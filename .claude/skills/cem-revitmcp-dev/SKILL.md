---
name: cem-revitmcp-dev
description: Add or modify tools in the CEM Revit MCP server — the 4-part pattern (Python tool + C# Command + EventHandler + Models) wired through command.json and a localhost socket. Use when adding an MCP tool that drives Revit, or changing the command set / server. Triggers "MCP tool", "Revit MCP", "add a command to the MCP server", "CEM_AIModeler", "send_code_to_revit".
---

# CEM_RevitMCP development

CEM_RevitMCP is a **fork of `mcp-servers-for-revit`** that lets an AI agent drive Revit. A
Python MCP server (`server/`, package `cem_revit_mcp`, 125 MCP tools) talks JSON-RPC over TCP :8080 to a C# plugin
(`plugin/`, CEM_IAModeler) that dispatches to a command set (`commandset/`,
CEM_IAModeler_CommandSet, 127 commands registered in `command.json`). It is hosted and deployed by
CEM_RibbonUI in the sibling `CEM_RevitAPI` repo. Upstream code is marked as such in the wiki; extend
the fork through its four-part pattern rather than reworking upstream plumbing.

**Before planning or editing, read [docs/index.md](../../../docs/index.md) ("Start here"), then
the pages it names.** Search with qmd when the index is not enough (MCP tools, or
`qmd query -c cem_revitmcp "..."`). The wiki holds the detail; this skill only holds the hard rules.
Also read [CROSS_REPO.md](../../../../../CROSS_REPO.md).

This skill is for **changing** the server. To **use** it on a live model (modelling, the Cemengal
add-ins), load [cem-aimodeler](../cem-aimodeler/SKILL.md) instead.

## C# procedure (hard rule, before any C#)

Any C# you write or touch here (`commandset/`, `plugin/`) follows the C# procedure: load
[`cem-csharp-mirror`](../../../../../CEM_CSharpExtended/.claude/skills/cem-csharp-mirror/SKILL.md)
(`CEM_CSharpExtended/.claude/skills/cem-csharp-mirror/SKILL.md`) before writing C#. New code goes on the mirror
structure (root [0041](../../../../../docs/decisions/0041-csharp-libraries-mirror-the-native-one.md)). Old library
names in a file you touch are migrated in the same change, from CEM_CSharpExtended's `docs/modules/migration.md`. A
reusable helper goes down a layer, never stays in the command set or the plugin: host-agnostic code to
CEM_CSharpExtended's mirrored namespaces (`XPath`, `XFile`…), Revit host code to `CEM_RevitAPI_Extended`'s X
classes. Procedure page: [csharp-procedure](../../../../../CEM_CSharpExtended/docs/workflows/csharp-procedure.md).

## Hard rules

1. A tool = a `RevitTool` in `server/cem_revit_mcp/tools/<domain>.py` + `commandset/{Commands,Services,Models}/<Domain>/` + a `command.json` entry → [0001](../../../docs/decisions/0001-extend-via-four-part-pattern.md)
2. `RevitTool(name="x")`, `CommandName => "x"` and `command.json` `commandName` are byte-identical; a mismatch fails silently → [0001](../../../docs/decisions/0001-extend-via-four-part-pattern.md)
3. The Command never calls the Revit API; the EventHandler owns the Transaction and signals in `finally` → [0002](../../../docs/decisions/0002-command-raises-external-event.md)
4. Domains from API namespaces; tool prefix == folder == namespace suffix → [0003](../../../docs/decisions/0003-domains-from-api-namespaces.md), [0004](../../../docs/decisions/0004-prefix-equals-folder-equals-namespace.md)
5. mm in/out, `AIResult<T>` with a readable `Message`, skip-and-warn batches, names and enums, idempotent → [0005](../../../docs/decisions/0005-ai-grade-tool-conventions.md)
6. Create methods plus common edits, not parity; the long tail goes to `send_code_to_revit` → [0006](../../../docs/decisions/0006-create-methods-not-full-parity.md)
7. Pick new tools from evidence of `send_code_to_revit` fallbacks, not wishlists; read the traced code in `code\` → [0008](../../../docs/decisions/0008-parent-tools-from-recipe-corpus.md), [0027](../../../docs/decisions/0027-send-code-scripts-traced-to-local-temp.md)
8. Family geometry on the family doc; small tools; no blend/sweep → [0009](../../../docs/decisions/0009-small-composable-family-tools.md), [0010](../../../docs/decisions/0010-no-newblend-use-sloped-extrusions.md)
9. CEM_RibbonUI owns deployment; rebuild it with Revit closed → [0011](../../../docs/decisions/0011-cem-ribbonui-hosts-deployment.md)
10. The code wins over `CEM_RevitMCP.md` (legacy, partly stale) → [doc drift](../../../docs/concepts/doc-drift.md)
11. `send_code_to_revit` writes the exact code to `%TEMP%\Cemengal\RevitMCP\code\` before it runs; the log line points at it (`"<see result.codeFile>"`) with the mode, document, outcome and duration, and a run that outlives its timeout adds a `late` line. No body in the JSONL, no `Recipes\` dump on ACC → [0027](../../../docs/decisions/0027-send-code-scripts-traced-to-local-temp.md) (superseding [0023](../../../docs/decisions/0023-send-code-scripts-not-persisted.md))
12. No CEM_API calls here today (the server talks to Revit only); any future one goes through CEM_CSharpExtended's `Api`, never a route or URL in this repo → root [0023](../../../../../docs/decisions/0023-one-shared-request-layer.md)
13. Nothing writes under ACC or beside the DLL: logs and temporary artefacts go through CEM_CSharpExtended's `CemTempFolder` to `%TEMP%\Cemengal\RevitMCP` (`McpLocalFiles.App`); a new writer goes on the inventory of `server/tests/guards/test_no_acc_writes.py` → [0026](../../../docs/decisions/0026-logs-and-artefacts-in-local-temp.md), root [0031](../../../../../docs/decisions/0031-nothing-writes-under-acc-logs-in-local-temp.md)
14. The socket is authenticated: every request carries the listener's token as `params.auth` (`server/cem_revit_mcp/connection.py` adds it; never bypass it). `SocketService` checks it, in constant time, before `CommandExecutor`, then removes it. Nothing may run a command before that check, and nothing may log, trace or return the token. Log values as `{0}` arguments, never by interpolation: `Logger` escapes every argument (CWE-117). The MCP server runs as the Revit user → [0022](../../../docs/decisions/0022-local-shared-secret-handshake.md)

The step-by-step procedure is in [add a tool](../../../docs/workflows/add-a-tool.md).

## Verify

```bash
cd server && .venv/Scripts/python.exe -m pytest -q    # write the new tool's test first; no build step
# first time: cd server && python -m venv .venv && .venv/Scripts/python.exe -m pip install -e ".[dev]"
```

```powershell
dotnet build commandset\CEM_IAModeler_CommandSet.csproj -c "Debug R24" -p:Platform=x64 -p:DeployRevitAddin=false -p:CemRibbonHostBuild=true
```

Then rebuild CEM_RibbonUI with Revit closed and run the
[smoke test](../../../docs/workflows/smoke-test.md). C# handler logic is Revit-bound: state the TDD
exemption rather than skipping silently. Driving Revit through MCP is not a test.

## Finish (commit-time ingest)

Commit only after the user sends the issue URL. In the **same** commit, ingest the change into
`docs/`: the source page (`sources/issues/<org>-<repo>-<N>.md`, or `sources/commits/<YYYY-MM>.md`)
with every decision, its reason and the rejected alternatives; the affected pages (new tools →
`modules/toolset.md`); `index.md`; and a `log.md` entry. `python ../../tools/wiki/wiki_lint.py .`
must show 0 errors. Message: one line, `FEAT|FIX|REFACTOR - Description. <issue URL>`, no body.
Stage explicit paths; `.claude/` is gitignored (`git add -f`). See
[finish a change](../../../docs/workflows/finish-a-change.md).
