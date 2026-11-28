---
title: server/ — the Python MCP server (cem_revit_mcp)
type: module
updated: 2026-11-28
sources: [server/pyproject.toml, server/cem_revit_mcp/server.py, server/cem_revit_mcp/connection.py, server/cem_revit_mcp/tools/base.py, server/cem_revit_mcp/tools/__init__.py, server/cem_revit_mcp/http_transport.py, server/cem_revit_mcp/http_token.py, server/cem_revit_mcp/cli.py, server/README.md, .mcp.json, server/tests/guards/test_revitauth_gate_pins.py]
related: [../decisions/0028-python-mcp-server.md, ../decisions/0022-local-shared-secret-handshake.md, ../decisions/0021-loopback-only-socket.md, ../concepts/four-part-tool-pattern.md, ../workflows/build-and-deploy.md, ../sources/issues/CEMENGAL-CEM_Workspace-10.md]
tags: [server, python]
---

# server/ — the Python MCP server (cem_revit_mcp)

**Cemengal**, since [CEM_Workspace#10](../sources/issues/CEMENGAL-CEM_Workspace-10.md)
([0028](../decisions/0028-python-mcp-server.md)). It replaced upstream's TypeScript server with the same 125 tools:
names, descriptions and input schemas unchanged, proven against fixtures captured from the TS server. This is what
the LLM sees: an MCP server (`cem-revitmcp-local`) whose tools forward to Revit over TCP.

**No login, no CEM_API call** (CEMENGAL/CEM_Workspace#11, root decision [0051](../../../../docs/decisions/0051-every-mcp-user-logs-in.md)). Unlike CEM_API's `/mcp`, this server
asks for no CEM_API login: the only gate is RevitAuth, before Revit's listener writes its token
([0014](../decisions/0014-license-gated-listener.md), [0022](../decisions/0022-local-shared-secret-handshake.md)). The
package imports no HTTP or MCP client and opens one outbound socket, `connection.py`'s, to `127.0.0.1:8080`; the HTTP
transport's bearer token is its own loopback secret, not a CEM_API login. Pinned by
`tests/guards/test_revitauth_gate_pins.py`.

## Layout

| Path | Role |
|---|---|
| `pyproject.toml` | `cem-revit-mcp` 2.0.0, Python ≥ 3.12; `mcp>=1.26,<2`, pydantic, jsonschema, uvicorn, pywin32 (Windows); `dev` extra: pytest |
| `cem_revit_mcp/server.py` | `RevitMcpServer(FastMCP)`, name `cem-revitmcp` (its `serverInfo.name` and the HTTP Bearer realm; the `.mcp.json` entry is `cem-revitmcp-local`, CEMENGAL/CEM_Workspace#12): lists each tool with its own draft-07 JSON Schema, prepares the input, calls it; bad input and unknown tools are tool errors |
| `cem_revit_mcp/connection.py` | `RevitConnection.call(command, params)`: `127.0.0.1:8080` ([0021](../decisions/0021-loopback-only-socket.md)), 5 s connect timeout, 120 s per attempt, a global lock (calls serialized), a new socket per call; adds the token from `%LOCALAPPDATA%\Cemengal\RevitMCP\token` (`RevitTokenFile`, read sharing delete) as `params.auth`, and on -33200 reads it again and retries once ([0022](../decisions/0022-local-shared-secret-handshake.md)) |
| `cem_revit_mcp/tools/base.py` | `RevitTool` (name, description, schema, failure text, `Params`); `InputSchema` does what zod did: unknown keys stripped, defaults filled, then validation |
| `cem_revit_mcp/tools/<domain>.py` | `core`, `arch`, `mep`, `struct`, `family`, `viz`, `coord`, `parent`, `cem`; each exports `TOOLS` |
| `cem_revit_mcp/tools/__init__.py` | `ALL_TOOLS`: the static list, sorted by name |
| `cem_revit_mcp/js_json.py` | writes JSON as `JSON.stringify` did, so the text agents read is unchanged |
| `cem_revit_mcp/http_transport.py` | the opt-in loopback Streamable HTTP transport and its bearer guard |
| `cem_revit_mcp/http_token.py` | the HTTP bearer token file: the server's only file write |
| `cem_revit_mcp/cli.py` | `python -m cem_revit_mcp [--transport stdio\|http] [--port 8765]` |
| `tests/` | pytest ([tests](tests.md)) |

## Run

- stdio (default): `server\.venv\Scripts\python.exe -m cem_revit_mcp`. This repo's `.mcp.json`:
  `"command": "${CEM_REVITMCP_PYTHON:-server\\.venv\\Scripts\\python.exe}", "args": ["-m", "cem_revit_mcp"]`.
- HTTP: `--transport http --port 8765` → `http://127.0.0.1:8765/mcp`. Binds 127.0.0.1 only; a foreign `Host` gets
  421, any `Origin` header 403 (an empty one too), no or a wrong bearer 401. The port is bound exclusively first;
  only then is the token written to `%LOCALAPPDATA%\Cemengal\RevitMCP\mcp-http-token` (user and SYSTEM only), and
  it is deleted at exit. A second start on a taken port exits 2 ("cannot bind …") and leaves the running server's
  token alone. The server prints the URL and the path, never the token.
- Windows only: `cli.main` refuses any other OS at once (exit 2), and the server has no POSIX branch.

## Rules

- Tool name == `command.json` name ([0001](../decisions/0001-extend-via-four-part-pattern.md));
  `test_command_registry.py` checks it.
- Describe every schema field; the LLM reads them.
- Revit errors come back as a text content block with the tool's failure text, never an exception.
- Images: an image content block (see `TakeScreenshotTool`). Keep payloads bounded.

## Gotchas

- Calls are serialized by the lock. A slow tool blocks every other tool call.
- **Run the server as the Windows user who runs Revit** ([0022](../decisions/0022-local-shared-secret-handshake.md)).
  Under another account the token file is unreadable by design ("Cannot read the Revit MCP token at …", EPERM). The
  same message with ENOENT means the MCP service is not started in Revit.
- On Windows the `.mcp.json` command path uses backslashes: Claude Code starts it through `cmd`.
- The old override `CEM_REVITMCP_SERVER` (a `build/index.js` for node) no longer applies; use `CEM_REVITMCP_PYTHON`.
