"""Run oracle on examples and print minimal buggy-baseline counterexamples."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from verified_merit_clear.buggy_baselines import (
    clear_float_drift,
    clear_naive_price_bug,
    clear_negative_price_bug,
    clear_off_by_one,
)
from verified_merit_clear.clearing import clear_book, compute_price_bracket, verify_clearing
from verified_merit_clear.io_format import load_book_file, result_to_dict
from verified_merit_clear.model import Book, ClearResult, Order, sort_book


@dataclass(frozen=True, slots=True)
class Counterexample:
    name: str
    description: str
    book: Book
    expected: ClearResult
    actual: ClearResult
    violations: tuple[str, ...]


def minimal_counterexamples() -> list[Counterexample]:
    cases: list[tuple[str, str, Callable[[Book], ClearResult], Book]] = [
        (
            "float_drift",
            "IEEE 754 float64 qty*0.01 truncated via int(v*100) breaks mass balance on (29, 29)/58",
            clear_float_drift,
            sort_book(
                [
                    Order(order_id=1, side="B", price_ticks=10_000, qty_units=29),
                    Order(order_id=2, side="B", price_ticks=9_000, qty_units=29),
                    Order(order_id=3, side="A", price_ticks=5_000, qty_units=58),
                ]
            ),
        ),
        (
            "off_by_one",
            "Strict '>' match condition skips exact-price marginal cross (bid == ask == 5000)",
            clear_off_by_one,
            sort_book(
                [
                    Order(order_id=1, side="B", price_ticks=5_000, qty_units=100),
                    Order(order_id=2, side="A", price_ticks=5_000, qty_units=100),
                ]
            ),
        ),
        (
            "negative_price_bug",
            "Clamping p* to max(0, p*) violates individual rationality on negative wind prices",
            clear_negative_price_bug,
            sort_book(
                [
                    Order(order_id=1, side="B", price_ticks=-1_000, qty_units=100),
                    Order(order_id=2, side="A", price_ticks=-2_000, qty_units=100),
                ]
            ),
        ),
        (
            "naive_price_bug",
            "Setting p* = last_bid_price ignores partial marginal ask fill and breaks optimality",
            clear_naive_price_bug,
            sort_book(
                [
                    Order(order_id=1, side="B", price_ticks=10_000, qty_units=50),
                    Order(order_id=2, side="A", price_ticks=5_000, qty_units=100),
                ]
            ),
        ),
    ]

    results: list[Counterexample] = []
    for name, description, fn, book in cases:
        expected = clear_book(book)
        actual = fn(book)
        ref_violations = verify_clearing(book, expected)
        if ref_violations:
            raise AssertionError(f"Reference oracle failed on {name}: {ref_violations}")
        bug_violations = verify_clearing(book, actual)
        if not bug_violations:
            raise AssertionError(f"Expected counterexample for {name}, but no violation found")
        results.append(
            Counterexample(
                name=name,
                description=description,
                book=book,
                expected=expected,
                actual=actual,
                violations=tuple(bug_violations),
            )
        )
    return results


def evaluate_examples(examples_dir: Path) -> dict[str, object]:
    outputs: dict[str, object] = {}
    for path in sorted(examples_dir.glob("*.book")):
        book = load_book_file(path)
        result = clear_book(book)
        violations = verify_clearing(book, result)
        if violations:
            raise AssertionError(f"Oracle failed on {path.name}: {violations}")
        bracket = compute_price_bracket(book, result)
        outputs[path.name] = result_to_dict(book, result, bracket)
    return outputs


def _default_examples_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "examples"


def main() -> None:
    examples_dir = _default_examples_dir()
    print("=== Examples ===")
    if examples_dir.is_dir():
        outputs = evaluate_examples(examples_dir)
        print(json.dumps(outputs, indent=2, sort_keys=True))
    else:
        print(f"Examples directory not found: {examples_dir}")

    print("\n=== Buggy Baseline Counterexamples ===")
    for cx in minimal_counterexamples():
        print(f"\n[{cx.name}] {cx.description}")
        print(f"  bids: {[(o.order_id, o.price_ticks, o.qty_units) for o in cx.book.bids]}")
        print(f"  asks: {[(o.order_id, o.price_ticks, o.qty_units) for o in cx.book.asks]}")
        print(
            f"  oracle: cleared={cx.expected.cleared_qty}, "
            f"p*={cx.expected.clearing_price_ticks}, "
            f"bid_fills={list(cx.expected.bid_fills)}, ask_fills={list(cx.expected.ask_fills)}"
        )
        print(
            f"  buggy:  cleared={cx.actual.cleared_qty}, "
            f"p*={cx.actual.clearing_price_ticks}, "
            f"bid_fills={list(cx.actual.bid_fills)}, ask_fills={list(cx.actual.ask_fills)}"
        )
        for v in cx.violations:
            print(f"  FAIL -> {v}")


if __name__ == "__main__":
    main()
