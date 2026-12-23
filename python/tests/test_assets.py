"""Ensure committed SVG assets stay valid XML and match render_svg output."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from verified_merit_clear.render_svg import build_clearing_svg, build_verification_svg

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLES_DIR = REPO_ROOT / "examples"
ASSETS_DIR = REPO_ROOT / "docs" / "assets"


def test_merit_order_clearing_svg_is_fresh_and_valid() -> None:
    svg_path = ASSETS_DIR / "merit_order_clearing.svg"
    actual = svg_path.read_text(encoding="utf-8")
    expected = build_clearing_svg(EXAMPLES_DIR)
    assert actual == expected
    root = ET.fromstring(actual)
    assert root.attrib["viewBox"] == "0 0 1200 410"


def test_verification_overview_svg_is_fresh_and_valid() -> None:
    svg_path = ASSETS_DIR / "verification_overview.svg"
    actual = svg_path.read_text(encoding="utf-8")
    expected = build_verification_svg()
    assert actual == expected
    root = ET.fromstring(actual)
    assert root.attrib["viewBox"] == "0 0 1200 486"
