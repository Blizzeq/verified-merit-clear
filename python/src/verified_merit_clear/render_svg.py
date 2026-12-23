"""Generate minimal, data-first SVGs for README from oracle outputs and verified CI facts."""

from __future__ import annotations

from collections.abc import Callable
from html import escape
from pathlib import Path

from verified_merit_clear.clearing import clear_book, compute_price_bracket, verify_clearing
from verified_merit_clear.demo import minimal_counterexamples
from verified_merit_clear.io_format import load_book_file
from verified_merit_clear.model import Book, ClearResult, Order

_FONT_SANS = "-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif"
_FONT_MONO = "ui-monospace, SFMono-Regular, SF Mono, Menlo, Consolas, monospace"

_BG = "#0d1117"
_SURFACE = "#131922"
_BORDER = "#30363d"
_GRID = "#21262d"
_ZERO = "#484f58"
_TEXT = "#e6edf3"
_MUTED = "#8b949e"
_BID = "#58a6ff"
_ASK = "#f78166"
_PRICE = "#e3b341"
_PRICE_LINE = "#d29922"
_OK = "#3fb950"
_BAD = "#f85149"


def _step_points(
    orders: tuple[Order, ...],
    qty_scale_x: float,
    price_to_y: Callable[[float], float],
    x0: float,
) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    cum = 0.0
    for order in orders:
        y = price_to_y(order.price_ticks)
        pts.append((x0 + cum * qty_scale_x, y))
        pts.append((x0 + (cum + order.qty_units) * qty_scale_x, y))
        cum += order.qty_units
    return pts


def _fmt_pts(pts: list[tuple[float, float]]) -> str:
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)


def _marginal_summary(book: Book, result: ClearResult) -> str:
    if result.cleared_qty == 0:
        return "All fills 0 MWh"
    parts: list[str] = []
    for order, fill in zip(book.bids, result.bid_fills, strict=True):
        if 0 < fill < order.qty_units:
            parts.append(f"B{order.order_id} {fill / 100:.0f}/{order.qty_units / 100:.0f} MWh")
    for order, fill in zip(book.asks, result.ask_fills, strict=True):
        if 0 < fill < order.qty_units:
            parts.append(f"A{order.order_id} {fill / 100:.0f}/{order.qty_units / 100:.0f} MWh")
    if parts:
        first_unfilled_ask = next(
            (
                f"A{order.order_id} 0/{order.qty_units / 100:.0f}"
                for order, fill in zip(book.asks, result.ask_fills, strict=True)
                if fill == 0
            ),
            None,
        )
        first_unfilled_bid = next(
            (
                f"B{order.order_id} 0/{order.qty_units / 100:.0f}"
                for order, fill in zip(book.bids, result.bid_fills, strict=True)
                if fill == 0
            ),
            None,
        )
        # Prefer showing the tied bid next to a partially filled bid when both exist.
        p_star = result.clearing_price_ticks
        has_tied_unfilled_bid = any(
            fill == 0 and order.price_ticks == p_star
            for order, fill in zip(book.bids, result.bid_fills, strict=True)
        )
        if has_tied_unfilled_bid and first_unfilled_bid is not None:
            parts.append(first_unfilled_bid)
        elif first_unfilled_ask is not None:
            parts.append(first_unfilled_ask)
    return ", ".join(parts) if parts else f"Full fill {result.cleared_qty / 100:.0f} MWh"


def _draw_clearing_panel(
    book: Book,
    *,
    panel_x: float,
    panel_w: float,
    title: str,
    note: str,
    p_min: int,
    p_max: int,
    y_ticks: list[int],
    x_max_qty: int,
    x_ticks: list[int],
    show_legend: bool,
    price_label_offset: tuple[float, float, str] = (7.0, -12.0, "start"),
) -> list[str]:
    result = clear_book(book)
    bracket = compute_price_bracket(book, result)
    marginal_label = _marginal_summary(book, result)
    violations = verify_clearing(book, result)
    if violations:
        raise AssertionError(f"Unexpected violations on {title}: {violations}")
    p_star = result.clearing_price_ticks

    plot_x = panel_x + 48.0
    plot_y = 74.0
    plot_w = panel_w - 64.0
    plot_h = 224.0

    def x_of(q: float) -> float:
        return plot_x + (q / x_max_qty) * plot_w

    def y_of(p: float) -> float:
        return plot_y + plot_h - ((p - p_min) / (p_max - p_min)) * plot_h

    lines: list[str] = [
        f'<rect x="{panel_x:.1f}" y="16.0" width="{panel_w:.1f}" height="378.0" '
        f'rx="6" fill="{_SURFACE}" stroke="{_BORDER}" stroke-width="1"/>',
        f'<text x="{panel_x + 16:.1f}" y="40.0" fill="{_TEXT}" '
        f'font-size="12.5" font-weight="600" font-family="{_FONT_MONO}">{escape(title)}</text>',
        f'<text x="{panel_x + 16:.1f}" y="56.5" fill="{_MUTED}" font-size="10.5">'
        f"{escape(note)}</text>",
    ]

    if show_legend:
        lx = panel_x + panel_w - 134.0
        lines.extend(
            [
                f'<line x1="{lx:.1f}" y1="36.0" x2="{lx + 13:.1f}" y2="36.0" '
                f'stroke="{_BID}" stroke-width="2.2"/>',
                f'<text x="{lx + 17:.1f}" y="39.5" fill="{_MUTED}" font-size="10">Demand</text>',
                f'<line x1="{lx + 64:.1f}" y1="36.0" x2="{lx + 77:.1f}" y2="36.0" '
                f'stroke="{_ASK}" stroke-width="2.2"/>',
                f'<text x="{lx + 81:.1f}" y="39.5" fill="{_MUTED}" font-size="10">Supply</text>',
            ]
        )

    for tick in y_ticks:
        yt = y_of(tick)
        stroke = _ZERO if tick == 0 else _GRID
        dash = ' stroke-dasharray="3 3"' if tick == 0 else ""
        lines.append(
            f'<line x1="{plot_x:.1f}" y1="{yt:.1f}" x2="{plot_x + plot_w:.1f}" '
            f'y2="{yt:.1f}" stroke="{stroke}" stroke-width="1"{dash}/>'
        )
        lines.append(
            f'<text x="{plot_x - 7:.1f}" y="{yt + 3.5:.1f}" fill="{_MUTED}" '
            f'font-size="9.5" font-family="{_FONT_MONO}" text-anchor="end">'
            f"{tick / 100.0:.0f}</text>"
        )

    for q in x_ticks:
        xq = x_of(q)
        lines.append(
            f'<line x1="{xq:.1f}" y1="{plot_y + plot_h:.1f}" '
            f'x2="{xq:.1f}" y2="{plot_y + plot_h + 4:.1f}" stroke="{_ZERO}" stroke-width="1"/>'
        )
        lines.append(
            f'<text x="{xq:.1f}" y="{plot_y + plot_h + 17:.1f}" fill="{_MUTED}" '
            f'font-size="9.5" font-family="{_FONT_MONO}" text-anchor="middle">'
            f"{q / 100.0:.0f}</text>"
        )

    lines.append(
        f'<line x1="{plot_x:.1f}" y1="{plot_y:.1f}" x2="{plot_x:.1f}" '
        f'y2="{plot_y + plot_h:.1f}" stroke="{_ZERO}" stroke-width="1"/>'
    )
    lines.append(
        f'<line x1="{plot_x:.1f}" y1="{plot_y + plot_h:.1f}" '
        f'x2="{plot_x + plot_w:.1f}" y2="{plot_y + plot_h:.1f}" stroke="{_ZERO}" stroke-width="1"/>'
    )
    lines.append(
        f'<text x="{plot_x + plot_w / 2:.1f}" y="{plot_y + plot_h + 33:.1f}" fill="{_MUTED}" '
        'font-size="9.5" text-anchor="middle">Cumulative volume (MWh)</text>'
    )
    lines.append(
        f'<text x="{panel_x + 14:.1f}" y="{plot_y + plot_h / 2:.1f}" fill="{_MUTED}" '
        'font-size="9.5" text-anchor="middle" '
        f'transform="rotate(-90 {panel_x + 14:.1f} {plot_y + plot_h / 2:.1f})">EUR/MWh</text>'
    )

    if result.cleared_qty > 0 and p_star is not None:
        xc = x_of(result.cleared_qty)
        yp = y_of(p_star)
        lines.append(
            f'<rect x="{plot_x:.1f}" y="{plot_y:.1f}" width="{xc - plot_x:.1f}" '
            f'height="{plot_h:.1f}" fill="{_OK}" fill-opacity="0.06"/>'
        )
        lines.append(
            f'<line x1="{xc:.1f}" y1="{plot_y:.1f}" x2="{xc:.1f}" y2="{plot_y + plot_h:.1f}" '
            f'stroke="{_PRICE_LINE}" stroke-width="1" stroke-dasharray="4 3"/>'
        )
        lines.append(
            f'<line x1="{plot_x:.1f}" y1="{yp:.1f}" x2="{plot_x + plot_w:.1f}" y2="{yp:.1f}" '
            f'stroke="{_PRICE_LINE}" stroke-width="1.2" stroke-dasharray="4 3"/>'
        )
    else:
        best_bid = book.bids[0].price_ticks
        best_ask = book.asks[0].price_ticks
        yb = y_of(best_bid)
        ya = y_of(best_ask)
        lines.append(
            f'<rect x="{plot_x:.1f}" y="{ya:.1f}" width="{plot_w:.1f}" '
            f'height="{yb - ya:.1f}" fill="{_MUTED}" fill-opacity="0.09"/>'
        )
        mid_y = (ya + yb) / 2.0
        gap_eur = (best_ask - best_bid) / 100.0
        lines.append(
            f'<text x="{plot_x + plot_w - 8:.1f}" y="{mid_y + 3.5:.1f}" fill="{_TEXT}" '
            f'font-size="9.5" font-family="{_FONT_MONO}" text-anchor="end">'
            f"spread {gap_eur:.2f} EUR/MWh</text>"
        )

    qty_scale_x = plot_w / x_max_qty
    bid_pts = _step_points(book.bids, qty_scale_x, y_of, plot_x)
    ask_pts = _step_points(book.asks, qty_scale_x, y_of, plot_x)
    lines.append(
        f'<polyline points="{_fmt_pts(bid_pts)}" fill="none" stroke="{_BID}" '
        'stroke-width="2.2" stroke-linejoin="round"/>'
    )
    lines.append(
        f'<polyline points="{_fmt_pts(ask_pts)}" fill="none" stroke="{_ASK}" '
        'stroke-width="2.2" stroke-linejoin="round"/>'
    )

    if result.cleared_qty > 0 and p_star is not None:
        xc = x_of(result.cleared_qty)
        yp = y_of(p_star)
        lines.append(
            f'<circle cx="{xc:.1f}" cy="{yp:.1f}" r="4.5" fill="{_PRICE_LINE}" '
            f'stroke="{_SURFACE}" stroke-width="1.5"/>'
        )
        dx, dy, anchor = price_label_offset
        label_x = xc + dx
        label_y = yp + dy
        lines.append(
            f'<text x="{label_x:.1f}" y="{label_y:.1f}" fill="{_PRICE}" '
            f'stroke="{_SURFACE}" stroke-width="4" stroke-linejoin="round" paint-order="stroke" '
            f'font-size="9.5" font-weight="600" font-family="{_FONT_MONO}" text-anchor="{anchor}">'
            f"p* = {p_star / 100:.2f} ({p_star})</text>"
        )
        lines.append(
            f'<text x="{xc + 6:.1f}" y="{plot_y + 13:.1f}" fill="{_MUTED}" '
            f'stroke="{_SURFACE}" stroke-width="3" paint-order="stroke" '
            f'font-size="9.5" font-family="{_FONT_MONO}">Q* = {result.cleared_qty / 100:.0f} MWh'
            "</text>"
        )

    # Bottom data strip per panel
    strip_y = 342.0
    lines.append(
        f'<line x1="{panel_x + 16:.1f}" y1="{strip_y:.1f}" '
        f'x2="{panel_x + panel_w - 16:.1f}" y2="{strip_y:.1f}" stroke="{_GRID}" stroke-width="1"/>'
    )
    p_text = "None" if p_star is None else f"{p_star / 100:.2f} EUR/MWh"
    br_text = "no bracket" if bracket is None else f"[{bracket[0]}, {bracket[1]}]"
    lines.extend(
        [
            f'<text x="{panel_x + 16:.1f}" y="361.0" fill="{_MUTED}" '
            'font-size="9.5">Q* / p*</text>',
            f'<text x="{panel_x + panel_w - 16:.1f}" y="361.0" fill="{_TEXT}" '
            f'font-size="9.5" font-family="{_FONT_MONO}" text-anchor="end">'
            f"{result.cleared_qty / 100:.0f} MWh / {escape(p_text)}</text>",
            f'<text x="{panel_x + 16:.1f}" y="378.0" fill="{_MUTED}" font-size="9.5">'
            f"{escape(marginal_label)}</text>",
            f'<text x="{panel_x + panel_w - 16:.1f}" y="378.0" fill="{_OK}" '
            f'font-size="9.5" font-family="{_FONT_MONO}" text-anchor="end">'
            f"{escape(br_text)}  P1-P5 OK</text>",
        ]
    )
    return lines


def build_clearing_svg(examples_dir: Path) -> str:
    neg_book = load_book_file(examples_dir / "negative_price_wind.book")
    tie_book = load_book_file(examples_dir / "marginal_tie_partial.book")
    no_cross_book = load_book_file(examples_dir / "no_cross.book")

    width = 1200
    height = 410
    panel_w = 378.0
    gap = 15.0
    start_x = 18.0

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" font-family="{_FONT_SANS}">',
        f'<rect width="{width}" height="{height}" fill="{_BG}" rx="6"/>',
    ]

    parts.extend(
        _draw_clearing_panel(
            neg_book,
            panel_x=start_x,
            panel_w=panel_w,
            title="negative_price_wind.book",
            note="Negative prices clear cleanly without sign drift",
            p_min=-17000,
            p_max=11000,
            y_ticks=[-15000, -10000, -5000, 0, 5000, 8000],
            x_max_qty=20000,
            x_ticks=[0, 5000, 10000, 15000, 20000],
            show_legend=False,
            price_label_offset=(8.0, -44.0, "start"),
        )
    )
    parts.extend(
        _draw_clearing_panel(
            tie_book,
            panel_x=start_x + panel_w + gap,
            panel_w=panel_w,
            title="marginal_tie_partial.book",
            note="Canonical tie-break by ascending order_id",
            p_min=0,
            p_max=8200,
            y_ticks=[0, 2000, 4500, 6000, 7000],
            x_max_qty=12000,
            x_ticks=[0, 3000, 5000, 8000, 12000],
            show_legend=False,
            price_label_offset=(8.0, -14.0, "start"),
        )
    )
    parts.extend(
        _draw_clearing_panel(
            no_cross_book,
            panel_x=start_x + 2 * (panel_w + gap),
            panel_w=panel_w,
            title="no_cross.book",
            note="No overlapping bid/ask pair leaves p* = None",
            p_min=2200,
            p_max=4800,
            y_ticks=[2800, 3200, 3500, 4200],
            x_max_qty=6500,
            x_ticks=[0, 2000, 4000, 6000],
            show_legend=True,
        )
    )

    parts.append("</svg>\n")
    return "\n".join(parts)


def _baseline_rows() -> list[tuple[str, str, str, str]]:
    rows: list[tuple[str, str, str, str]] = []
    for cx in minimal_counterexamples():
        if not cx.violations:
            raise AssertionError(f"Expected {cx.name} to fail verify_clearing")
        codes = " ".join(dict.fromkeys(v.split("_", 1)[0] for v in cx.violations))
        o_str = f"Q*={cx.expected.cleared_qty}  p*={cx.expected.clearing_price_ticks}"
        b_str = f"Q*={cx.actual.cleared_qty}  p*={cx.actual.clearing_price_ticks}"
        rows.append((cx.name, o_str, b_str, codes))
    return rows


def _arrow(x1: float, y1: float, x2: float, y2: float, color: str = _ZERO) -> list[str]:
    return [
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2 - 5:.1f}" y2="{y2:.1f}" '
        f'stroke="{color}" stroke-width="1.4"/>',
        f'<polygon points="{x2:.1f},{y2:.1f} {x2 - 6:.1f},{y2 - 3.5:.1f} '
        f'{x2 - 6:.1f},{y2 + 3.5:.1f}" fill="{color}"/>',
    ]


def _box(
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    sub: str,
    *,
    border: str = _BORDER,
    accent: str | None = None,
) -> list[str]:
    out = [
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="5" '
        f'fill="{_SURFACE}" stroke="{border}" stroke-width="1"/>'
    ]
    if accent is not None:
        out.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="3.5" height="{h:.1f}" rx="1.5" fill="{accent}"/>'
        )
    tx = x + (14.0 if accent is not None else 12.0)
    out.append(
        f'<text x="{tx:.1f}" y="{y + 21:.1f}" fill="{_TEXT}" '
        f'font-size="11.5" font-weight="600" font-family="{_FONT_MONO}">{escape(title)}</text>'
    )
    out.append(
        f'<text x="{tx:.1f}" y="{y + 38:.1f}" fill="{_MUTED}" font-size="10">{escape(sub)}</text>'
    )
    return out


def build_verification_svg() -> str:
    width = 1200
    height = 486
    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" font-family="{_FONT_SANS}">',
        f'<rect width="{width}" height="{height}" fill="{_BG}" rx="6"/>',
        f'<text x="24" y="34" fill="{_TEXT}" font-size="14" font-weight="600">'
        "Verification summary and caught baseline bugs</text>",
        f'<text x="1176" y="34" fill="{_MUTED}" font-size="10.5" font-family="{_FONT_MONO}" '
        'text-anchor="end">GitHub Actions 51209310104 (f9a7fdb)  |  x86-64 Linux</text>',
    ]

    # Top KPI strip
    kpis = [
        ("11 / 11", "Rattle functions proved", "#![total], 0 sorry, 0 axioms", _OK),
        ("147 KiB", "O3 x86-64 binary", "merit_clear_cli (ls -lh 147K)", _BID),
        ("580.5 s", "Zero-cache re-proof", "62 sandboxed actions (0 hits)", _PRICE),
        ("34 / 34", "Python 3.11/3.12 tests", "10k fuzz, 1k Hypothesis, 500 welfare", _OK),
    ]
    kw = 276.0
    kgap = 16.0
    kx0 = 24.0
    for idx, (val, label, detail, color) in enumerate(kpis):
        x = kx0 + idx * (kw + kgap)
        parts.extend(
            [
                f'<rect x="{x:.1f}" y="52.0" width="{kw:.1f}" height="74.0" rx="5" '
                f'fill="{_SURFACE}" stroke="{_BORDER}" stroke-width="1"/>',
                f'<rect x="{x:.1f}" y="52.0" width="3.5" height="74.0" rx="1.5" fill="{color}"/>',
                f'<text x="{x + 16:.1f}" y="81.0" fill="{_TEXT}" font-size="22" '
                f'font-weight="600" font-family="{_FONT_MONO}">{escape(val)}</text>',
                f'<text x="{x + 16:.1f}" y="99.0" fill="{_TEXT}" font-size="10.5" '
                f'font-weight="500">{escape(label)}</text>',
                f'<text x="{x + 16:.1f}" y="114.0" fill="{_MUTED}" font-size="9.5">'
                f"{escape(detail)}</text>",
            ]
        )

    # Middle flow diagram
    parts.append(
        f'<text x="24" y="152" fill="{_MUTED}" font-size="10.5" font-weight="600">'
        "DUAL VERIFICATION PIPELINE</text>"
    )

    # Rattle track
    parts.extend(
        _box(
            24,
            162,
            290,
            52,
            "src/lib.rt + specs + proofs",
            "No unsafe, floats, or iterators; explicit AnTT proofs",
            accent=_BID,
        )
    )
    parts.extend(_arrow(314, 188, 352, 188))
    parts.extend(
        _box(
            352,
            162,
            262,
            52,
            "Rattle / AnTT (Bazel 9.3.1)",
            "Proves P1-P5, ExactClearingPrice, soundness",
            accent=_OK,
        )
    )
    parts.extend(_arrow(614, 188, 652, 188))
    parts.extend(
        _box(
            652,
            162,
            248,
            52,
            "merit_clear_cli (O3)",
            "147 KiB binary; 4/4 tests pass (cached 0.0 s)",
            accent=_OK,
        )
    )
    parts.extend(_arrow(900, 188, 938, 188))

    # Mutation check sub-row under Rattle track
    parts.extend(
        [
            f'<line x1="483" y1="214" x2="483" y2="232" stroke="{_BAD}" stroke-width="1.2"/>',
            f'<line x1="483" y1="232" x2="508" y2="232" stroke="{_BAD}" stroke-width="1.2"/>',
            f'<rect x="508" y="221" width="392" height="22" rx="4" fill="{_BG}" '
            f'stroke="{_BAD}" stroke-opacity="0.7" stroke-width="1"/>',
            f'<text x="520" y="235.5" fill="{_BAD}" font-size="9.5" font-family="{_FONT_MONO}">'
            "mutation check: flip &lt; to &lt;= in clear  &#x2192;  rejected by prover</text>",
        ]
    )

    # Python track
    parts.extend(
        _box(
            24,
            256,
            290,
            52,
            "python/ oracle + examples/*.book",
            "Pure integer fixed-point model and merit-clear CLI",
            accent=_PRICE_LINE,
        )
    )
    parts.extend(_arrow(314, 282, 352, 282))
    parts.extend(
        _box(
            352,
            256,
            262,
            52,
            "ruff + mypy strict + pytest",
            "10,000 fuzz (8,699 cleared, 2,955 negative)",
            accent=_OK,
        )
    )
    parts.extend(_arrow(614, 282, 652, 282))
    parts.extend(
        _box(
            652,
            256,
            248,
            52,
            "4 buggy baselines checked",
            "Every planted bug caught on minimal book",
            accent=_OK,
        )
    )
    parts.extend(_arrow(900, 282, 938, 282))

    # Parity box spanning both tracks
    parts.extend(
        [
            f'<rect x="938" y="162" width="238" height="146" rx="5" '
            f'fill="{_SURFACE}" stroke="{_OK}" stroke-opacity="0.65" stroke-width="1.2"/>',
            f'<text x="954" y="191" fill="{_OK}" font-size="11.5" font-weight="600" '
            f'font-family="{_FONT_MONO}">EXACT PARITY</text>',
            f'<text x="954" y="211" fill="{_MUTED}" font-size="9.5">'
            "Rattle CLI and Python match on:</text>",
            f'<text x="954" y="229" fill="{_TEXT}" font-size="9.5" font-family="{_FONT_MONO}">'
            "negative_price_wind</text>",
            f'<text x="954" y="242" fill="{_MUTED}" font-size="9" font-family="{_FONT_MONO}">'
            "  Q*=10000  p*=-3000</text>",
            f'<text x="954" y="261" fill="{_TEXT}" font-size="9.5" font-family="{_FONT_MONO}">'
            "marginal_tie_partial</text>",
            f'<text x="954" y="274" fill="{_MUTED}" font-size="9" font-family="{_FONT_MONO}">'
            "  Q*=5000   p*=4500</text>",
            f'<text x="954" y="290" fill="{_TEXT}" font-size="9.5" font-family="{_FONT_MONO}">'
            "no_cross</text>",
            f'<text x="954" y="303" fill="{_MUTED}" font-size="9" font-family="{_FONT_MONO}">'
            "  Q*=0      p*=None</text>",
        ]
    )

    # Bottom buggy-baseline table
    parts.append(
        f'<text x="24" y="338" fill="{_MUTED}" font-size="10.5" font-weight="600">'
        "MINIMAL COUNTEREXAMPLES CAUGHT BY verify_clearing</text>"
    )
    parts.append(
        f'<rect x="24" y="348" width="1152" height="120" rx="5" '
        f'fill="{_SURFACE}" stroke="{_BORDER}" stroke-width="1"/>'
    )
    headers = [(42, "Baseline"), (250, "Oracle output"), (470, "Buggy output"), (700, "Failed")]
    for hx, label in headers:
        parts.append(
            f'<text x="{hx}" y="369" fill="{_MUTED}" font-size="9.5" font-weight="600">'
            f"{escape(label)}</text>"
        )
    parts.append(f'<line x1="24" y1="377" x2="1176" y2="377" stroke="{_GRID}" stroke-width="1"/>')

    explanations = {
        "float_drift": "float 0.29 truncation drops 1 unit on each bid",
        "off_by_one": "strict > instead of >= skips equal-price cross",
        "negative_price_bug": "clamping clearing price to 0 breaks negative wind",
        "naive_price_bug": "picking highest bid instead of tight midpoint",
    }
    for i, (name, o_str, b_str, codes) in enumerate(_baseline_rows()):
        ry = 397.0 + i * 21.0
        parts.extend(
            [
                f'<text x="42" y="{ry:.1f}" fill="{_TEXT}" font-size="10" '
                f'font-family="{_FONT_MONO}">{escape(name)}</text>',
                f'<text x="250" y="{ry:.1f}" fill="{_OK}" font-size="10" '
                f'font-family="{_FONT_MONO}">{escape(o_str)}</text>',
                f'<text x="470" y="{ry:.1f}" fill="{_ASK}" font-size="10" '
                f'font-family="{_FONT_MONO}">{escape(b_str)}</text>',
                f'<text x="700" y="{ry:.1f}" fill="{_BAD}" font-size="10" '
                f'font-weight="600" font-family="{_FONT_MONO}">{escape(codes)}</text>',
                f'<text x="1158" y="{ry:.1f}" fill="{_MUTED}" font-size="9.5" text-anchor="end">'
                f"{escape(explanations[name])}</text>",
            ]
        )

    parts.append("</svg>\n")
    return "\n".join(parts)


def main() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    examples_dir = repo_root / "examples"
    assets_dir = repo_root / "docs" / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    clearing_path = assets_dir / "merit_order_clearing.svg"
    clearing_svg = build_clearing_svg(examples_dir)
    clearing_path.write_text(clearing_svg, encoding="utf-8")
    print(f"Wrote {clearing_path.relative_to(repo_root)} ({len(clearing_svg)} bytes)")

    overview_path = assets_dir / "verification_overview.svg"
    overview_svg = build_verification_svg()
    overview_path.write_text(overview_svg, encoding="utf-8")
    print(f"Wrote {overview_path.relative_to(repo_root)} ({len(overview_svg)} bytes)")


if __name__ == "__main__":
    main()
