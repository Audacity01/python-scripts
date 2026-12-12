"""Helpers shared by the scripts in this folder. Standard library only.

Each script imports this module as ``_common``. Running ``python scripts/<name>.py`` puts this
folder on ``sys.path``, so the import works without installing anything.
"""

from __future__ import annotations

import argparse
import contextlib
import http.client
import io
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from email.message import Message
from pathlib import Path
from typing import IO

# Exit codes used by every script (documented in the README).
EXIT_OK = 0
EXIT_FAILURE = 1  # the tool ran but the result is negative, or an input could not be read
EXIT_USAGE = 2  # bad options or a malformed argument value (argparse uses 2 as well)

ALLOWED_SCHEMES = frozenset({"http", "https"})
DEFAULT_TIMEOUT = 10.0
MAX_TIMEOUT = 3600.0
DEFAULT_MAX_BYTES = 5 * 1024 * 1024
USER_AGENT = "python-scripts/1.0 (+https://github.com/Audacity01/python-scripts)"

_SIZE_UNITS = ("KB", "MB", "GB", "TB", "PB")


def format_size(num_bytes: float) -> str:
    """Return a size with binary units: ``512 B``, ``1.5 KB``, ``3.0 MB``."""
    if num_bytes < 0:
        raise ValueError("size cannot be negative")
    if num_bytes < 1024:
        return f"{int(num_bytes)} B"
    size = float(num_bytes)
    for unit in _SIZE_UNITS:
        size /= 1024
        if round(size, 1) < 1024 or unit == _SIZE_UNITS[-1]:
            return f"{size:.1f} {unit}"
    raise AssertionError("unreachable")  # pragma: no cover


def ensure_utf8_output() -> None:
    """Make ``print`` safe for any character.

    When output is piped or redirected on Windows, Python encodes it with the ANSI code page
    (cp1252), so printing a check mark or a tree-drawing character raises UnicodeEncodeError.
    Switching stdout and stderr to UTF-8 matches the default of Python 3.15 (PEP 686).
    """
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        if isinstance(stream, io.TextIOWrapper) and encoding != "utf8":
            stream.reconfigure(encoding="utf-8", errors="replace")


def make_parser(
    script: str, description: str, epilog: str | None = None
) -> argparse.ArgumentParser:
    """An ArgumentParser whose program name is the script's file name, also under pytest."""
    return argparse.ArgumentParser(
        prog=Path(script).name,
        description=description,
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )


def fail(parser: argparse.ArgumentParser, message: str, code: int = EXIT_FAILURE) -> int:
    """Print ``prog: error: message`` to stderr (the argparse format) and return ``code``."""
    print(f"{parser.prog}: error: {message}", file=sys.stderr)
    return code


def int_range(minimum: int, maximum: int) -> Callable[[str], int]:
    """An argparse ``type`` that accepts integers in ``[minimum, maximum]``."""

    def parse(value: str) -> int:
        try:
            number = int(value)
        except ValueError:
            raise argparse.ArgumentTypeError(f"not an integer: {value!r}") from None
        if not minimum <= number <= maximum:
            raise argparse.ArgumentTypeError(f"must be between {minimum} and {maximum}")
        return number

    return parse


def timeout_seconds(value: str) -> float:
    """An argparse ``type`` for timeouts: more than 0 and at most MAX_TIMEOUT seconds.

    The socket layer raises ValueError or OverflowError for negative, NaN or huge values, so
    they are rejected here as usage errors instead.
    """
    try:
        seconds = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {value!r}") from None
    if not 0 < seconds <= MAX_TIMEOUT:  # also false for NaN and infinity
        raise argparse.ArgumentTypeError(
            f"must be more than 0 and at most {MAX_TIMEOUT:g} seconds, got {value!r}"
        )
    return seconds


def read_text(path: str, encoding: str = "utf-8-sig") -> str:
    """Read a text file, or standard input when ``path`` is ``-``.

    Both are decoded as UTF-8 by default, and a leading byte-order mark is dropped. Standard
    input is read as bytes because a Windows pipe would otherwise be decoded with the ANSI code
    page (cp1252), turning UTF-8 input such as ``é`` into ``Ã©``.
    """
    if path == "-":
        buffer = getattr(sys.stdin, "buffer", None)
        if buffer is None:  # stdin was replaced by a text-only stream (e.g. io.StringIO)
            return sys.stdin.read()
        data: bytes = buffer.read()
        return data.decode(encoding)
    return Path(path).read_text(encoding=encoding)


# --- JSON -----------------------------------------------------------------------------------

# Deeper JSON is refused. Real documents rarely nest more than a few dozen levels.
MAX_JSON_DEPTH = 500

# A JSON string (the closing quote is optional, so an unterminated string cannot cause
# backtracking) or a single bracket. Everything else is skipped.
_JSON_TOKEN = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"?|[\[\]{}]', re.DOTALL)


class JsonTooDeepError(ValueError):
    """JSON text nests arrays and objects more deeply than allowed."""


def json_nesting_depth(text: str) -> int:
    """Return how deeply ``[`` and ``{`` nest in JSON text; brackets in strings do not count.

    The text is scanned in linear time without being parsed, so this is safe to call on
    untrusted input before ``json.loads``.
    """
    depth = deepest = 0
    for match in _JSON_TOKEN.finditer(text):
        token = match.group()
        if token in ("[", "{"):
            depth += 1
            deepest = max(deepest, depth)
        elif token in ("]", "}"):
            depth -= 1
    return deepest


def loads_json(text: str, max_depth: int = MAX_JSON_DEPTH) -> object:
    """``json.loads`` with the same nesting limit on every Python version and platform.

    On its own, ``json.loads`` stops at a depth that depends on the interpreter: Python 3.12
    and 3.13 raise RecursionError after a few thousand levels, but 3.14 and later measure the
    real stack and, with a large one (GitHub's Linux runners), parse 100,000 levels. Indenting
    such a value with ``json.dumps`` then needs memory quadratic in the depth. Raises
    ``JsonTooDeepError`` beyond ``max_depth`` and ``json.JSONDecodeError`` for invalid JSON.
    """
    if json_nesting_depth(text) > max_depth:
        raise JsonTooDeepError(f"JSON is nested more than {max_depth} levels deep")
    try:
        return json.loads(text)
    except RecursionError:  # only if max_depth is raised beyond what this interpreter allows
        raise JsonTooDeepError("JSON is nested too deeply for this Python") from None


# --- HTTP -----------------------------------------------------------------------------------


class FetchError(Exception):
    """A request could not be sent or answered (DNS, connection, TLS, timeout)."""


class UnsupportedURLError(FetchError, ValueError):
    """The URL is not an absolute ``http://`` or ``https://`` URL."""


@dataclass(frozen=True)
class HttpResponse:
    url: str  # final URL, after redirects
    status: int
    reason: str
    headers: Message
    body: bytes
    elapsed_ms: int
    truncated: bool

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 400

    def text(self) -> str:
        charset = self.headers.get_content_charset() or "utf-8"
        try:
            return self.body.decode(charset, errors="replace")
        except LookupError:
            return self.body.decode("utf-8", errors="replace")


def require_http_url(url: str) -> str:
    """Return ``url`` if it is an absolute http(s) URL, else raise UnsupportedURLError."""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError as error:  # e.g. an unclosed IPv6 bracket
        raise UnsupportedURLError(f"invalid URL {url!r}: {error}") from None
    if parts.scheme.lower() not in ALLOWED_SCHEMES or not parts.netloc:
        raise UnsupportedURLError(f"only absolute http:// and https:// URLs are allowed: {url!r}")
    return url


def http_url(value: str) -> str:
    """An argparse ``type`` that accepts absolute http(s) URLs only (usage error otherwise)."""
    try:
        return require_http_url(value)
    except UnsupportedURLError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


class _HttpOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Follow redirects, but only to other http(s) URLs.

    urllib's own handler follows ftp:// redirects and turns file:// ones into an HTTPError
    that carries the file URL; both are refused here with UnsupportedURLError instead.
    """

    def http_error_302(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: http.client.HTTPMessage,
    ) -> object:
        location = headers.get("location") or headers.get("uri")
        if location:
            try:
                require_http_url(urllib.parse.urljoin(req.full_url, location))
            except ValueError:  # includes UnsupportedURLError
                fp.close()
                raise UnsupportedURLError(f"refused redirect to {location!r}") from None
        return super().http_error_302(req, fp, code, msg, headers)

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def _build_opener() -> urllib.request.OpenerDirector:
    # Built by hand: urllib.request.build_opener() would also add the file://, ftp:// and data://
    # handlers, which a URL typed by a user (or a redirect) must never reach.
    opener = urllib.request.OpenerDirector()
    for handler in (
        urllib.request.ProxyHandler(),
        urllib.request.UnknownHandler(),
        urllib.request.HTTPHandler(),
        urllib.request.HTTPSHandler(),
        urllib.request.HTTPDefaultErrorHandler(),
        _HttpOnlyRedirectHandler(),
        urllib.request.HTTPErrorProcessor(),
    ):
        opener.add_handler(handler)
    return opener


def fetch(
    url: str,
    *,
    method: str = "GET",
    data: bytes | None = None,
    headers: Mapping[str, str] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> HttpResponse:
    """Send one request and return the response, including 4xx and 5xx responses.

    Only http and https are allowed, for the first URL and for every redirect. At most
    ``max_bytes`` of the body are read. Raises FetchError when no response arrives.
    """
    require_http_url(url)
    request_headers = {"User-Agent": USER_AGENT, **(headers or {})}
    # The scheme was checked above; the opener cannot follow a redirect to another scheme either.
    request = urllib.request.Request(url, data=data, headers=request_headers, method=method)  # noqa: S310
    started = time.perf_counter()
    try:
        try:
            response = _build_opener().open(request, timeout=timeout)
        except urllib.error.HTTPError as error:
            response = error  # an HTTPError is also the response: status, headers and body
        with contextlib.closing(response):
            body = b"" if method.upper() == "HEAD" else (response.read(max_bytes + 1) or b"")
            return HttpResponse(
                url=response.geturl() or url,
                status=int(response.status),
                reason=str(response.reason or ""),
                headers=response.headers,
                body=body[:max_bytes],
                elapsed_ms=round((time.perf_counter() - started) * 1000),
                truncated=len(body) > max_bytes,
            )
    except UnsupportedURLError:
        raise
    except urllib.error.URLError as error:
        raise FetchError(str(error.reason)) from error
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise FetchError(str(error) or type(error).__name__) from error
