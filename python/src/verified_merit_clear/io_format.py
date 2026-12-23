"""Plain-text .book parsing/formatting and JSON result conversion."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from verified_merit_clear.model import Book, ClearResult, Order, Side, sort_book

_ASCII_UINT_RE = re.compile(r"[0-9]+")
_ASCII_INT_RE = re.compile(r"-?[0-9]+")


def parse_book(text: str) -> Book:
    """Parse '<B|A> <order_id> <price_ticks> <qty_units>' lines into a sorted Book."""
    orders: list[Order] = []
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 4:
            raise ValueError(
                f"Line {line_no}: expected 4 tokens '<B|A> <id> <price_ticks> <qty_units>', "
                f"got {len(parts)}: {raw_line!r}"
            )
        side_token, id_token, price_token, qty_token = parts
        if side_token not in ("B", "A"):
            raise ValueError(f"Line {line_no}: side must be 'B' or 'A', got {side_token!r}")
        side: Side = "B" if side_token == "B" else "A"
        if (
            _ASCII_UINT_RE.fullmatch(id_token) is None
            or _ASCII_INT_RE.fullmatch(price_token) is None
            or _ASCII_UINT_RE.fullmatch(qty_token) is None
        ):
            raise ValueError(f"Line {line_no}: invalid integer token in {raw_line!r}")
        order_id = int(id_token, 10)
        price_ticks = int(price_token, 10)
        qty_units = int(qty_token, 10)
        orders.append(
            Order(
                order_id=order_id,
                side=side,
                price_ticks=price_ticks,
                qty_units=qty_units,
            )
        )
    return sort_book(orders)


def load_book_file(path: Path) -> Book:
    return parse_book(path.read_text(encoding="utf-8"))


def format_book(book: Book, *, header: str | None = None) -> str:
    lines: list[str] = []
    if header:
        for comment in header.splitlines():
            lines.append(f"# {comment}".rstrip())
    for bid in book.bids:
        lines.append(f"B {bid.order_id} {bid.price_ticks} {bid.qty_units}")
    for ask in book.asks:
        lines.append(f"A {ask.order_id} {ask.price_ticks} {ask.qty_units}")
    return "\n".join(lines) + ("\n" if lines else "")


def result_to_dict(
    book: Book,
    result: ClearResult,
    bracket: tuple[int, int] | None,
) -> dict[str, Any]:
    return {
        "cleared_qty": result.cleared_qty,
        "clearing_price_ticks": result.clearing_price_ticks,
        "price_bracket_ticks": list(bracket) if bracket is not None else None,
        "bid_fills": [
            {
                "order_id": order.order_id,
                "price_ticks": order.price_ticks,
                "qty_units": order.qty_units,
                "fill_units": fill,
            }
            for order, fill in zip(book.bids, result.bid_fills, strict=True)
        ],
        "ask_fills": [
            {
                "order_id": order.order_id,
                "price_ticks": order.price_ticks,
                "qty_units": order.qty_units,
                "fill_units": fill,
            }
            for order, fill in zip(book.asks, result.ask_fills, strict=True)
        ],
    }
