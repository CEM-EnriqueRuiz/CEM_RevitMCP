"""Pins the modelling agent's fixes (2026-11-01) in the C# source, which runs only inside Revit (exempt, 0016).

1. family_open_session leaves the opened .rfa as the ACTIVE document, which the family_* editor tools act on
   (CEM_RevitMCP box: modules/family-editing.md); family_save_session re-activates the project before it closes the
   family.
2. send_code_to_revit traces the exact code it runs to %TEMP%\\Cemengal\\RevitMCP\\code, and logs a snippet that ends
   after the timeout as a late completion (CEM_RevitMCP box: decisions/0027-send-code-scripts-traced-to-local-temp.md).
3. export_view_image applies the detail level only for the export, in a transaction group that is always rolled back,
   writes under images\\, and is tagged read in command.json (CEM_RevitMCP box: modules/toolset.md).
Ported from the TS guards/modeller-pins.test.ts, pin for pin. The skills' counts moved to test_command_registry.py,
which counts the Python server's tools.
"""

import json
import re

from cem_revit_mcp.tools import ALL_TOOLS

from .source import RepoSource as S

SESSION = "commandset/Services/Family/FamilySessionEventHandlers.cs"
SEND_CODE_COMMAND = "commandset/Commands/ExecuteDynamicCode/ExecuteCodeCommand.cs"
SEND_CODE_HANDLER = "commandset/Commands/ExecuteDynamicCode/ExecuteCodeEventHandler.cs"
EXPORT_COMMAND = "commandset/Commands/Views/ExportViewImageCommand.cs"
EXPORT_HANDLER = "commandset/Services/Views/ExportViewImageEventHandler.cs"
TOOLS = {tool.name: tool for tool in ALL_TOOLS}


def code(path: str) -> str:
    return S.code(S.read(path))


def search(pattern: str, text: str) -> bool:
    return re.search(pattern, text) is not None


def open_handler() -> str:
    return S.between(code(SESSION), "class FamilyOpenSessionEventHandler", "class FamilySaveSessionEventHandler")


# family_open_session activates the family it opens


def test_the_open_handler_activates_the_family_document_it_resolved():
    assert search(r"famDoc\s*=\s*FamilySessionHelpers\.Activate\(\s*uiApp,\s*famDoc,", open_handler())


def test_activation_goes_through_open_and_activate_document_saving_a_pathless_document_to_families_first():
    activate = S.between(code(SESSION), "public static Document Activate(", "public static ")
    assert search(
        r"string\.IsNullOrEmpty\(famDoc\.PathName\)[\s\S]*?NewFamilyCopyPath\(famDoc\.Title\)[\s\S]*?famDoc\.SaveAs\([\s\S]*?OverwriteExistingFile = false[\s\S]*?OpenAndActivateDocument\(famDoc\.PathName\)",
        activate,
    )


def test_family_save_session_re_activates_the_project_before_closing_the_family():
    save = S.between(code(SESSION), "class FamilySaveSessionEventHandler")
    assert search(r"OpenAndActivateDocument\(projectDoc\.PathName\)[\s\S]*?famDoc\.Close\(false\)", save)


# send_code_to_revit traces what it runs


def test_the_command_writes_the_exact_code_to_code_before_it_raises_the_event():
    assert search(
        r"CemTempFolder\.NewArtifactFile\(\s*McpLocalFiles\.App,\s*\"code\",[\s\S]*?File\.WriteAllText\(\s*codeFile,\s*code\b[\s\S]*?RaiseAndWaitForCompletion\(",
        code(SEND_CODE_COMMAND),
    )


def test_a_timed_out_call_abandons_its_run():
    assert search(r"RaiseAndWaitForCompletion\(\s*\w+\s*\)\s*\|\|\s*!\s*run\.TryAbandon\(\)", code(SEND_CODE_COMMAND))


def test_the_result_carries_the_code_file_mode_document_outcome_and_duration():
    handler = code(SEND_CODE_HANDLER)
    for key in ("codeFile", "transactionMode", "documentTitle", "isFamilyDocument", "outcome", "durationMs"):
        assert f'[JsonProperty("{key}")]' in handler, key
    for outcome in ("ok", "error", "rolledBack"):
        assert f'"{outcome}"' in handler, outcome


def test_an_auto_mode_commit_that_revit_rolls_back_is_reported_as_rolled_back():
    assert search(r"transaction\.Commit\(\)\s*!=\s*TransactionStatus\.Committed", code(SEND_CODE_HANDLER))


def test_a_snippet_that_ends_after_the_timeout_appends_its_own_late_completion_line():
    handler = code(SEND_CODE_HANDLER)
    assert search(r"CemTempFolder\.AppendLog\(\s*McpLocalFiles\.App,\s*\"actions\",[\s\S]*?\"\.jsonl\"\s*\)", handler)
    assert '["late"] = true' in handler


def test_waiting_never_resets_the_completion_signal():
    assert not search(r"\.Reset\(\)", S.between(code(SEND_CODE_HANDLER), "public bool WaitForCompletion(", "}"))


def test_the_action_log_points_at_the_code_file_instead_of_logging_the_body():
    assert '"<see result.codeFile>"' in code("plugin/Utils/ActionLogger.cs")


# export_view_image


def test_the_command_the_python_tool_and_command_json_share_the_name():
    assert 'CommandName => "export_view_image"' in code(EXPORT_COMMAND)
    assert "export_view_image" in TOOLS
    assert "export_view_image" in [c["commandName"] for c in json.loads(S.read("command.json"))["commands"]]


def test_applies_the_detail_level_in_a_transaction_group_that_is_always_rolled_back():
    handler = code(EXPORT_HANDLER)
    assert search(r"new TransactionGroup\(", handler)
    assert search(r"finally\s*\{\s*group\.RollBack\(\);", handler)
    assert not search(r"\.Assimilate\(|group\.Commit\(", handler)


def test_writes_a_new_file_under_images_never_an_existing_one():
    assert search(r"CemTempFolder\.NewArtifactFile\(\s*McpLocalFiles\.App,\s*\"images\",", code(EXPORT_HANDLER))


def test_is_tagged_read_in_command_json_and_every_access_tag_is_read_or_write():
    commands = json.loads(S.read("command.json"))["commands"]
    assert next(c for c in commands if c["commandName"] == "export_view_image").get("access") == "read"
    assert [c["commandName"] for c in commands if "access" in c and c["access"] not in ("read", "write")] == []


# The fix batch after the QA and security quick reviews (2026-11-01): family sessions


def test_qa2_a_family_opened_by_name_is_resolved_against_the_host_not_the_active_document():
    opened = open_handler()
    assert search(r"var host = FamilySessionHelpers\.ResolveHost\(\s*uiApp,\s*Request\.HostDocument\s*\)", opened)
    assert search(r"new FilteredElementCollector\(host\)", opened)
    assert search(r"host\.EditFamily\(", opened)
    assert not search(r"doc\.EditFamily\(|new FilteredElementCollector\(doc\)", opened)


def test_qa2_the_default_host_is_an_open_non_linked_project_an_explicit_host_document_wins():
    helpers = S.between(code(SESSION), "internal static class FamilySessionHelpers", "class FamilyOpenSessionEventHandler")
    assert search(r"!d\.IsFamilyDocument && !d\.IsLinked", helpers)
    assert search(r"IsNullOrWhiteSpace\(hostTitle\)[\s\S]*?FindProjectDoc\(", S.between(helpers, "public static Document ResolveHost("))


def test_qa7_with_no_host_document_the_active_project_wins_over_the_first_project_in_application_documents():
    resolve = S.between(code(SESSION), "public static Document ResolveHost(", "public static string NewFamilyCopyPath(")
    assert search(
        r"IsNullOrWhiteSpace\(hostTitle\)\)\s*\{\s*var active = uiApp\.ActiveUIDocument\?\.Document;\s*if \(active != null && !active\.IsFamilyDocument\) return active;\s*return FindProjectDoc\(app\) \?\? active;",
        resolve,
    )


def test_qa7_the_tool_description_gives_the_default_host_order():
    tool = TOOLS["family_open_session"]
    order = "the active document if it is a project, else the open project, else the active document"
    assert order in tool.description
    assert order in json.dumps(tool.input_schema)


def test_qa5_a_pathless_familys_temp_copy_never_overwrites():
    session = code(SESSION)
    assert not search(r"OverwriteExistingFile\s*=\s*true", session)
    assert search(
        r"CemTempFolder\.NewArtifactFile\(\s*McpLocalFiles\.App,\s*\"Families\",",
        S.between(session, "public static string NewFamilyCopyPath("),
    )
    assert len(re.findall(r"NewFamilyCopyPath\(", session)) >= 3  # defined, open, save


def test_a_family_opened_by_path_reuses_an_open_document_only_when_it_is_the_same_file():
    assert search(r"FamilySessionHelpers\.FindOpenFamilyByPath\(\s*app,\s*Request\.FamilyPath\s*\)", open_handler())
    assert search(r"Path\.GetFullPath\(d\.PathName\)", S.between(code(SESSION), "public static Document FindOpenFamilyByPath("))


# The review fix batch: export_view_image


def test_qa3_waiting_never_resets_the_completion_signal_the_command_resets_it_before_raising():
    handler = code(EXPORT_HANDLER)
    assert not search(r"\.Reset\(\)", S.between(handler, "public bool WaitForCompletion(", "}"))
    assert search(r"set\s*\{\s*_request = value;\s*_resetEvent\.Reset\(\);", handler)


def test_sec2_an_unsafe_view_name_is_replaced_inside_the_group_and_the_file_must_stay_in_images():
    handler = code(EXPORT_HANDLER)
    assert search(
        r"group\.Start\(\);[\s\S]*?MakeExportNameSafe\(view[\s\S]*?ImageExportOptions\.GetFileName\(doc,\s*view\.Id\)[\s\S]*?IsDirectlyIn\([\s\S]*?doc\.ExportImage\(options\)",
        handler,
    )
    assert search(r"Path\.GetFullPath[\s\S]*?Path\.GetDirectoryName", S.between(handler, "private static bool IsDirectlyIn("))


def test_qa6_the_detail_level_and_the_safe_name_change_only_inside_the_always_rolled_back_group():
    handler = code(EXPORT_HANDLER)
    group = S.between(handler, "group.Start();", "finally { group.RollBack(); }")
    assert search(r"ApplyDetailLevel\(", group)
    assert search(r"MakeExportNameSafe\(", group)
    outside = handler.replace(group, "", 1)
    assert len(re.findall(r"ApplyDetailLevel\(", outside)) == 1  # only its definition
    assert len(re.findall(r"MakeExportNameSafe\(", outside)) == 1
    assert search(r"\.DetailLevel = level", S.between(handler, "private void ApplyDetailLevel("))
    # The result DTO's res.DetailLevel is not the view.
    assert len(re.findall(r"(?<!res)\.DetailLevel\s*=(?!=)", handler)) == 1


# The review fix batch: send_code_to_revit


def test_sec6_the_trace_id_is_generated_here_never_taken_from_the_caller():
    command = code(SEND_CODE_COMMAND)
    assert search(r"string runId = Guid\.NewGuid\(\)\.ToString\(\"N\"\)", command)
    assert search(r"TraceCode\(code,\s*runId\)", command)
    assert not search(r"parameters\[\"(runId|id|codeFile|requestId)\"\]", command)
    assert not search(r"requestId", S.between(command, "private static string TraceCode(", "public override object Execute("))


def test_0027_a_run_abandoned_before_it_started_gets_its_never_ran_line_even_when_a_newer_call_replaces_it():
    handler = code(SEND_CODE_HANDLER)
    assert search(
        r"previous\.TryClaimNeverRan\(\)[\s\S]*?LogLateCompletion\(previous,",
        S.between(handler, "public ExecutionRun SetExecutionParameters(", "public bool WaitForCompletion("),
    )
    assert search(r"run\.TryClaimNeverRan\(\)", S.between(handler, "public void Execute(", "var info = run.Result;"))
    assert search(r"_started \|\| !_abandoned \|\| _neverRanClaimed", S.between(handler, "public bool TryClaimNeverRan("))


# SEC-8 consumer follow-up (2026-11-01): no write through a junction or link below the temp folder

LOCAL = "commandset/Utils/McpLocalFiles.cs"
SHARED = "commandset/Services/Core/CreateSharedParameterEventHandler.cs"


def test_mcp_local_files_tells_a_reparse_point_by_its_attributes_and_refuses_it():
    local = code(LOCAL)
    assert search(r"FileAttributes\.ReparsePoint", S.between(local, "public static bool IsReparsePoint("))
    assert search(
        r"IsReparsePoint\(path\)\)\s*throw new CemTempFolderUnsafeException\(path\)",
        S.between(local, "public static void RefuseReparsePoint("),
    )


def test_new_family_copy_path_checks_the_copy_folder_before_and_after_creating_it_and_the_file():
    copy = S.between(code(SESSION), "public static string NewFamilyCopyPath(", "private static void RemoveEmptyCopyFolders(")
    assert search(
        r"McpLocalFiles\.RefuseReparsePoint\(folder\);\s*System\.IO\.Directory\.CreateDirectory\(folder\);\s*McpLocalFiles\.RefuseReparsePoint\(folder,\s*file\);",
        copy,
    )


def test_activate_turns_a_refusal_into_a_clear_error_before_anything_is_saved():
    activate = S.between(code(SESSION), "public static Document Activate(", "public static string FileName(")
    assert search(r"catch \(CemTempFolderUnsafeException ex\)\s*\{\s*throw new InvalidOperationException\(", activate)
    assert search(r"try\s*\{\s*path = NewFamilyCopyPath\(famDoc\.Title\);\s*\}", activate)


def test_the_fixed_shared_parameter_file_is_refused_when_it_or_its_folder_is_a_reparse_point():
    assert search(
        r"McpLocalFiles\.RefuseReparsePoint\(folder,\s*tempPath\);\s*if \(!File\.Exists\(tempPath\)\)\s*File\.WriteAllText\(tempPath, string\.Empty\);\s*McpLocalFiles\.RefuseReparsePoint\(folder,\s*tempPath\);",
        code(SHARED),
    )
