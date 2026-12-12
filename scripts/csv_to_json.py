"""Convert a CSV file with a header row to a JSON array of objects.

Values stay strings (CSV has no types). A UTF-8 byte-order mark is ignored, and quoted
fields with commas or line breaks are handled by the csv module. Extra cells beyond the
header end up in a list under ``"_extra"``.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Sequence
from pathlib import Path

from _common import EXIT_OK, ensure_utf8_output, fail, make_parser, read_text

EXTRA_KEY = "_extra"


def csv_to_records(text: str, delimiter: str = ",") -> list[dict[str, object]]:
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter, restkey=EXTRA_KEY)
    return [dict(row) for row in reader]


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(__file__, __doc__ or "")
    parser.add_argument("input", help="CSV file, or - for standard input")
    parser.add_argument("-o", "--output", type=Path, help="write JSON here instead of stdout")
    parser.add_argument("-d", "--delimiter", default=",", help="field delimiter (default: ,)")
    parser.add_argument("--indent", type=int, default=2, help="JSON indentation (default: 2)")
    args = parser.parse_args(argv)
    if len(args.delimiter) != 1:
        parser.error("--delimiter must be a single character")

    try:
        records = csv_to_records(read_text(args.input), args.delimiter)
    except (OSError, UnicodeDecodeError) as error:
        return fail(parser, f"cannot read {args.input}: {error}")
    except csv.Error as error:
        return fail(parser, f"invalid CSV in {args.input}: {error}")

    result = json.dumps(records, indent=args.indent, ensure_ascii=False)
    if args.output:
        try:
            args.output.write_text(result + "\n", encoding="utf-8")
        except OSError as error:
            return fail(parser, f"cannot write {args.output}: {error}")
        print(f"Wrote {len(records)} record(s) to {args.output}")
    else:
        print(result)
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
