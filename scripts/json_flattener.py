"""Flatten nested JSON into one object with dotted keys.

``{"a": {"b": [1, 2]}, "c": {}}`` becomes ``{"a.b.0": 1, "a.b.1": 2, "c": {}}``. Empty
objects and arrays are kept as values, so no data disappears. If two paths flatten to the
same key (``{"a.b": 1, "a": {"b": 2}}``), the script stops instead of silently dropping one.
"""

from __future__ import annotations

import json
from collections.abc import Sequence

from _common import (
    EXIT_FAILURE,
    EXIT_OK,
    MAX_JSON_DEPTH,
    JsonTooDeepError,
    ensure_utf8_output,
    fail,
    loads_json,
    make_parser,
    read_text,
)


class KeyCollisionError(ValueError):
    """Two different paths produce the same flattened key."""


def flatten(value: object, prefix: str = "", sep: str = ".") -> dict[str, object]:
    """Return a flat dict mapping joined paths to leaf values (scalars or empty containers).

    The walk uses an explicit stack rather than recursion, so nesting depth is not limited by
    Python's recursion limit. Keys keep the order of the input.
    """
    flat: dict[str, object] = {}
    stack: list[tuple[str, object]] = [(prefix, value)]
    while stack:
        path, node = stack.pop()
        children: list[tuple[object, object]] = []
        if isinstance(node, dict):
            children = list(node.items())
        elif isinstance(node, list):
            children = list(enumerate(node))
        if children:
            joined = [(f"{path}{sep}{key}" if path else str(key), child) for key, child in children]
            stack.extend(reversed(joined))  # reversed, so the first child is visited first
        elif path or not isinstance(node, (dict, list)):
            if path in flat:
                raise KeyCollisionError(f"two paths flatten to the key {path!r}; try another --sep")
            flat[path] = node
        # An empty object or array at the top level flattens to {}.
    return flat


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(__file__, __doc__ or "")
    parser.add_argument("input", help="JSON file, or - for standard input")
    parser.add_argument("--sep", default=".", help="separator between key parts (default: .)")
    parser.add_argument("--indent", type=int, default=2, help="output indentation (default: 2)")
    args = parser.parse_args(argv)

    try:
        data = loads_json(read_text(args.input))
    except (OSError, UnicodeDecodeError) as error:
        return fail(parser, f"cannot read {args.input}: {error}")
    except json.JSONDecodeError as error:
        return fail(parser, f"invalid JSON in {args.input}: {error}")
    except JsonTooDeepError:
        return fail(
            parser, f"JSON in {args.input} is nested too deeply (limit: {MAX_JSON_DEPTH} levels)"
        )

    try:
        flat = flatten(data, sep=args.sep)
    except KeyCollisionError as error:
        return fail(parser, str(error), EXIT_FAILURE)
    print(json.dumps(flat, indent=args.indent, ensure_ascii=False))
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
