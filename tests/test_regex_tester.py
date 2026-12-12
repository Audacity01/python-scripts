from __future__ import annotations

import pytest

import regex_tester


def test_find_matches_with_named_groups() -> None:
    matches = regex_tester.find_matches(r"(?P<user>\w+)@(\w+)", "a@b and c@d")
    assert [m.text for m in matches] == ["a@b", "c@d"]
    assert matches[0].groups == (("1 (user)", "a"), ("2", "b"))


def test_regex_cli_exit_codes(capsys: pytest.CaptureFixture[str]) -> None:
    assert regex_tester.main([r"\d+", "abc 123"]) == 0
    assert "'123' at 4-7" in capsys.readouterr().out
    assert regex_tester.main([r"\d+", "abc"]) == 1
    assert regex_tester.main(["(", "abc"]) == 2
    assert regex_tester.main(["-i", "ABC", "abc"]) == 0


@pytest.mark.parametrize(
    "pattern",
    ["a{99999999999}", "(" * 1000 + ")" * 1000],
    ids=["huge-repeat", "deep-nesting"],
)
def test_uncompilable_patterns_are_usage_errors(
    pattern: str, capsys: pytest.CaptureFixture[str]
) -> None:
    # These raise OverflowError and RecursionError rather than re.error and used to end in a
    # traceback.
    assert regex_tester.main([pattern, "abc"]) == 2
    assert "invalid pattern" in capsys.readouterr().err


def test_regex_interactive(capsys: pytest.CaptureFixture[str]) -> None:
    answers = iter(["b+", "abbbc", "(", "x", "a{99999999999}", "a", ""])
    assert regex_tester.interactive(0, read=lambda _prompt: next(answers)) == 0
    out = capsys.readouterr().out
    assert "'bbb' at 1-4" in out
    assert out.count("Invalid pattern:") == 2
