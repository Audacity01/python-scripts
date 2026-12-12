from __future__ import annotations

import time
from pathlib import Path

import pytest

import yaml_lint
from yaml_lint import lint


def codes(text: str) -> list[tuple[int, str]]:
    return [(issue.line, issue.code) for issue in lint(text)]


def test_clean_file_has_no_issues() -> None:
    text = """\
# comment
version: 2
services:
  api:
    image: "app:1"
    ports:
      - "8080:80"
      - 9090:90
---
second: document
"""
    assert codes(text) == []


def test_same_key_in_different_mappings_is_not_a_duplicate() -> None:
    # The original yaml_validator reported "name" here as a duplicate.
    assert codes("a:\n  name: x\nb:\n  name: y\n") == []


def test_duplicate_keys_in_one_mapping() -> None:
    issues = lint("a: 1\nb: 2\na: 3\n")
    assert [(i.line, i.code, i.severity) for i in issues] == [(3, "duplicate-key", "error")]
    assert "first defined on line 1" in issues[0].message


def test_list_items_start_new_mappings() -> None:
    text = "items:\n  - name: a\n    size: 1\n  - name: b\n    name: c\n"
    assert codes(text) == [(5, "duplicate-key")]


def test_quoted_keys() -> None:
    assert codes("\"a b\": 1\n'a b': 2\n") == [(2, "duplicate-key")]


def test_block_scalars_are_skipped() -> None:
    text = """\
script: |
  name: x
  name: y
next: 1
list:
  - >
    a: 1
    a: 2
"""
    assert codes(text) == []


def test_tabs_odd_indent_and_trailing_space() -> None:
    text = "a:\n\tb: 1\nc:\n   d: 2\ne: 3  \n"
    assert codes(text) == [(2, "tab-indent"), (4, "indent"), (5, "trailing-space")]


def test_document_marker_resets_keys() -> None:
    assert codes("a: 1\n---\na: 2\n") == []


def test_yaml_lint_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    clean = tmp_path / "clean.yaml"
    clean.write_text("a: 1\n", encoding="utf-8")
    warn = tmp_path / "warn.yaml"
    warn.write_text("a: 1 \n", encoding="utf-8")
    broken = tmp_path / "broken.yaml"
    broken.write_text("a: 1\na: 2\n", encoding="utf-8")

    assert yaml_lint.main([str(clean)]) == 0
    assert "no issues found" in capsys.readouterr().out
    assert yaml_lint.main([str(warn)]) == 0
    assert yaml_lint.main([str(warn), "--strict"]) == 1
    assert yaml_lint.main([str(broken)]) == 1
    assert f"{broken}:2: error: duplicate key 'a'" in capsys.readouterr().out
    assert yaml_lint.main([str(tmp_path / "missing.yaml")]) == 1


def test_keys_with_inner_colons_and_spaces() -> None:
    text = "http://x: 1\nkey with spaces  : 2\na:b: 3\nhttp://x: 4\n"
    assert codes(text) == [(4, "duplicate-key")]


@pytest.mark.parametrize(
    "line", ["a" + " " * 50_000 + "x", "-a" + " " * 50_000 + "b"], ids=["spaces", "dash"]
)
def test_long_lines_lint_in_linear_time(line: str) -> None:
    # The plain-key pattern used to take quadratic time here (2 seconds at 20,000 characters).
    started = time.perf_counter()
    assert codes(line) == []
    assert time.perf_counter() - started < 2
