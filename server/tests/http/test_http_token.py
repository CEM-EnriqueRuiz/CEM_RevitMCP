"""The HTTP transport's bearer token file: %LOCALAPPDATA%\\Cemengal\\RevitMCP\\mcp-http-token.

Written at each HTTP start, with 0022's protections: 32 bytes from a CSPRNG (64 hex), a protected ACL that grants only
the current user and SYSTEM (inheritance off), a new temp file ACL'd before its content and then one replacing move,
never through a junction or link, and deleted on shutdown when it still holds this run's token. A local process under
another account (the Codex sandbox) therefore cannot read it, and cannot drive Revit through HTTP either.
"""

import re
import subprocess
import sys

import pytest

from cem_revit_mcp.http_token import McpHttpToken

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the ACL is a Windows one")


def acl(path) -> tuple[bool, set[str], str]:
    """(protected, the SIDs granted, the owner SID) of a file or folder, read with Windows PowerShell's Get-Acl."""
    script = (
        f"$a = Get-Acl -LiteralPath '{path}'; "
        "$sids = @($a.Access | ForEach-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value }); "
        "$owner = (New-Object Security.Principal.NTAccount($a.Owner)).Translate([Security.Principal.SecurityIdentifier]).Value; "
        "@{protected=$a.AreAccessRulesProtected; sids=$sids; owner=$owner} | ConvertTo-Json -Compress"
    )
    import json

    out = json.loads(subprocess.run(["powershell.exe", "-NoProfile", "-Command", script], capture_output=True, text=True, check=True).stdout)
    sids = out["sids"] if isinstance(out["sids"], list) else [out["sids"]]
    return out["protected"], set(sids), out["owner"]


def current_user_sid() -> str:
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", "[Security.Principal.WindowsIdentity]::GetCurrent().User.Value"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()


def test_lives_in_localappdata_cemengal_revitmcp(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert McpHttpToken().path == tmp_path / "Cemengal" / "RevitMCP" / "mcp-http-token"
    assert McpHttpToken.FILE_NAME != "token"  # never 0022's own file


def test_issue_writes_64_hex_from_a_csprng_and_a_new_one_each_start(tmp_path):
    folder = tmp_path / "Cemengal" / "RevitMCP"
    first = McpHttpToken(folder).issue()
    assert re.fullmatch(r"[0-9a-f]{64}", first)
    assert (folder / "mcp-http-token").read_text() == first
    second = McpHttpToken(folder).issue()
    assert second != first
    assert (folder / "mcp-http-token").read_text() == second
    assert sorted(p.name for p in folder.iterdir()) == ["mcp-http-token"]  # no temp file left


def test_the_folder_and_the_file_allow_the_user_and_system_only_with_inheritance_off(tmp_path):
    folder = tmp_path / "Cemengal" / "RevitMCP"
    McpHttpToken(folder).issue()
    user = current_user_sid()
    for path in (folder, folder / "mcp-http-token"):
        protected, sids, _ = acl(path)
        assert protected is True, path
        assert sids == {user, "S-1-5-18"}, path


def test_revoke_deletes_the_file_only_while_it_holds_this_runs_token(tmp_path):
    folder = tmp_path / "Cemengal" / "RevitMCP"
    token = McpHttpToken(folder)
    issued = token.issue()
    newer = McpHttpToken(folder).issue()  # another server started since
    token.revoke(issued)
    assert (folder / "mcp-http-token").read_text() == newer
    McpHttpToken(folder).revoke(newer)
    assert not (folder / "mcp-http-token").exists()


def test_never_through_a_junction(tmp_path):
    target = tmp_path / "elsewhere"
    target.mkdir()
    parent = tmp_path / "Cemengal"
    parent.mkdir()
    junction = parent / "RevitMCP"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(target)], capture_output=True, check=True)
    try:
        with pytest.raises(PermissionError):
            McpHttpToken(junction).issue()
        assert list(target.iterdir()) == []
    finally:
        subprocess.run(["cmd", "/c", "rmdir", str(junction)], capture_output=True)
