from __future__ import annotations

from pathlib import Path

import pytest

import log_parser

LOG = """\
2026-01-15 10:32:01 INFO Service started
2026-01-15 10:32:05 WARN Slow query
2026-01-15T10:33:00.123 [ERROR] Payment failed
2026-01-15 10:34:00,456 - ERROR - Retry limit reached
garbage line
2026-01-16 08:00:00 INFO Nightly job done
"""


def test_parse_lines_understands_common_formats() -> None:
    entries, unparsed = log_parser.parse_lines(LOG.splitlines())
    assert unparsed == 1
    assert [e.level for e in entries] == ["INFO", "WARNING", "ERROR", "ERROR", "INFO"]
    assert entries[2].message == "Payment failed"
    assert entries[3].message == "Retry limit reached"


@pytest.mark.parametrize(
    "line",
    [
        "2026-01-15 10:32:01 Payment failed",  # no level: used to count as level "PAYMENT"
        "2026-01-15 10:32:01 [main] INFO Started",  # a thread name where the level should be
        "2026-01-15 10:32:01 ERRORS: 3",  # a word that only starts with a level name
    ],
)
def test_lines_without_a_known_level_are_unparsed(line: str) -> None:
    assert log_parser.parse_lines([line]) == ([], 1)


def test_level_names_are_case_insensitive() -> None:
    entries, _ = log_parser.parse_lines(["2026-01-15 10:32:01 warning: Disk 91% full"])
    assert [(e.level, e.message) for e in entries] == [("WARNING", "Disk 91% full")]


def test_filters() -> None:
    entries, _ = log_parser.parse_lines(LOG.splitlines())
    assert len(log_parser.filter_entries(entries, level="warn")) == 1
    assert len(log_parser.filter_entries(entries, date="2026-01-16")) == 1


def test_log_parser_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "app.log"
    path.write_text(LOG, encoding="utf-8")
    assert log_parser.main([str(path), "--errors", "1"]) == 0
    out = capsys.readouterr().out
    assert "Entries: 5 (1 unparsed lines)" in out
    assert "line 4 [2026-01-15 10:34:00,456] Retry limit reached" in out
    assert "Payment failed" not in out
    assert log_parser.main([str(tmp_path / "missing.log")]) == 1
