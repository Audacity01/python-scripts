"""Show the format, pixel dimensions and file size of images, reading only their headers.

Supports PNG, JPEG, GIF, BMP and WebP with the standard library only. Truncated or corrupt
files are reported with unknown dimensions instead of crashing. Nothing is resized or changed.
"""

from __future__ import annotations

import json
import os
import struct
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import BinaryIO

from _common import EXIT_OK, ensure_utf8_output, fail, format_size, make_parser

HEADER_BYTES = 32
# Start-of-frame markers carry the dimensions; C4 (DHT), C8 (JPG) and CC (DAC) do not.
_JPEG_SOF = frozenset(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}
# Markers without a length field.
_JPEG_STANDALONE = frozenset({0x01, 0xD8, *range(0xD0, 0xD8)})


@dataclass(frozen=True)
class ImageInfo:
    path: str
    format: str
    width: int | None
    height: int | None
    size_bytes: int


def jpeg_size(handle: BinaryIO) -> tuple[int, int] | None:
    """Walk the JPEG segments up to the first start-of-frame. None if the file ends first."""
    handle.seek(2)  # skip SOI
    while True:
        byte = handle.read(1)
        if not byte:
            return None
        if byte != b"\xff":
            continue  # tolerate junk between segments
        marker = handle.read(1)
        while marker == b"\xff":  # fill bytes
            marker = handle.read(1)
        if not marker:
            return None
        code = marker[0]
        if code in _JPEG_STANDALONE:
            continue
        if code in (0xD9, 0xDA):  # end of image, or start of scan before any frame header
            return None
        length_bytes = handle.read(2)
        if len(length_bytes) < 2:
            return None
        (length,) = struct.unpack(">H", length_bytes)
        if length < 2:
            return None
        if code in _JPEG_SOF:
            frame = handle.read(5)
            if len(frame) < 5:
                return None
            _precision, height, width = struct.unpack(">BHH", frame)
            return width, height
        handle.seek(length - 2, os.SEEK_CUR)


def _webp_size(header: bytes) -> tuple[int, int] | None:
    if len(header) < 30:
        return None
    chunk = header[12:16]
    if chunk == b"VP8X":
        width = int.from_bytes(header[24:27], "little") + 1
        height = int.from_bytes(header[27:30], "little") + 1
        return width, height
    if chunk == b"VP8L" and header[20] == 0x2F:
        bits = int.from_bytes(header[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if chunk == b"VP8 " and header[23:26] == b"\x9d\x01\x2a":
        width, height = struct.unpack("<HH", header[26:30])
        return width & 0x3FFF, height & 0x3FFF
    return None


def _detect(header: bytes, handle: BinaryIO) -> tuple[str, tuple[int, int] | None]:
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        if len(header) >= 24 and header[12:16] == b"IHDR":
            width, height = struct.unpack(">II", header[16:24])
            return "PNG", (width, height)
        return "PNG", None
    if header.startswith(b"\xff\xd8"):
        return "JPEG", jpeg_size(handle)
    if header[:6] in (b"GIF87a", b"GIF89a"):
        if len(header) >= 10:
            width, height = struct.unpack("<HH", header[6:10])
            return "GIF", (width, height)
        return "GIF", None
    if header.startswith(b"BM"):
        if len(header) >= 26:
            (dib_size,) = struct.unpack("<I", header[14:18])
            if dib_size == 12:  # OS/2 BITMAPCOREHEADER: 16-bit sizes
                width, height = struct.unpack("<HH", header[18:22])
            else:  # height is negative for top-down bitmaps
                width, height = struct.unpack("<ii", header[18:26])
            return "BMP", (abs(width), abs(height))
        return "BMP", None
    if header.startswith(b"RIFF") and header[8:12] == b"WEBP":
        return "WebP", _webp_size(header)
    return "unknown", None


def get_image_info(path: Path) -> ImageInfo:
    """Read the header of ``path``. Raises OSError if the file cannot be read."""
    with path.open("rb") as handle:
        header = handle.read(HEADER_BYTES)
        image_format, size = _detect(header, handle)
    width, height = size if size else (None, None)
    return ImageInfo(str(path), image_format, width, height, path.stat().st_size)


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(__file__, __doc__ or "")
    parser.add_argument("images", nargs="+", type=Path, help="image files")
    parser.add_argument("--json", action="store_true", help="print a JSON array instead")
    args = parser.parse_args(argv)

    results: list[ImageInfo] = []
    status = EXIT_OK
    for path in args.images:
        try:
            results.append(get_image_info(path))
        except OSError as error:
            status = fail(parser, f"cannot read {path}: {error.strerror or error}")

    if args.json:
        print(json.dumps([asdict(info) for info in results], indent=2))
        return status

    for info in results:
        print(Path(info.path).name)
        print(f"  Format:     {info.format}")
        print(f"  File size:  {format_size(info.size_bytes)}")
        if info.width is not None and info.height is not None:
            print(f"  Dimensions: {info.width} x {info.height}")
        else:
            print("  Dimensions: unknown (unsupported or truncated file)")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
