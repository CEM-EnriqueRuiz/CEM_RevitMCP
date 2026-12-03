"""Decision 0022 (CEM_RevitMCP box: decisions/0022-local-shared-secret-handshake.md, SEC-5) on the client side.

The server reads the token the Revit plugin writes at each listener start (%LOCALAPPDATA%\\Cemengal\\RevitMCP\\token)
and sends it as the `auth` param of every request. On an Unauthorized answer (Revit restarted and wrote a new token) it
reads the file again and retries once. The token never appears in an error, a log or on the console. The plugin side is
pinned in guards/test_socket_auth_pins.py (its C# runs only inside Revit, 0016). Ported from the TS
tests/utils/auth.test.ts, with the same cases.
"""

import logging
from pathlib import Path

import pytest

from cem_revit_mcp.connection import AUTH_PARAM, UNAUTHORIZED, RevitConnection, RevitTokenFile

from .fake_revit import FakeRevit

TOKEN_A = "a" * 64
TOKEN_B = "b" * 64

pytestmark = pytest.mark.anyio


def client(fake: FakeRevit, token_file: Path) -> RevitConnection:
    return RevitConnection("127.0.0.1", fake.port, RevitTokenFile(token_file))


async def test_reads_the_token_file_and_sends_it_as_the_auth_param_with_the_params_unchanged(tmp_path):
    token_file = tmp_path / "token"
    token_file.write_text(TOKEN_A)
    async with FakeRevit(TOKEN_A) as fake:
        c = client(fake, token_file)
        assert await c.call("say_hello", {"x": 1}) == {"method": "say_hello"}
        assert await c.call("say_again", {}) == {"method": "say_again"}
    assert [r["params"] for r in fake.requests] == [{"x": 1, AUTH_PARAM: TOKEN_A}, {AUTH_PARAM: TOKEN_A}]


async def test_ignores_the_line_break_an_editor_may_leave_at_the_end_of_the_file(tmp_path):
    token_file = tmp_path / "token"
    token_file.write_bytes((TOKEN_A + "\r\n").encode())
    async with FakeRevit(TOKEN_A) as fake:
        assert await client(fake, token_file).call("say_hello") == {"method": "say_hello"}
    assert fake.requests[0]["params"][AUTH_PARAM] == TOKEN_A


async def test_after_revit_restarts_reads_the_file_again_and_retries_once(tmp_path):
    token_file = tmp_path / "token"
    token_file.write_text(TOKEN_A)
    async with FakeRevit(TOKEN_A) as fake:
        c = client(fake, token_file)
        await c.call("first", {})  # the client now holds TOKEN_A

        fake.expected = TOKEN_B  # the listener restarted and wrote a new token
        token_file.write_text(TOKEN_B)
        assert await c.call("second", {"y": 2}) == {"method": "second"}

    assert [(r["method"], r["params"][AUTH_PARAM]) for r in fake.requests] == [
        ("first", TOKEN_A),
        ("second", TOKEN_A),
        ("second", TOKEN_B),
    ]
    # A new socket per call; the retry goes on the call's own socket.
    assert fake.connections == 2


async def test_a_wrong_token_is_refused_after_one_retry_and_the_error_names_the_file_never_the_token(
    tmp_path, capsys, caplog
):
    caplog.set_level(logging.DEBUG)
    token_file = tmp_path / "token"
    token_file.write_text(TOKEN_A)
    async with FakeRevit(TOKEN_B) as fake:
        with pytest.raises(Exception) as error:
            await client(fake, token_file).call("say_hello", {})

    assert len(fake.requests) == 2
    message = str(error.value)
    assert "refused" in message.lower()
    assert str(token_file) in message
    assert TOKEN_A not in message and TOKEN_B not in message
    out = capsys.readouterr()
    for text in (out.out, out.err, caplog.text):
        assert TOKEN_A not in text and TOKEN_B not in text


async def test_without_a_readable_token_file_nothing_is_sent_and_the_error_says_why(tmp_path):
    token_file = tmp_path / "token"
    async with FakeRevit(TOKEN_A) as fake:
        with pytest.raises(Exception) as error:
            await client(fake, token_file).call("say_hello", {})

    assert fake.requests == []
    message = str(error.value)
    assert str(token_file) in message
    assert "(ENOENT)" in message
    assert "start the mcp service in revit" in message.lower()
    assert "same windows user" in message.lower()
    assert "sandbox" in message.lower()


async def test_an_empty_token_file_is_refused_the_same_way_before_anything_is_sent(tmp_path):
    token_file = tmp_path / "token"
    token_file.write_text("")
    async with FakeRevit(TOKEN_A) as fake:
        with pytest.raises(Exception) as error:
            await client(fake, token_file).call("say_hello", {})
    assert fake.requests == []
    assert str(token_file) in str(error.value)


async def test_the_120_s_timeout_still_applies_and_a_timed_out_request_is_not_retried(tmp_path, monkeypatch):
    assert RevitConnection.ATTEMPT_TIMEOUT == 120
    monkeypatch.setattr(RevitConnection, "ATTEMPT_TIMEOUT", 0.3)  # the same path, without waiting two minutes
    token_file = tmp_path / "token"
    token_file.write_text(TOKEN_A)
    async with FakeRevit(TOKEN_A, answer=False) as fake:
        with pytest.raises(Exception) as error:
            await client(fake, token_file).call("slow", {})
    assert str(error.value) == "Command timed out after 2 minutes: slow"
    assert len(fake.requests) == 1


def test_the_token_lives_in_localappdata_never_temp_or_acc(monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", "C:\\Users\\someone\\AppData\\Local")
    assert RevitTokenFile.default_path() == Path("C:\\Users\\someone\\AppData\\Local", "Cemengal", "RevitMCP", "token")
    assert RevitTokenFile().path == RevitTokenFile.default_path()


def test_the_unauthorized_code_is_the_sdks_json_rpc_error_codes_unauthorized():
    assert UNAUTHORIZED == -33200
    assert AUTH_PARAM == "auth"


async def test_an_unreadable_token_file_names_the_windows_error_code(tmp_path):
    # A folder where the file should be: the read fails, not with ENOENT, and the code is named as Node named it.
    token_file = tmp_path / "token"
    token_file.mkdir()
    async with FakeRevit(TOKEN_A) as fake:
        with pytest.raises(Exception) as error:
            await client(fake, token_file).call("say_hello", {})
    assert fake.requests == []
    assert "(EPERM)" in str(error.value) or "(EISDIR)" in str(error.value)


async def test_the_read_only_refusal_is_revits_own_message_never_a_token_mismatch_and_is_not_retried(tmp_path):
    # CEMENGAL/CEM_Workspace#21: the local socket refuses a command that is not read-only with its own code (-33201,
    # plugin/Security/ReadOnlyCommands.cs), not Unauthorized; found live, when the client called it a token mismatch.
    token_file = tmp_path / "token"
    token_file.write_text(TOKEN_A)
    said = "Read-only on this PC: this command changes the model."
    async with FakeRevit(TOKEN_A, error=(-33201, said)) as fake:
        with pytest.raises(Exception) as refused:
            await client(fake, token_file).call("send_code_to_revit", {"code": "return 1;"})
    assert str(refused.value) == said
    assert "token" not in str(refused.value)
    assert len(fake.requests) == 1
