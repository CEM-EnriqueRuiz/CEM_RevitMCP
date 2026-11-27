---
title: "CEMENGAL/CEM_Workspace#10: the Python MCP server replaces the Node one, localhost first"
type: source
updated: 2026-11-27
sources: [https://github.com/CEMENGAL/CEM_Workspace/issues/10, "the Orca brief of 2026-11-27 (task_813b1d3efa4b)", "the user, 2026-11-27 («include inside repo mcp claude config now», «ok, commit it and push»)", server/pyproject.toml, server/cem_revit_mcp, server/tests, .mcp.json]
related: [../../decisions/0028-python-mcp-server.md, ../../modules/server.md, ../../modules/tests.md, ../../workflows/test.md, ../../workflows/build-and-deploy.md, ../../workflows/smoke-test.md]
tags: [issue, server, python, transport, security]
---
# CEM_Workspace#10: the Python MCP server replaces the Node one

**Issue:** https://github.com/CEMENGAL/CEM_Workspace/issues/10. Step 1 of moving the Revit MCP towards a service.
Step 2 (a production service through the tunnel, the plugin connecting out) is a later issue with a root decision
first.

## What was asked

Replace the TS/Node server with a Python one on the official MCP SDK, running locally: the same tools, the same
socket client, stdio plus an opt-in loopback Streamable HTTP with Host/Origin checks and a bearer token; delete the
Node server; switch the `.mcp.json` consumers and the test runner; no C#.

## What was built

| Module | Role |
|---|---|
| `server.py` | `RevitMcpServer(FastMCP)`: lists the tools with their own draft-07 JSON Schemas and calls them |
| `connection.py` | `RevitConnection`, `RevitTokenFile`: the port of `ConnectionManager.ts` and `SocketClient.ts` |
| `tools/base.py` | `RevitTool`; `InputSchema` (zod's parse: unknown keys stripped, defaults filled, then Draft 7 validation); `Params` (the TS handler's params: `Arg`, `ArgOr` = `??`, `ArgOrIfFalsy` = `\|\|`, `Fixed`) |
| `tools/<domain>.py` | one module per domain; the five tools with their own behaviour are subclasses (`ColorSplashTool`, `SendCodeToRevitTool`, `TakeScreenshotTool`, `ExportViewImageTool`, `CemSwapRunTool`) |
| `js_json.py` | JSON as `JSON.stringify` wrote it (Revit's `3000.0` comes back as `3000`) |
| `http_transport.py`, `http_token.py` | the loopback HTTP transport, its bearer guard and its token file |
| `cli.py` | `--transport stdio\|http`, `--host` (127.0.0.1 only), `--port` (8765) |

## Decisions and why

All recorded in [0028](../../decisions/0028-python-mcp-server.md), with the rejected alternatives. In short:
- Parity proven against fixtures captured from the TS server before its deletion (`tools/list` equal, 384/384 calls
  equal), because every agent and skill depends on the tool contract.
- Raw JSON Schemas published as they were, not rebuilt through pydantic, so nothing drifts.
- `CEM_REVITMCP_PYTHON` instead of reusing `CEM_REVITMCP_SERVER`, which is set on machines to the old `.js`.
- A backslash default path, because Claude Code runs the command through `cmd`.
- The HTTP token revoked on every graceful stop: uvicorn re-raises Ctrl+Break and Python's default handler ended the
  process before `finally`; `cli.py` now turns the stop signals into `KeyboardInterrupt` (red first).

## Replaced behaviours

| Behaviour | Now |
|---|---|
| `.mcpb` packaging (`manifest.json`, `.mcpbignore`) | dropped; already stale |
| esbuild bundle ([0015](../../decisions/0015-single-file-bundle.md)) | covered by the package: `pip install`; superseded |
| npm bin `mcp-server-for-revit` | the `cem-revit-mcp` script and `python -m cem_revit_mcp` |
| runtime tool discovery (`register.ts`) | the static `ALL_TOOLS`; the double-registration gotcha is gone |
| vitest | pytest, every test ported |
| connect-timeout message in Chinese | `connect to revit client failed`, as the cem-aimodeler skill expects |
| socket closed before Revit answers | fails at once (was a 120 s wait) |
| numbers outside 1e-4…1e16 | Python's repr, still valid JSON |
| serverInfo | `cem-revit-ai` 2.0.0 (was `mcp-server-for-revit` 1.0.0) |
| release workflow and `scripts/release.ps1` | untouched (release.md says to file an issue first); they now fail at npm |

## Tests

`cd server; .venv\Scripts\python.exe -m pytest -q` → **599 passed, 0 skipped** (plugin Debug R24 built). Every test
was red first (18 files failed on import). Mutation-checked: the bearer check, the Origin and Host checks, the retry,
the 127.0.0.1 pin, the global lock, the ACL, unknown keys, integral floats and the delete-sharing token read each
make tests fail when broken.

## Live acceptance (what was driven, separate from what is asserted)

Revit 2024 on a CEM_Test model, deployed through CEM_RibbonUI (Debug R24), over **stdio and HTTP**: 125 tools,
`say_hello`, `get_current_view_info`, `create_level` then `delete_element` (checked gone), a read-only
`send_code_to_revit`, `cem_swap_find_types`; HTTP without or with a wrong bearer → 401; port 8765 on 127.0.0.1 only;
the token file's ACL protected. One call through `claude -p` with this repo's `.mcp.json`. Revit was closed without
saving.

Not proven live: `take_screenshot` (the workstation was locked; to redo on an unlocked desktop).
`cem_swap_list_presets` failed inside the add-in (`System.Text.Json 9.0.0.0` not loadable): a CEM_RevitAPI deploy
issue, not this server. `say_hello` opens a modal dialog that blocks later calls until closed.

## Configuration on the user's machine (2026-11-27, at the user's request)

- The stale user-scope `cem-revit-ai` (`node …\server\build\index.js`) was removed, so the project `.mcp.json` entry
  applies; `.claude/settings.local.json` (ignored) approves its servers for this user.
- CEM_RevitAPI and CEM_RevitModeler already run the Python server from their own `.mcp.json`. CEM_RevitModeler is a
  knowledge repo that uses this MCP: only that config line concerned it.
- The user environment variable `CEM_REVITMCP_SERVER` is obsolete; nothing reads it.

## Open items

- The root `CROSS_REPO.md` §8 test command and `run-tests.ps1` are the root's to update.
- Release workflow: delete or rework, the user's decision.
- The ribbon button's label is CEM_AIModeler; older pages said CEM_RevitAI (fixed where touched).
