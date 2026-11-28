---
title: Test suites (server/tests and tests/commandset)
type: module
updated: 2026-11-28
sources: [server/tests/TESTS.md, server/tests/test_tools_list_parity.py, server/tests/test_tool_calls_parity.py, server/tests/connection/test_auth.py, server/tests/http/test_http_transport.py, server/tests/http/test_http_token.py, server/tests/guards/test_no_acc_writes.py, server/tests/guards/test_socket_auth_pins.py, server/tests/guards/test_revitauth_gate_pins.py, server/tests/guards/test_mcp_names.py, server/tests/plugin/test_runtime.py, tests/commandset/CEM_IAModeler_Test.csproj, ea54485]
related: [../decisions/0028-python-mcp-server.md, ../decisions/0016-schema-only-ts-unit-tests.md, ../workflows/test.md]
tags: [testing]
---

# Test suites (server/tests and tests/commandset)

| Suite | Path | Framework | Origin | Needs |
|---|---|---|---|---|
| Server, socket and source-guard tests | `server/tests/` | pytest | Cemengal; vitest from `0556fb0` ([CEM_API#50](../sources/issues/CEM-EnriqueRuiz-CEM_API-50.md)), ported to pytest in [CEM_Workspace#10](../sources/issues/CEMENGAL-CEM_Workspace-10.md) | nothing; plugin Debug R24 built for `plugin/` |
| C# integration tests | `tests/commandset/` (`CEM_IAModeler_Test.csproj`) | `Nice3point.TUnit.Revit` | upstream, `ea54485` (40 tests) | a live, licensed Revit |

## server/tests (646 tests, 25 files, 2026-11-28)

`server/tests/TESTS.md` is the traceability note: one line per test file, with what it protects. Add one per new test.

- **Parity** ([0028](../decisions/0028-python-mcp-server.md)): `test_tools_list_parity.py` (`tools/list` equals
  `fixtures/ts-tools-list.json`, the TS server's own, with no normalisation) and `test_tool_calls_parity.py` (384
  cases from `fixtures/ts-tool-calls.json`, run through every TS handler before its deletion: the same params in the
  same order, the same content, the same refusals).
- `test_command_registry.py`: every tool is in `command.json`, and every command has a tool except `tag_walls` and
  `tag_rooms` (consolidated into `tag_elements`); the skills' tool and command counts.
- `test_js_json.py`: JSON written as `JSON.stringify` did.
- `test_cli.py`: the transports, the 127.0.0.1-only host, the HTTP token written at start and deleted on a graceful
  stop (red first, the Ctrl+Break fix).
- `tools/`: schema tests, one per representative domain, plus `cem_tools`, `export_view_image`,
  `family_open_session` (`schema_case.py` is the shared shape).
- `connection/`: the real `RevitConnection` against a fake plugin (`fake_revit.py`): the 127.0.0.1:8080 pin
  ([0021](../decisions/0021-loopback-only-socket.md)); the token sent with every request, a restart re-read and
  retried once, a wrong token refused after one retry, a missing or empty file explained, the token never in an error
  or on the console, the timeouts, the lock ([0022](../decisions/0022-local-shared-secret-handshake.md)).
- `http/`: the loopback transport (foreign Host 421, any Origin 403, no or wrong bearer 401, bind refused off
  loopback) and the token file (ACL user and SYSTEM only, foreign owner refused, temp file ACL'd before its content,
  reparse points refused, revoked at exit).
- `guards/` (C# read from source, unchanged since the TS suite): `test_socket_auth_pins.py` (the plugin's side of
  0022), `test_log_format.py` (every `_logger` message a valid composite format), `test_revitauth_gate_pins.py` (*new*, #11: RevitAuth the only gate, the token issued only on the gated command's path, the Python server never calling CEM_API; [0014](../decisions/0014-license-gated-listener.md)), `test_mcp_names.py` (*new*, #12: the `.mcp.json` entry `cem-revitmcp-local`, the server's own `serverInfo.name` and Bearer realm `cem-revitmcp`), `test_modeller_pins.py` (the
  modelling agent's fixes, the skills' counts), `test_no_acc_writes.py` (the root-0031 guard, now also over
  `server/cem_revit_mcp`, whose only writer, `http_token.py`, is on the inventory;
  [0026](../decisions/0026-logs-and-artefacts-in-local-temp.md)).
- `plugin/test_runtime.py`: the built plugin DLL loaded in Windows PowerShell: the Logger's `EscapeArgs` on
  `EscapeForLog`, and 200 `McpAuthToken` writes under two readers (the Python server's own read, via
  `fixtures/token_reader.py`, and a scanner that does not share delete). Skips without the DLL; fails when it is older
  than its sources.

Mutation-checked (2026-11-27): the bearer check, the Origin and Host checks, the retry on Unauthorized, the 127.0.0.1
pin, the lock, the ACL, unknown keys kept, integral floats kept, and a token read that does not share delete.

## tests/commandset

Covers upstream commands only: level and room creation, room tagging, color splash, model
statistics, room data export, material quantities. It is not run by the root `run-tests.ps1`.
