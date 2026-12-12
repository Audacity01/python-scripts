# python-scripts

[![CI](https://github.com/Audacity01/python-scripts/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Audacity01/python-scripts/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.12 to 3.15](https://img.shields.io/badge/python-3.12%20%7C%203.13%20%7C%203.14%20%7C%203.15-blue.svg)](.github/workflows/ci.yml)

Twenty small command-line utilities for everyday developer chores, written with the Python
standard library only. Each tool is one script you run in place from a clone (they share one
small helper module); nothing needs installing.

> Status: a personal utility collection. Written in March and April 2026 as quick scripts, then
> reworked in December 2026 after a review found an insecure password generator, an XSS-prone
> Markdown converter and a file organizer that could overwrite files. Every script now has
> `--help`, consistent exit codes and tests on Linux and Windows.

## What it does

| Area | Script | What it does |
|---|---|---|
| Files | `dir_tree.py` | Folder tree with sizes and totals; shows symlinks and junctions but never follows them |
| | `duplicate_finder.py` | Finds identical files: groups by size, then hashes only the candidates (BLAKE2b) |
| | `file_organizer.py` | Sorts a folder's files into `Images/`, `Documents/` ...; `--dry-run`, never overwrites |
| | `image_info.py` | Format and pixel size of PNG, JPEG, GIF, BMP and WebP files, read from the headers |
| Text and data | `csv_to_json.py` | CSV with a header row to a JSON array of objects |
| | `json_flattener.py` | Nested JSON to dotted keys; keeps empty objects and arrays |
| | `markdown_to_html.py` | A Markdown subset to HTML; escapes raw HTML and blocks `javascript:` links |
| | `text_stats.py` | Words, sentences, reading time and the most frequent words |
| | `log_parser.py` | Entries per level and the latest errors from a timestamped log |
| | `regex_tester.py` | Shows every match and (named) group; grep-style exit codes |
| | `yaml_lint.py` | Line-based YAML checks: tabs, duplicate keys, indentation, trailing spaces |
| | `cron_parser.py` | Explains a cron expression in English and lists its next run times |
| | `color_converter.py` | HEX, RGB and HSL conversions with range checks |
| | `password_generator.py` | Random passwords from the `secrets` module, at least 8 characters |
| Web and network | `api_tester.py` | One HTTP request with timing, headers and pretty-printed JSON |
| | `url_checker.py` | Checks many URLs in parallel; HEAD first, GET if HEAD is refused |
| | `web_scraper.py` | Title and absolute links of one page, fetched once |
| | `port_scanner.py` | Which TCP ports accept connections on a host you are allowed to test |
| System | `env_checker.py` | Which dev tools are on `PATH`, their versions, and key environment variables |
| | `system_info.py` | OS, CPU, Python, local IP and disk usage, as text or JSON |

## Quick start

Python 3.12 or later. Start from a clean virtual environment, as CI does:
`python3 -m venv .venv && source .venv/bin/activate` (on Windows: `py -m venv .venv` and
`.venv\Scripts\activate`), then `python -m pip install --upgrade pip`. These are the commands
CI runs:

```bash
python scripts/cron_parser.py "*/15 9-17 * * MON-FRI"   # run any tool in place; no install
python -m pip install ".[dev]"                          # pinned dev tools: pytest, ruff, mypy, pip-audit
python -m pytest --cov                                  # the test suite with coverage
```

Every script prints its options with `--help`.

## Usage

Real runs (Linux, Python 3.12):

```console
$ python scripts/cron_parser.py "*/15 9-17 * * MON-FRI" --from 2026-12-12T10:07 -n 3
Expression: */15 9-17 * * MON-FRI
Meaning:    Every 15 minutes, between 09:00 and 17:59, on Monday through Friday
Next 3 run(s) after 2026-12-12 10:07:
  2026-12-14 09:00 (Mon)
  2026-12-14 09:15 (Mon)
  2026-12-14 09:30 (Mon)
```

```console
$ cat notes.md
# Release **notes**
See [the docs](https://example.com/docs), not [this](javascript:alert(1)).
<img src=x onerror=alert(1)>
$ python scripts/markdown_to_html.py notes.md
<h1>Release <strong>notes</strong></h1>
<p>See <a href="https://example.com/docs">the docs</a>, not <a href="#">this</a>.
&lt;img src=x onerror=alert(1)&gt;</p>
```

```console
$ python scripts/yaml_lint.py compose.yaml
compose.yaml:4: error: duplicate key 'image' (first defined on line 3) [duplicate-key]
compose.yaml: 1 error(s), 0 warning(s)
```

```console
$ python scripts/file_organizer.py Downloads --dry-run
would move photo.jpg -> Images/photo.jpg
would move report.pdf -> Documents/report (1).pdf
would move setup.py -> Code/setup.py
would move song.mp3 -> Audio/song.mp3
Dry run: 4 file(s) would be moved.
```

```console
$ echo '{"user": {"name": "Ada", "tags": ["x", "y"], "prefs": {}}}' | python scripts/json_flattener.py -
{
  "user.name": "Ada",
  "user.tags.0": "x",
  "user.tags.1": "y",
  "user.prefs": {}
}
```

### Exit codes

All scripts use the same convention, so they compose in shell scripts and CI jobs:

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | The tool ran but the result is negative (an unreachable URL, a YAML error, no regex match, a missing tool) or an input could not be read |
| `2` | Usage error: a bad option or a malformed value (cron expression, regex, colour, port list, timeout, a non-http URL) |

### Responsible use

`port_scanner.py` and `web_scraper.py` touch other people's systems. Only scan hosts you own or
have written permission to test, and check a site's terms and `robots.txt` before scraping it.

## Design decisions

- **Standard library only.** Every tool runs on a fresh Python 3.12+ with nothing to install. The
  price is small hand-written parsers (Markdown, YAML, image headers) that cover a subset; the
  limits are listed below rather than hidden.
- **One file per tool, one shared helper.** `scripts/_common.py` holds only what must behave the
  same everywhere: the HTTP helper, UTF-8 output, size formatting, argument helpers and exit codes.
- **Safe defaults.** The HTTP helper builds its own `urllib` opener with only HTTP and HTTPS
  handlers, so neither a typed URL nor a redirect can reach `file://`, `ftp://` or `data:`.
  Bodies are capped at 5 MB. `file_organizer` renames instead of overwriting, and passwords come
  from `secrets`, not `random`.
- **Tested where it broke.** Windows pipes default to the cp1252 code page in both directions:
  printing tree or check-mark characters crashed, and UTF-8 text piped in arrived garbled.
  Output is now switched to UTF-8 and standard input is decoded as UTF-8. CI runs every test on
  Windows and Linux, tests force cp1252 and ASCII on purpose, and the Windows legs also cover
  directory junctions, which `os.walk` follows by default.
- **No network in tests.** The HTTP tools run against a local `http.server` and the port scanner
  against a localhost socket, so CI is deterministic and never depends on the internet.

## Testing and quality

```bash
python -m pip install --upgrade pip   # an outdated pip is itself reported by pip-audit
python -m pip install ".[dev]"
python -m pytest --cov                # tests and branch coverage (fails under 80 %)
ruff check . && ruff format --check .
mypy                                  # strict mode, scripts/ and tests/
pip-audit                             # known vulnerabilities in the installed dev tools
```

CI ([`ci.yml`](.github/workflows/ci.yml)) runs on every push to `main` and every pull request:

- ruff lint (pycodestyle, pyflakes, bugbear, pyupgrade, isort and a subset of the bandit
  security rules) and the ruff formatter check;
- mypy in strict mode over the scripts and the tests;
- `pip-audit` against the dev toolchain (the scripts themselves have no dependencies);
- a check that no build output or virtualenv is committed;
- pytest with branch coverage on Ubuntu and Windows with Python 3.12, 3.13, 3.14 and 3.15. The
  coverage table goes to each job summary.

Dependabot keeps the pinned dev tools and the GitHub Actions current.

### Development

- Changes go through pull requests with [Conventional Commits](https://www.conventionalcommits.org/)
  titles (`fix(cron_parser): ...`, `feat: ...`) and are squash-merged once CI is green.
- Before opening one: the checks above pass, and a bug fix comes with a test that fails
  without it.

### Project layout

```text
scripts/            one file per tool, plus _common.py (shared helpers)
tests/              one test module per tool, plus conftest.py (local HTTP server, fixtures)
pyproject.toml      metadata, pinned dev tools, ruff, mypy, pytest and coverage settings
```

## Configuration

No configuration files and no secrets. The HTTP tools (`api_tester`, `url_checker`,
`web_scraper`) honour the standard proxy variables through `urllib`:

| Variable | Effect |
|---|---|
| `HTTP_PROXY`, `HTTPS_PROXY` | Proxy for http and https requests |
| `NO_PROXY` | Comma-separated hosts that bypass the proxy |

## Limitations and roadmap

- `markdown_to_html.py` handles a subset: no nested lists, tables, reference-style links, setext
  headings or raw HTML (it is shown as text). Use a full Markdown library for real documents.
- `yaml_lint.py` is line-based, not a YAML parser. It does not understand flow collections
  (`{a: 1}`), multi-line scalars, anchors, aliases or complex keys, so it can miss problems
  there. Use `yamllint` or a real parser for validation.
- `cron_parser.py` supports the classic five fields (Vixie cron / cronie syntax). No seconds,
  no `L`, `W` or `#`, and run times are naive local times (no time zones or DST).
- `log_parser.py` understands lines that start with a timestamp and a standard level name
  (`DEBUG`, `INFO`, `WARN`, `ERROR` ...); stack traces, continuation lines and lines with a
  thread or logger name before the level are counted as unparsed.
- `web_scraper.py` does not run JavaScript and does not read `robots.txt`.
- JSON nested more than 500 levels deep is refused: `json_flattener.py` exits 1 and
  `api_tester.py` rejects such a `--data` body and prints such a response body as plain text.
- The tools are run in place rather than installed as console commands. That is deliberate:
  there is nothing to install, and the project stays dependency-free.

There is no feature roadmap. Changes are bug fixes, Python version updates and Dependabot bumps.

## License and credits

[MIT](LICENSE), copyright 2026 Vaibhav Joshi.

Written by Vaibhav Joshi. `color_converter.py`, `system_info.py` and `yaml_lint.py` started in
pull request #5 (April 2026) and were brought in here in reworked form; `yaml_lint.py` was called
`yaml_validator.py` there, and `image_info.py` was `image_resizer.py` (it never resized).
