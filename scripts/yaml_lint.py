"""A small, line-based linter for common YAML mistakes. It is not a YAML parser.

Checks:
  error    tab-indent       a tab in the indentation (YAML forbids tabs there)
  error    duplicate-key    the same key twice in one mapping
  warning  indent           indentation that is not a multiple of --indent (default 2)
  warning  trailing-space   whitespace at the end of a line

Block scalars (``|`` and ``>``) and comments are skipped. Flow collections (``{a: 1}``),
multi-line plain or quoted scalars, anchors and aliases, merge keys and complex keys (``?``)
are not understood, so the tool can miss problems in them. For full validation, load the
file with a real YAML parser or use yamllint.

Exit code 0 if there are no errors (or no issues at all, with --strict), otherwise 1.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from _common import (
    EXIT_FAILURE,
    EXIT_OK,
    ensure_utf8_output,
    fail,
    int_range,
    make_parser,
    read_text,
)

_KEY = re.compile(
    r"""
    ^(?:
        "(?P<dq>(?:[^"\\]|\\.)*)"\s*             # "double-quoted key"
      | '(?P<sq>(?:[^']|'')*)'\s*                # 'single-quoted key'
      | (?P<plain>                               # plain key: must not start with an indicator
            (?:[^\s#'"\[\]{},&*!|>%@`-]|-[^\s#]) # ("-" is allowed if not followed by a space)
            (?:[^#:]|:(?=\S))*                   # a ":" inside must be followed by a non-space
        )                                        # (trailing spaces are stripped afterwards)
    )
    :(?:\s|$)                                    # the colon must be followed by a space or EOL
    """,
    re.VERBOSE,
)
_BLOCK_SCALAR = re.compile(r"^[|>][0-9+-]*\s*(?:#.*)?$")
_DOCUMENT_MARKER = re.compile(r"^(?:---|\.\.\.)(?:\s|$)")


@dataclass(frozen=True)
class Issue:
    line: int
    severity: str  # "error" or "warning"
    code: str
    message: str


@dataclass
class _Scope:
    column: int
    keys: dict[str, int] = field(default_factory=dict)


def _split_list_item(text: str, column: int) -> tuple[str, int, bool]:
    """Strip "- " list markers: returns (content, content column, was a list item)."""
    is_item = False
    while text == "-" or text.startswith("- "):
        is_item = True
        stripped = text[1:].lstrip(" ")
        column += len(text) - len(stripped)
        text = stripped
    return text, column, is_item


def lint(text: str, indent_size: int = 2) -> list[Issue]:
    issues: list[Issue] = []
    scopes: list[_Scope] = []
    block_scalar_parent: int | None = None  # column of the key that opened a | or > block

    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip("\r")
        if line != line.rstrip():
            issues.append(Issue(number, "warning", "trailing-space", "trailing whitespace"))
        content = line.strip()
        if not content:
            continue

        leading = line[: len(line) - len(line.lstrip(" \t"))]
        column = len(leading)
        if block_scalar_parent is not None:
            if column > block_scalar_parent:
                continue  # inside the block scalar
            block_scalar_parent = None
        if content.startswith("#"):
            continue
        if "\t" in leading:
            issues.append(Issue(number, "error", "tab-indent", "tab character in indentation"))
            continue
        if _DOCUMENT_MARKER.match(content):
            scopes.clear()
            continue
        if column % indent_size:
            issues.append(
                Issue(
                    number,
                    "warning",
                    "indent",
                    f"indentation of {column} is not a multiple of {indent_size}",
                )
            )

        body, key_column, is_item = _split_list_item(content, column)
        if is_item:
            # A list item starts a new mapping at the column of its content.
            while scopes and scopes[-1].column >= key_column:
                scopes.pop()
            if body:
                scopes.append(_Scope(key_column))
        else:
            while scopes and scopes[-1].column > key_column:
                scopes.pop()
            if not scopes or scopes[-1].column != key_column:
                scopes.append(_Scope(key_column))
        if not body:
            continue

        match = _KEY.match(body)
        if not match:
            if _BLOCK_SCALAR.match(body) and is_item:
                block_scalar_parent = key_column - 1
            continue
        key = match["dq"] if match["dq"] is not None else match["sq"]
        key = key if key is not None else (match["plain"] or "").strip()
        scope = scopes[-1]
        if key in scope.keys:
            issues.append(
                Issue(
                    number,
                    "error",
                    "duplicate-key",
                    f"duplicate key {key!r} (first defined on line {scope.keys[key]})",
                )
            )
        else:
            scope.keys[key] = number
        value = body[match.end() :].strip()
        if _BLOCK_SCALAR.match(value):
            block_scalar_parent = key_column
    return issues


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(__file__, __doc__ or "")
    parser.add_argument("files", nargs="+", help="YAML files, or - for standard input")
    parser.add_argument(
        "--indent", type=int_range(1, 8), default=2, help="expected indent step (default: 2)"
    )
    parser.add_argument("--strict", action="store_true", help="fail on warnings as well")
    args = parser.parse_args(argv)

    status = EXIT_OK
    for path in args.files:
        try:
            text = read_text(path)
        except (OSError, UnicodeDecodeError) as error:
            status = fail(parser, f"cannot read {path}: {error}")
            continue
        issues = lint(text, args.indent)
        for issue in issues:
            print(f"{path}:{issue.line}: {issue.severity}: {issue.message} [{issue.code}]")
        errors = sum(issue.severity == "error" for issue in issues)
        warnings = len(issues) - errors
        if not issues:
            print(f"✓ {path}: no issues found")
        else:
            print(f"{path}: {errors} error(s), {warnings} warning(s)")
        if errors or (args.strict and warnings):
            status = EXIT_FAILURE
    return status


if __name__ == "__main__":
    raise SystemExit(main())
