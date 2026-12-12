"""Check which developer tools are installed (and their versions) and show key env vars.

With no arguments, a default list of common tools is checked and the exit code is always 0.
When you name tools (``env_checker.py git docker``), the exit code is 1 if any is missing,
which makes it usable as a preflight check in other scripts.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass

from _common import EXIT_FAILURE, EXIT_OK, ensure_utf8_output, make_parser

DEFAULT_TOOLS = (
    "python",
    "pip",
    "git",
    "node",
    "npm",
    "dotnet",
    "java",
    "docker",
    "kubectl",
    "az",
    "aws",
    "gcloud",
    "terraform",
    "code",
    "curl",
)
VERSION_ARGS = {"java": ["-version"], "go": ["version"], "kubectl": ["version", "--client"]}
DEFAULT_ENV_VARS = ("PATH", "HOME", "USERPROFILE", "JAVA_HOME", "DOTNET_ROOT", "VIRTUAL_ENV")
MAX_VALUE_WIDTH = 60


@dataclass(frozen=True)
class ToolStatus:
    name: str
    path: str | None
    version: str | None

    @property
    def found(self) -> bool:
        return self.path is not None


def check_tool(name: str, timeout: float = 5.0) -> ToolStatus:
    """Find ``name`` on PATH and ask it for its version (first line of its output)."""
    path = shutil.which(name)
    if path is None:
        return ToolStatus(name, None, None)
    args = VERSION_ARGS.get(name, ["--version"])
    try:
        result = subprocess.run(  # the resolved path, never a shell
            [path, *args], capture_output=True, text=True, timeout=timeout, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return ToolStatus(name, path, None)
    output = (result.stdout or "").strip() or (result.stderr or "").strip()
    first_line = output.splitlines()[0].strip() if output else None
    return ToolStatus(name, path, first_line)


def shorten(value: str, width: int = MAX_VALUE_WIDTH) -> str:
    return value if len(value) <= width else value[: width - 3] + "..."


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(__file__, __doc__ or "")
    parser.add_argument("tools", nargs="*", help="tools to check (default: a common list)")
    parser.add_argument(
        "-e",
        "--env",
        action="append",
        default=[],
        metavar="NAME",
        help="also show this environment variable; repeat for more",
    )
    args = parser.parse_args(argv)

    print(f"System: {platform.system()} {platform.release()} ({platform.machine()})")
    print(f"Python: {platform.python_version()}")
    print()

    tools = args.tools or list(DEFAULT_TOOLS)
    print("Tools:")
    statuses = [check_tool(tool) for tool in tools]
    for status in statuses:
        if status.found:
            print(f"  ✓ {status.name:<10} {shorten(status.version or '(version unknown)')}")
        else:
            print(f"  ✗ {status.name:<10} not found")

    print("\nEnvironment variables:")
    for name in (*DEFAULT_ENV_VARS, *args.env):
        value = os.environ.get(name)
        if value is not None:
            print(f"  {name}={shorten(value)}")

    missing = [status.name for status in statuses if not status.found]
    if args.tools and missing:
        print(f"\nMissing: {', '.join(missing)}")
        return EXIT_FAILURE
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
