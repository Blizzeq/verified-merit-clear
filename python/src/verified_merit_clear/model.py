"""Order, Book, ClearResult types and fixed-point domain bounds."""

from __future__ import annotations

import itertools
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

Side = Literal["B", "A"]

# 1 price tick = 0.01 EUR/MWh, 1 qty unit = 0.01 MWh.
TICK_SCALE = 100
QTY_SCALE = 100

# Bounded integer domain shared with the Rattle core so sums and midpoint
# differences stay well inside signed i64 / unsigned u64.
MIN_PRICE_TICKS = -50_000
MAX_PRICE_TICKS = 500_000
MAX_TOTAL_QTY = 1_000_000_000_000

I64_MIN = -(1 << 63)
I64_MAX = (1 << 63) - 1
U64_MAX = (1 << 64) - 1


@dataclass(frozen=True, slots=True)
class Order:
    order_id: int
    side: Side
    price_ticks: int
    qty_units: int

    def __post_init__(self) -> None:
        if isinstance(self.order_id, bool) or self.order_id < 0:
            raise ValueError(f"order_id must be a non-negative integer, got {self.order_id!r}")
        if self.side not in ("B", "A"):
            raise ValueError(f"side must be 'B' or 'A', got {self.side!r}")
        if isinstance(self.price_ticks, bool) or not isinstance(self.price_ticks, int):
            raise ValueError(f"price_ticks must be an int, got {self.price_ticks!r}")
        if isinstance(self.qty_units, bool) or not isinstance(self.qty_units, int):
            raise ValueError(f"qty_units must be an int, got {self.qty_units!r}")
        if self.qty_units <= 0:
            raise ValueError(f"qty_units must be strictly positive, got {self.qty_units}")


@dataclass(frozen=True, slots=True)
class Book:
    """Bids sorted descending, asks ascending; ties broken by ascending order_id."""

    bids: tuple[Order, ...] = ()
    asks: tuple[Order, ...] = ()

    def __post_init__(self) -> None:
        seen_ids: set[int] = set()
        for prev, curr in _adjacent_pairs(self.bids):
            if curr.side != "B":
                raise ValueError(f"Non-bid order in bids: {curr}")
            if (prev.price_ticks, -prev.order_id) < (curr.price_ticks, -curr.order_id):
                raise ValueError(f"Bids not canonically sorted: {prev} before {curr}")
        for b in self.bids:
            if b.side != "B":
                raise ValueError(f"Non-bid order in bids: {b}")
            if b.order_id in seen_ids:
                raise ValueError(f"Duplicate order_id: {b.order_id}")
            seen_ids.add(b.order_id)

        for prev, curr in _adjacent_pairs(self.asks):
            if curr.side != "A":
                raise ValueError(f"Non-ask order in asks: {curr}")
            if (prev.price_ticks, prev.order_id) > (curr.price_ticks, curr.order_id):
                raise ValueError(f"Asks not canonically sorted: {prev} before {curr}")
        for a in self.asks:
            if a.side != "A":
                raise ValueError(f"Non-ask order in asks: {a}")
            if a.order_id in seen_ids:
                raise ValueError(f"Duplicate order_id: {a.order_id}")
            seen_ids.add(a.order_id)

    @property
    def total_bid_qty(self) -> int:
        return sum(order.qty_units for order in self.bids)

    @property
    def total_ask_qty(self) -> int:
        return sum(order.qty_units for order in self.asks)


@dataclass(frozen=True, slots=True)
class ClearResult:
    cleared_qty: int
    clearing_price_ticks: int | None
    bid_fills: tuple[int, ...]
    ask_fills: tuple[int, ...]


def _adjacent_pairs(items: tuple[Order, ...]) -> Iterable[tuple[Order, Order]]:
    return itertools.pairwise(items)


def sort_book(orders: Iterable[Order]) -> Book:
    bids: list[Order] = []
    asks: list[Order] = []
    seen_ids: set[int] = set()
    for order in orders:
        if order.order_id in seen_ids:
            raise ValueError(f"Duplicate order_id: {order.order_id}")
        seen_ids.add(order.order_id)
        if order.side == "B":
            bids.append(order)
        else:
            asks.append(order)
    bids.sort(key=lambda o: (-o.price_ticks, o.order_id))
    asks.sort(key=lambda o: (o.price_ticks, o.order_id))
    return Book(bids=tuple(bids), asks=tuple(asks))


def validate_rattle_domain(book: Book) -> list[str]:
    errors: list[str] = []
    for order in (*book.bids, *book.asks):
        if order.price_ticks < MIN_PRICE_TICKS or order.price_ticks > MAX_PRICE_TICKS:
            errors.append(
                f"order {order.order_id}: price_ticks {order.price_ticks} "
                f"outside [{MIN_PRICE_TICKS}, {MAX_PRICE_TICKS}]"
            )
        if order.order_id > U64_MAX:
            errors.append(f"order {order.order_id}: order_id exceeds u64 max")
    if book.total_bid_qty > MAX_TOTAL_QTY:
        errors.append(f"total_bid_qty {book.total_bid_qty} exceeds MAX_TOTAL_QTY {MAX_TOTAL_QTY}")
    if book.total_ask_qty > MAX_TOTAL_QTY:
        errors.append(f"total_ask_qty {book.total_ask_qty} exceeds MAX_TOTAL_QTY {MAX_TOTAL_QTY}")
    return errors
