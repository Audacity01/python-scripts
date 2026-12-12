"""Explain a five-field cron expression in plain English and list its next run times.

Fields: minute, hour, day of month, month, day of week. Each field accepts ``*``, numbers,
ranges (``1-5``), lists (``1,15``), steps (``*/15``, ``0-30/10``, ``5/10``) and, for month and
day of week, names (``JAN``, ``MON``). Day of week 0 and 7 are both Sunday. Macros:
``@yearly``, ``@annually``, ``@monthly``, ``@weekly``, ``@daily``, ``@midnight``, ``@hourly``.

As in Vixie cron and cronie, when both day of month and day of week are restricted, a day
matches if either one matches. Times are local, naive datetimes (no DST handling).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from _common import EXIT_OK, EXIT_USAGE, ensure_utf8_output, fail, int_range, make_parser

MONTH_NAMES = (
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
DAY_NAMES = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
MONTH_ALIASES = {name[:3].upper(): number for number, name in enumerate(MONTH_NAMES) if name}
DAY_ALIASES = {name[:3].upper(): number for number, name in enumerate(DAY_NAMES)}

MACROS = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}

# Day-by-day search limit for next runs: covers "29 February" (every 4 years) with room to spare.
MAX_SEARCH_DAYS = 366 * 9

_PART = re.compile(r"^(?:(\*)|([A-Z0-9]+)(?:-([A-Z0-9]+))?)(?:/(\d+))?$")


class CronError(ValueError):
    """The expression is not a valid five-field cron expression."""


@dataclass(frozen=True)
class FieldSpec:
    name: str
    unit: str
    low: int
    high: int
    aliases: dict[str, int]


FIELDS = (
    FieldSpec("minute", "minute", 0, 59, {}),
    FieldSpec("hour", "hour", 0, 23, {}),
    FieldSpec("day of month", "day", 1, 31, {}),
    FieldSpec("month", "month", 1, 12, MONTH_ALIASES),
    FieldSpec("day of week", "day", 0, 7, DAY_ALIASES),
)


@dataclass(frozen=True)
class Part:
    """One comma-separated piece of a field: ``*``, ``5``, ``1-5`` with an optional step."""

    star: bool
    start: int
    end: int
    step: int
    has_range: bool  # "a-b" (as opposed to a single value or "a/n")

    @property
    def is_single(self) -> bool:
        return not self.star and not self.has_range and self.step == 1


@dataclass(frozen=True)
class CronField:
    spec: FieldSpec
    text: str
    parts: tuple[Part, ...]
    values: frozenset[int]

    @property
    def is_star(self) -> bool:
        return self.text == "*"

    @property
    def restricted(self) -> bool:
        # Vixie cron treats a field that starts with "*" (including "*/2") as unrestricted
        # for the day-of-month / day-of-week OR rule.
        return not self.text.startswith("*")


@dataclass(frozen=True)
class CronExpression:
    source: str
    minute: CronField
    hour: CronField
    day: CronField
    month: CronField
    weekday: CronField


def _value(token: str, spec: FieldSpec) -> int:
    if token.isdigit():
        number = int(token)
    elif token in spec.aliases:
        number = spec.aliases[token]
    else:
        raise CronError(f"invalid {spec.name} value {token!r}")
    if not spec.low <= number <= spec.high:
        raise CronError(f"{spec.name} value {number} is outside {spec.low}-{spec.high}")
    return number


def _parse_field(text: str, spec: FieldSpec) -> CronField:
    parts: list[Part] = []
    values: set[int] = set()
    for piece in text.upper().split(","):
        match = _PART.match(piece)
        if not match:
            raise CronError(f"invalid {spec.name} field {text!r}")
        star, first, last, step_text = match.groups()
        step = int(step_text) if step_text else 1
        if step < 1:
            raise CronError(f"step must be at least 1 in {spec.name} field {text!r}")
        if star:
            start, end, has_range = spec.low, spec.high, False
        else:
            start = _value(first, spec)
            has_range = last is not None
            # "5/10" means "from 5 to the end of the range, every 10".
            end = _value(last, spec) if has_range else (spec.high if step_text else start)
            if start > end:
                raise CronError(f"range {start}-{end} runs backwards in {spec.name} field")
        parts.append(Part(bool(star), start, end, step, has_range))
        values.update(range(start, end + 1, step))
    if spec.name == "day of week":
        values = {0 if v == 7 else v for v in values}
    return CronField(spec, text, tuple(parts), frozenset(values))


def parse(expression: str) -> CronExpression:
    """Parse a cron expression or macro. Raises CronError."""
    source = expression.strip()
    expanded = MACROS.get(source.lower(), source)
    if expanded.startswith("@"):
        raise CronError(f"unsupported macro {source!r}")
    fields = expanded.split()
    if len(fields) != 5:
        raise CronError(f"expected 5 fields, got {len(fields)}: {source!r}")
    parsed = [_parse_field(text, spec) for text, spec in zip(fields, FIELDS, strict=True)]
    return CronExpression(source, *parsed)


def _day_matches(cron: CronExpression, day: date) -> bool:
    if day.month not in cron.month.values:
        return False
    dom = day.day in cron.day.values
    dow = day.isoweekday() % 7 in cron.weekday.values  # isoweekday: Monday=1 ... Sunday=7
    if cron.day.restricted and cron.weekday.restricted:
        return dom or dow
    return dom and dow


def matches(cron: CronExpression, when: datetime) -> bool:
    """True if the expression fires at ``when`` (seconds are ignored)."""
    return (
        when.minute in cron.minute.values
        and when.hour in cron.hour.values
        and _day_matches(cron, when.date())
    )


def next_runs(cron: CronExpression, after: datetime, count: int) -> list[datetime]:
    """The next ``count`` run times strictly after ``after`` (fewer if none within ~9 years)."""
    start = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    hours = sorted(cron.hour.values)
    minutes = sorted(cron.minute.values)
    runs: list[datetime] = []
    day = start.date()
    for offset in range(MAX_SEARCH_DAYS):
        if _day_matches(cron, day):
            for hour in hours:
                for minute in minutes:
                    candidate = datetime.combine(day, time(hour, minute), tzinfo=after.tzinfo)
                    if offset == 0 and candidate < start:
                        continue
                    runs.append(candidate)
                    if len(runs) == count:
                        return runs
        day += timedelta(days=1)
    return runs


# --- Plain-English description --------------------------------------------------------------


def _join(items: Sequence[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _name(field: CronField, value: int) -> str:
    if field.spec.name == "month":
        return MONTH_NAMES[value]
    if field.spec.name == "day of week":
        return DAY_NAMES[value % 7]
    if field.spec.name == "hour":
        return f"{value:02d}:00"
    return str(value)


def _plural(count: int, unit: str) -> str:
    return f"{count} {unit}s" if count != 1 else unit


def _describe_parts(field: CronField) -> str:
    """Generic description of a field's parts, e.g. "Monday through Friday"."""
    out: list[str] = []
    for part in field.parts:
        if part.star:
            out.append(f"every {_plural(part.step, field.spec.unit)}")
        elif part.is_single:
            out.append(_name(field, part.start))
        elif part.has_range and part.step == 1:
            out.append(f"{_name(field, part.start)} through {_name(field, part.end)}")
        else:
            span = f"{_name(field, part.start)} through {_name(field, part.end)}"
            out.append(f"every {_plural(part.step, field.spec.unit)} from {span}")
    return _join(out)


def _is_star_step(field: CronField) -> bool:
    """True for "*/n" with n > 1."""
    return len(field.parts) == 1 and field.parts[0].star and field.parts[0].step > 1


def _singles(field: CronField) -> list[int] | None:
    if all(part.is_single for part in field.parts):
        return sorted(part.start for part in field.parts)
    return None


def _describe_time(cron: CronExpression) -> str:
    minute, hour = cron.minute, cron.hour
    minute_values, hour_values = _singles(minute), _singles(hour)
    if minute_values and hour_values and len(minute_values) * len(hour_values) <= 6:
        times = [f"{h:02d}:{m:02d}" for h in hour_values for m in minute_values]
        return "At " + _join(times)

    if minute.is_star:
        text = "Every minute"
    elif minute_values:
        label = "minute" if len(minute_values) == 1 else "minutes"
        text = f"At {label} {_join([str(v) for v in minute_values])}"
    elif len(minute.parts) == 1 and minute.parts[0].star:
        text = f"Every {_plural(minute.parts[0].step, 'minute')}"
    else:
        parts = _describe_parts(minute)
        text = parts.capitalize() if parts.startswith("every") else f"At minutes {parts}"

    if hour.is_star:
        return text if text.startswith("Every") else f"{text} past every hour"
    if hour_values and len(hour_values) == 1:
        h = hour_values[0]
        return f"{text}, between {h:02d}:00 and {h:02d}:59"
    if hour_values:
        return f"{text}, during hours {_join([str(v) for v in hour_values])}"
    if len(hour.parts) == 1 and hour.parts[0].has_range and hour.parts[0].step == 1:
        part = hour.parts[0]
        return f"{text}, between {part.start:02d}:00 and {part.end:02d}:59"
    parts = _describe_parts(hour)
    return f"{text}, {parts}" if parts.startswith("every") else f"{text}, during hours {parts}"


def describe(cron: CronExpression) -> str:
    """A plain-English sentence for the expression."""
    sentence = _describe_time(cron)

    day_text = ""
    if _is_star_step(cron.day):
        day_text = _describe_parts(cron.day)
    elif not cron.day.is_star:
        single_day = len(cron.day.parts) == 1 and cron.day.parts[0].is_single
        label = "day" if single_day else "days"
        day_text = f"on {label} {_describe_parts(cron.day)} of the month"

    weekday_text = ""
    if not cron.weekday.is_star:
        weekday_text = _describe_parts(cron.weekday)
        if not _is_star_step(cron.weekday):
            weekday_text = f"on {weekday_text}"

    if day_text and weekday_text and cron.day.restricted and cron.weekday.restricted:
        sentence += f", {day_text} or {weekday_text}"
    else:
        for text in (day_text, weekday_text):
            if text:
                sentence += f", {text}"

    if _is_star_step(cron.month):
        sentence += f", {_describe_parts(cron.month)}"
    elif not cron.month.is_star:
        sentence += f", in {_describe_parts(cron.month)}"
    return sentence


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(
        __file__,
        __doc__ or "",
        epilog="examples:\n"
        "  python scripts/cron_parser.py '*/15 9-17 * * MON-FRI'\n"
        "  python scripts/cron_parser.py @weekly --next 3",
    )
    parser.add_argument("expression", help="cron expression (quote it) or macro such as @daily")
    parser.add_argument(
        "-n",
        "--next",
        type=int_range(0, 100),
        default=5,
        metavar="N",
        help="list the next N run times (default: 5; 0 to skip)",
    )
    parser.add_argument(
        "--from",
        dest="start",
        type=datetime.fromisoformat,
        metavar="YYYY-MM-DDTHH:MM",
        help="list run times after this moment instead of now",
    )
    args = parser.parse_args(argv)

    try:
        cron = parse(args.expression)
    except CronError as error:
        return fail(parser, str(error), EXIT_USAGE)

    print(f"Expression: {cron.source}")
    print(f"Meaning:    {describe(cron)}")
    if args.next:
        start = args.start or datetime.now()
        runs = next_runs(cron, start, args.next)
        print(f"Next {len(runs)} run(s) after {start:%Y-%m-%d %H:%M}:")
        for run in runs:
            print(f"  {run:%Y-%m-%d %H:%M (%a)}")
        if not runs:
            print("  none in the next nine years")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
