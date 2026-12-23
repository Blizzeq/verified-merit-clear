"""Reference Python oracle for verified-merit-clear."""

from verified_merit_clear.clearing import clear_book, compute_price_bracket, verify_clearing
from verified_merit_clear.io_format import format_book, load_book_file, parse_book, result_to_dict
from verified_merit_clear.model import (
    MAX_PRICE_TICKS,
    MAX_TOTAL_QTY,
    MIN_PRICE_TICKS,
    Book,
    ClearResult,
    Order,
    sort_book,
    validate_rattle_domain,
)

__version__ = "0.1.0"

__all__ = [
    "MAX_PRICE_TICKS",
    "MAX_TOTAL_QTY",
    "MIN_PRICE_TICKS",
    "Book",
    "ClearResult",
    "Order",
    "__version__",
    "clear_book",
    "compute_price_bracket",
    "format_book",
    "load_book_file",
    "parse_book",
    "result_to_dict",
    "sort_book",
    "validate_rattle_domain",
    "verify_clearing",
]
