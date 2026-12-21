"""Pins how a tool waits for Revit (CEMENGAL/CEM_Workspace#76): what Revit has not started when its call is given up never
runs, as in Civil 3D (its WriteQueue).

The SDK's ExternalEventCommandBase raised the handler's own external event and waited for it, and nothing took a raise
back: R77 saw a write that waited for Revit run as soon as Revit was free, after the person had pressed the button and
closed, and one the agent had been told had timed out run later. So:
1. every command derives from the command set's XExternalEventCommandBase, whose own external event runs its handler
   through an ExternalEventTurn, and whose RaiseAndWaitForCompletion hides the SDK's: nothing else raises or waits;
2. the turn gives a run up when its wait ends (the command's time) or when the connection that brought its call closes,
   and a run given up never runs; what Revit already runs finishes;
3. the add-in hands each call the CancellationToken of its connection, through the thread's data slot both name
   (CommandExecutor.WithClosing): the link's stop, cancelled when it ends; the local socket's gate's.
The turn and WithClosing run in plugin/test_external_event_turn.py, from the built DLLs. The base and the add-in's wiring
run only inside Revit (exempt, 0016): they are pinned here, in their source.
"""

import re

import pytest

from .source import RepoSource as S

BASE = "commandset/Commands/XExternalEventCommandBase.cs"
TURN = "commandset/Utils/ExternalEventTurn.cs"
EXECUTOR = "plugin/Core/CommandExecutor.cs"
ENDPOINT = "plugin/Core/JsonRpcEndpoint.cs"
LINK = "plugin/Core/RevitServiceLink.cs"
SOCKET = "plugin/Core/SocketService.cs"
DERIVES = re.compile(r"\bclass\s+(\w+)\s*:\s*([\w.]+)")


def code(path: str) -> str:
    return S.code(S.read(path))


def commandset() -> dict[str, str]:
    return {S.rel(f): S.code(f.read_text(encoding="utf-8-sig")) for f in S.csharp("commandset")}


class Commands:
    @staticmethod
    def wrong(sources: dict[str, str]) -> list[str]:
        """What raises or waits for Revit other than through the base."""
        wrong = []
        for path, text in sorted(sources.items()):
            for name, parent in DERIVES.findall(text):
                if parent.split(".")[-1] == "ExternalEventCommandBase" and (path, name) != (BASE, "XExternalEventCommandBase"):
                    wrong.append(f"{path}: {name} derives from the SDK's base")
            if path == BASE:
                continue
            if re.search(r"\bExternalEvent\.Create\(|\.Raise\(\)|\bbase\.RaiseAndWaitForCompletion\b|\bEvent\.", text):
                wrong.append(f"{path}: raises an external event of its own")
            if re.search(r"(?<!public bool )\bWaitForCompletion\(", text):
                wrong.append(f"{path}: waits for a handler itself")
        return wrong


def test_every_command_derives_from_the_command_sets_base_and_nothing_else_raises_or_waits():
    sources = commandset()
    assert Commands.wrong(sources) == []
    commands = [name for text in sources.values() for name, parent in DERIVES.findall(text) if parent == "XExternalEventCommandBase"]
    assert len(commands) == 127


@pytest.mark.parametrize(
    "line",
    [
        "public class Qa : ExternalEventCommandBase { }",
        "public class Qa : RevitMCPSDK.API.Base.ExternalEventCommandBase { }",
        "void F() { Event.Raise(); }",
        "void F() { base.RaiseAndWaitForCompletion(1000); }",
        "void F() { Handler.WaitForCompletion(1000); }",
        "void F() { var e = ExternalEvent.Create(h); e.Raise(); }",
    ],
    ids=["sdk-base", "sdk-base-qualified", "sdk-event", "sdk-wait", "handler-wait", "own-event"],
)
def test_the_check_catches_a_command_that_goes_around_the_base(line):
    assert Commands.wrong({**commandset(), "commandset/Commands/Views/Other.cs": line}) != []


def test_the_base_runs_its_handler_through_its_turn_from_its_own_event():
    base = code(BASE)
    assert re.search(r"public\s+abstract\s+class\s+XExternalEventCommandBase\s*:\s*ExternalEventCommandBase\b", base)
    assert re.search(r"_event\s*=\s*ExternalEvent\.Create\(\s*new\s+TurnHandler\(\s*_turn\s*,\s*handler\s*\)\s*\)", base)
    assert re.search(
        r"protected\s+new\s+bool\s+RaiseAndWaitForCompletion\(\s*int\s+timeoutMilliseconds\s*=\s*10000\s*\)\s*=>\s*"
        r"_turn\.RaiseAndWait\(\s*\(\)\s*=>\s*_event\.Raise\(\)\s*,\s*timeoutMilliseconds\s*\)\s*;",
        base,
    )
    assert re.search(r"public\s+void\s+Execute\(\s*UIApplication\s+app\s*\)\s*=>\s*_turn\.Execute\(\s*\(\)\s*=>\s*_handler\.Execute\(\s*app\s*\)\s*\)", base)
    assert len(re.findall(r"\.Raise\(\)", base)) == 1


def test_the_add_in_and_the_command_set_name_the_same_slot():
    slot = re.findall(r'public\s+const\s+string\s+ClosingSlot\s*=\s*("[^"]+")\s*;', code(TURN))
    assert slot and slot == re.findall(r'public\s+const\s+string\s+CallClosingSlot\s*=\s*("[^"]+")\s*;', code(EXECUTOR))


def test_the_executor_hands_each_command_its_connections_closing_and_takes_it_back():
    executor = code(EXECUTOR)
    assert re.search(r"public\s+string\s+ExecuteCommand\(\s*JsonRPCRequest\s+request\s*,\s*CancellationToken\s+closing\s*=\s*default\s*\)", executor)
    assert re.findall(r"\bcommand\.Execute\([^;]*;", executor) == [
        "command.Execute(paramsObject, request.Id));"
    ]
    assert re.search(r"object\s+result\s*=\s*WithClosing\(\s*closing\s*,\s*\(\)\s*=>\s*command\.Execute\(\s*paramsObject\s*,\s*request\.Id\s*\)\s*\)\s*;", executor)


def test_the_link_hands_its_stop_and_the_socket_its_own_token_to_the_dispatch():
    assert re.search(
        r"protected\s+string\s+Dispatch\(\s*string\s+requestJson\s*,\s*CancellationToken\s+closing\s*\)[\s\S]*?"
        r"_commandExecutor\.ExecuteCommand\(\s*request\s*,\s*closing\s*\)",
        code(ENDPOINT),
    )
    assert re.search(
        r"private\s+Task<string>\s+RunAsync\(\s*string\s+request\s*,\s*CancellationToken\s+stop\s*\)\s*=>\s*"
        r"Task\.FromResult\(\s*Dispatch\(\s*request\s*,\s*stop\s*\)\s*\)",
        code(LINK),
    )
    assert re.search(r"\(\s*request\s*,\s*stop\s*\)\s*=>\s*Task\.FromResult\(\s*Dispatch\(\s*request\s*,\s*stop\s*\)\s*\)", code(SOCKET))
