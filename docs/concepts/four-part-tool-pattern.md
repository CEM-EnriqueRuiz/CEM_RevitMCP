---
title: The four-part tool pattern
type: concept
updated: 2026-11-27
sources: [CEM_RevitMCP.md, commandset/Commands/Struct/StructCommands.cs, server/cem_revit_mcp/tools/__init__.py, command.json]
related: [../decisions/0001-extend-via-four-part-pattern.md, ../workflows/add-a-tool.md, threading-and-external-events.md]
tags: [tools, architecture]
---

# The four-part tool pattern

> **Since [0028](../decisions/0028-python-mcp-server.md)** (2026-11-27): The server part is a `RevitTool` in `server/cem_revit_mcp/tools/<domain>.py`, listed statically
> in `ALL_TOOLS`; it was a TS file found by a `register.ts` folder scan ([add a tool](../workflows/add-a-tool.md)).

One MCP tool spans both projects. A single command-name string ties them together.

```
server/cem_revit_mcp/tools/<domain>.py   RevitTool(name="my_command", description, input_schema, failure, params)
                                         → RevitConnection.send_command("my_command", params)
        │  TCP JSON-RPC, 127.0.0.1:8080 (loopback only, 0021)
        ▼
commandset/Commands/<Domain>/MyCommand.cs     : ExternalEventCommandBase — parse JObject, raise event, wait
commandset/Services/<Domain>/MyEventHandler.cs: IExternalEventHandler   — Revit work on the UI thread
commandset/Models/<Domain>/MyModels.cs        : request/result DTOs ([JsonProperty])
        │  registered in
        ▼
command.json  →  { "commandName": "my_command", "description": "…", "assemblyPath": "CEM_IAModeler_CommandSet.dll" }
```

**Three names must match byte-for-byte:** the tool's `name="my_command"`,
`CommandName => "my_command"` and `command.json`'s `commandName`
([0001](../decisions/0001-extend-via-four-part-pattern.md)).

## Registration is asymmetric

- **Server side: automatic.** Each domain module's `TOOLS` joins `ALL_TOOLS`
  (`server/cem_revit_mcp/tools/__init__.py`); add the tool to its domain's `TOOLS` and there is no other list to
  edit. `test_command_registry.py` fails when a tool and a `command.json` entry do not match.
- **C# side: hand-maintained.** `command.json` lists every command. At startup,
  `plugin/Core/CommandManager.LoadCommands` loads the assembly named in `assemblyPath` (relative to
  the plugin's `Commands` directory), reflects over every non-abstract `IRevitCommand`, instantiates
  each one (with a `UIApplication` constructor if it has one), and registers the one whose
  `CommandName` equals the config entry.

```bash
grep -c '"commandName"' command.json           # the real count (127)
grep -o '"commandName"[^,]*' command.json      # the list
```

## Canonical Command (compact Cemengal style)

From `commandset/Commands/Struct/StructCommands.cs` and `Commands/ParentTools/`:

```csharp
public class MyCommand : ExternalEventCommandBase
{
    private MyEventHandler H => (MyEventHandler)Handler;
    public override string CommandName => "my_command";
    public MyCommand(UIApplication u) : base(new MyEventHandler(), u) { }
    public override object Execute(JObject p, string r)
    {
        var d = p?.ToObject<MyRequest>();
        if (d == null) throw new ArgumentException("body required");
        H.Request = d;
        if (RaiseAndWaitForCompletion(20000)) return H.Result;   // ms; 60–300 s for heavy/geometry ops
        throw new TimeoutException("my_command timed out");
    }
}
```

Upstream commands use an older, more verbose style: a `data` array, `SetParameters(...)` and
`WaitForCompletion(...)`. Both styles work; new Cemengal tools use the compact one.

## EventHandler

`IExternalEventHandler, IWaitableExternalEventHandler`. It owns its own `Transaction`, returns
`AIResult<T>` with a rich `Message`, never hard-fails a batch, and signals `_resetEvent.Set()` in
`finally`. See [threading and external events](threading-and-external-events.md) and
[AI-grade conventions](ai-grade-conventions.md).

## Python tool

The JSON Schema mirrors the C# DTO field for field, and every field has a `description`. `Params` maps the
arguments to the command's params. A tool with its own behaviour subclasses `RevitTool`; to return an image, its
`content` returns an MCP `ImageContent` block with base64 data and `image/png` (see `TakeScreenshotTool` in
`server/cem_revit_mcp/tools/core.py`).
