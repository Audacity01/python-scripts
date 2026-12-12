"""Send one HTTP request and show the status, timing, headers and (pretty-printed) body.

A small curl-like helper for poking at JSON APIs. Only http:// and https:// URLs are
accepted. Exit code 0 for a 1xx-3xx response, 1 for 4xx/5xx or a network error, and 2 for a
usage error such as a non-http URL.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence

from _common import (
    EXIT_FAILURE,
    EXIT_OK,
    MAX_JSON_DEPTH,
    FetchError,
    HttpResponse,
    JsonTooDeepError,
    ensure_utf8_output,
    fail,
    fetch,
    http_url,
    int_range,
    loads_json,
    make_parser,
    timeout_seconds,
)

METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")


def parse_header(value: str) -> tuple[str, str]:
    """``"Name: value"`` -> ``("Name", "value")`` (argparse type)."""
    name, sep, content = value.partition(":")
    if not sep or not name.strip():
        raise argparse.ArgumentTypeError(f"expected 'Name: value', got {value!r}")
    return name.strip(), content.strip()


def parse_json_body(value: str) -> bytes:
    """Validate a JSON request body and return it encoded (argparse type)."""
    try:
        loads_json(value)
    except json.JSONDecodeError as error:
        raise argparse.ArgumentTypeError(f"invalid JSON: {error}") from None
    except JsonTooDeepError:
        raise argparse.ArgumentTypeError(
            f"JSON body is nested too deeply (limit: {MAX_JSON_DEPTH} levels)"
        ) from None
    return value.encode("utf-8")


def format_body(response: HttpResponse, limit: int) -> str:
    """Pretty-print JSON bodies; show other bodies as text. Cut at ``limit`` characters."""
    text = response.text()
    try:
        # The server controls the nesting depth; loads_json() caps it, because indenting a
        # deeply nested value takes memory quadratic in the depth.
        text = json.dumps(loads_json(text), indent=2, ensure_ascii=False)
    except (json.JSONDecodeError, JsonTooDeepError):
        pass
    if limit and len(text) > limit:
        text = text[:limit] + f"\n... ({len(text) - limit} more characters; use --max-body 0)"
    return text


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(
        __file__,
        __doc__ or "",
        epilog="examples:\n"
        "  python scripts/api_tester.py https://api.github.com/repos/python/cpython\n"
        '  python scripts/api_tester.py -X POST -d \'{"name": "x"}\' https://httpbin.org/post',
    )
    parser.add_argument("url", type=http_url, help="http:// or https:// URL")
    parser.add_argument(
        "-X", "--method", default=None, type=str.upper, choices=METHODS, help="default: GET"
    )
    parser.add_argument(
        "-d", "--data", type=parse_json_body, help="JSON request body (implies POST)"
    )
    parser.add_argument(
        "-H",
        "--header",
        action="append",
        type=parse_header,
        default=[],
        metavar="'NAME: VALUE'",
        help="extra request header; repeat for more",
    )
    parser.add_argument(
        "-i", "--include", action="store_true", help="also print the response headers"
    )
    parser.add_argument(
        "--timeout", type=timeout_seconds, default=30.0, help="seconds to wait (default: 30)"
    )
    parser.add_argument(
        "--max-body",
        type=int_range(0, 10_000_000),
        default=2000,
        help="characters of body to print, 0 for all (default: 2000)",
    )
    args = parser.parse_args(argv)

    method = args.method or ("POST" if args.data is not None else "GET")
    headers = dict(args.header)
    if args.data is not None:
        headers.setdefault("Content-Type", "application/json")

    print(f"{method} {args.url}")
    try:
        response = fetch(
            args.url, method=method, data=args.data, headers=headers, timeout=args.timeout
        )
    except FetchError as error:
        return fail(parser, str(error))

    print(
        f"{response.status} {response.reason} | {response.elapsed_ms} ms | "
        f"{len(response.body)} bytes" + (" (truncated)" if response.truncated else "")
    )
    if response.url != args.url:
        print(f"Final URL: {response.url}")
    if args.include:
        for name, value in response.headers.items():
            print(f"{name}: {value}")
    if response.body:
        print()
        print(format_body(response, args.max_body))
    return EXIT_OK if response.status < 400 else EXIT_FAILURE


if __name__ == "__main__":
    raise SystemExit(main())
