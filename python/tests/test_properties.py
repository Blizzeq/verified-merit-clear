"""Property-based and differential fuzz tests for clear_book."""

from __future__ import annotations

import random

from hypothesis import given, settings
from hypothesis import strategies as st

from verified_merit_clear.clearing import (
    clear_book,
    compute_price_bracket,
    midpoint_price,
    verify_clearing,
)
from verified_merit_clear.model import (
    MAX_PRICE_TICKS,
    MIN_PRICE_TICKS,
    Book,
    Order,
    sort_book,
    validate_rattle_domain,
)

DETERMINISTIC_FUZZ_COUNT = 10_000


def _max_social_welfare_qty(book: Book) -> int:
    """Compute maximum feasible trade volume via exact prefix-sum crossing.

    Independent of the two-pointer implementation in clear_book.
    """
    bid_prices: list[int] = []
    for order in book.bids:
        bid_prices.extend([order.price_ticks] * order.qty_units)
    ask_prices: list[int] = []
    for order in book.asks:
        ask_prices.extend([order.price_ticks] * order.qty_units)
    matched = 0
    for bp, ap in zip(bid_prices, ask_prices, strict=False):
        if bp >= ap:
            matched += 1
        else:
            break
    return matched


@st.composite
def random_books(draw: st.DrawFn) -> Book:
    n_orders = draw(st.integers(min_value=0, max_value=24))
    orders: list[Order] = []
    for oid in range(1, n_orders + 1):
        side = draw(st.sampled_from(["B", "A"]))
        # Bias toward tight bands so ties and partial fills occur frequently.
        price = draw(
            st.one_of(
                st.integers(min_value=-200, max_value=200),
                st.integers(min_value=MIN_PRICE_TICKS, max_value=MAX_PRICE_TICKS),
            )
        )
        qty = draw(st.integers(min_value=1, max_value=5_000))
        orders.append(Order(order_id=oid, side=side, price_ticks=price, qty_units=qty))
    return sort_book(orders)


@settings(max_examples=1_000, deadline=None, derandomize=True)
@given(book=random_books())
def test_hypothesis_all_invariants_and_midpoint(book: Book) -> None:
    assert validate_rattle_domain(book) == []
    res = clear_book(book)
    assert verify_clearing(book, res) == []
    bracket = compute_price_bracket(book, res)
    if res.cleared_qty == 0:
        assert bracket is None
        assert res.clearing_price_ticks is None
    else:
        assert bracket is not None
        lo, hi = bracket
        assert lo <= hi
        assert res.clearing_price_ticks == midpoint_price(lo, hi)


def test_deterministic_fuzz_10000_books() -> None:
    """Fuzz 10,000 seeded random books including negative prices, ties, and single-unit lots."""
    rng = random.Random(20261222)
    cleared_cases = 0
    negative_price_cases = 0
    tie_cases = 0

    for _ in range(DETERMINISTIC_FUZZ_COUNT):
        n_orders = rng.randint(0, 30)
        # Alternate between narrow tie-heavy buckets and full energy-market domain.
        narrow = rng.random() < 0.7
        orders: list[Order] = []
        for oid in range(1, n_orders + 1):
            side = "B" if rng.random() < 0.5 else "A"
            if narrow:
                price = rng.randint(-50, 50) * 10
            else:
                price = rng.randint(MIN_PRICE_TICKS, MAX_PRICE_TICKS)
            qty = rng.randint(1, 1000)
            orders.append(Order(order_id=oid, side=side, price_ticks=price, qty_units=qty))

        book = sort_book(orders)
        res = clear_book(book)
        assert verify_clearing(book, res) == []

        if res.cleared_qty > 0:
            cleared_cases += 1
            assert res.clearing_price_ticks is not None
            if res.clearing_price_ticks < 0:
                negative_price_cases += 1
            bid_prices = {o.price_ticks for o in book.bids}
            ask_prices = {o.price_ticks for o in book.asks}
            if res.clearing_price_ticks in bid_prices and res.clearing_price_ticks in ask_prices:
                tie_cases += 1
            bracket = compute_price_bracket(book, res)
            assert bracket is not None
            lo, hi = bracket
            assert res.clearing_price_ticks == midpoint_price(lo, hi)
            # Verify negative-safe equivalence with naive truncation toward zero on (hi - lo).
            assert lo + int((hi - lo) / 2) == res.clearing_price_ticks

    assert cleared_cases == 8_699
    assert negative_price_cases == 2_955
    assert tie_cases == 492


def test_differential_against_unit_expansion_oracle() -> None:
    """Compare clear_book against brute-force unit-by-unit welfare maximization."""
    rng = random.Random(42)
    for _ in range(500):
        n_orders = rng.randint(0, 12)
        orders = [
            Order(
                order_id=oid,
                side="B" if rng.random() < 0.5 else "A",
                price_ticks=rng.randint(-15, 15),
                qty_units=rng.randint(1, 8),
            )
            for oid in range(1, n_orders + 1)
        ]
        book = sort_book(orders)
        res = clear_book(book)
        assert verify_clearing(book, res) == []
        assert res.cleared_qty == _max_social_welfare_qty(book)
