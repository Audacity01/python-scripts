from __future__ import annotations

import argparse
import io
import json
import sys
import time
from pathlib import Path
from types import ModuleType

import pytest

import _common
import api_tester
import port_scanner
import url_checker
import web_scraper
from _common import (
    MAX_JSON_DEPTH,
    FetchError,
    JsonTooDeepError,
    UnsupportedURLError,
    fetch,
    format_size,
    int_range,
    json_nesting_depth,
    loads_json,
    read_text,
    timeout_seconds,
)


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (0, "0 B"),
        (512, "512 B"),
        (1023, "1023 B"),
        (1024, "1.0 KB"),
        (1536, "1.5 KB"),
        (1024**2 - 1, "1.0 MB"),  # rounds up to the next unit, never "1024.0 KB"
        (5 * 1024**3, "5.0 GB"),
        (2 * 1024**6, "2048.0 PB"),
    ],
)
def test_format_size(size: int, expected: str) -> None:
    assert format_size(size) == expected


def test_format_size_rejects_negative() -> None:
    with pytest.raises(ValueError, match="negative"):
        format_size(-1)


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/x",
        "javascript:alert(1)",
        "/relative",
        "http://",
        "http://[::1/",
    ],
)
def test_require_http_url_rejects_other_schemes(url: str) -> None:
    with pytest.raises(UnsupportedURLError):
        _common.require_http_url(url)


def test_int_range() -> None:
    parse = int_range(1, 10)
    assert parse("7") == 7
    with pytest.raises(argparse.ArgumentTypeError, match="between 1 and 10"):
        parse("11")
    with pytest.raises(argparse.ArgumentTypeError, match="not an integer"):
        parse("seven")


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf", "1e20", "soon"])
def test_timeout_seconds_rejects_unusable_values(value: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        timeout_seconds(value)


def test_timeout_seconds_accepts_fractions() -> None:
    assert timeout_seconds("0.5") == 0.5


@pytest.mark.parametrize(
    ("tool", "target"),
    [
        (api_tester, "http://127.0.0.1/"),
        (url_checker, "http://127.0.0.1/"),
        (web_scraper, "http://127.0.0.1/"),
        (port_scanner, "127.0.0.1"),
    ],
)
@pytest.mark.parametrize("value", ["-1", "inf"])
def test_network_tools_treat_bad_timeouts_as_usage_errors(
    tool: ModuleType, target: str, value: str, capsys: pytest.CaptureFixture[str]
) -> None:
    # Both values used to end in a ValueError or OverflowError traceback from the socket layer.
    with pytest.raises(SystemExit) as exit_info:
        tool.main([target, "--timeout", value])
    assert exit_info.value.code == 2
    assert "--timeout" in capsys.readouterr().err


def test_read_text_from_stdin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("from stdin"))
    assert read_text("-") == "from stdin"


def test_read_text_decodes_stdin_bytes_as_utf8(monkeypatch: pytest.MonkeyPatch) -> None:
    # The text layer claims cp1252, as a Windows pipe does; the bytes underneath are UTF-8.
    legacy_stdin = io.TextIOWrapper(io.BytesIO("\ufeffZoë ✓".encode()), encoding="cp1252")
    monkeypatch.setattr(sys, "stdin", legacy_stdin)
    assert read_text("-") == "Zoë ✓"


def test_read_text_drops_a_byte_order_mark(tmp_path: Path) -> None:
    path = tmp_path / "bom.txt"
    path.write_bytes("\ufeffhello".encode())
    assert read_text(str(path)) == "hello"


def test_ensure_utf8_output_reconfigures_legacy_encodings(monkeypatch: pytest.MonkeyPatch) -> None:
    buffer = io.BytesIO()
    legacy = io.TextIOWrapper(buffer, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", legacy)
    _common.ensure_utf8_output()
    print("✓ └──", end="")
    legacy.flush()
    assert buffer.getvalue().decode("utf-8") == "✓ └──"


@pytest.mark.parametrize(
    ("text", "depth"),
    [
        ("42", 0),
        ('"[[[{"', 0),
        ('{"a": [1, {"b": "]]}}[["}]}', 3),
        ('["quote \\" and [[ inside", [[]]]', 3),
        ('["unterminated [[[', 1),
        ("[[]][[[]]]", 3),
    ],
)
def test_json_nesting_depth_ignores_brackets_in_strings(text: str, depth: int) -> None:
    assert json_nesting_depth(text) == depth


def test_json_nesting_depth_is_linear_on_unterminated_escapes() -> None:
    started = time.perf_counter()
    assert json_nesting_depth('"' + '\\"' * 200_000) == 0
    assert time.perf_counter() - started < 2


def test_loads_json_accepts_the_depth_limit() -> None:
    text = "[" * MAX_JSON_DEPTH + "]" * MAX_JSON_DEPTH
    assert json.dumps(loads_json(text)) == text


def test_loads_json_refuses_deeper_nesting_on_every_python() -> None:
    # Python 3.14 and later parse this on a large stack (as on GitHub's Linux runners), and
    # indenting the result for display then ran the runner out of memory. The limit must not
    # depend on how deep json.loads() happens to get.
    for depth in (MAX_JSON_DEPTH + 1, 100_000):
        with pytest.raises(JsonTooDeepError, match="nested more than"):
            loads_json("[" * depth + "]" * depth)


def test_loads_json_maps_recursion_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def too_deep(text: str) -> object:
        raise RecursionError

    monkeypatch.setattr(json, "loads", too_deep)
    with pytest.raises(JsonTooDeepError, match="too deeply"):
        loads_json("[[1]]")


def test_loads_json_reports_invalid_json() -> None:
    with pytest.raises(json.JSONDecodeError):
        loads_json("[1,")


def test_fetch_returns_error_responses_instead_of_raising(http_server: str) -> None:
    response = fetch(f"{http_server}/missing")
    assert response.status == 404
    assert not response.ok
    assert response.text() == "not here"


def test_fetch_follows_http_redirects(http_server: str) -> None:
    response = fetch(f"{http_server}/redirect")
    assert response.status == 200
    assert response.url.endswith("/json")


@pytest.mark.parametrize("route", ["/redirect-file", "/redirect-ftp"])
def test_fetch_refuses_redirect_to_another_scheme(http_server: str, route: str) -> None:
    with pytest.raises(UnsupportedURLError):
        fetch(f"{http_server}{route}")


def test_fetch_truncates_large_bodies(http_server: str) -> None:
    response = fetch(f"{http_server}/big", max_bytes=100)
    assert len(response.body) == 100
    assert response.truncated


def test_fetch_decodes_declared_charset(http_server: str) -> None:
    assert "Café" in fetch(f"{http_server}/latin1").text()


def test_fetch_wraps_connection_errors(unused_port: int) -> None:
    with pytest.raises(FetchError):
        fetch(f"http://127.0.0.1:{unused_port}/", timeout=2)
