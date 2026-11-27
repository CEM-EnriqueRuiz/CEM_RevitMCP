"""The command line: stdio by default (what every .mcp.json runs), Streamable HTTP opt-in on 127.0.0.1 only."""

import os
import signal
import socket
import subprocess
import sys
import time

import httpx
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


@pytest.mark.parametrize("argv", [[], ["--transport", "http"]])
def test_any_other_os_than_windows_is_refused_at_once(argv, monkeypatch, capsys, tmp_path):
    # QA-2: Revit, its token ACL and this server's are Windows ones; elsewhere it must not run without them.
    from cem_revit_mcp import cli

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(SystemExit) as stop:
        cli.main(argv)
    assert stop.value.code != 0
    assert "Windows" in capsys.readouterr().err
    assert not (tmp_path / "Cemengal").exists()


def test_the_server_keeps_no_posix_branch():
    import inspect

    from cem_revit_mcp import connection, http_token

    assert not hasattr(http_token, "_PosixAcl")
    for module in (connection, http_token):
        source = inspect.getsource(module)
        assert "sys.platform" not in source and "chmod" not in source and "getuid" not in source, module.__name__


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start_http(port: int, env: dict) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-m", "cem_revit_mcp", "--transport", "http", "--port", str(port)],
        cwd=SERVER, env=env, stderr=subprocess.PIPE, text=True, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )


def _wait_serving(port: int, token_file) -> None:
    """Until the port listens and the token is written: the port is bound first, then the token (SEC-1)."""
    for _ in range(150):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            if token_file.exists():
                return
        except OSError:
            pass
        time.sleep(0.2)
    raise AssertionError(f"no server with a token on 127.0.0.1:{port}")


def _status_with(port: int, token: str) -> int:
    return httpx.post(
        f"http://127.0.0.1:{port}/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"},
        timeout=10,
    ).status_code


@pytest.mark.skipif(sys.platform != "win32", reason="the server runs on Windows only")
def test_a_second_http_start_that_cannot_bind_leaves_the_running_servers_token_alone(tmp_path):
    # SEC-1: the second run used to write its own token, fail to bind, then delete the file the first run's clients
    # read. A run writes the token only once its socket is bound, and never revokes a file it did not serve.
    port = _free_port()
    token_file = tmp_path / "Cemengal" / "RevitMCP" / "mcp-http-token"
    env = {**os.environ, "LOCALAPPDATA": str(tmp_path)}
    first = _start_http(port, env)
    try:
        _wait_serving(port, token_file)
        first_token = token_file.read_text(encoding="ascii").strip()
        second = _start_http(port, env)
        _, stderr = second.communicate(timeout=60)
        assert second.returncode != 0
        assert str(port) in stderr
        assert token_file.read_text(encoding="ascii").strip() == first_token
        assert _status_with(port, first_token) != 401
        assert _status_with(port, "f" * 64) == 401
    finally:
        first.send_signal(signal.CTRL_BREAK_EVENT)
        try:
            first.wait(timeout=30)
        finally:
            if first.poll() is None:
                first.kill()
    assert not token_file.exists()


@pytest.mark.skipif(sys.platform != "win32", reason="Ctrl+Break is Windows' console stop")
def test_http_writes_its_token_at_start_and_deletes_it_on_a_graceful_stop(tmp_path):
    # uvicorn re-raises Ctrl+Break after its shutdown; the server must still run its cleanup and revoke the token.
    port = _free_port()
    token = tmp_path / "Cemengal" / "RevitMCP" / "mcp-http-token"
    env = {**os.environ, "LOCALAPPDATA": str(tmp_path)}
    process = _start_http(port, env)
    try:
        _wait_serving(port, token)
        assert token.exists()
        process.send_signal(signal.CTRL_BREAK_EVENT)
        process.wait(timeout=30)
    finally:
        if process.poll() is None:
            process.kill()
    assert not token.exists()
