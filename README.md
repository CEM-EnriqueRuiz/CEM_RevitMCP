[![Cover Image](./assets/cover.png?v=2)](https://github.com/mcp-servers-for-revit/mcp-servers-for-revit)

# CEM_RevitMCP

**Connect AI assistants to Autodesk Revit via the Model Context Protocol.**

CEM_RevitMCP enables AI clients like Claude, Cline, and other MCP-compatible tools to read, create, modify, and delete elements in Revit projects. It consists of three components: a Python MCP server (`cem-revit-mcp`, in `server/`) that exposes tools to AI, a C# Revit add-in (`CEM_RevitMCP`) that bridges commands into Revit, and a command set (`CEM_RevitMCP_CommandSet`) that implements the actual Revit API operations.

> [!NOTE]
> This is a fork of the original [revit-mcp](https://github.com/mcp-servers-for-revit/revit-mcp) project with additional tools and functionality improvements.

## Architecture

```mermaid
flowchart LR
    Client["MCP Client<br/>(Claude, Cline, etc.)"]
    Server["MCP Server<br/><code>server/</code>"]
    Plugin["Revit Plugin<br/><code>plugin/</code>"]
    CommandSet["Command Set<br/><code>commandset/</code>"]
    Revit["Revit API"]

    Client <-->|stdio| Server
    Server <-->|TCP socket| Plugin
    Plugin -->|loads| CommandSet
    CommandSet -->|executes| Revit
```

The **MCP Server** (Python, in this fork) translates tool calls from AI clients into socket messages. The **Revit Plugin** (C#) runs inside Revit, listens for those messages, and dispatches them to the **Command Set** (C#), which executes the actual Revit API operations and returns results back up the chain.

## Requirements

- **Python 3.12+** on Windows (for the MCP server)
- **Autodesk Revit 2020 - 2026** (any supported version)

## Quick Start

This fork has no release ZIP. The add-in and the command set reach Revit through CEM_RibbonUI (sibling `CEM_RevitAPI`
repo), which deploys them under `%AppData%\Autodesk\Revit\Addins\<version>\CEM_RibbonUI\`:

```
CEM_RibbonUI/
├── CEM_RevitMCP.dll
├── ...
└── Commands/
    ├── commandRegistry.json   # command.json
    ├── CEM_RevitMCP_CommandSet.dll
    └── ...
```

1. Configure the MCP server in your AI client (see [MCP Server Setup](#mcp-server-setup))
2. In Revit, press **CEM_RevitMCP** in the Cemengal tab (see `CEM_RevitMCP box: workflows/build-and-deploy.md`)

## MCP Server Setup

In this fork the MCP server is the Python package in `server/` (`cem_revit_mcp`, see [server/README.md](server/README.md)).
Install it once into its own venv:

```powershell
cd server
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

**Claude Code** and **Codex** in this repo need nothing more: `.mcp.json` declares three entries (CEMENGAL/CEM_Workspace#21):

| Entry | What it is | Tools |
| ---- | ---- | ---- |
| `cem-revitmcp-default` | `python -m cem_revit_mcp` over stdio, straight to the add-in's socket on `127.0.0.1:8080` with the token the RevitAuth-gated **CEM_RevitMCP** button writes | the 26 read-only tools only |
| `cem-revitmcp-local` | the stdio bridge (`--transport bridge`) to the RevitMCP service on this machine, `http://localhost:7445/revit/mcp`, with the CEM session the add-in's login wrote; that service asks a local CEM_API who you are | your CEM role's tools |
| `cem-revitmcp` | the same bridge to the NES service through the VPN, `https://vpn.cemengal.app/revit/mcp` | your CEM role's tools |

In every mode, press **CEM_RevitMCP** in Revit's Cemengal tab first. `cem-revitmcp-local` also needs a local CEM_API and
the service (`python -m cem_revit_mcp --transport service`) running, and you signed in through the add-in's login
dialog; on plain http the bridge sends your session only to a service your own Windows user runs. Elsewhere, run this
in a **terminal** (not inside Claude Code) for the read-only default:

```powershell
claude mcp add cem-revitmcp-default -- "<checkout>\server\.venv\Scripts\python.exe" -m cem_revit_mcp
```

**Claude Desktop**

Claude Desktop → Settings → Developer → Edit Config → `claude_desktop_config.json`:

```json
{
    "mcpServers": {
        "cem-revitmcp-default": {
            "command": "<checkout>\server\.venv\Scripts\python.exe",
            "args": ["-m", "cem_revit_mcp"]
        }
    }
}
```

Restart Claude Desktop. When you see the hammer icon, the MCP server is connected.

![Claude Desktop connection](./assets/claude.png)

## Supported Tools

The server exposes 125 tools, one `RevitTool` each in `server/cem_revit_mcp/tools/<domain>.py`, and a client sees the
ones its CEM role reaches (lector 26, editor 124, admin 125; the default mode the 26 read-only ones). An MCP client's
`tools/list` gives the current list; [server/README.md](server/README.md) describes the server.

## Testing

The test project uses [Nice3point.TUnit.Revit](https://github.com/Nice3point/RevitUnit) to run integration tests against a live Revit instance. No separate addin installation is required — the framework injects into the running Revit process automatically.

### Prerequisites

- **.NET 10 SDK** — required by Nice3point.Revit.Sdk 6.1.0. Install via `winget install Microsoft.DotNet.SDK.10`
- **Autodesk Revit 2026** (or 2025) — must be installed and licensed on your machine

### Running Tests

1. Open Revit 2026 (or 2025) and wait for it to fully load
2. Run the tests from the command line:

```bash
# For Revit 2026
dotnet test -c Debug.R26 -r win-x64 tests/commandset

# For Revit 2025
dotnet test -c Debug.R25 -r win-x64 tests/commandset
```

> **Note:** The `-r win-x64` flag is required on ARM64 machines because the Revit API assemblies are x64-only.

Alternatively, you can use `dotnet run`:

```bash
cd tests/commandset
dotnet run -c Debug.R26
```

### IDE Support

- **JetBrains Rider** — enable "Testing Platform support" in Settings > Build, Execution, Deployment > Unit Testing > Testing Platform
- **Visual Studio** — tests should be discoverable through the standard Test Explorer

### Test Structure

| Directory | Purpose |
|-----------|---------|
| `tests/commandset/AssemblyInfo.cs` | Global `[assembly: TestExecutor<RevitThreadExecutor>]` registration |
| `tests/commandset/Architecture/` | Tests for level and room creation commands |
| `tests/commandset/DataExtraction/` | Tests for model statistics, room data export, and material quantities |
| `tests/commandset/ColorSplashTests.cs` | Tests for color override functionality |
| `tests/commandset/TagRoomsTests.cs` | Tests for room tagging functionality |

### Writing New Tests

Test classes inherit from `RevitApiTest` and use TUnit's async assertion API:

```csharp
public class MyTests : RevitApiTest
{
    private static Document _doc;

    [Before(HookType.Class)]
    [HookExecutor<RevitThreadExecutor>]
    public static void Setup()
    {
        _doc = Application.NewProjectDocument(UnitSystem.Imperial);
    }

    [After(HookType.Class)]
    [HookExecutor<RevitThreadExecutor>]
    public static void Cleanup()
    {
        _doc?.Close(false);
    }

    [Test]
    public async Task MyTest_Condition_ExpectedResult()
    {
        var elements = new FilteredElementCollector(_doc)
            .WhereElementIsNotElementType()
            .ToElements();

        await Assert.That(elements.Count).IsGreaterThan(0);
    }
}
```

## Development

### MCP Server

```powershell
cd server
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"   # editable: no build step
.venv\Scripts\python.exe -m pytest -q                 # the test suite
.venv\Scripts\python.exe -m cem_revit_mcp             # run it (stdio)
```

### Revit Plugin + Command Set

Open `CEM_RevitMCP.sln` in Visual Studio. The solution contains the plugin (`plugin/CEM_RevitMCP.csproj`) and command set (`commandset/CEM_RevitMCP_CommandSet.csproj`) projects. Build configurations target Revit 2020-2026:

- **Revit 2020-2024**: .NET Framework 4.8 (`Release R20` through `Release R24`)
- **Revit 2025-2026**: .NET 8 (`Release R25`, `Release R26`)

In a Cemengal checkout, CEM_RibbonUI's build stages and deploys both (with Revit closed); a build of either project
alone only compiles (for the command set, pass `-p:CemRibbonHostBuild=true`).

## Project Structure

```
CEM_RevitMCP/
├── CEM_RevitMCP.sln # Combined solution (plugin + commandset + tests)
├── command.json     # Command set manifest
├── server/          # MCP server (Python) - tools exposed to AI clients
├── plugin/          # Revit add-in (C#) - socket bridge inside Revit
├── commandset/      # Command implementations (C#) - Revit API operations
├── tests/           # Integration tests (C#) - TUnit tests against live Revit
├── assets/          # Images for documentation
├── LICENSE
└── README.md
```

## Releasing

This fork has no tag release: Cemengal builds and deploys the plugin and command set through CEM_RibbonUI (sibling
`CEM_RevitAPI` repo; see `CEM_RevitMCP box: workflows/build-and-deploy.md` on the CEM platform), and the MCP server
runs from `server/` (see [server/README.md](server/README.md)).

## Acknowledgements

This project is a fork of the work by the [mcp-servers-for-revit](https://github.com/mcp-servers-for-revit) team. The original repositories:

- [revit-mcp](https://github.com/mcp-servers-for-revit/revit-mcp) - MCP server
- [revit-mcp-plugin](https://github.com/mcp-servers-for-revit/revit-mcp-plugin) - Revit plugin
- [revit-mcp-commandset](https://github.com/mcp-servers-for-revit/revit-mcp-commandset) - Command set

Thank you to the original authors for creating the foundation that this project builds upon.

## License

[MIT](LICENSE)
