from __future__ import annotations

import json
import platform
import sys
from pathlib import Path

import pytest

import system_info


def test_system_info_text(capsys: pytest.CaptureFixture[str]) -> None:
    assert system_info.main([]) == 0
    out = capsys.readouterr().out
    assert f"Python:    {platform.python_implementation()} {platform.python_version()}" in out
    assert "Total:" in out


def test_system_info_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert system_info.main(["--json", "--disk", str(tmp_path)]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["disk"]["total"] >= data["disk"]["free"] > 0
    assert data["python"].endswith(sys.version.split()[0])


def test_disk_usage_of_missing_path(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    missing = str(tmp_path / "missing")
    assert system_info.disk_usage(tmp_path / "missing") is None
    assert system_info.main(["--disk", missing]) == 1
    capsys.readouterr()
    assert system_info.main(["--disk", missing, "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["disk"] is None
