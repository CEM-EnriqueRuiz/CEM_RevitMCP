---
title: "CEMENGAL/CEM_Workspace#11: a login for every MCP; the Revit MCP keeps RevitAuth as its only gate"
type: source
updated: 2026-11-27
sources: [https://github.com/CEMENGAL/CEM_Workspace/issues/11, "the contract of #11, section 3 (CEM_IA/CEM_RevitMCP), and the Orca briefs of 2026-11-27 (task_8496c814496f, task_306673d68978)", "the user, 2026-11-27 («RevitMCP could only need the RevitAuth token of the menu, to work»)", server/tests/guards/test_revitauth_gate_pins.py, plugin/Core/MCPServiceConnection.cs, plugin/Core/SocketService.cs, plugin/Core/Application.cs]
related: [../../decisions/0014-license-gated-listener.md, ../../decisions/0022-local-shared-secret-handshake.md, ../../modules/plugin.md, ../../modules/server.md, ../../modules/tests.md]
tags: [issue, security, license, guard]
---
# CEM_Workspace#11: a login for every MCP; the Revit MCP keeps RevitAuth

**Issue:** https://github.com/CEMENGAL/CEM_Workspace/issues/11 (Major: auth and tokens). CEM_API's `/mcp` gets an
OAuth 2.1 login and loses its anonymous `CEM_MCP_USER` access; CEM_Frontend gets the consent page; the root writes
decision [0051](../../../../../docs/decisions/0051-every-mcp-user-logs-in.md). This repo's part is section 3 of the contract.

## What was asked

- **No new login here.** The user: «RevitMCP could only need the RevitAuth token of the menu, to work». The Revit
  MCP needs only the licence check of the ribbon's CEM_AIModeler command (`MCPServiceConnection`, an
  `AuthenticatedExternalCommand`, CEM_RevitAPI 0028); only after it does the listener open and write the token
  ([0022](../../decisions/0022-local-shared-secret-handshake.md)) the Python server needs.
- **Pin it with a guard:** the command derives from `AuthenticatedExternalCommand`; the token is issued only on that
  command's authenticated path, never by another command or at start-up; the Python server never calls CEM_API.
- Check that the wiki says so.

## What was found

The code already complied, so the change is a guard and the wiki, with no product code and no C#:

- `MCPServiceConnection : AuthenticatedExternalCommand`, whose sealed `Execute` returns unless
  `LicenseCommandGuard.EnsureAuthorized`, then calls `ExecuteAuthorized`, the only place `service.Start()` runs;
- `McpAuthToken.Issue` is called once, in `SocketService.Start`, after `_listener.Start()`;
- `Application.OnStartup` touches no service and `OnShutdown` only stops it; the command set never names the service
  or the token; CEM_RibbonUI only adds the `MCPServiceConnection` push button;
- the Python package imports no HTTP or MCP client, and its one outbound socket is `connection.py`'s, to
  `127.0.0.1:8080`.

The wiki said that RevitAuth gates the listener ([0014](../../decisions/0014-license-gated-listener.md)), but not
that this MCP has no login of its own nor that it never calls CEM_API, and nothing pinned the gate.

## What was built

| Item | Detail |
|---|---|
| `server/tests/guards/test_revitauth_gate_pins.py` | 38 tests: 8 on the real source (the command, the sibling base class in `../../CEM_RevitAPI/CEM_RevitAuth`, the plugin's csproj reference, the issue site, the starters, the command set, CEM_RevitAPI, the Python package) and 30 on synthetic violations, so each check is proved to catch one without changing any repo file |
| Wiki | [0014](../../decisions/0014-license-gated-listener.md) (RevitAuth the only gate, no login, the pin), [plugin](../../modules/plugin.md), [server](../../modules/server.md) (no login, no CEM_API call), [tests](../../modules/tests.md) (643 tests, 24 files), `server/tests/TESTS.md` |

## Decisions and why

- **A static guard, not a C# test:** `tests/commandset` is `Nice3point.TUnit.Revit` and needs a live, licensed
  Revit, and the plugin needs RevitAPI to load. Rejected: a C# test project that builds without Revit (it could not
  load `MCPServiceConnection` either).
- **Negative tests on synthetic snippets in place of red-first:** the code already complied, so no test could fail
  first; mutating repo files to prove the guard was rejected (nothing temporary in the repo).
- **The sibling base class is read, and its absence fails:** the plugin already has a `ProjectReference` to
  `CEM_RevitAuth`, so a checkout without it cannot build; a silent skip would hide a broken gate.
- **No product change:** the user's rule is already what the code does; a CEM_API login for the Revit MCP was
  rejected by the user's rule ("not needed"), and is out of scope with step 2 (outside users through the tunnel).

## Proof

`.\.claude\run-tests.ps1 -Repos revitmcp` from the root: 643 passed. Wiki lint: 0 errors. Revit was not touched.

## Left

- Nothing on the decision: root [0051](../../../../../docs/decisions/0051-every-mcp-user-logs-in.md) (renumbered from 0050, which a teammate took for #12) is linked.
