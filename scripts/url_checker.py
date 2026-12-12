"""Check that URLs respond, in parallel, and report status codes and response times.

Each URL gets a HEAD request; servers that answer HEAD with 405 or 501 are asked again
with GET. A URL without a scheme gets ``https://``. Only http and https are allowed.
Exit code 0 when every URL answers with 1xx-3xx, otherwise 1.
"""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from _common import (
    EXIT_FAILURE,
    EXIT_OK,
    FetchError,
    ensure_utf8_output,
    fail,
    fetch,
    int_range,
    make_parser,
    timeout_seconds,
)

HEAD_NOT_SUPPORTED = frozenset({405, 501})


@dataclass(frozen=True)
class CheckResult:
    url: str
    ok: bool
    status: int = 0
    elapsed_ms: int = 0
    method: str = "HEAD"
    final_url: str | None = None
    error: str | None = None


def normalize_url(url: str) -> str:
    url = url.strip()
    return url if "://" in url else f"https://{url}"


def check_url(url: str, timeout: float = 10.0) -> CheckResult:
    url = normalize_url(url)
    method = "HEAD"
    try:
        response = fetch(url, method=method, timeout=timeout)
        if response.status in HEAD_NOT_SUPPORTED:
            method = "GET"
            response = fetch(url, method=method, timeout=timeout, max_bytes=0)
    except FetchError as error:
        return CheckResult(url, ok=False, method=method, error=str(error))
    return CheckResult(
        url,
        ok=response.ok,
        status=response.status,
        elapsed_ms=response.elapsed_ms,
        method=method,
        final_url=response.url if response.url != url else None,
    )


def read_url_file(path: Path) -> list[str]:
    """One URL per line; blank lines and lines starting with # are skipped."""
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(__file__, __doc__ or "")
    parser.add_argument("urls", nargs="*", help="URLs to check")
    parser.add_argument("-f", "--file", type=Path, help="read URLs from a file, one per line")
    parser.add_argument(
        "--timeout", type=timeout_seconds, default=10.0, help="seconds per request (default: 10)"
    )
    parser.add_argument(
        "-w", "--workers", type=int_range(1, 64), default=8, help="parallel requests (default: 8)"
    )
    args = parser.parse_args(argv)

    urls: list[str] = list(args.urls)
    if args.file:
        try:
            urls += read_url_file(args.file)
        except (OSError, UnicodeDecodeError) as error:
            return fail(parser, f"cannot read {args.file}: {error}")
    if not urls:
        parser.error("give at least one URL or --file")

    print(f"Checking {len(urls)} URL(s)...")
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(lambda u: check_url(u, args.timeout), urls))

    for result in results:
        icon = "✓" if result.ok else "✗"
        status = result.status or "---"
        timing = f"{result.elapsed_ms} ms" if result.status else ""
        print(f"  {icon} [{status}] {result.url}  {timing}".rstrip())
        if result.method == "GET":
            print("      (HEAD not allowed; checked with GET)")
        if result.final_url:
            print(f"      -> redirected to {result.final_url}")
        if result.error:
            print(f"      error: {result.error}")

    reachable = sum(result.ok for result in results)
    print(f"\n{reachable}/{len(results)} URL(s) OK")
    return EXIT_OK if reachable == len(results) else EXIT_FAILURE


if __name__ == "__main__":
    raise SystemExit(main())
