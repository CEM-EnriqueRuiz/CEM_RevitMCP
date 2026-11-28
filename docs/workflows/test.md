---
title: Run the tests
type: workflow
updated: 2026-11-28
sources: [server/pyproject.toml, server/tests/TESTS.md, server/tests/guards/test_no_acc_writes.py, server/tests/plugin/test_runtime.py, tests/commandset/CEM_IAModeler_Test.csproj]
related: [../modules/tests.md, ../decisions/0028-python-mcp-server.md, smoke-test.md]
tags: [testing, tdd]
---

# Run the tests

## Fast loop (always run)

```powershell
cd server
.venv\Scripts\python.exe -m pytest -q
# first time: python -m venv .venv; .venv\Scripts\python.exe -m pip install -e ".[dev]"
```

From the Cemengal root, `.\.claude\run-tests.ps1 -Repos revitmcp` (the root owns its command line).

## TDD here

- New tool → write its schema test first in `server/tests/tools/` ([add a tool](add-a-tool.md) step 1).
- The parity fixtures freeze the TS server's 125 tools. `test_tools_list_parity.py` compares the whole name set, so
  the first new tool must also teach it to check the TS tools as a subset; that change goes with that tool.
- The socket client is tested for real against a fake plugin (`tests/connection/fake_revit.py`), not mocked.
- C# EventHandler logic needs a live `Document`. That is the stated TDD exemption ("Revit-bound").
  Say so in your report rather than skipping silently.
- **Plugin code that never touches Revit runs for real:** `tests/plugin/test_runtime.py` loads the built
  `plugin\bin\Debug\2024\CEM_IAModeler.dll` into Windows PowerShell (the Logger's escaping, the token write under
  readers, [0022](../decisions/0022-local-shared-secret-handshake.md)). Build plugin Debug R24 first: the test skips
  without the DLL and fails when it is older than its sources.
- **Where C# and the server write is pinned:** `tests/guards/test_no_acc_writes.py` reads the plugin, command-set
  and server source and fails when anything writes under ACC, beside the DLL, to the raw `%TEMP%` or the Desktop,
  or when a file not on its inventory writes at all ([0026](../decisions/0026-logs-and-artefacts-in-local-temp.md)).

## Integration tier (manual, needs licensed Revit)

`tests/commandset/` (`Nice3point.TUnit.Revit`, upstream). Run it from the IDE or test runner with
Revit available. It is not part of the fast loop or `run-tests.ps1`.

## Not a test

Driving Revit through the `cem-revitmcp-local` MCP server while developing is useful, but it is not
coverage. Report "what I drove" and "what is asserted" as separate claims. Never put MCP calls in a
test project. The [smoke test](smoke-test.md) is a manual end-to-end check.

## Never ship tests

The wheel packages only `cem_revit_mcp` (`[tool.hatch.build.targets.wheel] packages`); `tests/`, `TESTS.md` and
the fixtures stay out.
