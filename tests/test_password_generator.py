from __future__ import annotations

import string
from pathlib import Path

import pytest

import password_generator
from password_generator import MIN_LENGTH, SYMBOLS, generate_password, main


def test_uses_the_secrets_module_not_random() -> None:
    source = Path(password_generator.__file__).read_text(encoding="utf-8")
    assert "import random" not in source
    assert "secrets" in source


@pytest.mark.parametrize("length", [MIN_LENGTH, 16, 64])
def test_contains_every_character_class(length: int) -> None:
    for _ in range(50):
        password = generate_password(length)
        assert len(password) == length
        assert any(c in string.ascii_uppercase for c in password)
        assert any(c in string.ascii_lowercase for c in password)
        assert any(c in string.digits for c in password)
        assert any(c in SYMBOLS for c in password)


def test_no_symbols() -> None:
    password = generate_password(32, use_symbols=False)
    assert password.isalnum()


def test_rejects_short_passwords() -> None:
    with pytest.raises(ValueError, match="between"):
        generate_password(MIN_LENGTH - 1)


def test_passwords_differ() -> None:
    assert len({generate_password() for _ in range(20)}) == 20


def test_cli_prints_count_passwords(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["-n", "3", "-l", "12"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 3
    assert all(len(line) == 12 for line in lines)


def test_cli_rejects_short_length() -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--length", "4"])
    assert exit_info.value.code == 2
