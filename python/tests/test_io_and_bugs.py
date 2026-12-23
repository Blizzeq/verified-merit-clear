"""Tests for .book I/O format, expected example results, and buggy baselines."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from verified_merit_clear.clearing import clear_book, verify_clearing
from verified_merit_clear.demo import evaluate_examples, minimal_counterexamples
from verified_merit_clear.io_format import format_book, load_book_file, parse_book
from verified_merit_clear.model import Order, sort_book, validate_rattle_domain

EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "examples"


def test_parse_and_format_round_trip() -> None:
    raw = """
    # comment line
    B 10 5000 100
    A 3 2000 80
    B 2 5000 50
    A 1 4000 40
    """
    book = parse_book(raw)
    assert [(o.order_id, o.price_ticks, o.qty_units) for o in book.bids] == [
        (2, 5000, 50),
        (10, 5000, 100),
    ]
    assert [(o.order_id, o.price_ticks, o.qty_units) for o in book.asks] == [
        (3, 2000, 80),
        (1, 4000, 40),
    ]
    formatted = format_book(book, header="round-trip")
    assert formatted.startswith("# round-trip\n")
    assert parse_book(formatted) == book


def test_parse_rejects_malformed_lines() -> None:
    with pytest.raises(ValueError, match="expected 4 tokens"):
        parse_book("B 1 100\n")
    with pytest.raises(ValueError, match="side must be"):
        parse_book("X 1 100 10\n")
    with pytest.raises(ValueError, match="invalid integer"):
        parse_book("B 1 10.5 10\n")
    with pytest.raises(ValueError, match="invalid integer"):
        parse_book("B 1_0 100 10\n")
    with pytest.raises(ValueError, match="invalid integer"):
        parse_book("B \u0661 100 10\n")


def test_examples_match_expected_json() -> None:
    expected_path = EXAMPLES_DIR / "expected_results.json"
    assert expected_path.is_file()
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    actual = evaluate_examples(EXAMPLES_DIR)
    assert actual == expected


def test_all_example_books_in_rattle_domain() -> None:
    for path in sorted(EXAMPLES_DIR.glob("*.book")):
        book = load_book_file(path)
        assert validate_rattle_domain(book) == []
        res = clear_book(book)
        assert verify_clearing(book, res) == []


def test_every_buggy_baseline_has_real_counterexample() -> None:
    cxs = minimal_counterexamples()
    by_name = {cx.name: cx for cx in cxs}
    assert set(by_name.keys()) == {
        "float_drift",
        "off_by_one",
        "negative_price_bug",
        "naive_price_bug",
    }
    assert any("P2_MASS_BALANCE" in v for v in by_name["float_drift"].violations)
    assert any("P5_NO_UNEXECUTED_CROSS" in v for v in by_name["off_by_one"].violations)
    assert any("P3_INDIVIDUAL_RATIONALITY" in v for v in by_name["negative_price_bug"].violations)
    assert any("P4_MARGINAL_OPTIMALITY" in v for v in by_name["naive_price_bug"].violations)


def test_verify_clearing_catches_direct_violations() -> None:
    book = sort_book([Order(1, "B", 100, 10), Order(2, "A", 50, 10)])
    good = clear_book(book)
    assert verify_clearing(book, good) == []

    # P1: fill exceeds qty
    bad_p1 = type(good)(11, 75, (11,), (11,))
    assert any("P1_BOUNDS" in v for v in verify_clearing(book, bad_p1))

    # P2: cleared_qty disagrees with fills
    bad_p2 = type(good)(9, 75, (10,), (10,))
    assert any("P2_MASS_BALANCE" in v for v in verify_clearing(book, bad_p2))

    # P3: p* > bid price
    bad_p3 = type(good)(10, 120, (10,), (10,))
    assert any("P3_INDIVIDUAL_RATIONALITY" in v for v in verify_clearing(book, bad_p3))

    # P4: strictly in-the-money bid not fully filled
    bad_p4 = type(good)(5, 75, (5,), (5,))
    assert any("P4_MARGINAL_OPTIMALITY" in v for v in verify_clearing(book, bad_p4))

    # P5: cleared_qty == 0 despite crossing pair
    bad_p5 = type(good)(0, None, (0,), (0,))
    assert any("P5_NO_UNEXECUTED_CROSS" in v for v in verify_clearing(book, bad_p5))

    # Negative fill with matching positive total must report P1 without raising
    neg_book = sort_book(
        [
            Order(1, "B", 100, 10),
            Order(2, "B", 90, 10),
            Order(3, "A", 50, 10),
        ]
    )
    bad_neg = type(good)(1, 75, (-1, 2), (1,))
    violations = verify_clearing(neg_book, bad_neg)
    assert any("P1_BOUNDS" in v for v in violations)
