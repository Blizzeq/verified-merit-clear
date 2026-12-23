"""Unit tests for exact pay-as-clear auction clearing."""

from __future__ import annotations

import pytest

from verified_merit_clear.clearing import (
    clear_book,
    compute_price_bracket,
    midpoint_price,
    verify_clearing,
)
from verified_merit_clear.model import (
    I64_MAX,
    I64_MIN,
    MAX_PRICE_TICKS,
    MAX_TOTAL_QTY,
    MIN_PRICE_TICKS,
    U64_MAX,
    Book,
    Order,
    sort_book,
    validate_rattle_domain,
)


def test_empty_book() -> None:
    book = Book()
    res = clear_book(book)
    assert res.cleared_qty == 0
    assert res.clearing_price_ticks is None
    assert res.bid_fills == ()
    assert res.ask_fills == ()
    assert verify_clearing(book, res) == []
    assert compute_price_bracket(book, res) is None


def test_single_bid_only() -> None:
    book = sort_book([Order(order_id=1, side="B", price_ticks=5000, qty_units=100)])
    res = clear_book(book)
    assert res.cleared_qty == 0
    assert res.clearing_price_ticks is None
    assert res.bid_fills == (0,)
    assert res.ask_fills == ()
    assert verify_clearing(book, res) == []


def test_single_ask_only() -> None:
    book = sort_book([Order(order_id=2, side="A", price_ticks=1000, qty_units=100)])
    res = clear_book(book)
    assert res.cleared_qty == 0
    assert res.clearing_price_ticks is None
    assert res.bid_fills == ()
    assert res.ask_fills == (0,)
    assert verify_clearing(book, res) == []


def test_no_cross() -> None:
    book = sort_book(
        [
            Order(1, "B", 3200, 250),
            Order(2, "B", 2800, 300),
            Order(10, "A", 3500, 200),
            Order(11, "A", 4200, 350),
        ]
    )
    res = clear_book(book)
    assert res.cleared_qty == 0
    assert res.clearing_price_ticks is None
    assert res.bid_fills == (0, 0)
    assert res.ask_fills == (0, 0)
    assert verify_clearing(book, res) == []


def test_exact_match_midpoint_and_odd_difference() -> None:
    book = sort_book(
        [
            Order(1, "B", 101, 50),
            Order(2, "A", 100, 50),
        ]
    )
    res = clear_book(book)
    assert res.cleared_qty == 50
    assert res.clearing_price_ticks == 100  # 100 + (101 - 100) // 2
    assert res.bid_fills == (50,)
    assert res.ask_fills == (50,)
    assert compute_price_bracket(book, res) == (100, 101)
    assert verify_clearing(book, res) == []


def test_exact_equal_price_cross() -> None:
    book = sort_book(
        [
            Order(1, "B", 4500, 200),
            Order(2, "A", 4500, 200),
        ]
    )
    res = clear_book(book)
    assert res.cleared_qty == 200
    assert res.clearing_price_ticks == 4500
    assert verify_clearing(book, res) == []


def test_partial_marginal_bid_fill() -> None:
    book = sort_book(
        [
            Order(1, "B", 8000, 100),
            Order(2, "A", 4000, 60),
        ]
    )
    res = clear_book(book)
    assert res.cleared_qty == 60
    assert res.clearing_price_ticks == 8000
    assert res.bid_fills == (60,)
    assert res.ask_fills == (60,)
    assert compute_price_bracket(book, res) == (8000, 8000)
    assert verify_clearing(book, res) == []


def test_partial_marginal_ask_fill() -> None:
    book = sort_book(
        [
            Order(1, "B", 10000, 50),
            Order(2, "A", 5000, 100),
        ]
    )
    res = clear_book(book)
    assert res.cleared_qty == 50
    assert res.clearing_price_ticks == 5000
    assert res.bid_fills == (50,)
    assert res.ask_fills == (50,)
    assert compute_price_bracket(book, res) == (5000, 5000)
    assert verify_clearing(book, res) == []


def test_negative_prices_exact_midpoint_matches_truncating_div() -> None:
    # lo = -101, hi = -100 -> hi - lo = 1 -> lo + 1 // 2 = -101
    # Matches Rust/Rattle lo + (hi - lo) / 2 even for negative endpoints.
    book = sort_book(
        [
            Order(1, "B", -100, 80),
            Order(2, "A", -101, 80),
        ]
    )
    res = clear_book(book)
    assert res.cleared_qty == 80
    assert res.clearing_price_ticks == -101
    assert midpoint_price(-101, -100) == -101
    assert verify_clearing(book, res) == []


def test_negative_price_oversupply_with_partial_bid() -> None:
    book = sort_book(
        [
            Order(1, "B", 8000, 5000),
            Order(2, "B", -1000, 4000),
            Order(3, "B", -3000, 4000),
            Order(4, "B", -8000, 3000),
            Order(101, "A", -15000, 4000),
            Order(102, "A", -5000, 6000),
            Order(103, "A", -2500, 5000),
            Order(104, "A", 1200, 4000),
        ]
    )
    res = clear_book(book)
    assert res.cleared_qty == 10000
    assert res.clearing_price_ticks == -3000
    assert res.bid_fills == (5000, 4000, 1000, 0)
    assert res.ask_fills == (4000, 6000, 0, 0)
    assert compute_price_bracket(book, res) == (-3000, -3000)
    assert verify_clearing(book, res) == []


def test_price_ties_deterministic_order_id_priority() -> None:
    book = sort_book(
        [
            Order(12, "B", 4500, 3000),
            Order(5, "B", 7000, 4000),
            Order(8, "B", 4500, 2500),
            Order(15, "B", 3000, 2000),
            Order(22, "A", 4500, 2000),
            Order(20, "A", 2000, 3000),
            Order(25, "A", 6000, 4000),
        ]
    )
    assert [o.order_id for o in book.bids] == [5, 8, 12, 15]
    assert [o.order_id for o in book.asks] == [20, 22, 25]
    res = clear_book(book)
    assert res.cleared_qty == 5000
    assert res.clearing_price_ticks == 4500
    assert res.bid_fills == (4000, 1000, 0, 0)
    assert res.ask_fills == (3000, 2000, 0)
    assert verify_clearing(book, res) == []


def test_both_sides_exhausted_with_gap_bracket() -> None:
    book = sort_book(
        [
            Order(1, "B", 9000, 300),
            Order(2, "B", 6000, 200),
            Order(3, "A", 2000, 250),
            Order(4, "A", 4000, 250),
        ]
    )
    res = clear_book(book)
    assert res.cleared_qty == 500
    assert compute_price_bracket(book, res) == (4000, 6000)
    assert res.clearing_price_ticks == 5000
    assert verify_clearing(book, res) == []


def test_extreme_i64_and_u64_magnitudes() -> None:
    book = sort_book(
        [
            Order(1, "B", I64_MAX, U64_MAX // 2),
            Order(2, "B", I64_MAX - 10, U64_MAX // 2),
            Order(3, "A", I64_MIN, U64_MAX // 2),
            Order(4, "A", I64_MIN + 10, U64_MAX // 2),
        ]
    )
    res = clear_book(book)
    assert res.cleared_qty == (U64_MAX // 2) * 2
    assert res.clearing_price_ticks is not None
    assert I64_MIN + 10 <= res.clearing_price_ticks <= I64_MAX - 10
    assert verify_clearing(book, res) == []
    # Confirm validate_rattle_domain properly flags out-of-domain bounds.
    domain_errors = validate_rattle_domain(book)
    assert len(domain_errors) >= 4


def test_rattle_domain_boundaries() -> None:
    valid_book = sort_book(
        [
            Order(1, "B", MAX_PRICE_TICKS, MAX_TOTAL_QTY),
            Order(2, "A", MIN_PRICE_TICKS, MAX_TOTAL_QTY),
        ]
    )
    assert validate_rattle_domain(valid_book) == []
    res = clear_book(valid_book)
    assert res.cleared_qty == MAX_TOTAL_QTY
    assert res.clearing_price_ticks == MIN_PRICE_TICKS + (MAX_PRICE_TICKS - MIN_PRICE_TICKS) // 2
    assert verify_clearing(valid_book, res) == []

    overflow_book = sort_book(
        [
            Order(1, "B", MAX_PRICE_TICKS + 1, MAX_TOTAL_QTY + 1),
            Order(2, "A", MIN_PRICE_TICKS - 1, 1),
        ]
    )
    errs = validate_rattle_domain(overflow_book)
    assert len(errs) == 3


def test_model_validation_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="strictly positive"):
        Order(1, "B", 100, 0)
    with pytest.raises(ValueError, match="non-negative"):
        Order(-1, "B", 100, 10)
    with pytest.raises(ValueError, match="non-negative"):
        Order(1.5, "B", 100, 10)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Duplicate order_id"):
        sort_book([Order(1, "B", 100, 10), Order(1, "A", 90, 10)])
    with pytest.raises(ValueError, match="not canonically sorted"):
        Book(bids=(Order(1, "B", 100, 10), Order(2, "B", 200, 10)), asks=())
    with pytest.raises(ValueError, match="Expected lo <= hi"):
        midpoint_price(200, 100)
