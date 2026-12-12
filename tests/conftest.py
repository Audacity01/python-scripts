"""Shared fixtures: a local HTTP server (so no test touches the internet) and a script runner."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"

PAGE = """<!DOCTYPE html>
<html><head><title>  Test   page </title></head>
<body>
<a href="/docs">Docs <b>here</b></a>
<a href="https://example.org/x">External</a>
<a name="anchor-only">no href</a>
<a href="sub/page.html"></a>
</body></html>
"""


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:
        pass  # keep test output quiet

    def _send(self, status: int, body: bytes, content_type: str, **headers: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _route(self) -> None:
        path = self.path
        if path == "/":
            self._send(200, PAGE.encode(), "text/html; charset=utf-8")
        elif path == "/json":
            self._send(200, b'{"name": "demo", "items": [1, 2]}', "application/json")
        elif path == "/big":
            self._send(200, b"x" * 5000, "text/plain")
        elif path == "/latin1":
            self._send(200, "<title>Café</title>".encode("latin-1"), "text/html; charset=latin-1")
        elif path == "/missing":
            self._send(404, b"not here", "text/plain")
        elif path == "/error":
            self._send(500, b"boom", "text/plain")
        elif path == "/no-head":
            if self.command == "HEAD":
                self._send(405, b"", "text/plain", Allow="GET")
            else:
                self._send(200, b"ok", "text/plain")
        elif path == "/redirect":
            self._send(302, b"", "text/plain", Location="/json")
        elif path == "/redirect-file":
            self._send(302, b"", "text/plain", Location="file:///etc/passwd")
        elif path == "/redirect-ftp":
            self._send(302, b"", "text/plain", Location="ftp://127.0.0.1/secret")
        elif path == "/echo":
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length).decode() if length else ""
            echo = {
                "method": self.command,
                "body": body,
                "content_type": self.headers.get("Content-Type"),
                "x_test": self.headers.get("X-Test"),
            }
            self._send(200, json.dumps(echo).encode(), "application/json")
        else:
            self._send(404, b"unknown route", "text/plain")

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = _route


@pytest.fixture(scope="session")
def http_server() -> Iterator[str]:
    """Base URL (no trailing slash) of a local HTTP server running for the whole session."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.fixture(autouse=True)
def _no_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep requests to 127.0.0.1 away from any proxy configured on the machine."""
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("no_proxy", "*")


def _run_script(
    name: str, *args: str, env: dict[str, str] | None = None, stdin: str | None = None
) -> subprocess.CompletedProcess[bytes]:
    child_env = {**os.environ, **(env or {})}
    child_env.pop("PYTHONUTF8", None)
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / f"{name}.py"), *args],
        input=stdin.encode() if stdin is not None else None,
        capture_output=True,
        env=child_env,
        timeout=60,
        check=False,
    )


@pytest.fixture
def run_script() -> Callable[..., subprocess.CompletedProcess[bytes]]:
    """Run ``python scripts/<name>.py ARGS`` in a child process, the way a user would."""
    return _run_script


@pytest.fixture
def listening_port() -> Iterator[int]:
    """A localhost TCP port that accepts connections while the test runs."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        server.listen()
        yield server.getsockname()[1]


@pytest.fixture
def unused_port() -> int:
    """A localhost TCP port that nothing listens on (it was free a moment ago)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
    return port


def _create_junction(link: Path, target: Path) -> None:
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        pytest.skip("directory junctions exist only on Windows")


@pytest.fixture
def make_junction() -> Callable[[Path, Path], None]:
    """``make_junction(link, target)`` creates a Windows directory junction (no admin rights
    needed, unlike a symlink). Tests that use it are skipped on other systems."""
    return _create_junction
