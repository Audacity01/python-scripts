from __future__ import annotations

import sys

import pytest

import env_checker


def test_check_tool_finds_the_running_python() -> None:
    status = env_checker.check_tool(sys.executable)
    assert status.found
    assert status.version and "Python" in status.version


def test_check_tool_missing() -> None:
    assert not env_checker.check_tool("surely-not-a-real-tool-xyz").found


def test_env_checker_exit_codes(capsys: pytest.CaptureFixture[str]) -> None:
    assert env_checker.main([sys.executable]) == 0
    assert env_checker.main(["surely-not-a-real-tool-xyz"]) == 1
    assert "Missing: surely-not-a-real-tool-xyz" in capsys.readouterr().out


def test_shorten() -> None:
    assert env_checker.shorten("x" * 100, 10) == "xxxxxxx..."
    assert env_checker.shorten("short", 10) == "short"
