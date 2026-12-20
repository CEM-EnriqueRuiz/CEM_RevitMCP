# cem-revit-mcp

Cemengal's Revit MCP server (`cem-revitmcp`; its `.mcp.json` entries are below): a Python package on the official MCP Python SDK that exposes Revit
operations as MCP tools. It drives Revit through the CEM_RevitMCP plugin's socket on `127.0.0.1:8080`, every request
authenticated with the token the plugin writes at each start (`%LOCALAPPDATA%\Cemengal\RevitMCP\token`, decision 0022).
It replaced the TypeScript server of the upstream fork (`mcp-servers-for-revit`) with the same 125 tools: names,
descriptions and input schemas unchanged.

> [!NOTE]
> Revit must be open with a model, and **CEM_RevitMCP** pressed in the Cemengal ribbon, which starts the plugin's
> listener. Run the server as the same Windows user as Revit: under another account the token is unreadable by design.

## Install

Python 3.13 (3.12 or later):

The service, its bridge and its roles are the shared core `cem-mcp-service` (CEMENGAL/CEM_Workspace#68), which lives in
the sibling repo `CEM_PythonExtended/software_mcp` and is not on PyPI: it is installed from there, in the same
environment, before or with this package. It is not in this package's `dependencies`; without it `cem_revit_mcp` stops
at once with the line to run.

```powershell
cd server
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ..\..\..\CEM_PythonExtended\software_mcp -e ".[dev]"
```

On NES the supervised service is `run_service.sh`, a wrapper of the core's general one
(`CEM_PythonExtended/software_mcp/run_service.sh`) with Revit's values and the same `CEM_REVITMCP_*` variables as before.

## Run

stdio, the default (read-only since CEMENGAL/CEM_Workspace#21: the 26 lector tools):

```powershell
server\.venv\Scripts\python.exe -m cem_revit_mcp      # or server\.venv\Scripts\cem-revit-mcp.exe
```

In this repo's `.mcp.json`, three entries:

| Entry | What it is | Tools |
| ---- | ---- | ---- |
| `cem-revitmcp-default` | `python -m cem_revit_mcp` over stdio, straight to the add-in's socket on `127.0.0.1:8080` with the token the RevitAuth-gated **CEM_RevitMCP** button writes | the 26 read-only tools only |
| `cem-revitmcp-local` | the stdio bridge (`--transport bridge`) to the RevitMCP service on this machine, `http://localhost:7445/revit/mcp`, with the CEM session the add-in's login wrote; that service asks a local CEM_API who you are | your CEM role's tools |
| `cem-revitmcp` | the same bridge to the NES service through the VPN, `https://vpn.cemengal.app/revit/mcp` | your CEM role's tools |

```json
"cem-revitmcp-default": { "type": "stdio", "command": "${CEM_REVITMCP_PYTHON:-server\\.venv\\Scripts\\python.exe}", "args": ["-m", "cem_revit_mcp"] },
"cem-revitmcp-local": { "type": "stdio", "command": "${CEM_REVITMCP_PYTHON:-server\\.venv\\Scripts\\python.exe}", "args": ["-m", "cem_revit_mcp", "--transport", "bridge"], "env": { "CEM_REVITMCP_HUB_URL": "http://localhost:7445/revit/mcp" } },
"cem-revitmcp": { "type": "stdio", "command": "${CEM_REVITMCP_PYTHON:-server\\.venv\\Scripts\\python.exe}", "args": ["-m", "cem_revit_mcp", "--transport", "bridge"] }
```

The bridge reads the session the add-in's login wrote (`%LOCALAPPDATA%\Cemengal\RevitMCP\session-token`) on each
request. `CEM_REVITMCP_HUB_URL` may be https for any host, or plain http on localhost or 127.0.0.1 only; on plain http
the session goes only when every listener on that port belongs to your Windows user (the core's
`cem_mcp_service/loopback_owner.py`), and otherwise nothing is sent and the client reads why. The service on this
machine:

```powershell
server\.venv\Scripts\python.exe -m cem_revit_mcp --transport service    # 127.0.0.1:7445, asks the local CEM_API who each caller is
```

`CEM_REVITMCP_PYTHON` overrides the Python to run: the `python.exe` of any venv where `cem_revit_mcp` is installed. The
path uses backslashes: Claude Code on Windows starts the command through `cmd`, which cannot run a relative path
written with `/`. The old `CEM_REVITMCP_SERVER` named the TS server's `build/index.js` for `node`; it no longer applies.

Streamable HTTP, opt-in, for local MCP clients that speak HTTP:

```powershell
server\.venv\Scripts\python.exe -m cem_revit_mcp --transport http --port 8765
```

- It binds `127.0.0.1` only, and refuses to start on any other host.
- It refuses any request whose `Host` is not `127.0.0.1:<port>` or `localhost:<port>` (421), and any request with an
  `Origin` header (403).
- Every request needs `Authorization: Bearer <token>`. The token is written at each start to
  `%LOCALAPPDATA%\Cemengal\RevitMCP\mcp-http-token`, readable only by you and SYSTEM, and deleted at exit. The server
  prints the URL and the file's path, never the token.

## Test

```powershell
cd server
.venv\Scripts\python.exe -m pytest -q
```

Build plugin Debug R24 first, or `tests/plugin/test_runtime.py` skips (see `CEM_RevitMCP box: workflows/test.md`).

## Layout

| Path | Role |
| ---- | ---- |
| `cem_revit_mcp/server.py` | `RevitMcpServer`: FastMCP, listing and calling the tools with their own JSON Schemas |
| `cem_revit_mcp/connection.py` | `RevitConnection` and `RevitTokenFile`: the socket client of the plugin (0021, 0022) |
| `cem_revit_mcp/tools/` | one module per domain (`core`, `arch`, `mep`, `struct`, `family`, `viz`, `coord`, `parent`, `cem`), `base.py` the shared `RevitTool` |
| `cem_revit_mcp/http_transport.py` | the loopback Streamable HTTP transport and its bearer guard |
| `cem_revit_mcp/http_token.py` | the HTTP bearer token file, the server's only file write |
| `cem_revit_mcp/profile.py` | `REVIT`, Revit's profile for the shared service core: every name that says "revit" (the routes, the port, the header, the refusal code, the two session tools, the variables, the folder, the words a person reads) |
| `cem_revit_mcp/service.py` | the RevitMCP service (`--transport service`): the core's service with Revit's profile and the 125 tools; each caller's CEM role decides its tools, each call goes to the caller's own Revit |
| `cem_revit_mcp/cem_api_identity.py`, `hub_bridge.py`, `relay_connection.py` | the core's classes bound to Revit's profile (`X = core.X.of(REVIT)`), under the names they had before CEMENGAL/CEM_Workspace#68 |
| `cem_mcp_service` (installed, not here) | the shared service core, `CEM_PythonExtended/software_mcp`, which names no software: the service and its guard, the sessions, the identity, the bridge, the roles and the tool contract, used through a `SoftwareProfile`. Its files and tests are in that repo |
| `run_service.sh` | NES's supervised start: the core's general script with Revit's module, label, path, port and variables |
| `cem_revit_mcp/cli.py` | the command line (`python -m cem_revit_mcp`, `cem-revit-mcp`) |
| `tests/` | pytest; `fixtures/ts-tools-list.json` and `ts-tool-calls.json` are the TS server's captured behaviour |

## License

[MIT](https://github.com/mcp-servers-for-revit/mcp-servers-for-revit/blob/main/LICENSE)
