"""Stopping the real server while a client still has a connection open."""

import os
import socket
import subprocess
import sys
import time

import pytest

from awaitdecision_mcp.config import STOP_TIMEOUT_SECONDS
from awaitdecision_mcp.desktop import ServerThread

UNFINISHED_POST = b"POST /api/questions HTTP/1.1\r\nHost: localhost\r\nContent-Length: 100\r\n\r\n{"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def connect(port: int) -> socket.socket:
    deadline = time.monotonic() + 20
    while True:
        try:
            return socket.create_connection(("127.0.0.1", port), timeout=5)
        except OSError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.1)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no SIGTERM")
def test_server_stops_while_a_request_is_open(tmp_path):
    port = free_port()
    env = {**os.environ, "AWAITDECISION_DB_PATH": str(tmp_path / "questions.db")}
    server = subprocess.Popen([sys.executable, "-m", "awaitdecision_mcp", "--port", str(port)], env=env)
    try:
        with connect(port) as client:
            client.sendall(UNFINISHED_POST)
            time.sleep(0.5)  # let the server start on the request
            server.terminate()
            server.wait(timeout=STOP_TIMEOUT_SECONDS + 5)
    finally:
        server.kill()
        server.wait()


def test_desktop_server_has_the_same_limit():
    assert ServerThread(0).server.config.timeout_graceful_shutdown == STOP_TIMEOUT_SECONDS
