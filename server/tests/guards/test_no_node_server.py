"""The Node server is gone (CEMENGAL/CEM_Workspace#10, decision 0028): nothing tracked may still tell anyone to build
or run it.

Every tracked file is read: an `npm`/`npx` command, or the deleted `server/build/index.js`, fails the test with the file
and line. The history (the TS server's decisions and sources) is in the agent's box on the CEM platform, not in git, so
no folder is exempt (CEMENGAL/CEM_Workspace#22: the `docs/` wiki left the repo).

`.mcp.json` is read as JSON instead (CEMENGAL/CEM_Workspace#19): its `cem-api-local` entry runs `npx mcp-remote`, the
generic client of the platform's local CEM_API, which is not this server. So every npm/npx entry there must be an
`mcp-remote` client of a URL, and this server's own entries (`cem-revitmcp` and `cem-revitmcp-local`, the service in
production and on this computer, CEMENGAL/CEM_Workspace#21) must take their bearer from the Python package, and
`cem-revitmcp-default` (the read-only default mode) must run it.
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

SERVICE_ENTRIES = ("cem-revitmcp", "cem-revitmcp-local")
DEFAULT_ENTRY = "cem-revitmcp-default"
OWN_SERVERS = (*SERVICE_ENTRIES, DEFAULT_ENTRY)
OWN_SERVER = SERVICE_ENTRIES[1]
BRIDGE = ["-m", "cem_revit_mcp", "--transport", "bridge"]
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
            if name in OWN_SERVERS or not remote.startswith(("https://", "http://")):
                found.append(f"{name}: {line}")
        elif NODE_SERVER.search(line):
            found.append(f"{name}: {line}")
    for own_name in SERVICE_ENTRIES:
        own = servers.get(own_name)
        if own is None:
            found.append(f"{own_name}: missing")
        elif own.get("type") != "stdio" or "python" not in _command_name(own) or own.get("args") != BRIDGE:
            found.append(f"{own_name}: not python {' '.join(BRIDGE)}")
    default = servers.get(DEFAULT_ENTRY)
    if default is None:
        found.append(f"{DEFAULT_ENTRY}: missing")
    elif "python" not in _command_name(default) or default.get("args") != ["-m", "cem_revit_mcp"]:
        found.append(f"{DEFAULT_ENTRY}: does not run python -m cem_revit_mcp")
    return found


def test_mcp_json_runs_npx_only_as_an_mcp_remote_client_and_this_server_in_python():
    servers = json.loads((REPO / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    assert mcp_json_violations(servers) == []


def test_the_mcp_json_check_catches_the_node_server_back_in_any_form():
    python = {"type": "stdio", "command": r"server\.venv\Scripts\python.exe", "args": ["-m", "cem_revit_mcp"]}
    service = {**python, "args": BRIDGE}
    own = {**{name: service for name in SERVICE_ENTRIES}, DEFAULT_ENTRY: python}
    client = {"command": "npx", "args": ["-y", "mcp-remote", "https://localhost/mcp"]}
    assert mcp_json_violations({**own, "cem-api-local": client}) == []
    synthetic = [
        {**own, OWN_SERVER: {"command": "npx", "args": ["-y", "mcp-remote", "https://localhost/mcp"]}},
        {**own, OWN_SERVER: {"command": "node", "args": ["server/build/index.js"]}},
        {**own, OWN_SERVER: {**service, "command": "node"}},
        {**own, "cem-revitmcp": {"type": "http", "url": "https://vpn.cemengal.app/revit/mcp"}},
        {**own, "cem-revitmcp": {**service, "args": ["-m", "cem_revit_mcp"]}},
        {**own, "other": {"command": "npx", "args": ["-y", "cem-revit-mcp"]}},
        {**own, "other": {"command": "npx.cmd", "args": ["mcp-remote"]}},
        {**own, "other": {"command": "cmd", "args": ["/c", "npm run start"]}},
        {"cem-revitmcp": service, "cem-api-local": client},
        {**own, DEFAULT_ENTRY: {"command": "npx", "args": ["-y", "mcp-remote", "http://localhost:7445/revit/mcp"]}},
        {**own, DEFAULT_ENTRY: {**python, "args": ["-m", "cem_revit_mcp", "--transport", "service"]}},
        {k: v for k, v in own.items() if k != DEFAULT_ENTRY},
        {"cem-api-local": client},
    ]
    for servers in synthetic:
        assert mcp_json_violations(servers) != [], servers
