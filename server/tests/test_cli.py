"""The command line: stdio by default (what every .mcp.json runs), Streamable HTTP opt-in on 127.0.0.1 only."""

import os
import signal
import socket
import subprocess
import sys
import time

import pytest

from cem_revit_mcp.cli import parse_arguments
from cem_revit_mcp.http_transport import LoopbackHttpTransport

from .paths import SERVER


def test_stdio_is_the_default():
    options = parse_arguments([])
    assert options.transport == "stdio"


def test_http_is_opt_in_with_its_own_default_port():
    options = parse_arguments(["--transport", "http"])
    assert (options.transport, options.host, options.port) == ("http", "127.0.0.1", LoopbackHttpTransport.DEFAULT_PORT)
    assert parse_arguments(["--transport", "http", "--port", "9001"]).port == 9001


def test_an_unknown_transport_is_refused():
    with pytest.raises(SystemExit):
        parse_arguments(["--transport", "sse"])


@pytest.mark.parametrize("host", ["0.0.0.0", "localhost"])
def test_python_m_refuses_http_on_another_host_before_writing_anything(host, tmp_path):
    result = subprocess.run(
        [sys.executable, "-m", "cem_revit_mcp", "--transport", "http", "--host", host],
        capture_output=True,
        text=True,
        cwd=SERVER,
        env={"LOCALAPPDATA": str(tmp_path), "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")},
        timeout=60,
    )
    assert result.returncode != 0
    assert "127.0.0.1" in result.stderr
    assert not (tmp_path / "Cemengal").exists()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.skipif(sys.platform != "win32", reason="Ctrl+Break is Windows' console stop")
def test_http_writes_its_token_at_start_and_deletes_it_on_a_graceful_stop(tmp_path):
    # uvicorn re-raises Ctrl+Break after its shutdown; the server must still run its cleanup and revoke the token.
    port = _free_port()
    token = tmp_path / "Cemengal" / "RevitMCP" / "mcp-http-token"
    env = {**os.environ, "LOCALAPPDATA": str(tmp_path)}
    process = subprocess.Popen(
        [sys.executable, "-m", "cem_revit_mcp", "--transport", "http", "--port", str(port)],
        cwd=SERVER, env=env, stderr=subprocess.PIPE, text=True, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), 0.2).close()
                break
            except OSError:
                time.sleep(0.2)
        assert token.exists()
        process.send_signal(signal.CTRL_BREAK_EVENT)
        process.wait(timeout=30)
    finally:
        if process.poll() is None:
            process.kill()
    assert not token.exists()
