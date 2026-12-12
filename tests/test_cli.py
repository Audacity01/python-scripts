"""End-to-end checks that run each script as a child process, the way a user would."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
RunScript = Callable[..., subprocess.CompletedProcess[bytes]]
SCRIPTS = sorted(p.stem for p in SCRIPTS_DIR.glob("*.py") if not p.name.startswith("_"))


def test_every_script_is_listed() -> None:
    assert len(SCRIPTS) == 20


@pytest.mark.parametrize("name", SCRIPTS)
def test_help_exits_zero(run_script: RunScript, name: str) -> None:
    result = run_script(name, "--help")
    assert result.returncode == 0, result.stderr.decode()
    assert b"usage:" in result.stdout


def test_bad_option_exits_two(run_script: RunScript) -> None:
    result = run_script("password_generator", "--no-such-option")
    assert result.returncode == 2
    assert b"error:" in result.stderr


@pytest.mark.parametrize("encoding", ["cp1252", "ascii"])
def test_unicode_output_survives_legacy_console_encodings(
    run_script: RunScript, tmp_path: Path, encoding: str
) -> None:
    # Windows pipes default to cp1252; the tree characters used to crash with UnicodeEncodeError.
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "file.txt").write_text("hi", encoding="utf-8")
    result = run_script("dir_tree", str(tmp_path), env={"PYTHONIOENCODING": encoding})
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert "└── file.txt" in result.stdout.decode("utf-8")


def test_stdin_input(run_script: RunScript) -> None:
    result = run_script("json_flattener", "-", stdin='{"a": {"b": 1}}')
    assert result.returncode == 0
    assert b'"a.b": 1' in result.stdout


@pytest.mark.parametrize(
    ("name", "args", "stdin", "expected"),
    [
        ("json_flattener", ["-"], '{"user": {"name": "Zoë ✓"}}', '"user.name": "Zoë ✓"'),
        ("csv_to_json", ["-"], "\ufeffname\nZoë ✓\n", '"name": "Zoë ✓"'),
        ("regex_tester", [r"Zo\w ✓"], "Zoë ✓", "'Zoë ✓' at 0-5"),
    ],
    ids=["json_flattener", "csv_to_json", "regex_tester"],
)
def test_utf8_stdin_is_not_decoded_with_the_legacy_code_page(
    run_script: RunScript, name: str, args: list[str], stdin: str, expected: str
) -> None:
    # A Windows pipe decodes stdin with cp1252, so "Zoë" used to arrive as "ZoÃ«".
    # PYTHONIOENCODING forces the same legacy decoding on every OS.
    result = run_script(name, *args, env={"PYTHONIOENCODING": "cp1252"}, stdin=stdin)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert expected in result.stdout.decode("utf-8")
