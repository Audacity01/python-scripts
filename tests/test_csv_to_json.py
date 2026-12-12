from __future__ import annotations

import json
from pathlib import Path

import pytest

import csv_to_json


def test_csv_to_json_handles_bom_quotes_and_extra_cells(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "people.csv"
    source.write_bytes('\ufeffname,city\n"Joshi, V",Pune\nAda,London,extra\n'.encode())
    assert csv_to_json.main([str(source)]) == 0
    assert json.loads(capsys.readouterr().out) == [
        {"name": "Joshi, V", "city": "Pune"},
        {"name": "Ada", "city": "London", "_extra": ["extra"]},
    ]


def test_csv_to_json_writes_file_with_delimiter(tmp_path: Path) -> None:
    source = tmp_path / "in.csv"
    source.write_text("a;b\n1;2\n", encoding="utf-8")
    target = tmp_path / "out.json"
    assert csv_to_json.main([str(source), "-d", ";", "-o", str(target)]) == 0
    assert json.loads(target.read_text(encoding="utf-8")) == [{"a": "1", "b": "2"}]


def test_csv_to_json_missing_file(tmp_path: Path) -> None:
    assert csv_to_json.main([str(tmp_path / "nope.csv")]) == 1
