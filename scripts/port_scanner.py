"""Check which TCP ports accept connections on a host (a plain connect() scan).

Responsible use: only scan hosts you own or have written permission to test. Scanning other
people's systems can break their terms of service or the law, and it is easy to detect.
"""

from __future__ import annotations

import argparse
import socket
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor

from _common import (
    EXIT_OK,
    ensure_utf8_output,
    fail,
    int_range,
    make_parser,
    timeout_seconds,
)

COMMON_PORTS = {
    21: "FTP",
    22: "SSH",
    23: "Telnet",
    25: "SMTP",
    53: "DNS",
    80: "HTTP",
    110: "POP3",
    143: "IMAP",
    443: "HTTPS",
    993: "IMAPS",
    995: "POP3S",
    1433: "SQL Server",
    3306: "MySQL",
    3389: "RDP",
    5432: "PostgreSQL",
    5672: "AMQP",
    6379: "Redis",
    8080: "HTTP-Alt",
    8443: "HTTPS-Alt",
    9200: "Elasticsearch",
    27017: "MongoDB",
}
MAX_PORTS = 65535


def parse_ports(spec: str) -> list[int]:
    """``"22,80,8000-8010"`` -> sorted unique ports (argparse type)."""
    ports: set[int] = set()
    for piece in spec.split(","):
        first, sep, last = piece.strip().partition("-")
        try:
            start = int(first)
            end = int(last) if sep else start
        except ValueError:
            raise argparse.ArgumentTypeError(f"invalid port or range: {piece!r}") from None
        if not 1 <= start <= end <= MAX_PORTS:
            raise argparse.ArgumentTypeError(f"ports must be within 1-{MAX_PORTS}: {piece!r}")
        ports.update(range(start, end + 1))
    return sorted(ports)


def is_open(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def scan(host: str, ports: Iterable[int], timeout: float = 1.0, workers: int = 50) -> list[int]:
    """Open ports, in ascending order."""
    port_list = list(ports)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        flags = pool.map(lambda port: is_open(host, port, timeout), port_list)
        return [port for port, open_ in zip(port_list, flags, strict=True) if open_]


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(
        __file__,
        __doc__ or "",
        epilog="examples:\n"
        "  python scripts/port_scanner.py localhost\n"
        "  python scripts/port_scanner.py 127.0.0.1 -p 8000-8100,5432",
    )
    parser.add_argument("host", help="host name or IP address")
    parser.add_argument(
        "-p",
        "--ports",
        type=parse_ports,
        help="ports and ranges, e.g. 22,80,8000-8100 (default: common service ports)",
    )
    parser.add_argument(
        "--timeout", type=timeout_seconds, default=1.0, help="seconds per connection (default: 1)"
    )
    parser.add_argument(
        "-w", "--workers", type=int_range(1, 500), default=50, help="parallel connections"
    )
    args = parser.parse_args(argv)

    try:
        socket.getaddrinfo(args.host, None)
    except (OSError, UnicodeError) as error:  # UnicodeError: not a valid host name (IDNA)
        return fail(parser, f"cannot resolve {args.host}: {error}")

    ports = args.ports or sorted(COMMON_PORTS)
    print(f"Scanning {len(ports)} port(s) on {args.host}...")
    open_ports = scan(args.host, ports, args.timeout, args.workers)
    if not open_ports:
        print("No open ports found.")
        return EXIT_OK
    print(f"Open ports on {args.host}:")
    for port in open_ports:
        print(f"  {port:>5}  {COMMON_PORTS.get(port, 'unknown')}")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
