from __future__ import annotations

from pathlib import Path

import pytest

import text_stats


def test_analyze_text() -> None:
    stats = text_stats.analyze_text("Don't panic. Don't stop!\nOK?\n", top=1)
    assert stats.lines == 2
    assert stats.words == 5
    assert stats.sentences == 3
    assert stats.unique_words == 4
    assert stats.most_common == [("don't", 2)]


@pytest.mark.parametrize(
    ("words", "expected"),
    [
        (0, "nothing to read"),
        (50, "about 1 minute"),
        (200, "about 1 minute"),
        (450, "about 3 minutes"),
    ],
)
def test_reading_time(words: int, expected: str) -> None:
    assert text_stats.reading_time(words) == expected


def test_text_stats_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "t.txt"
    path.write_text("one two two", encoding="utf-8")
    assert text_stats.main([str(path), "--top", "1"]) == 0
    assert "two             2" in capsys.readouterr().out
