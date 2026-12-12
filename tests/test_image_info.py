from __future__ import annotations

import struct
import zlib
from pathlib import Path

import pytest

import image_info
from image_info import get_image_info


def png_bytes(width: int, height: int) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunk = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr
    return b"\x89PNG\r\n\x1a\n" + chunk + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))


def jpeg_bytes(width: int, height: int) -> bytes:
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x00" * 9
    sof0 = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, height, width, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + app0 + sof0 + b"\xff\xd9"


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (png_bytes(640, 480), ("PNG", 640, 480)),
        (jpeg_bytes(1920, 1080), ("JPEG", 1920, 1080)),
        (b"GIF89a" + struct.pack("<HH", 32, 16) + b"\x00" * 20, ("GIF", 32, 16)),
        (
            b"BM" + b"\x00" * 12 + struct.pack("<Iii", 40, 100, -50) + b"\x00" * 10,
            ("BMP", 100, 50),
        ),
        (
            b"RIFF\x00\x00\x00\x00WEBPVP8X"
            + b"\x00" * 8
            + (299).to_bytes(3, "little")
            + (199).to_bytes(3, "little"),
            ("WebP", 300, 200),
        ),
        (b"hello, not an image", ("unknown", None, None)),
    ],
)
def test_image_formats(
    tmp_path: Path, data: bytes, expected: tuple[str, int | None, int | None]
) -> None:
    path = tmp_path / "image.bin"
    path.write_bytes(data)
    info = get_image_info(path)
    assert (info.format, info.width, info.height) == expected
    assert info.size_bytes == len(data)


@pytest.mark.parametrize("cut", [3, 10, 22, 26])
def test_truncated_jpeg_does_not_crash(tmp_path: Path, cut: int) -> None:
    path = tmp_path / "broken.jpg"
    path.write_bytes(jpeg_bytes(10, 10)[:cut])
    info = get_image_info(path)
    assert (info.format, info.width, info.height) == ("JPEG", None, None)


def test_image_info_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "pic.png"
    path.write_bytes(png_bytes(2, 3))
    assert image_info.main([str(path), str(tmp_path / "missing.png")]) == 1
    captured = capsys.readouterr()
    assert "Dimensions: 2 x 3" in captured.out
    assert "cannot read" in captured.err
    assert image_info.main([str(path), "--json"]) == 0
    assert '"width": 2' in capsys.readouterr().out
