"""Fetch one web page and list its title and links (absolute URLs).

The page is downloaded once and parsed with the standard-library HTML parser. Only http
and https URLs are fetched. Be polite: check a site's terms and robots.txt before scraping.
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin

from _common import (
    EXIT_OK,
    FetchError,
    ensure_utf8_output,
    fail,
    fetch,
    http_url,
    make_parser,
    timeout_seconds,
)


@dataclass
class Link:
    href: str
    text: str


@dataclass
class Page:
    url: str
    title: str
    links: list[Link] = field(default_factory=list)


class PageParser(HTMLParser):
    """Collects the <title> and every <a href>, resolving links against the page URL
    (or a <base href>, if the page has one)."""

    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.title = ""
        self.links: list[Link] = []
        self._in_title = False
        self._title_done = False
        self._link_text: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # The page is untrusted input: urljoin() raises ValueError for malformed URLs such as
        # "http://[::1", so a bad <base href> is ignored (as browsers do) and a bad link is
        # listed as written instead of being resolved.
        attributes = dict(attrs)
        if tag == "base" and attributes.get("href"):
            with contextlib.suppress(ValueError):
                self.base_url = urljoin(self.base_url, (attributes["href"] or "").strip())
        elif tag == "title" and not self._title_done:
            self._in_title = True
        elif tag == "a" and attributes.get("href"):
            href = (attributes["href"] or "").strip()
            with contextlib.suppress(ValueError):
                href = urljoin(self.base_url, href)
            self.links.append(Link(href, ""))
            self._link_text = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "title" and self._in_title:
            self._in_title = False
            self._title_done = True
        elif tag == "a" and self._link_text is not None:
            self.links[-1].text = " ".join("".join(self._link_text).split())
            self._link_text = None

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        if self._link_text is not None:
            self._link_text.append(data)


def parse_page(html: str, url: str) -> Page:
    parser = PageParser(url)
    parser.feed(html)
    parser.close()
    return Page(url=url, title=" ".join(parser.title.split()), links=parser.links)


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(__file__, __doc__ or "")
    parser.add_argument("url", type=http_url, help="http:// or https:// page URL")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    parser.add_argument(
        "--timeout", type=timeout_seconds, default=10.0, help="seconds to wait (default: 10)"
    )
    args = parser.parse_args(argv)

    try:
        response = fetch(args.url, timeout=args.timeout)
    except FetchError as error:
        return fail(parser, str(error))
    if response.status >= 400:
        return fail(parser, f"{args.url} answered {response.status} {response.reason}")

    page = parse_page(response.text(), response.url)
    if args.json:
        print(json.dumps(asdict(page), indent=2, ensure_ascii=False))
        return EXIT_OK

    print(f"Title: {page.title or '(no title)'}")
    print(f"Links: {len(page.links)}")
    for link in page.links:
        print(f"  [{link.text or '(no text)'}] -> {link.href}")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
