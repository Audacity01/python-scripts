"""Summarize a log file: entries per level, the latest errors, and lines it could not parse.

Understands lines that start with a timestamp and a level, for example
``2026-01-15 10:32:01 ERROR Payment failed``, ``2026-01-15T10:32:01.123 [WARN] Slow query``
or ``2026-01-15 10:32:01,456 - INFO - Started``. The level must be one of TRACE, DEBUG, INFO,
NOTICE, WARN/WARNING, ERR/ERROR, CRIT/CRITICAL or FATAL (any case); other lines count as
unparsed. WARN is counted as WARNING, ERR as ERROR, and CRIT and FATAL as CRITICAL.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from _common import EXIT_OK, ensure_utf8_output, fail, int_range, make_parser, read_text

# Longer names first, so that "WARNING" is not read as "WARN" followed by "ING".
LEVEL_NAMES = "TRACE DEBUG INFO NOTICE WARNING WARN ERROR ERR CRITICAL CRIT FATAL".split()
LOG_LINE = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?)"
    r"\s*(?:-\s*)?\[?(?P<level>" + "|".join(LEVEL_NAMES) + r")(?![A-Za-z])\]?"
    r"\s*(?:-\s*|:\s*)?(?P<message>.*)$",
    re.IGNORECASE,
)
LEVEL_ALIASES = {"WARN": "WARNING", "ERR": "ERROR", "FATAL": "CRITICAL", "CRIT": "CRITICAL"}


@dataclass(frozen=True)
class LogEntry:
    line_number: int
    timestamp: str
    level: str
    message: str


def parse_lines(lines: Iterable[str]) -> tuple[list[LogEntry], int]:
    """Parsed entries plus the number of non-blank lines that did not match."""
    entries: list[LogEntry] = []
    unparsed = 0
    for number, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line:
            continue
        match = LOG_LINE.match(line)
        if not match:
            unparsed += 1
            continue
        level = match["level"].upper()
        entries.append(
            LogEntry(number, match["timestamp"], LEVEL_ALIASES.get(level, level), match["message"])
        )
    return entries, unparsed


def filter_entries(
    entries: Iterable[LogEntry], level: str | None = None, date: str | None = None
) -> list[LogEntry]:
    wanted = LEVEL_ALIASES.get(level.upper(), level.upper()) if level else None
    return [
        entry
        for entry in entries
        if (wanted is None or entry.level == wanted)
        and (date is None or entry.timestamp.startswith(date))
    ]


def summarize(entries: Sequence[LogEntry], unparsed: int, last_errors: int) -> list[str]:
    lines = [f"Entries: {len(entries)}" + (f" ({unparsed} unparsed lines)" if unparsed else "")]
    for level, count in Counter(entry.level for entry in entries).most_common():
        lines.append(f"  {level:<9} {count}")
    errors = [entry for entry in entries if entry.level in ("ERROR", "CRITICAL")]
    if errors and last_errors:
        lines.append(f"\nLast {min(last_errors, len(errors))} error(s):")
        for entry in errors[-last_errors:]:
            lines.append(f"  line {entry.line_number} [{entry.timestamp}] {entry.message}")
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(__file__, __doc__ or "")
    parser.add_argument("logfile", help="log file, or - for standard input")
    parser.add_argument("-l", "--level", help="only count entries of this level")
    parser.add_argument("-d", "--date", help="only count entries whose timestamp starts with this")
    parser.add_argument(
        "--errors",
        type=int_range(0, 1000),
        default=5,
        metavar="N",
        help="show the last N errors (default: 5)",
    )
    args = parser.parse_args(argv)

    try:
        text = read_text(args.logfile)
    except (OSError, UnicodeDecodeError) as error:
        return fail(parser, f"cannot read {args.logfile}: {error}")

    entries, unparsed = parse_lines(text.splitlines())
    entries = filter_entries(entries, args.level, args.date)
    print("\n".join(summarize(entries, unparsed, args.errors)))
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
