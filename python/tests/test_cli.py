"""Tests for the merit-clear CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from verified_merit_clear.cli import main

EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "examples"


def test_cli_clear_text(capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["clear", str(EXAMPLES_DIR / "negative_price_wind.book")])
    assert rc == 0
    out = capsys.readouterr().out
    assert "cleared_qty=10000" in out
    assert "clearing_price_ticks=-3000" in out
    assert "verify_clearing=true" in out
    assert "B 3 price=-3000 fill=1000/4000" in out


def test_cli_clear_json(capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["clear", str(EXAMPLES_DIR / "marginal_tie_partial.book"), "--format", "json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["cleared_qty"] == 5000
    assert payload["clearing_price_ticks"] == 4500
    assert payload["violations"] == []


def test_cli_clear_stdin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin.read", lambda: "B 1 -1000 100\nA 2 -2000 100\n")
    rc = main(["clear", "-"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "clearing_price_ticks=-1500" in out


def test_cli_compare_catches_negative_price_bug(capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["compare", str(EXAMPLES_DIR / "negative_price_wind.book")])
    assert rc == 0
    out = capsys.readouterr().out
    assert "oracle: cleared_qty=10000 p*=-3000 ok=true" in out
    assert "negative_price_bug: cleared_qty=10000 p*=0" in out
    assert "P3_INDIVIDUAL_RATIONALITY" in out


def test_cli_rejects_out_of_domain_price(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin.read", lambda: "B 1 999999 10\n")
    rc = main(["clear", "-"])
    assert rc == 2
    assert "error:" in capsys.readouterr().err


def test_cli_no_cross_json(capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["clear", str(EXAMPLES_DIR / "no_cross.book"), "--format", "json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["cleared_qty"] == 0
    assert payload["clearing_price_ticks"] is None
    assert payload["price_bracket_ticks"] is None
    assert payload["violations"] == []


def test_cli_missing_file_and_malformed_input(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    assert main(["clear", str(tmp_path / "does_not_exist.book")]) == 2
    assert "error:" in capsys.readouterr().err

    monkeypatch.setattr("sys.stdin.read", lambda: "B 1 100 10\nB 1 200 10\n")
    assert main(["clear", "-"]) == 2
    assert "Duplicate order_id" in capsys.readouterr().err


def test_cli_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "merit-clear 0.1.0" in capsys.readouterr().out
