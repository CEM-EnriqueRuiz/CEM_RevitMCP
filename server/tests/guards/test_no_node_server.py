"""The Node server is gone (CEMENGAL/CEM_Workspace#10, decision 0028): nothing tracked may still tell anyone to build
or run it.

Every tracked file is read: an `npm`/`npx` command, or the deleted `server/build/index.js`, fails the test with the file
and line. The history (the TS server's decisions and sources) is in the agent's box on the CEM platform, not in git, so
no folder is exempt (CEMENGAL/CEM_Workspace#22: the `docs/` wiki left the repo).

`.mcp.json` is read as JSON instead (CEMENGAL/CEM_Workspace#19): its `cem-api-local` entry runs `npx mcp-remote`, the
generic client of the platform's local CEM_API, which is not this server. So every npm/npx entry there must be an
`mcp-remote` client of a URL, and this server's own entry must run the Python package.
"""

import json
import re
import subprocess

from ..paths import REPO

NODE_SERVER = re.compile(
    r"\bnpm\s+(install|ci|run|publish|test|i)\b|\bnpx\b|server[/\\]+build[/\\]+index\.js|server[/\\]+package(-lock)?\.json"
)

# Tracked files that may name the old server, each with its reason.
ALLOWED = {
    "server/tests/fixtures/ts-tools-list.json": "its capturedFrom records where the parity fixture came from",
    "server/tests/guards/test_no_node_server.py": "this guard's own pattern",
    ".mcp.json": "read as JSON by the tests below: its npx entry is the cem-api-local client, not this server",
}

OWN_SERVER = "cem-revitmcp-local"
NODE_COMMANDS = {"npm", "npx", "node"}


def tracked_files() -> list[str]:
    listed = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True).stdout
    return [path for path in listed.splitlines() if path not in ALLOWED]


def test_no_tracked_file_runs_npm_for_the_server_or_names_its_build():
    hits = []
    for path in tracked_files():
        try:
            text = (REPO / path).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue  # binaries, and files deleted in the working tree
        for number, line in enumerate(text.splitlines(), 1):
            if NODE_SERVER.search(line):
                hits.append(f"{path}:{number}: {line.strip()[:120]}")
    assert hits == []


def _command_name(entry: dict) -> str:
    command = entry.get("command", "").replace("\\", "/").rsplit("/", 1)[-1].lower()
    return command.removesuffix(".cmd").removesuffix(".exe")


def mcp_json_violations(servers: dict) -> list[str]:
    """What in an .mcp.json `mcpServers` map would build or run the Node server."""
    found = []
    for name, entry in servers.items():
        args = [str(a) for a in entry.get("args", [])]
        line = " ".join([entry.get("command", ""), *args])
        if _command_name(entry) in NODE_COMMANDS:
            remote = args[args.index("mcp-remote") + 1] if "mcp-remote" in args[:-1] else ""
            if name == OWN_SERVER or not remote.startswith(("https://", "http://")):
                found.append(f"{name}: {line}")
        elif NODE_SERVER.search(line):
            found.append(f"{name}: {line}")
    own = servers.get(OWN_SERVER)
    if own is None:
        found.append(f"{OWN_SERVER}: missing")
    elif "python" not in _command_name(own) or own.get("args") != ["-m", "cem_revit_mcp"]:
        found.append(f"{OWN_SERVER}: does not run python -m cem_revit_mcp")
    return found


def test_mcp_json_runs_npx_only_as_an_mcp_remote_client_and_this_server_in_python():
    servers = json.loads((REPO / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    assert mcp_json_violations(servers) == []


def test_the_mcp_json_check_catches_the_node_server_back_in_any_form():
    python = {"command": r"server\.venv\Scripts\python.exe", "args": ["-m", "cem_revit_mcp"]}
    client = {"command": "npx", "args": ["-y", "mcp-remote", "https://localhost/mcp"]}
    assert mcp_json_violations({OWN_SERVER: python, "cem-api-local": client}) == []
    synthetic = [
        {OWN_SERVER: {"command": "npx", "args": ["-y", "mcp-remote", "https://localhost/mcp"]}},
        {OWN_SERVER: {"command": "node", "args": ["server/build/index.js"]}},
        {OWN_SERVER: python, "other": {"command": "npx", "args": ["-y", "cem-revit-mcp"]}},
        {OWN_SERVER: python, "other": {"command": "npx.cmd", "args": ["mcp-remote"]}},
        {OWN_SERVER: python, "other": {"command": "cmd", "args": ["/c", "npm run start"]}},
        {"cem-api-local": client},
    ]
    for servers in synthetic:
        assert mcp_json_violations(servers) != [], servers
