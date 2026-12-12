"""Generate random passwords with the cryptographically secure ``secrets`` module."""

from __future__ import annotations

import secrets
import string
from collections.abc import Sequence

from _common import EXIT_OK, ensure_utf8_output, int_range, make_parser

SYMBOLS = "!@#$%^&*"
MIN_LENGTH = 8
MAX_LENGTH = 1024

_random = secrets.SystemRandom()


def generate_password(length: int = 16, *, use_symbols: bool = True) -> str:
    """Return a password with at least one upper-case letter, lower-case letter and digit
    (and one symbol unless ``use_symbols`` is false)."""
    if not MIN_LENGTH <= length <= MAX_LENGTH:
        raise ValueError(f"length must be between {MIN_LENGTH} and {MAX_LENGTH}")
    classes = [string.ascii_uppercase, string.ascii_lowercase, string.digits]
    if use_symbols:
        classes.append(SYMBOLS)
    alphabet = "".join(classes)
    chars = [secrets.choice(group) for group in classes]
    chars += [secrets.choice(alphabet) for _ in range(length - len(chars))]
    _random.shuffle(chars)
    return "".join(chars)


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(__file__, "Generate random passwords (uses the secrets module).")
    parser.add_argument(
        "-l",
        "--length",
        type=int_range(MIN_LENGTH, MAX_LENGTH),
        default=16,
        help=f"characters per password, {MIN_LENGTH} to {MAX_LENGTH} (default: 16)",
    )
    parser.add_argument(
        "-n",
        "--count",
        type=int_range(1, 100),
        default=5,
        help="how many passwords to print (default: 5)",
    )
    parser.add_argument(
        "--no-symbols", action="store_true", help="use letters and digits only (no symbols)"
    )
    args = parser.parse_args(argv)

    for _ in range(args.count):
        # Printing the generated password is this tool's purpose, not an accidental leak.
        # codeql[py/clear-text-logging-sensitive-data]
        print(generate_password(args.length, use_symbols=not args.no_symbols))
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
