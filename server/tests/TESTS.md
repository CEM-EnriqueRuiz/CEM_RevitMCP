# server/ test suite

pytest, run from `server/`: `.venv\Scripts\python.exe -m pytest -q`. One line per test file: what it verifies and why.

Every file was ported from the TypeScript server's vitest suite (deleted with that server, CEMENGAL/CEM_Workspace#10),
case for case, written before the Python package existed and red first (import errors). New files are marked *new*.
The C# plugin and command set run only inside Revit (exempt, 0016): the guards pin their source, and
`plugin/test_runtime.py` loads the built plugin DLL. Driving Revit through the MCP is not a test (`CEM_RevitMCP box: workflows/test.md`).

## Parity with the TypeScript server (*new*)

| File | Verifies | Why |
|---|---|---|
| `test_tools_list_parity.py` | `tools/list` equals `fixtures/ts-tools-list.json`, the TS server's own `tools/list` captured with the MCP Python SDK client before it was deleted: the 125 names, descriptions and input schemas (fields, types, required, enums, defaults, bounds, every description). No normalisation is needed; the test keeps an empty list of normalised keys, each to be given a reason | The tools' contract with every agent and skill stays unchanged |
| `test_tool_calls_parity.py` | each of the 384 cases of `fixtures/ts-tool-calls.json`, run through every TS handler before it was deleted (minimal input, full input with an unknown key, a Revit error, and hand-written edge cases): the Python tool refuses what zod refused, and otherwise sends the same params in the same key order and returns the same content; bad input is an error result through the server, and reaches nothing | The params each C# command receives, and the text the agent reads, stay unchanged |
| `test_command_registry.py` | every tool is a `command.json` `commandName`, and every command is a tool except `tag_walls` and `tag_rooms` (consolidated into `tag_elements`, `CEM_RevitMCP box: modules/toolset.md`); 125 tools and 127 commands, the counts the box's `cem-aimodeler` and `cem-revitmcp-dev` skills state (pinned here since the skills left git, CEMENGAL/CEM_Workspace#19) | Decision 0001: a name mismatch fails silently. The counts pin moved here from `modeller-pins` |
| `test_js_json.py` | JSON written as `JSON.stringify` wrote it: `3000.0` from Revit becomes `3000`, no ASCII escaping | The tools' text and the requests' params byte for byte |
| `test_cli.py` | stdio by default; HTTP opt-in on its own port; `python -m cem_revit_mcp --transport http --host 0.0.0.0` (or `localhost`) exits before writing anything; any OS but Windows refused at once, and no POSIX branch left (QA-2); the HTTP token written at start and deleted on Ctrl+Break; a second HTTP start on a taken port, as two real processes, exits with a bind error and leaves the first run's token file in place and working (SEC-1, red first: it deleted it) | The transports' contract |

## Tool input schemas

`tools/schema_case.py` applies a tool's preparation (zod's parse: case normalisation where the tool has one, unknown
keys stripped, defaults filled, JSON Schema validation) and is what the TS tests' `safeParse` was.

| File | Tool | Notable features |
|---|---|---|
| `tools/test_create_level.py` | `create_level` | an array of objects; required, optional and defaulted fields (defaults filled inside each item) |
| `tools/test_family_add_parameter.py` | `family_add_parameter` | enums, defaults |
| `tools/test_arch_create_wall.py` | `arch_create_wall` | `minItems: 1`, nested point/segment objects, defaults |
| `tools/test_mep_create_duct.py` | `mep_create_duct` | optional round or rectangular sizes |
| `tools/test_viz_create_material.py` | `viz_create_material` | numeric bounds, integers, a fixed-length array |
| `tools/test_cem_tools.py` | the six `cem_*` tools | the inline swap in the `SwapPresets.json` shape and the add-in's enums (0025) |
| `tools/test_export_view_image.py` | `export_view_image` | the default size, the detail level in any case and normalised, bounds |
| `tools/test_family_open_session.py` | `family_open_session` | `hostDocument` kept (QA-2) |

## The socket client (decisions 0021, 0022)

| File | Verifies |
|---|---|
| `connection/test_auth.py` | the real `RevitConnection` against a fake plugin (`connection/fake_revit.py`) on an ephemeral port: the token as `params.auth` on every request, trimmed, the params unchanged; after a restart the file is read again and the request retried once, on the same socket; a wrong token refused after one retry, the error naming the file and never the token (nor stdout, stderr or the log); a missing (`ENOENT`) or empty file sends nothing and says to start the service and run as the same Windows user; an unreadable one names its code; the 120 s timeout, not retried; the default path; `-33200` and `auth` |
| `connection/test_connection.py` | pinned to `127.0.0.1:8080` and reaching a listener bound only there (skipped when 8080 is busy); the 5 s connect timeout; "connect to revit client failed" when refused; an answer split across writes and multibyte characters buffered until it parses; a new socket per call and never two calls at once across connection objects (the global lock); a socket closed before the answer fails at once; a Revit error raised with its message, or "Unknown error from Revit", and not retried |

## The HTTP transport (*new*)

| File | Verifies |
|---|---|
| `http/test_http_transport.py` | any Origin header refused, even an empty one, which the SDK treats as absent (SEC-2, red first); refuses to start on any host but `127.0.0.1` (`0.0.0.0`, `localhost`, `::1`, a LAN address); a short token refused; with the right bearer token a request is served from `127.0.0.1:<port>` or `localhost:<port>`; a missing or wrong token, another scheme or no space is 401 with `WWW-Authenticate: Bearer`, GET and DELETE included; a foreign Host (another name, another port, a LAN address, `[::1]`) is 421 even with the token; any Origin, loopback ones included, is 403; the banner names the file, never the token; a real MCP client lists the 125 tools over HTTP with the token, is refused without it, and nothing listens on `::1` |
| `http/test_http_token.py` | `%LOCALAPPDATA%\Cemengal\RevitMCP\mcp-http-token`, never 0022's `token`; 64 hex, new at each start, no temp file left; the folder and the file protected and granted only to the user and SYSTEM (read back with `Get-Acl`); revoked only while it holds this run's token; refused through a junction, with nothing written |

Mutation-checked (2026-11-27): an always-true bearer check fails 10; a loopback Origin allowed fails 1; a loosened host
check fails 4; no retry on Unauthorized fails 2; `localhost` fails 1; no lock fails 1; Administrators in the ACL fails 1;
unknown keys kept fails 121 call cases; integral floats kept fails 251; a token read that does not share delete fails
the runtime test's 200 writes.

## Source guards (0016: the C# runs only inside Revit)

| File | Verifies |
|---|---|
| `guards/test_socket_auth_pins.py` | decision 0022 in the plugin's C#, pin for pin as `socket-auth-pins.test.ts` had them (24): the CSPRNG token, its path, the user-and-SYSTEM ACL, the owner check, the atomic write with its POSIX rename and bounded retry, the reparse checks, issue after the bind and revoke on stop and on Revit's closing, the exclusive port, the check before `CommandExecutor` in constant time, `Unauthorized` with no detail, the stripped param, no token in any log, trace or exception, the escaped log arguments, no `LogText` |
| `guards/test_revitauth_gate_pins.py` (*new*, CEMENGAL/CEM_Workspace#11) | decision 0014 and root 0051: `MCPServiceConnection` derives from `AuthenticatedExternalCommand`, overrides only `ExecuteAuthorized` and starts the service there; the sibling base (`CEM_RevitAPI/CEM_RevitAuth`) seals `Execute` and returns before `ExecuteAuthorized` unless `EnsureAuthorized`; `McpAuthToken.Issue` once, in `SocketService.Start` after the bind; nothing else starts the service (the add-in's start-up only stops it; the command set and CEM_RevitAPI never name it or the token); the Python package imports no HTTP or MCP client, names no CEM_API host, route or token and connects only from `connection.py` to `127.0.0.1`. Each check also catches a synthetic violation (30 of its 38 tests; no repo file changed) | The Revit MCP has no login: RevitAuth is its only gate, so the token must exist only on that path |
| `guards/test_mcp_names.py` (*new*, CEMENGAL/CEM_Workspace#12) | root 0050 point 8: the `.mcp.json` entry is `cem-revitmcp-local` (running `-m cem_revit_mcp`) and `cem-revit-ai` is gone from it; the server's `serverInfo.name`, read through an MCP client session, and the HTTP transport's Bearer realm are `cem-revitmcp`, with no `-local` | Each MCP is named after its repo, `-local` only on the entry that points at the user's computer |
| `guards/test_log_format.py` | every `_logger` message in `plugin/` is a valid .NET composite format string for its argument count |
| `guards/test_no_acc_writes.py` | root 0031: no ACC path in the C#, the projects or the Python server; no raw temp, Desktop or Documents; every C# writer inventoried and on `CemTempFolder` (the token writer the one exception); the Python server's only write is `http_token.py`, under `%LOCALAPPDATA%\Cemengal\RevitMCP`, and it never derives a path from its own location (*new*, replacing the Node server's "writes no file") |
| `guards/test_no_node_server.py` (*new*, QA-1) | no tracked file runs a Node package-manager command for the server or names the deleted TS build or its npm package files; the fixture's provenance line the one exception. `.mcp.json` is parsed instead (CEMENGAL/CEM_Workspace#19): a Node package-manager entry only as an `mcp-remote` client of a URL (`cem-api-local`), `cem-revitmcp-local` only as `python -m cem_revit_mcp`, each rule also catching a synthetic violation | The deleted Node server is not built or pointed at by anyone (decision 0028) |
| `guards/test_modeller_pins.py` | the modelling agent's fixes (2026-11-01) and their review batches: family sessions, `send_code_to_revit`'s code trace, `export_view_image`'s rolled-back group, QA-2/3/5/6/7, SEC-2/6/8 |

## Plugin runtime

| File | Verifies |
|---|---|
| `plugin/test_runtime.py` (+ `fixtures/plugin-runtime.ps1`, `fixtures/token_reader.py`) | the built `plugin\bin\Debug\2024\CEM_IAModeler.dll`, no Revit: the Logger's escaping (CWE-117), and 200 `McpAuthToken.Write` calls under two readers, now the **Python client's own read** (`RevitTokenFile.read_text`, which shares delete as Node's `readFileSync` did) and a no-delete-share .NET reader: no failure, no partial read, the file never vanishes, the ACL is user + SYSTEM. Skips without the DLL; fails when it is older than its sources |
