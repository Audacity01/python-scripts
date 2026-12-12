from __future__ import annotations

import pytest

import color_converter
from color_converter import ColorError, parse_color, rgb_to_hex, rgb_to_hsl


@pytest.mark.parametrize(
    "text",
    [
        "#ff5733",
        "ff5733",
        "#FF5733",
        "rgb(255, 87, 51)",
        "255 87 51",
        "255,87,51",
        "rgba(255,87,51,0.5)",
    ],
)
def test_parse_color_notations(text: str) -> None:
    assert parse_color(text) == (255, 87, 51)


def test_short_hex_and_hsl() -> None:
    assert parse_color("#f53") == (255, 85, 51)
    assert parse_color("hsl(0, 100%, 50%)") == (255, 0, 0)
    assert rgb_to_hsl(255, 87, 51) == (11, 100, 60)
    assert rgb_to_hex(0, 128, 255) == "#0080ff"


@pytest.mark.parametrize(
    "text", ["rgb(256, 0, 0)", "300 1 1", "#12345", "#gggggg", "hsl(400, 50%, 50%)", "blue"]
)
def test_invalid_colors(text: str) -> None:
    with pytest.raises(ColorError):
        parse_color(text)


def test_color_converter_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert color_converter.main(["255", "87", "51"]) == 0
    assert (
        capsys.readouterr().out == "HEX: #ff5733\nRGB: rgb(255, 87, 51)\nHSL: hsl(11, 100%, 60%)\n"
    )
    assert color_converter.main(["rgb(999, 0, 0)"]) == 2
    assert "between 0 and 255" in capsys.readouterr().err
