from __future__ import annotations

import argparse

import pytest

import port_scanner


def test_parse_ports() -> None:
    assert port_scanner.parse_ports("80, 22,8000-8002,80") == [22, 80, 8000, 8001, 8002]


@pytest.mark.parametrize("spec", ["0", "70000", "10-5", "abc", "1-"])
def test_parse_ports_rejects_invalid(spec: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        port_scanner.parse_ports(spec)


def test_scan_finds_a_listening_localhost_port(listening_port: int, unused_port: int) -> None:
    assert port_scanner.scan("127.0.0.1", [unused_port, listening_port], timeout=1) == [
        listening_port
    ]


def test_port_scanner_cli(listening_port: int, capsys: pytest.CaptureFixture[str]) -> None:
    assert port_scanner.main(["127.0.0.1", "-p", str(listening_port)]) == 0
    assert f"{listening_port:>5}  unknown" in capsys.readouterr().out


def test_port_scanner_unresolvable_host() -> None:
    assert port_scanner.main(["no-such-host.invalid", "-p", "80"]) == 1


def test_port_scanner_invalid_host_name(capsys: pytest.CaptureFixture[str]) -> None:
    # A DNS label longer than 63 characters used to escape as a UnicodeError traceback.
    assert port_scanner.main(["a" * 70 + ".example", "-p", "80"]) == 1
    assert "cannot resolve" in capsys.readouterr().err
