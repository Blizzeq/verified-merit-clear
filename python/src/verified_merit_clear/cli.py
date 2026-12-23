"""CLI for clearing and inspecting plain-text .book auction files."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from verified_merit_clear import __version__
from verified_merit_clear.buggy_baselines import (
    clear_float_drift,
    clear_naive_price_bug,
    clear_negative_price_bug,
    clear_off_by_one,
)
from verified_merit_clear.clearing import clear_book, compute_price_bracket, verify_clearing
from verified_merit_clear.io_format import parse_book, result_to_dict
from verified_merit_clear.model import Book, validate_rattle_domain

_BASELINES = (
    ("float_drift", clear_float_drift),
    ("off_by_one", clear_off_by_one),
    ("negative_price_bug", clear_negative_price_bug),
    ("naive_price_bug", clear_naive_price_bug),
)


def _read_book(target: str) -> Book:
    raw = sys.stdin.read() if target == "-" else Path(target).read_text(encoding="utf-8")
    book = parse_book(raw)
    domain_errors = validate_rattle_domain(book)
    if domain_errors:
        joined = "; ".join(domain_errors)
        raise ValueError(f"Book violates Rattle domain bounds: {joined}")
    return book


def _format_text(book: Book) -> str:
    result = clear_book(book)
    bracket = compute_price_bracket(book, result)
    violations = verify_clearing(book, result)
    if violations:
        raise RuntimeError(f"Oracle invariant failure: {violations}")
    price_str = "None" if result.clearing_price_ticks is None else str(result.clearing_price_ticks)
    bracket_str = "None" if bracket is None else f"[{bracket[0]}, {bracket[1]}]"
    lines = [
        f"cleared_qty={result.cleared_qty}",
        f"clearing_price_ticks={price_str}",
        f"price_bracket_ticks={bracket_str}",
        "verify_clearing=true",
    ]
    for order, fill in zip(book.bids, result.bid_fills, strict=True):
        lines.append(f"B {order.order_id} price={order.price_ticks} fill={fill}/{order.qty_units}")
    for order, fill in zip(book.asks, result.ask_fills, strict=True):
        lines.append(f"A {order.order_id} price={order.price_ticks} fill={fill}/{order.qty_units}")
    return "\n".join(lines)


def _cmd_clear(target: str, fmt: str) -> int:
    book = _read_book(target)
    if fmt == "json":
        result = clear_book(book)
        bracket = compute_price_bracket(book, result)
        violations = verify_clearing(book, result)
        payload = result_to_dict(book, result, bracket)
        payload["violations"] = violations
        print(json.dumps(payload, indent=2))
        return 0 if not violations else 1
    print(_format_text(book))
    return 0


def _cmd_compare(target: str) -> int:
    book = _read_book(target)
    oracle = clear_book(book)
    print(f"oracle: cleared_qty={oracle.cleared_qty} p*={oracle.clearing_price_ticks} ok=true")
    for name, fn in _BASELINES:
        res = fn(book)
        violations = verify_clearing(book, res)
        codes = dict.fromkeys(v.split(":", 1)[0] for v in violations)
        status = "ok" if not violations else ",".join(codes)
        print(
            f"{name}: cleared_qty={res.cleared_qty} p*={res.clearing_price_ticks} status={status}"
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="merit-clear",
        description="Clear and inspect synthetic pay-as-clear .book auction files.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_clear = sub.add_parser("clear", help="Clear a .book file (or '-' for stdin).")
    p_clear.add_argument("book", help="Path to a .book file, or '-' for stdin.")
    p_clear.add_argument("--format", choices=("text", "json"), default="text")

    p_compare = sub.add_parser("compare", help="Compare oracle against all 4 buggy baselines.")
    p_compare.add_argument("book", help="Path to a .book file, or '-' for stdin.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "clear":
            return _cmd_clear(args.book, args.format)
        return _cmd_compare(args.book)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
