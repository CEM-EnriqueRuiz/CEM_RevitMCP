"""What a tool's write does when its call is given up before Revit starts it (CEMENGAL/CEM_Workspace#76): it never runs.

R77 saw it run anyway: a write waiting for Revit when the person pressed the button and closed ran as soon as Revit was
free, and the agent never knew; one the agent had been told had timed out ran later. Civil 3D gave up its own (its
WriteQueue). Here every command waits through the command set's ExternalEventTurn (XExternalEventCommandBase, pinned in
guards/test_external_event_pins.py), with the closing of the connection that brought its call, which the add-in's
CommandExecutor.WithClosing hands it. fixtures/external-event-turn.ps1 runs the built DLLs of both, a write made as the
base makes one, and "Revit is free" as a call that runs the turn, as Revit runs the external event; the idea of R77's
probe, not its files. Both DLLs are built from the current source when they are missing or stale (conftest.py), never
deploying.
"""

import json
import subprocess

import pytest

from ..paths import FIXTURES, REPO
from .conftest import COMMAND_SET_DLL
from .test_runtime import DLL

SOURCES = ["plugin/Core/CommandExecutor.cs", "commandset/Utils/ExternalEventTurn.cs"]
NOT_RUN_CLOSED = "not run: Not run: the connection that brought this call closed before Revit started it."
NOT_RUN_NEWER = "not run: Not run: a newer call of the same tool took its place before Revit started it."
TIMED_OUT = "error: TimeoutException: qa: timed out"

pytestmark = pytest.mark.usefixtures("built_plugin", "built_command_set")


@pytest.fixture(scope="module")
def turns():
    ps = subprocess.run(
        [
            "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(FIXTURES / "external-event-turn.ps1"),
            "-Plugin", str(DLL), "-CommandSet", str(COMMAND_SET_DLL),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    lines = ps.stdout.strip().splitlines()
    assert lines and lines[-1].startswith("{"), ps.stdout + ps.stderr
    return json.loads(lines[-1])


def test_the_dlls_are_built_from_the_current_source():
    assert [f for f in SOURCES[:1] if (REPO / f).stat().st_mtime > DLL.stat().st_mtime] == []
    assert [f for f in SOURCES[1:] if (REPO / f).stat().st_mtime > COMMAND_SET_DLL.stat().st_mtime] == []


def test_a_write_revit_runs_while_its_call_waits_answers_its_call(turns):
    assert turns["control"] == {"answer": "ok: wrote control", "raises": 1, "ran": ["wrote control"]}


def test_closing_ends_a_waiting_call_at_once_and_its_write_never_runs(turns):
    closed = turns["closedWhileWaiting"]
    assert closed["answer"] == NOT_RUN_CLOSED
    assert closed["tookMs"] < 2000
    assert (closed["raises"], closed["ran"]) == (1, [])


def test_a_write_whose_call_timed_out_before_revit_started_it_never_runs(turns):
    assert turns["timedOutWaiting"] == {"answer": TIMED_OUT, "raises": 1, "ran": []}


def test_a_call_closed_before_it_is_sent_raises_nothing(turns):
    assert turns["closedBefore"] == {"answer": NOT_RUN_CLOSED, "raises": 0, "ran": []}


def test_what_revit_already_runs_when_the_link_closes_finishes_and_its_call_waits_for_it(turns):
    assert turns["closedWhileRunning"] == {"early": None, "answer": "ok: wrote corriendo", "raises": 1, "ran": ["wrote corriendo"]}


def test_what_revit_already_runs_when_the_time_runs_out_finishes_after_its_call_is_told(turns):
    assert turns["timedOutRunning"] == {"answer": TIMED_OUT, "ranBefore": [], "raises": 1, "ran": ["wrote larga"]}


def test_after_a_call_that_timed_out_revit_runs_only_the_newer_one_once(turns):
    assert turns["newerAfterTimeout"] == {"old": TIMED_OUT, "answer": "ok: wrote nueva", "raises": 2, "ran": ["wrote nueva"]}


def test_an_older_call_not_started_gives_way_to_a_newer_one_of_the_same_tool_and_says_so(turns):
    assert turns["newerAtOnce"] == {"first": NOT_RUN_NEWER, "answer": "ok: wrote segunda", "raises": 2, "ran": ["wrote segunda"]}


def test_the_add_in_hands_the_closing_to_the_command_only_while_it_runs(turns):
    assert turns["slot"] == {
        "before": False, "outer": True, "inner": True, "outerAgain": True, "after": False, "afterThrow": False,
        "names": ["CEM_RevitMCP.CallClosing", "CEM_RevitMCP.CallClosing"],
    }
