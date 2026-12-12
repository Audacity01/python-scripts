"""api_tester, url_checker and web_scraper, all against the local server from conftest."""

from __future__ import annotations

import argparse
import json
from email.message import Message
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

import api_tester
import url_checker
import web_scraper
from _common import HttpResponse, fetch
from url_checker import check_url, normalize_url
from web_scraper import parse_page

# --- api_tester -------------------------------------------------------------------------------


def test_api_tester_pretty_prints_json(
    http_server: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert api_tester.main([f"{http_server}/json"]) == 0
    out = capsys.readouterr().out
    assert "200 OK" in out
    assert '"name": "demo"' in out


def test_api_tester_post_json_with_headers(
    http_server: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code = api_tester.main([f"{http_server}/echo", "-d", '{"a": 1}', "-H", "X-Test: yes"])
    assert code == 0
    body = capsys.readouterr().out.split("\n\n", 1)[1]
    echo = json.loads(body)
    assert echo == {
        "method": "POST",
        "body": '{"a": 1}',
        "content_type": "application/json",
        "x_test": "yes",
    }


def test_api_tester_error_status_exits_1(http_server: str) -> None:
    assert api_tester.main([f"{http_server}/error"]) == 1


@pytest.mark.parametrize("tool", [api_tester, web_scraper])
@pytest.mark.parametrize("url", ["file:///etc/passwd", "example.com", "http://[::1/"])
def test_non_http_urls_are_usage_errors(
    tool: ModuleType, url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        tool.main([url])
    assert exit_info.value.code == 2
    err = capsys.readouterr().err
    assert "only absolute http:// and https://" in err or "invalid URL" in err


@pytest.mark.parametrize("args", [["-d", "{not json}"], ["-H", "no colon"]])
def test_api_tester_validates_arguments(http_server: str, args: list[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        api_tester.main([*args, http_server])
    assert exit_info.value.code == 2


def test_api_tester_truncates_long_bodies(
    http_server: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert api_tester.main([f"{http_server}/big", "--max-body", "10", "-i"]) == 0
    out = capsys.readouterr().out
    assert "Content-Length: 5000" in out
    assert "4990 more characters" in out


def test_api_tester_shows_absurdly_nested_json_as_text() -> None:
    # The server controls the body. json.loads() raised RecursionError for this on Python 3.12
    # and 3.13 (a traceback) and parsed it on 3.14+ with a large stack, after which indenting
    # it exhausted memory. It is now refused before parsing and shown as plain text.
    body = b"[" * 100_000 + b"]" * 100_000
    response = HttpResponse("http://x.test/", 200, "OK", Message(), body, 0, False)
    assert api_tester.format_body(response, 0) == body.decode()
    with pytest.raises(argparse.ArgumentTypeError, match="nested too deeply"):
        api_tester.parse_json_body(body.decode())


# --- url_checker ------------------------------------------------------------------------------


def test_normalize_url_adds_https() -> None:
    assert normalize_url(" example.com ") == "https://example.com"
    assert normalize_url("http://x.test") == "http://x.test"


def test_check_url_ok_and_missing(http_server: str) -> None:
    assert check_url(f"{http_server}/json").ok
    missing = check_url(f"{http_server}/missing")
    assert (missing.ok, missing.status) == (False, 404)


def test_check_url_falls_back_to_get_on_405(http_server: str) -> None:
    result = check_url(f"{http_server}/no-head")
    assert (result.ok, result.status, result.method) == (True, 200, "GET")


def test_check_url_reports_redirects(http_server: str) -> None:
    result = check_url(f"{http_server}/redirect")
    assert result.final_url == f"{http_server}/json"


def test_check_url_rejects_other_schemes() -> None:
    result = check_url("ftp://example.com/file")
    assert not result.ok
    assert result.error and "http" in result.error


def test_check_url_connection_refused(unused_port: int) -> None:
    result = check_url(f"http://127.0.0.1:{unused_port}/", timeout=2)
    assert not result.ok
    assert result.error


def test_url_checker_cli_with_file(
    http_server: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    url_file = tmp_path / "urls.txt"
    url_file.write_text(f"# comment\n\n{http_server}/json\n", encoding="utf-8")
    assert url_checker.main(["--file", str(url_file), f"{http_server}/missing"]) == 1
    out = capsys.readouterr().out
    assert "1/2 URL(s) OK" in out
    assert "✓ [200]" in out
    assert "✗ [404]" in out


def test_url_checker_needs_input() -> None:
    with pytest.raises(SystemExit) as exit_info:
        url_checker.main([])
    assert exit_info.value.code == 2


# --- web_scraper ------------------------------------------------------------------------------


def test_parse_page_survives_malformed_urls() -> None:
    # urljoin() raises ValueError for an unclosed IPv6 bracket; a hostile page used to crash
    # the scraper with it.
    page = parse_page(
        '<base href="http://[bad"><a href="http://[::1">Bad</a><a href="/ok">OK</a>',
        "https://e.com/dir/",
    )
    assert [(link.href, link.text) for link in page.links] == [
        ("http://[::1", "Bad"),
        ("https://e.com/ok", "OK"),
    ]


def test_parse_page_resolves_links() -> None:
    page = parse_page(
        '<base href="https://e.com/dir/"><title>T</title><a href="x">X</a><a href="/y">Y</a>',
        "https://ignored.test/",
    )
    assert page.title == "T"
    assert [(link.href, link.text) for link in page.links] == [
        ("https://e.com/dir/x", "X"),
        ("https://e.com/y", "Y"),
    ]


def test_web_scraper_fetches_once_and_lists_links(
    http_server: str, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def counting_fetch(url: str, **kwargs: Any) -> HttpResponse:
        calls.append(url)
        return fetch(url, **kwargs)

    monkeypatch.setattr(web_scraper, "fetch", counting_fetch)
    assert web_scraper.main([f"{http_server}/"]) == 0
    out = capsys.readouterr().out
    assert calls == [f"{http_server}/"]
    assert "Title: Test page" in out
    assert f"[Docs here] -> {http_server}/docs" in out
    assert "[External] -> https://example.org/x" in out
    assert f"[(no text)] -> {http_server}/sub/page.html" in out


def test_web_scraper_json_output(http_server: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert web_scraper.main([f"{http_server}/", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["title"] == "Test page"
    assert len(data["links"]) == 3


def test_web_scraper_http_error_exits_1(http_server: str) -> None:
    assert web_scraper.main([f"{http_server}/missing"]) == 1
