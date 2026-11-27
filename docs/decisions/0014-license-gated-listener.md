---
title: "0014 The MCP listener only starts for a licensed CEM user"
type: decision
status: current
updated: 2026-11-27
sources: [aa88b96, plugin/Core/MCPServiceConnection.cs, plugin/CEM_IAModeler.csproj, "CEMENGAL/CEM_Workspace#11 (the user, 2026-11-27: «RevitMCP could only need the RevitAuth token of the menu, to work»)", server/tests/guards/test_revitauth_gate_pins.py]
related: [0011-cem-ribbonui-hosts-deployment.md, ../modules/plugin.md]
tags: [license, security, cross-repo]
---

# 0014 The MCP listener only starts for a licensed CEM user

## Context

Upstream's `MCPServiceConnection` is a plain `IExternalCommand` that toggles the socket service.
Cemengal ships the MCP server as a product feature of its ribbon.

## Decision

`MCPServiceConnection` inherits `CEM_RevitAuth.AuthenticatedExternalCommand`, from
`../../../CEM_RevitAPI/CEM_RevitAuth/CEM_RevitAuth.csproj` (a `ProjectReference`). The sealed
`Execute()` runs `EnsureAuthorized()` first, and `ExecuteAuthorized()` toggles the listener only
with a valid CEM license. This is checked alongside the ribbon button's `Enabled` flag.

## Consequences

- The plugin cannot build without the sibling `CEM_RevitAPI` checkout. This is a cross-repo
  coupling.
- The plugin also needs `Nice3point.Revit.Toolkit`, because the base type is Nice3point's
  `ExternalCommand`.
- Note: the listener used to bind `IPAddress.Any:8080` (upstream). Since [0021](0021-loopback-only-socket.md) it binds loopback only. Since 2026-11-01 every request must carry the token the listener writes when it starts ([0022](0022-local-shared-secret-handshake.md)).
  The license gate controls *whether* it starts, not who can connect.
- **RevitAuth is the Revit MCP's only gate; it has no login of its own** (CEMENGAL/CEM_Workspace#11, root decision
  [0051](../../../../docs/decisions/0051-every-mcp-user-logs-in.md), 2026-11-27). Every other MCP needs a CEM_API login; this one needs only the licence check of the ribbon's
  CEM_AIModeler command («RevitMCP could only need the RevitAuth token of the menu, to work»). So:
  - the listener and its token ([0022](0022-local-shared-secret-handshake.md)) exist only after
    `AuthenticatedExternalCommand`'s sealed `Execute` has passed `EnsureAuthorized`: `McpAuthToken.Issue` is called
    once, in `SocketService.Start` after the bind, and only `MCPServiceConnection.ExecuteAuthorized` starts the
    service. The add-in's start-up only stops it, and neither the command set nor CEM_RibbonUI names the service or
    the token;
  - the Python server never calls CEM_API: no HTTP or MCP client, no CEM_API host, route or token, and its one
    outbound socket is `connection.py`'s, to `127.0.0.1:8080`.
- **Pinned** by `server/tests/guards/test_revitauth_gate_pins.py` (38): the command, the sibling base class (read from
  `../../CEM_RevitAPI`, already a `ProjectReference`), the issue site, the starters, the command set, CEM_RevitAPI and
  the Python package, each check also run on synthetic violations so it is proved to catch one. A static guard,
  because `tests/commandset` (`Nice3point.TUnit.Revit`) needs a live, licensed Revit.
