from __future__ import annotations

from datetime import datetime

import pytest

from cron_parser import CronError, describe, main, matches, next_runs, parse


@pytest.mark.parametrize(
    ("expression", "meaning"),
    [
        ("* * * * *", "Every minute"),
        ("*/5 * * * *", "Every 5 minutes"),
        ("0 * * * *", "At minute 0 past every hour"),
        ("@weekly", "At 00:00, on Sunday"),
        ("30 2 1 JAN,JUL *", "At 02:30, on day 1 of the month, in January and July"),
        (
            "*/15 9-17 * * MON-FRI",
            "Every 15 minutes, between 09:00 and 17:59, on Monday through Friday",
        ),
        ("0 0 1 * MON", "At 00:00, on day 1 of the month or on Monday"),
        ("15 */2 * * *", "At minute 15, every 2 hours"),
        ("0,30 8,17 * * *", "At 08:00, 08:30, 17:00 and 17:30"),
    ],
)
def test_describe(expression: str, meaning: str) -> None:
    assert describe(parse(expression)) == meaning


@pytest.mark.parametrize("sunday", ["0", "7", "SUN", "sun"])
def test_sunday_is_0_7_and_sun(sunday: str) -> None:
    cron = parse(f"0 12 * * {sunday}")
    assert cron.weekday.values == frozenset({0})
    assert matches(cron, datetime(2026, 12, 13, 12, 0))  # a Sunday
    assert not matches(cron, datetime(2026, 12, 14, 12, 0))  # a Monday


def test_weekday_range_ending_in_7() -> None:
    assert parse("0 0 * * 5-7").weekday.values == frozenset({5, 6, 0})


def test_day_of_month_or_day_of_week() -> None:
    cron = parse("0 0 1 * MON")
    assert matches(cron, datetime(2026, 12, 1, 0, 0))  # the 1st, a Tuesday
    assert matches(cron, datetime(2026, 12, 7, 0, 0))  # a Monday
    assert not matches(cron, datetime(2026, 12, 8, 0, 0))


def test_next_runs() -> None:
    runs = next_runs(parse("*/15 9-17 * * MON-FRI"), datetime(2026, 12, 12, 10, 7), 3)
    assert runs == [
        datetime(2026, 12, 14, 9, 0),
        datetime(2026, 12, 14, 9, 15),
        datetime(2026, 12, 14, 9, 30),
    ]


def test_next_runs_leap_day_and_impossible_date() -> None:
    assert next_runs(parse("0 0 29 2 *"), datetime(2026, 1, 1), 1) == [datetime(2028, 2, 29)]
    assert next_runs(parse("0 0 31 2 *"), datetime(2026, 1, 1), 1) == []


@pytest.mark.parametrize(
    "expression",
    [
        "* * * *",
        "60 * * * *",
        "* 24 * * *",
        "* * 0 * *",
        "* * * 13 *",
        "* * * * 8",
        "*/0 * * * *",
        "5-1 * * * *",
        "* * * FOO *",
        "@reboot",
        "L * * * *",
    ],
)
def test_invalid_expressions(expression: str) -> None:
    with pytest.raises(CronError):
        parse(expression)


def test_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["@daily", "--from", "2026-12-12T23:59", "-n", "2"]) == 0
    out = capsys.readouterr().out
    assert "Meaning:    At 00:00" in out
    assert "2026-12-13 00:00 (Sun)" in out
    assert "2026-12-14 00:00 (Mon)" in out


def test_cli_invalid_expression_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["61 * * * *"]) == 2
    assert "outside 0-59" in capsys.readouterr().err
