"""The command line: stdio by default (what every .mcp.json runs), Streamable HTTP opt-in on 127.0.0.1 only."""

import json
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


def test_service_is_opt_in_on_7445_with_cem_apis_loopback_address():
    # CEMENGAL/CEM_Workspace#21: the NES service. stdio and http stay as they are.
    from cem_revit_mcp.service import RevitMcpService

    options = parse_arguments(["--transport", "service"])
    assert (options.transport, options.host, options.port) == ("service", "127.0.0.1", RevitMcpService.DEFAULT_PORT)
    assert parse_arguments([]).port == LoopbackHttpTransport.DEFAULT_PORT


def test_no_option_names_where_cem_api_is():
    # Always this machine, at CEM_API's own port (cem_api_identity.CemApiIdentity.local_url): nothing to point elsewhere.
    with pytest.raises(SystemExit):
        parse_arguments(["--transport", "service", "--cem-api", "https://localhost:443"])


@pytest.mark.parametrize(
    "extra, env, says",
    [
        (["--cem-api-cert", "tests/paths.py"], {"CEM_API_PORT": "abc"}, "CEM_API_PORT"),
        ([], {}, "certificate"),
        (["--cem-api-cert", "no-such-cert.pem"], {}, "certificate"),
        (["--host", "0.0.0.0"], {}, "127.0.0.1"),
    ],
    ids=["cem-api-port-not-a-port", "no-certificate", "missing-certificate", "off-loopback"],
)
def test_python_m_refuses_a_service_it_cannot_run_safely_before_binding(extra, env, says, tmp_path):
    port = _free_port()
    result = subprocess.run(
        [sys.executable, "-m", "cem_revit_mcp", "--transport", "service", "--port", str(port), *extra],
        capture_output=True, text=True, cwd=SERVER, timeout=60,
        env={"LOCALAPPDATA": str(tmp_path), "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""), **env},
    )
    assert result.returncode == 2
    assert says in result.stderr
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", port))  # nothing was left listening
    assert not (tmp_path / "Cemengal").exists()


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


def _bridge(tmp_path, env: dict, stdin: str = "") -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "cem_revit_mcp", "--transport", "bridge"],
        input=stdin, capture_output=True, text=True, cwd=SERVER, timeout=60,
        env={"LOCALAPPDATA": str(tmp_path), "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""), **env},
    )


@pytest.mark.parametrize("url", ["http://cemengal.app/revit/mcp", "http://nes:7445/revit/mcp", "ftp://localhost/x"])
def test_the_bridge_refuses_a_service_address_in_the_clear_off_this_machine(tmp_path, url):
    result = _bridge(tmp_path, {"CEM_REVITMCP_HUB_URL": url})
    assert result.returncode == 2
    assert "CEM_REVITMCP_HUB_URL" in result.stderr and result.stdout == ""


def test_the_bridge_is_a_stdio_server_that_says_to_sign_in_in_revit_without_a_session(tmp_path):
    # QA-1: what the cem-revitmcp entries run, in Claude Code and in Codex. stdout carries only JSON-RPC.
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "get_warnings", "arguments": {}}},
    ]
    env = {"LOCALAPPDATA": str(tmp_path), "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
           "CEM_REVITMCP_HUB_URL": "http://127.0.0.1:9/revit/mcp"}
    bridge = subprocess.Popen(
        [sys.executable, "-m", "cem_revit_mcp", "--transport", "bridge"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=SERVER, env=env,
    )
    answers = {}
    try:
        # stdin stays open until both answers are in: at EOF the server stops, and a call still running goes with it.
        for message in messages:
            bridge.stdin.write(json.dumps(message) + "\n")
        bridge.stdin.flush()
        while len(answers) < 2:
            line = bridge.stdout.readline()
            assert line, bridge.stderr.read()
            answer = json.loads(line)
            answers[answer["id"]] = answer
    finally:
        bridge.stdin.close()
        bridge.wait(timeout=30)
    assert answers[1]["result"]["serverInfo"]["name"] == "cem-revitmcp"
    call = answers[2]["result"]
    assert call["isError"] and "CEM_RevitMCP" in call["content"][0]["text"] and "sign in" in call["content"][0]["text"]


def test_no_option_prints_the_session_any_more():
    # The headersHelper is gone with QA-1: nothing prints the add-in's session token.
    with pytest.raises(SystemExit):
        parse_arguments(["--session-header"])
