---
title: "0028 The MCP server is a Python package on the official MCP SDK, localhost first"
type: decision
status: current
updated: 2026-11-27
sources: [https://github.com/CEMENGAL/CEM_Workspace/issues/10, server/pyproject.toml, server/cem_revit_mcp/server.py, server/cem_revit_mcp/connection.py, server/cem_revit_mcp/http_transport.py, server/cem_revit_mcp/http_token.py, server/cem_revit_mcp/cli.py, server/tests/test_tools_list_parity.py, server/tests/test_tool_calls_parity.py]
related: [../sources/issues/CEMENGAL-CEM_Workspace-10.md, ../modules/server.md, ../modules/tests.md, 0015-single-file-bundle.md, 0016-schema-only-ts-unit-tests.md, 0021-loopback-only-socket.md, 0022-local-shared-secret-handshake.md]
tags: [server, python, transport, security]
---

# 0028 The MCP server is a Python package on the official MCP SDK, localhost first

## Context

Step 1 of moving the Revit MCP towards a service ([CEM_Workspace#10](../sources/issues/CEMENGAL-CEM_Workspace-10.md)).
The TypeScript server of the upstream fork was a thin layer: 125 tools that each build a params object and send one
command over the authenticated socket. Step 2 (a production service through a tunnel, the plugin connecting out)
needs its own root decision and is not part of this one.

## Decision

- `server/` is the Python package `cem_revit_mcp` (`cem-revit-mcp` 2.0.0, Python 3.12 or later, `mcp>=1.26,<2`). It
  runs as `python -m cem_revit_mcp` or the `cem-revit-mcp` script, from `server\.venv`.
- **Exact tool parity, proven, not assumed.** Before the TS server was deleted, its own `tools/list` and 384 handler
  calls against a fake plugin were captured as fixtures. The Python tools publish the same raw draft-07 JSON Schemas,
  so `tools/list` is equal with no normalisation, and every captured call sends the same params in the same key order
  and returns the same text.
- **The socket client is unchanged in behaviour:** 127.0.0.1:8080 ([0021](0021-loopback-only-socket.md)), the token
  as `params.auth` with one re-read and retry on -33200 ([0022](0022-local-shared-secret-handshake.md)), a 5 s
  connect timeout, 120 s per attempt, calls serialized by a global lock, a new socket per call.
- **stdio is the default transport**, what every `.mcp.json` runs.
- **Streamable HTTP is opt-in** (`--transport http --port 8765`) and loopback only: it binds 127.0.0.1 and refuses
  to start on another host; it refuses a `Host` other than `127.0.0.1:<port>` or `localhost:<port>` (421) and any
  `Origin` (403); every request needs `Authorization: Bearer <token>` (401 otherwise, compared in constant time). The
  token is written at each start to `%LOCALAPPDATA%\Cemengal\RevitMCP\mcp-http-token`, with a protected ACL for the
  user and SYSTEM only, and deleted at exit, including Ctrl+C, Ctrl+Break and SIGTERM. It is never printed or logged.
- The TS server, its npm scripts, the esbuild bundle and the `.mcpb` manifest are deleted. The vitest suite is ported
  to pytest.
- The `.mcp.json` override is `CEM_REVITMCP_PYTHON` (a venv's `python.exe`), with a backslash default path.

## Rejected

- **Keeping `CEM_REVITMCP_SERVER` as the override name:** it is set at user level on existing machines to the old
  `build/index.js`, which would then run as the command.
- **A forward-slash default path:** Claude Code on Windows starts the command through `cmd`, which cannot run a
  relative path written with `/`.
- **Normalising the schemas through pydantic models:** the TS fixture would no longer compare equal, and the
  descriptions agents rely on could drift.
- **An HTTP entry in `.mcp.json`:** the bearer token changes at every start and lives in a file a static config
  cannot read.
- **A tunnel, or a transport choice in the Revit add-in:** step 2, with C# and a root decision first.
- **Rebuilding the `.mcpb` one-click install:** it was already stale; a Python manifest is a separate task if wanted.

## Consequences

- Supersedes [0015](0015-single-file-bundle.md) (no bundle; `pip install` installs everything) and
  [0016](0016-schema-only-ts-unit-tests.md) (the suite is pytest, with full call parity and the socket client tested
  against a fake plugin).
- Two messages changed on purpose: a connect timeout says `connect to revit client failed` (was Chinese), and a
  socket closed before Revit answers fails at once instead of waiting 120 s.
- JS number formatting outside 1e-4…1e16 differs (Python's shortest repr); integral floats are written as JS did.
- `.github/workflows/release.yml` and `scripts/release.ps1` (upstream's tag release, npm included) are deleted in
  pass 2, with every npm or `build/index.js` instruction outside `docs/`; the guard
  `server/tests/guards/test_no_node_server.py` keeps them out ([release](../workflows/release.md)).
- Fix batch 1 (pass 2, from the QA and security reviews): a second HTTP start on a taken port fails to bind before
  it writes anything, so it no longer deletes the running server's token (SEC-1); an empty `Origin` is refused like
  any other (SEC-2); the server is Windows only and refuses another OS at once, with no POSIX branch (QA-2).
