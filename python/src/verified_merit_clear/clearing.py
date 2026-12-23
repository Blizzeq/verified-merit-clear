"""Exact fixed-point pay-as-clear clearing and independent invariant checker."""

from __future__ import annotations

from verified_merit_clear.model import Book, ClearResult


def clear_book(book: Book) -> ClearResult:
    """Two-pointer uniform-price clearing using p* = lo + (hi - lo) // 2.

    Because hi - lo >= 0 always holds, Python floor division (//) and Rust/Rattle
    truncating division (/) agree on every input, including negative prices.
    """
    bids = book.bids
    asks = book.asks
    bid_fills = [0] * len(bids)
    ask_fills = [0] * len(asks)

    if not bids or not asks:
        return ClearResult(
            cleared_qty=0,
            clearing_price_ticks=None,
            bid_fills=tuple(bid_fills),
            ask_fills=tuple(ask_fills),
        )

    bi = 0
    ai = 0
    bid_rem = bids[0].qty_units
    ask_rem = asks[0].qty_units
    cleared_qty = 0
    last_bid_idx = -1
    last_ask_idx = -1

    while bi < len(bids) and ai < len(asks):
        if bids[bi].price_ticks < asks[ai].price_ticks:
            break

        trade = bid_rem if bid_rem < ask_rem else ask_rem
        bid_fills[bi] += trade
        ask_fills[ai] += trade
        cleared_qty += trade
        last_bid_idx = bi
        last_ask_idx = ai
        bid_rem -= trade
        ask_rem -= trade

        if bid_rem == 0:
            bi += 1
            if bi < len(bids):
                bid_rem = bids[bi].qty_units
        if ask_rem == 0:
            ai += 1
            if ai < len(asks):
                ask_rem = asks[ai].qty_units

    if cleared_qty == 0:
        return ClearResult(
            cleared_qty=0,
            clearing_price_ticks=None,
            bid_fills=tuple(bid_fills),
            ask_fills=tuple(ask_fills),
        )

    lo = asks[last_ask_idx].price_ticks
    if bi < len(bids) and bids[bi].price_ticks > lo:
        lo = bids[bi].price_ticks

    hi = bids[last_bid_idx].price_ticks
    if ai < len(asks) and asks[ai].price_ticks < hi:
        hi = asks[ai].price_ticks

    # hi - lo >= 0 avoids negative-dividend rounding divergence across languages.
    clearing_price_ticks = lo + (hi - lo) // 2

    return ClearResult(
        cleared_qty=cleared_qty,
        clearing_price_ticks=clearing_price_ticks,
        bid_fills=tuple(bid_fills),
        ask_fills=tuple(ask_fills),
    )


def compute_price_bracket(book: Book, result: ClearResult) -> tuple[int, int] | None:
    if result.cleared_qty == 0:
        return None

    accepted_bid_prices = [
        order.price_ticks
        for order, fill in zip(book.bids, result.bid_fills, strict=True)
        if fill > 0
    ]
    accepted_ask_prices = [
        order.price_ticks
        for order, fill in zip(book.asks, result.ask_fills, strict=True)
        if fill > 0
    ]
    if not accepted_bid_prices or not accepted_ask_prices:
        raise ValueError("cleared_qty > 0 requires at least one accepted bid and ask")

    unfilled_bid_prices = [
        order.price_ticks
        for order, fill in zip(book.bids, result.bid_fills, strict=True)
        if fill < order.qty_units
    ]
    unfilled_ask_prices = [
        order.price_ticks
        for order, fill in zip(book.asks, result.ask_fills, strict=True)
        if fill < order.qty_units
    ]

    lo = max(accepted_ask_prices)
    if unfilled_bid_prices:
        lo = max(lo, max(unfilled_bid_prices))

    hi = min(accepted_bid_prices)
    if unfilled_ask_prices:
        hi = min(hi, min(unfilled_ask_prices))

    return (lo, hi)


def verify_clearing(book: Book, result: ClearResult) -> list[str]:
    """Check P1-P5 independently of clear_book; returns empty list if valid."""
    violations: list[str] = []

    if len(result.bid_fills) != len(book.bids):
        violations.append(
            f"P1_BOUNDS: bid_fills length {len(result.bid_fills)} != bids length {len(book.bids)}"
        )
        return violations
    if len(result.ask_fills) != len(book.asks):
        violations.append(
            f"P1_BOUNDS: ask_fills length {len(result.ask_fills)} != asks length {len(book.asks)}"
        )
        return violations

    # P1: fill bounds
    for order, fill in zip(book.bids, result.bid_fills, strict=True):
        if fill < 0 or fill > order.qty_units:
            violations.append(
                f"P1_BOUNDS: bid {order.order_id} fill {fill} outside [0, {order.qty_units}]"
            )
    for order, fill in zip(book.asks, result.ask_fills, strict=True):
        if fill < 0 or fill > order.qty_units:
            violations.append(
                f"P1_BOUNDS: ask {order.order_id} fill {fill} outside [0, {order.qty_units}]"
            )

    # P2: mass balance
    sum_buy = sum(result.bid_fills)
    sum_sell = sum(result.ask_fills)
    if result.cleared_qty < 0:
        violations.append(f"P2_MASS_BALANCE: negative cleared_qty {result.cleared_qty}")
    if sum_buy != sum_sell or sum_buy != result.cleared_qty:
        violations.append(
            f"P2_MASS_BALANCE: sum_buy={sum_buy}, sum_sell={sum_sell}, "
            f"cleared_qty={result.cleared_qty}"
        )

    if result.cleared_qty == 0:
        if result.clearing_price_ticks is not None:
            violations.append(
                "P2_MASS_BALANCE: cleared_qty is 0 but clearing_price_ticks is "
                f"{result.clearing_price_ticks}"
            )
        # P5: unexecuted profitable cross when nothing cleared
        if book.bids and book.asks and book.bids[0].price_ticks >= book.asks[0].price_ticks:
            violations.append(
                f"P5_NO_UNEXECUTED_CROSS: cleared_qty is 0 despite crossing pair "
                f"bid={book.bids[0].price_ticks} >= ask={book.asks[0].price_ticks}"
            )
        return violations

    p_star = result.clearing_price_ticks
    if p_star is None:
        violations.append(
            "P3_INDIVIDUAL_RATIONALITY: cleared_qty > 0 but clearing_price_ticks is None"
        )
        return violations

    # P3: individual rationality
    for order, fill in zip(book.bids, result.bid_fills, strict=True):
        if fill > 0 and order.price_ticks < p_star:
            violations.append(
                f"P3_INDIVIDUAL_RATIONALITY: accepted bid {order.order_id} "
                f"price {order.price_ticks} < p* {p_star}"
            )
    for order, fill in zip(book.asks, result.ask_fills, strict=True):
        if fill > 0 and order.price_ticks > p_star:
            violations.append(
                f"P3_INDIVIDUAL_RATIONALITY: accepted ask {order.order_id} "
                f"price {order.price_ticks} > p* {p_star}"
            )

    # P4: strict marginal optimality
    for order, fill in zip(book.bids, result.bid_fills, strict=True):
        if order.price_ticks > p_star and fill != order.qty_units:
            violations.append(
                f"P4_MARGINAL_OPTIMALITY: bid {order.order_id} "
                f"price {order.price_ticks} > p* {p_star} not fully filled "
                f"({fill}/{order.qty_units})"
            )
    for order, fill in zip(book.asks, result.ask_fills, strict=True):
        if order.price_ticks < p_star and fill != order.qty_units:
            violations.append(
                f"P4_MARGINAL_OPTIMALITY: ask {order.order_id} "
                f"price {order.price_ticks} < p* {p_star} not fully filled "
                f"({fill}/{order.qty_units})"
            )

    # P5: no unexecuted cross and p* within valid bracket
    unfilled_bids = [
        order
        for order, fill in zip(book.bids, result.bid_fills, strict=True)
        if fill < order.qty_units
    ]
    unfilled_asks = [
        order
        for order, fill in zip(book.asks, result.ask_fills, strict=True)
        if fill < order.qty_units
    ]
    if unfilled_bids and unfilled_asks:
        max_unfilled_bid = max(o.price_ticks for o in unfilled_bids)
        min_unfilled_ask = min(o.price_ticks for o in unfilled_asks)
        if max_unfilled_bid >= min_unfilled_ask:
            violations.append(
                f"P5_NO_UNEXECUTED_CROSS: unfilled bid {max_unfilled_bid} >= "
                f"unfilled ask {min_unfilled_ask}"
            )

    if (
        sum_buy > 0
        and sum_sell > 0
        and not any(f < 0 for f in (*result.bid_fills, *result.ask_fills))
    ):
        bracket = compute_price_bracket(book, result)
        if bracket is not None:
            lo, hi = bracket
            if lo > hi:
                violations.append(
                    f"P5_NO_UNEXECUTED_CROSS: empty clearing price bracket [{lo}, {hi}]"
                )
            elif p_star < lo or p_star > hi:
                violations.append(
                    f"P5_NO_UNEXECUTED_CROSS: p* {p_star} outside valid bracket [{lo}, {hi}]"
                )

    return violations


def midpoint_price(lo: int, hi: int) -> int:
    if lo > hi:
        raise ValueError(f"Expected lo <= hi, got lo={lo}, hi={hi}")
    return lo + (hi - lo) // 2
