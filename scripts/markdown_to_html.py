"""Convert a small, common subset of Markdown to HTML.

Supported: ATX headings (``#`` to ``######``), paragraphs, ``-``/``*``/``+`` and numbered
lists, ``>`` block quotes, fenced code blocks, horizontal rules, and inline code, images,
links, bold and italic. Not supported: nested lists, tables, reference links, raw HTML
(it is escaped and shown as text) and setext headings.

All input text is HTML-escaped, and link and image URLs with a scheme other than http,
https or mailto (``javascript:``, ``data:`` ...) are replaced with ``#``.
"""

from __future__ import annotations

import html
import re
from collections.abc import Sequence
from pathlib import Path

from _common import EXIT_FAILURE, EXIT_OK, ensure_utf8_output, fail, make_parser, read_text

SAFE_SCHEMES = frozenset({"http", "https", "mailto"})

_HEADING = re.compile(r"^(#{1,6})\s+(.*?)(?:\s+#+)?\s*$")
_RULE = re.compile(r"^ {0,3}(?:(?:\*\s*){3,}|(?:-\s*){3,}|(?:_\s*){3,})$")
_BULLET = re.compile(r"^\s*[-*+]\s+(.*)$")
_NUMBERED = re.compile(r"^\s*\d{1,9}[.)]\s+(.*)$")
_QUOTE = re.compile(r"^\s{0,3}>\s?(.*)$")
_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})\s*([\w+#.-]*)")

_CODE_SPAN = re.compile(r"`([^`]+)`")
# A URL may contain one level of balanced parentheses: https://en.wikipedia.org/wiki/Go_(game)
# It may not contain a stashed code span (\ue000...\ue001): code spans bind tighter than links,
# as in CommonMark, and their <code> markup must never end up inside an href attribute.
_URL = r"\(\s*((?:[^()\s\ue000\ue001]|\([^()\s\ue000\ue001]*\))+)\s*\)"
# Link text and emphasis may not run past the next opening bracket or delimiter run. Besides
# matching CommonMark more closely ("**a **b**" -> "**a <strong>b</strong>"), this keeps each
# match attempt short: with ".+?" a long line full of unmatched "[" or "**" took quadratic time.
_IMAGE = re.compile(r"!\[([^\[\]]*)\]" + _URL)
_LINK = re.compile(r"\[([^\[\]]+)\]" + _URL)
_BOLD = re.compile(
    r"\*\*(?=\S)((?:[^*]|\*(?!\*))+?)(?<=\S)\*\*"
    r"|(?<!\w)__(?=\S)((?:[^_]|_(?!_))+?)(?<=\S)__(?!\w)"
)
_ITALIC = re.compile(
    r"\*(?=\S)([^*]+?)(?<=\S)\*"
    r"|(?<!\w)_(?=\S)((?:[^_]|(?<=\w)_(?=\w))+?)(?<=\S)_(?!\w)"  # snake_case stays inside
)
_PLACEHOLDER = re.compile("\ue000(\\d+)\ue001")
_SCHEME = re.compile(r"^([a-z][a-z0-9+.\-]*):")


def safe_url(url: str) -> str:
    """Return ``url`` unchanged, or ``#`` if its scheme is not http, https or mailto.

    ``url`` is HTML-escaped already. Browsers ignore control characters and whitespace
    inside a scheme (``java\\tscript:``), so those are removed before the check.
    """
    probe = re.sub(r"[\x00-\x20\x7f]+", "", html.unescape(url)).lower()
    match = _SCHEME.match(probe)
    if match and match.group(1) not in SAFE_SCHEMES:
        return "#"
    return url


def render_inline(text: str) -> str:
    """Escape ``text`` and apply inline formatting. Code spans are left unformatted."""
    stash: list[str] = []

    def keep(fragment: str) -> str:
        stash.append(fragment)
        return f"\ue000{len(stash) - 1}\ue001"

    text = html.escape(text, quote=True)
    text = _CODE_SPAN.sub(lambda m: keep(f"<code>{m.group(1)}</code>"), text)
    # Images first: otherwise the link rule would turn the "[alt](src)" part into a link.
    text = _IMAGE.sub(
        lambda m: keep(f'<img src="{safe_url(m.group(2))}" alt="{m.group(1)}">'), text
    )
    text = _LINK.sub(
        lambda m: keep(f'<a href="{safe_url(m.group(2))}">') + m.group(1) + keep("</a>"), text
    )
    text = _BOLD.sub(lambda m: f"<strong>{m.group(1) or m.group(2)}</strong>", text)
    text = _ITALIC.sub(lambda m: f"<em>{m.group(1) or m.group(2)}</em>", text)
    while _PLACEHOLDER.search(text):
        text = _PLACEHOLDER.sub(lambda m: stash[int(m.group(1))], text)
    return text


def _clean(line: str) -> str:
    # NUL and the private-use placeholder characters must not survive into the output.
    return line.replace("\x00", "\ufffd").replace("\ue000", "\ufffd").replace("\ue001", "\ufffd")


def convert(markdown: str) -> str:
    """Convert Markdown text to an HTML fragment."""
    out: list[str] = []
    block: list[str] = []
    block_kind = ""  # "p" or "blockquote"
    list_tag = ""  # "ul" or "ol"
    fence = ""
    code: list[str] = []
    code_lang = ""

    def flush_block() -> None:
        nonlocal block_kind
        if block:
            body = "\n".join(render_inline(line) for line in block)
            if block_kind == "blockquote":
                out.append(f"<blockquote>\n<p>{body}</p>\n</blockquote>")
            else:
                out.append(f"<p>{body}</p>")
            block.clear()
        block_kind = ""

    def close_list() -> None:
        nonlocal list_tag
        if list_tag:
            out.append(f"</{list_tag}>")
            list_tag = ""

    def open_list(tag: str) -> None:
        nonlocal list_tag
        flush_block()
        if list_tag != tag:
            close_list()
            out.append(f"<{tag}>")
            list_tag = tag

    for raw in markdown.splitlines():
        line = _clean(raw)
        if fence:
            if line.strip().startswith(fence):
                cls = f' class="language-{html.escape(code_lang)}"' if code_lang else ""
                out.append(f"<pre><code{cls}>" + "\n".join(code) + "</code></pre>")
                fence, code = "", []
            else:
                code.append(html.escape(line, quote=False))
            continue

        if match := _FENCE.match(line):
            flush_block()
            close_list()
            fence, code_lang = match.group(1), match.group(2)
            continue
        if not line.strip():
            flush_block()
            close_list()
        elif match := _HEADING.match(line):
            flush_block()
            close_list()
            level = len(match.group(1))
            out.append(f"<h{level}>{render_inline(match.group(2))}</h{level}>")
        elif _RULE.match(line):
            flush_block()
            close_list()
            out.append("<hr>")
        elif match := _BULLET.match(line):
            open_list("ul")
            out.append(f"<li>{render_inline(match.group(1))}</li>")
        elif match := _NUMBERED.match(line):
            open_list("ol")
            out.append(f"<li>{render_inline(match.group(1))}</li>")
        elif match := _QUOTE.match(line):
            close_list()
            if block_kind != "blockquote":
                flush_block()
                block_kind = "blockquote"
            block.append(match.group(1))
        else:
            close_list()
            if block_kind != "p":
                flush_block()
                block_kind = "p"
            block.append(line.strip())

    if fence:  # unclosed fence: close it at the end of the document
        cls = f' class="language-{html.escape(code_lang)}"' if code_lang else ""
        out.append(f"<pre><code{cls}>" + "\n".join(code) + "</code></pre>")
    flush_block()
    close_list()
    return "\n".join(out) + "\n"


def standalone_page(body: str, title: str) -> str:
    """Wrap an HTML fragment in a minimal HTML5 document."""
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{html.escape(title)}</title>\n"
        "</head>\n"
        "<body>\n"
        f"{body}"
        "</body>\n"
        "</html>\n"
    )


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(__file__, __doc__ or "")
    parser.add_argument("input", help="Markdown file to convert, or - for standard input")
    parser.add_argument("-o", "--output", help="write the HTML here instead of standard output")
    parser.add_argument(
        "--standalone",
        action="store_true",
        help="emit a complete HTML document instead of a fragment",
    )
    parser.add_argument("--title", help="document title for --standalone (default: file name)")
    args = parser.parse_args(argv)

    try:
        markdown = read_text(args.input)
    except (OSError, UnicodeDecodeError) as error:
        return fail(parser, f"cannot read {args.input}: {error}")

    result = convert(markdown)
    if args.standalone:
        title = args.title or (Path(args.input).stem if args.input != "-" else "Document")
        result = standalone_page(result, title)

    if args.output:
        try:
            Path(args.output).write_text(result, encoding="utf-8")
        except OSError as error:
            return fail(parser, f"cannot write {args.output}: {error}", EXIT_FAILURE)
        print(f"Wrote {args.output}")
    else:
        print(result, end="")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
