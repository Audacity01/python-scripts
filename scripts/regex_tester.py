"""Test a regular expression against some text and show every match and group.

Exit codes follow grep: 0 if something matched, 1 if nothing matched, 2 if the pattern is
invalid. Without TEXT, the text is read from standard input; use --interactive for a loop.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from _common import (
    EXIT_FAILURE,
    EXIT_OK,
    EXIT_USAGE,
    ensure_utf8_output,
    fail,
    make_parser,
    read_text,
)

# re.compile() raises OverflowError for a repeat count such as a{99999999999} and RecursionError
# for very deeply nested groups, not re.error.
PATTERN_ERRORS = (re.error, OverflowError, RecursionError)


@dataclass(frozen=True)
class MatchInfo:
    text: str
    start: int
    end: int
    groups: tuple[tuple[str, str | None], ...] = ()  # (label, value); label "2" or "2 (name)"


def find_matches(pattern: str, text: str, flags: int = 0) -> list[MatchInfo]:
    """All non-overlapping matches. Raises one of PATTERN_ERRORS for an invalid pattern."""
    compiled = re.compile(pattern, flags)
    names = {index: name for name, index in compiled.groupindex.items()}

    def label(index: int) -> str:
        return f"{index} ({names[index]})" if index in names else str(index)

    return [
        MatchInfo(
            m.group(),
            m.start(),
            m.end(),
            tuple((label(i), value) for i, value in enumerate(m.groups(), start=1)),
        )
        for m in compiled.finditer(text)
    ]


def format_matches(matches: Sequence[MatchInfo]) -> list[str]:
    if not matches:
        return ["No matches."]
    lines = [f"{len(matches)} match(es):"]
    for number, match in enumerate(matches, start=1):
        lines.append(f"  [{number}] {match.text!r} at {match.start}-{match.end}")
        for label, value in match.groups:
            lines.append(f"      group {label}: {value!r}")
    return lines


def interactive(flags: int, read: Callable[[str], str] = input) -> int:
    print("Regex tester. Empty pattern or Ctrl+D to quit.")
    while True:
        try:
            pattern = read("\nPattern: ")
            if not pattern:
                return EXIT_OK
            text = read("Text:    ")
        except (EOFError, KeyboardInterrupt):
            print()
            return EXIT_OK
        try:
            print("\n".join(format_matches(find_matches(pattern, text, flags))))
        except PATTERN_ERRORS as error:
            print(f"Invalid pattern: {error}")


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(
        __file__,
        __doc__ or "",
        epilog="example:\n"
        r"  python scripts/regex_tester.py '(?P<user>\w+)@(?P<host>[\w.]+)' 'mail me@example.com'",
    )
    parser.add_argument("pattern", nargs="?", help="regular expression (Python syntax)")
    parser.add_argument("text", nargs="?", help="text to search (default: standard input)")
    parser.add_argument("-i", "--ignore-case", action="store_true")
    parser.add_argument("-m", "--multiline", action="store_true", help="^ and $ match at lines")
    parser.add_argument("-s", "--dotall", action="store_true", help=". also matches newlines")
    parser.add_argument("-I", "--interactive", action="store_true", help="prompt in a loop")
    args = parser.parse_args(argv)

    flags = (
        (re.IGNORECASE if args.ignore_case else 0)
        | (re.MULTILINE if args.multiline else 0)
        | (re.DOTALL if args.dotall else 0)
    )
    if args.interactive:
        return interactive(flags)
    if args.pattern is None:
        parser.error("a pattern is required (or use --interactive)")

    if args.text is not None:
        text = args.text
    else:
        try:
            text = read_text("-")
        except UnicodeDecodeError as error:
            return fail(parser, f"cannot read standard input: {error}")
    try:
        matches = find_matches(args.pattern, text, flags)
    except PATTERN_ERRORS as error:
        return fail(parser, f"invalid pattern: {error}", EXIT_USAGE)
    print("\n".join(format_matches(matches)))
    return EXIT_OK if matches else EXIT_FAILURE


if __name__ == "__main__":
    raise SystemExit(main())
