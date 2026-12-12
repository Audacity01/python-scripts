from __future__ import annotations

import json
from pathlib import Path

import pytest

import json_flattener
from json_flattener import KeyCollisionError, flatten


def test_flatten_nested_values() -> None:
    data = {"a": {"b": [1, {"c": None}]}, "d": True}
    assert flatten(data) == {"a.b.0": 1, "a.b.1.c": None, "d": True}


def test_flatten_keeps_empty_containers() -> None:
    assert flatten({"a": {}, "b": [], "c": {"d": []}}) == {"a": {}, "b": [], "c.d": []}


def test_flatten_top_level_list_and_separator() -> None:
    assert flatten([{"x": 1}, 2], sep="/") == {"0/x": 1, "1": 2}


def test_flatten_detects_key_collisions() -> None:
    with pytest.raises(KeyCollisionError):
        flatten({"a.b": 1, "a": {"b": 2}})
    assert flatten({"a.b": 1, "a": {"b": 2}}, sep="/") == {"a.b": 1, "a/b": 2}


def test_json_flattener_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = tmp_path / "in.json"
    good.write_text('{"a": {"b": 1}}', encoding="utf-8")
    assert json_flattener.main([str(good)]) == 0
    assert json.loads(capsys.readouterr().out) == {"a.b": 1}
    bad = tmp_path / "bad.json"
    bad.write_text("{oops", encoding="utf-8")
    assert json_flattener.main([str(bad)]) == 1
    assert "invalid JSON" in capsys.readouterr().err


def test_flatten_keeps_key_order() -> None:
    data = {"z": 1, "a": {"y": 2, "b": 3}, "m": [4, 5]}
    assert list(flatten(data)) == ["z", "a.y", "a.b", "m.0", "m.1"]


def test_flatten_is_not_limited_by_the_recursion_limit() -> None:
    node: object = "leaf"
    for _ in range(10_000):
        node = {"k": node}
    assert flatten(node) == {".".join(["k"] * 10_000): "leaf"}


def test_json_flattener_cli_rejects_absurd_nesting(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # json.loads() raised RecursionError here on Python 3.12 and 3.13 (a traceback) but parsed
    # it on 3.14+ with a large stack; the depth limit now applies on every version.
    deep = tmp_path / "deep.json"
    deep.write_text("[" * 100_000 + "]" * 100_000, encoding="utf-8")
    assert json_flattener.main([str(deep)]) == 1
    assert "nested too deeply" in capsys.readouterr().err
