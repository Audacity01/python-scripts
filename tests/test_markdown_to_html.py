from __future__ import annotations

import time
from pathlib import Path

import pytest

from markdown_to_html import convert, main, render_inline, safe_url


def test_escapes_raw_html() -> None:
    html = convert("<script>alert('x')</script>")
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


@pytest.mark.parametrize(
    "url",
    ["javascript:alert(1)", "JaVaScRiPt:alert(1)", "java\tscript:alert(1)", "data:text/html,x"],
)
def test_blocks_dangerous_url_schemes(url: str) -> None:
    assert safe_url(url) == "#"


@pytest.mark.parametrize("url", ["https://example.com", "mailto:a@b.c", "/docs", "#top", "a.png"])
def test_keeps_safe_urls(url: str) -> None:
    assert safe_url(url) == url


def test_dangerous_link_is_neutralised_in_output() -> None:
    assert convert("[click](javascript:alert(1)).") == '<p><a href="#">click</a>.</p>\n'


@pytest.mark.parametrize("markdown", ["[x](`javascript:alert(1)`)", "[x](java`script`:alert(1))"])
def test_code_spans_never_become_link_targets(markdown: str) -> None:
    # The code span used to be stashed first and then pasted into href="<code>...</code>".
    html = render_inline(markdown)
    assert "href" not in html
    assert "<code>" in html


def test_urls_with_balanced_parentheses() -> None:
    html = render_inline("[Go](https://en.wikipedia.org/wiki/Go_(game))")
    assert html == '<a href="https://en.wikipedia.org/wiki/Go_(game)">Go</a>'


def test_image_is_not_turned_into_a_link() -> None:
    assert render_inline("![logo](img/logo.png)") == '<img src="img/logo.png" alt="logo">'


def test_inline_formatting_in_headings() -> None:
    assert (
        convert("## Hello **big** `code`")
        == "<h2>Hello <strong>big</strong> <code>code</code></h2>\n"
    )


def test_code_spans_and_urls_are_not_formatted() -> None:
    html = render_inline("`**raw**` and [x](https://e.com/a_b_c)")
    assert "<code>**raw**</code>" in html
    assert 'href="https://e.com/a_b_c"' in html


def test_blocks() -> None:
    markdown = "Para line one\nline two\n\n- a\n- b\n1. one\n\n> quote\n\n```py\nx = '<'\n```\n---"
    assert convert(markdown) == (
        "<p>Para line one\nline two</p>\n"
        "<ul>\n<li>a</li>\n<li>b</li>\n</ul>\n"
        "<ol>\n<li>one</li>\n</ol>\n"
        "<blockquote>\n<p>quote</p>\n</blockquote>\n"
        "<pre><code class=\"language-py\">x = '&lt;'</code></pre>\n"
        "<hr>\n"
    )


def test_unclosed_code_fence_is_closed() -> None:
    assert convert("```\ncode").endswith("<pre><code>code</code></pre>\n")


def test_cli_standalone_output_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "notes.md"
    source.write_text("# Title", encoding="utf-8")
    target = tmp_path / "notes.html"
    assert main([str(source), "-o", str(target), "--standalone"]) == 0
    page = target.read_text(encoding="utf-8")
    assert page.startswith("<!DOCTYPE html>")
    assert "<title>notes</title>" in page
    assert "Wrote" in capsys.readouterr().out


def test_cli_missing_file(tmp_path: Path) -> None:
    assert main([str(tmp_path / "nope.md")]) == 1


@pytest.mark.parametrize(
    ("markdown", "expected"),
    [
        ("a*b and 2 * 3 **", "a*b and 2 * 3 **"),  # stray stars are not paired up
        ("**a **b**", "**a <strong>b</strong>"),  # as in CommonMark
        ("**bold *it* bold**", "<strong>bold <em>it</em> bold</strong>"),
        ("_snake_case word_ and x_y_z", "<em>snake_case word</em> and x_y_z"),
    ],
)
def test_emphasis_pairs_only_matching_delimiters(markdown: str, expected: str) -> None:
    assert render_inline(markdown) == expected


@pytest.mark.parametrize(
    "line",
    ["[" * 50_000, "**a " * 12_500, "*a " * 16_000, "__a " * 12_500],
    ids=["brackets", "double-stars", "single-stars", "double-underscores"],
)
def test_long_unmatched_lines_convert_in_linear_time(line: str) -> None:
    # These took quadratic time (seconds at 20,000 characters, minutes beyond); now milliseconds.
    started = time.perf_counter()
    convert(line)
    assert time.perf_counter() - started < 2
