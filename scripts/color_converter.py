"""Convert a colour between HEX, RGB and HSL.

Accepted input: ``#ff5733``, ``#f53``, ``ff5733``, ``rgb(255, 87, 51)``, ``255 87 51``,
``255,87,51`` and ``hsl(11, 100%, 60%)``. Out-of-range values are rejected (exit code 2).
"""

from __future__ import annotations

import colorsys
import re
from collections.abc import Sequence

from _common import EXIT_OK, EXIT_USAGE, ensure_utf8_output, fail, make_parser

RGB = tuple[int, int, int]

_HEX = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_RGB_FUNC = re.compile(r"^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*[\d.]+\s*)?\)$", re.I)
_HSL_FUNC = re.compile(
    r"^hsla?\(\s*(\d+(?:\.\d+)?)(?:deg)?\s*,\s*(\d+(?:\.\d+)?)%\s*,\s*(\d+(?:\.\d+)?)%"
    r"\s*(?:,\s*[\d.]+\s*)?\)$",
    re.I,
)
_TRIPLE = re.compile(r"^(\d+)[\s,]+(\d+)[\s,]+(\d+)$")


class ColorError(ValueError):
    """The input is not a colour this tool understands, or a value is out of range."""


def _check_rgb(r: int, g: int, b: int) -> RGB:
    for name, value in zip("RGB", (r, g, b), strict=True):
        if not 0 <= value <= 255:
            raise ColorError(f"{name} must be between 0 and 255, got {value}")
    return r, g, b


def hex_to_rgb(value: str) -> RGB:
    match = _HEX.match(value.strip())
    if not match:
        raise ColorError(f"not a 3- or 6-digit hex colour: {value!r}")
    digits = match.group(1)
    if len(digits) == 3:
        digits = "".join(char * 2 for char in digits)
    return int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)


def rgb_to_hex(r: int, g: int, b: int) -> str:
    _check_rgb(r, g, b)
    return f"#{r:02x}{g:02x}{b:02x}"


def rgb_to_hsl(r: int, g: int, b: int) -> tuple[int, int, int]:
    """(hue 0-359, saturation %, lightness %), rounded."""
    _check_rgb(r, g, b)
    hue, lightness, saturation = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return round(hue * 360) % 360, round(saturation * 100), round(lightness * 100)


def hsl_to_rgb(h: float, s: float, lightness: float) -> RGB:
    if not 0 <= h <= 360:
        raise ColorError(f"hue must be between 0 and 360, got {h:g}")
    for name, value in (("saturation", s), ("lightness", lightness)):
        if not 0 <= value <= 100:
            raise ColorError(f"{name} must be between 0% and 100%, got {value:g}%")
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360, lightness / 100, s / 100)
    return round(r * 255), round(g * 255), round(b * 255)


def parse_color(text: str) -> RGB:
    """Parse any supported notation into an (r, g, b) tuple. Raises ColorError."""
    value = text.strip()
    if match := _RGB_FUNC.match(value):
        return _check_rgb(*(int(group) for group in match.groups()))
    if match := _HSL_FUNC.match(value):
        h, s, lightness = (float(group) for group in match.groups())
        return hsl_to_rgb(h, s, lightness)
    if match := _TRIPLE.match(value):
        return _check_rgb(*(int(group) for group in match.groups()))
    if _HEX.match(value):
        return hex_to_rgb(value)
    raise ColorError(f"could not parse colour: {text!r}")


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(
        __file__,
        __doc__ or "",
        epilog="examples (quote the value; # starts a comment in most shells):\n"
        "  python scripts/color_converter.py '#ff5733'\n"
        "  python scripts/color_converter.py 'rgb(255, 87, 51)'\n"
        "  python scripts/color_converter.py 255 87 51",
    )
    parser.add_argument("color", nargs="+", help="the colour, in any supported notation")
    args = parser.parse_args(argv)

    try:
        r, g, b = parse_color(" ".join(args.color))
    except ColorError as error:
        return fail(parser, str(error), EXIT_USAGE)

    h, s, lightness = rgb_to_hsl(r, g, b)
    print(f"HEX: {rgb_to_hex(r, g, b)}")
    print(f"RGB: rgb({r}, {g}, {b})")
    print(f"HSL: hsl({h}, {s}%, {lightness}%)")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
