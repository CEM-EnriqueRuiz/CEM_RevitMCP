# cem-revit-mcp

Cemengal's Revit MCP server (`cem-revitmcp`; its `.mcp.json` entry is `cem-revitmcp-local`): a Python package on the official MCP Python SDK that exposes Revit
operations as MCP tools. It drives Revit through the CEM_IAModeler plugin's socket on `127.0.0.1:8080`, every request
authenticated with the token the plugin writes at each start (`%LOCALAPPDATA%\Cemengal\RevitMCP\token`, decision 0022).
It replaced the TypeScript server of the upstream fork (`mcp-servers-for-revit`) with the same 125 tools: names,
descriptions and input schemas unchanged.

> [!NOTE]
> Revit must be open with a model, and **CEM_RevitAI** pressed in the Cemengal ribbon, which starts the plugin's
> listener. Run the server as the same Windows user as Revit: under another account the token is unreadable by design.

## Install

Python 3.13 (3.12 or later):

```powershell
cd server
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

## Run

stdio, the default, which every `.mcp.json` uses:

```powershell
server\.venv\Scripts\python.exe -m cem_revit_mcp      # or server\.venv\Scripts\cem-revit-mcp.exe
```

In this repo's `.mcp.json`:

```json
"cem-revitmcp-local": { "type": "stdio", "command": "${CEM_REVITMCP_PYTHON:-server\\.venv\\Scripts\\python.exe}", "args": ["-m", "cem_revit_mcp"] }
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
| `cem_revit_mcp/cli.py` | the command line (`python -m cem_revit_mcp`, `cem-revit-mcp`) |
| `tests/` | pytest; `fixtures/ts-tools-list.json` and `ts-tool-calls.json` are the TS server's captured behaviour |

## License

[MIT](https://github.com/mcp-servers-for-revit/mcp-servers-for-revit/blob/main/LICENSE)
