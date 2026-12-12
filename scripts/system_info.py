"""Show basic information about this machine: OS, CPU, Python, local IP and disk usage.

Everything comes from the standard library (platform, socket, shutil.disk_usage), so the
output is the same shape on Windows, Linux and macOS. Nothing is sent over the network: the
local IP is found by "connecting" a UDP socket, which only picks a route.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import socket
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from _common import EXIT_OK, ensure_utf8_output, fail, format_size, make_parser

# TEST-NET-1 (RFC 5737): routable-looking, never answered. connect() on UDP sends no packet.
_ROUTE_PROBE = ("192.0.2.1", 9)


@dataclass(frozen=True)
class DiskUsage:
    path: str
    total: int
    used: int
    free: int

    @property
    def percent_used(self) -> float:
        return round(self.used / self.total * 100, 1) if self.total else 0.0


@dataclass(frozen=True)
class SystemInfo:
    hostname: str
    os: str
    os_version: str
    machine: str
    processor: str
    cpu_count: int | None
    python: str
    local_ip: str
    time: str
    disk: DiskUsage | None


def local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(_ROUTE_PROBE)
            return str(probe.getsockname()[0])
    except OSError:
        return "unknown"


def disk_usage(path: Path) -> DiskUsage | None:
    try:
        usage = shutil.disk_usage(path)
    except OSError:
        return None
    return DiskUsage(str(path), usage.total, usage.used, usage.free)


def collect(disk_path: Path) -> SystemInfo:
    return SystemInfo(
        hostname=socket.gethostname(),
        os=f"{platform.system()} {platform.release()}",
        os_version=platform.version(),
        machine=platform.machine(),
        processor=platform.processor() or "unknown",
        cpu_count=os.cpu_count(),
        python=f"{platform.python_implementation()} {platform.python_version()}",
        local_ip=local_ip(),
        time=datetime.now().astimezone().isoformat(timespec="seconds"),
        disk=disk_usage(disk_path),
    )


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(__file__, __doc__ or "")
    parser.add_argument(
        "--disk",
        type=Path,
        default=Path(Path.cwd().anchor),
        help="report disk usage for this path (default: the current drive or /)",
    )
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    args = parser.parse_args(argv)

    info = collect(args.disk)
    if args.json:
        print(json.dumps(asdict(info), indent=2))
        if info.disk is None:  # "disk": null in the JSON, and the same exit code as text mode
            return fail(parser, f"cannot read disk usage for {args.disk}")
        return EXIT_OK

    print(f"Hostname:  {info.hostname}")
    print(f"OS:        {info.os} ({info.os_version})")
    print(f"Machine:   {info.machine}, {info.cpu_count or '?'} logical CPUs")
    print(f"Processor: {info.processor}")
    print(f"Python:    {info.python}")
    print(f"Local IP:  {info.local_ip}")
    print(f"Time:      {info.time}")
    if info.disk is None:
        return fail(parser, f"cannot read disk usage for {args.disk}")
    disk = info.disk
    print(f"\nDisk {disk.path}")
    print(f"  Total: {format_size(disk.total)}")
    print(f"  Used:  {format_size(disk.used)} ({disk.percent_used}%)")
    print(f"  Free:  {format_size(disk.free)}")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
