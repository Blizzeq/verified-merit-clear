"""Buggy clearing baselines illustrating concrete invariant failures."""

from __future__ import annotations

from verified_merit_clear.clearing import clear_book
from verified_merit_clear.model import Book, ClearResult


def clear_float_drift(book: Book) -> ClearResult:
    bids = book.bids
    asks = book.asks
    bid_fills_f = [0.0] * len(bids)
    ask_fills_f = [0.0] * len(asks)

    if not bids or not asks:
        return ClearResult(
            cleared_qty=0,
            clearing_price_ticks=None,
            bid_fills=tuple(0 for _ in bids),
            ask_fills=tuple(0 for _ in asks),
        )

    bi = 0
    ai = 0
    bid_rem = bids[0].qty_units * 0.01
    ask_rem = asks[0].qty_units * 0.01
    cleared_f = 0.0
    last_bid_idx = -1
    last_ask_idx = -1

    while bi < len(bids) and ai < len(asks):
        if bids[bi].price_ticks < asks[ai].price_ticks:
            break
        trade = bid_rem if bid_rem < ask_rem else ask_rem
        bid_fills_f[bi] += trade
        ask_fills_f[ai] += trade
        cleared_f += trade
        last_bid_idx = bi
        last_ask_idx = ai
        bid_rem -= trade
        ask_rem -= trade

        if bid_rem <= 0.0:
            bi += 1
            if bi < len(bids):
                bid_rem = bids[bi].qty_units * 0.01
        if ask_rem <= 0.0:
            ai += 1
            if ai < len(asks):
                ask_rem = asks[ai].qty_units * 0.01

    if cleared_f <= 0.0:
        return ClearResult(
            cleared_qty=0,
            clearing_price_ticks=None,
            bid_fills=tuple(0 for _ in bids),
            ask_fills=tuple(0 for _ in asks),
        )

    # 29 * 0.01 * 100.0 == 28.999999999999996, so int() truncates to 28.
    bid_fills = tuple(int(v * 100.0) for v in bid_fills_f)
    ask_fills = tuple(int(v * 100.0) for v in ask_fills_f)
    cleared_qty = int(cleared_f * 100.0)

    lo = asks[last_ask_idx].price_ticks
    if bi < len(bids) and bids[bi].price_ticks > lo:
        lo = bids[bi].price_ticks
    hi = bids[last_bid_idx].price_ticks
    if ai < len(asks) and asks[ai].price_ticks < hi:
        hi = asks[ai].price_ticks
    p_star = lo + (hi - lo) // 2

    return ClearResult(
        cleared_qty=cleared_qty,
        clearing_price_ticks=p_star,
        bid_fills=bid_fills,
        ask_fills=ask_fills,
    )


def clear_off_by_one(book: Book) -> ClearResult:
    bids = book.bids
    asks = book.asks
    bid_fills = [0] * len(bids)
    ask_fills = [0] * len(asks)

    if not bids or not asks:
        return ClearResult(0, None, tuple(bid_fills), tuple(ask_fills))

    bi = 0
    ai = 0
    bid_rem = bids[0].qty_units
    ask_rem = asks[0].qty_units
    cleared_qty = 0
    last_bid_idx = -1
    last_ask_idx = -1

    while bi < len(bids) and ai < len(asks):
        # Skips equal-price marginal crosses where bid == ask.
        if bids[bi].price_ticks <= asks[ai].price_ticks:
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
        return ClearResult(0, None, tuple(bid_fills), tuple(ask_fills))

    lo = asks[last_ask_idx].price_ticks
    if bi < len(bids) and bids[bi].price_ticks > lo:
        lo = bids[bi].price_ticks
    hi = bids[last_bid_idx].price_ticks
    if ai < len(asks) and asks[ai].price_ticks < hi:
        hi = asks[ai].price_ticks
    p_star = lo + (hi - lo) // 2

    return ClearResult(cleared_qty, p_star, tuple(bid_fills), tuple(ask_fills))


def clear_negative_price_bug(book: Book) -> ClearResult:
    res = clear_book(book)
    if res.clearing_price_ticks is None or res.clearing_price_ticks >= 0:
        return res
    return ClearResult(
        cleared_qty=res.cleared_qty,
        clearing_price_ticks=0,
        bid_fills=res.bid_fills,
        ask_fills=res.ask_fills,
    )


def clear_naive_price_bug(book: Book) -> ClearResult:
    res = clear_book(book)
    if res.cleared_qty == 0:
        return res
    last_bid_idx = max(i for i, fill in enumerate(res.bid_fills) if fill > 0)
    return ClearResult(
        cleared_qty=res.cleared_qty,
        clearing_price_ticks=book.bids[last_bid_idx].price_ticks,
        bid_fills=res.bid_fills,
        ask_fills=res.ask_fills,
    )
