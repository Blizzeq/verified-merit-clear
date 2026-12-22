"""Generate a minimal side-by-side merit-order step chart SVG from oracle outputs."""

from __future__ import annotations

from collections.abc import Callable
from html import escape
from pathlib import Path

from verified_merit_clear.clearing import clear_book, verify_clearing
from verified_merit_clear.io_format import load_book_file
from verified_merit_clear.model import Book, Order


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


def _draw_panel(
    book: Book,
    *,
    panel_x: float,
    panel_w: float,
    title: str,
    p_min: int,
    p_max: int,
    y_ticks: list[int],
    x_max_qty: int,
    x_ticks: list[int],
    show_legend: bool,
) -> list[str]:
    result = clear_book(book)
    violations = verify_clearing(book, result)
    if violations:
        raise AssertionError(f"Unexpected violations on {title}: {violations}")
    p_star = result.clearing_price_ticks

    plot_x = panel_x + 54.0
    plot_y = 62.0
    plot_w = panel_w - 74.0
    plot_h = 238.0

    def x_of(q: float) -> float:
        return plot_x + (q / x_max_qty) * plot_w

    def y_of(p: float) -> float:
        return plot_y + plot_h - ((p - p_min) / (p_max - p_min)) * plot_h

    lines: list[str] = [
        f'<text x="{plot_x:.1f}" y="38.0" fill="#e6edf3" '
        f'font-size="13" font-weight="600">{escape(title)}</text>'
    ]

    if show_legend:
        lx = plot_x + plot_w - 134.0
        lines.extend(
            [
                f'<line x1="{lx:.1f}" y1="34.0" x2="{lx + 14:.1f}" y2="34.0" '
                'stroke="#58a6ff" stroke-width="2.2"/>',
                f'<text x="{lx + 19:.1f}" y="37.5" fill="#8b949e" font-size="10.5">Demand</text>',
                f'<line x1="{lx + 68:.1f}" y1="34.0" x2="{lx + 82:.1f}" y2="34.0" '
                'stroke="#f78166" stroke-width="2.2"/>',
                f'<text x="{lx + 87:.1f}" y="37.5" fill="#8b949e" font-size="10.5">Supply</text>',
            ]
        )

    for tick in y_ticks:
        yt = y_of(tick)
        stroke = "#3d444d" if tick == 0 else "#21262d"
        dash = ' stroke-dasharray="3 3"' if tick == 0 else ""
        lines.append(
            f'<line x1="{plot_x:.1f}" y1="{yt:.1f}" x2="{plot_x + plot_w:.1f}" '
            f'y2="{yt:.1f}" stroke="{stroke}" stroke-width="1"{dash}/>'
        )
        lines.append(
            f'<text x="{plot_x - 8:.1f}" y="{yt + 3.5:.1f}" fill="#8b949e" '
            f'font-size="10" text-anchor="end">{tick / 100.0:.0f}</text>'
        )

    for q in x_ticks:
        xq = x_of(q)
        lines.append(
            f'<line x1="{xq:.1f}" y1="{plot_y + plot_h:.1f}" '
            f'x2="{xq:.1f}" y2="{plot_y + plot_h + 4:.1f}" stroke="#484f58" stroke-width="1"/>'
        )
        lines.append(
            f'<text x="{xq:.1f}" y="{plot_y + plot_h + 18:.1f}" fill="#8b949e" '
            f'font-size="10" text-anchor="middle">{q / 100.0:.0f}</text>'
        )

    # Axes
    lines.append(
        f'<line x1="{plot_x:.1f}" y1="{plot_y:.1f}" x2="{plot_x:.1f}" '
        f'y2="{plot_y + plot_h:.1f}" stroke="#484f58" stroke-width="1"/>'
    )
    lines.append(
        f'<line x1="{plot_x:.1f}" y1="{plot_y + plot_h:.1f}" '
        f'x2="{plot_x + plot_w:.1f}" y2="{plot_y + plot_h:.1f}" stroke="#484f58" stroke-width="1"/>'
    )

    lines.append(
        f'<text x="{plot_x + plot_w / 2:.1f}" y="{plot_y + plot_h + 38:.1f}" fill="#8b949e" '
        'font-size="10.5" text-anchor="middle">Cumulative volume (MWh)</text>'
    )
    lines.append(
        f'<text x="{panel_x + 14:.1f}" y="{plot_y + plot_h / 2:.1f}" fill="#8b949e" '
        'font-size="10.5" text-anchor="middle" '
        f'transform="rotate(-90 {panel_x + 14:.1f} {plot_y + plot_h / 2:.1f})">EUR/MWh</text>'
    )

    if result.cleared_qty > 0 and p_star is not None:
        xc = x_of(result.cleared_qty)
        yp = y_of(p_star)
        lines.append(
            f'<rect x="{plot_x:.1f}" y="{plot_y:.1f}" width="{xc - plot_x:.1f}" '
            f'height="{plot_h:.1f}" fill="#2ea043" fill-opacity="0.07"/>'
        )
        lines.append(
            f'<line x1="{xc:.1f}" y1="{plot_y:.1f}" x2="{xc:.1f}" y2="{plot_y + plot_h:.1f}" '
            'stroke="#d29922" stroke-width="1" stroke-dasharray="4 3"/>'
        )
        lines.append(
            f'<line x1="{plot_x:.1f}" y1="{yp:.1f}" x2="{plot_x + plot_w:.1f}" y2="{yp:.1f}" '
            'stroke="#d29922" stroke-width="1.2" stroke-dasharray="4 3"/>'
        )

    qty_scale_x = plot_w / x_max_qty
    bid_pts = _step_points(book.bids, qty_scale_x, y_of, plot_x)
    ask_pts = _step_points(book.asks, qty_scale_x, y_of, plot_x)
    lines.append(
        f'<polyline points="{_fmt_pts(bid_pts)}" fill="none" stroke="#58a6ff" '
        'stroke-width="2.2" stroke-linejoin="round"/>'
    )
    lines.append(
        f'<polyline points="{_fmt_pts(ask_pts)}" fill="none" stroke="#f78166" '
        'stroke-width="2.2" stroke-linejoin="round"/>'
    )

    if result.cleared_qty > 0 and p_star is not None:
        xc = x_of(result.cleared_qty)
        yp = y_of(p_star)
        lines.append(
            f'<circle cx="{xc:.1f}" cy="{yp:.1f}" r="4.5" fill="#d29922" '
            'stroke="#0d1117" stroke-width="1.5"/>'
        )
        lines.append(
            f'<text x="{xc + 6:.1f}" y="{yp - 12:.1f}" fill="#e3b341" '
            'stroke="#0d1117" stroke-width="4" stroke-linejoin="round" paint-order="stroke" '
            f'font-size="10" font-weight="600">p* = {p_star / 100:.2f} EUR/MWh</text>'
        )
        lines.append(
            f'<text x="{xc + 6:.1f}" y="{plot_y + 12:.1f}" fill="#8b949e" '
            'stroke="#0d1117" stroke-width="3" paint-order="stroke" '
            f'font-size="10">Q* = {result.cleared_qty / 100:.0f} MWh</text>'
        )

    return lines


def build_svg(examples_dir: Path) -> str:
    neg_book = load_book_file(examples_dir / "negative_price_wind.book")
    tie_book = load_book_file(examples_dir / "marginal_tie_partial.book")

    width = 1040
    height = 360

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" '
        'font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#0d1117" rx="6"/>',
    ]

    parts.extend(
        _draw_panel(
            neg_book,
            panel_x=18,
            panel_w=492,
            title="negative_price_wind.book",
            p_min=-17000,
            p_max=11000,
            y_ticks=[-15000, -10000, -5000, 0, 5000, 8000],
            x_max_qty=20000,
            x_ticks=[0, 5000, 10000, 15000, 20000],
            show_legend=False,
        )
    )

    parts.extend(
        _draw_panel(
            tie_book,
            panel_x=530,
            panel_w=492,
            title="marginal_tie_partial.book",
            p_min=0,
            p_max=8200,
            y_ticks=[0, 2000, 4500, 6000, 7000],
            x_max_qty=12000,
            x_ticks=[0, 3000, 5000, 8000, 12000],
            show_legend=True,
        )
    )

    # Subtle vertical divider between plots
    parts.append('<line x1="520" y1="24" x2="520" y2="338" stroke="#21262d" stroke-width="1"/>')
    parts.append("</svg>\n")
    return "\n".join(parts)


def main() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    examples_dir = repo_root / "examples"
    out_path = repo_root / "docs" / "assets" / "merit_order_clearing.svg"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    svg = build_svg(examples_dir)
    out_path.write_text(svg, encoding="utf-8")
    print(f"Wrote {out_path.relative_to(repo_root)} ({len(svg)} bytes)")


if __name__ == "__main__":
    main()
