"""Root decision 0031 (CEM_RevitMCP box: decisions/0026-logs-and-artefacts-in-local-temp.md): nothing of ours
writes under ACC or next to its own code.

On colleagues' machines the plugin loads from the ACC menu, so a write beside it, or into a hard-coded ACCDocs path, is
synced to the whole team. Logs and temporary artefacts go to %TEMP%\\Cemengal\\RevitMCP through CEM_CSharpExtended's
CemTempFolder, which prunes itself. The C# runs only inside Revit (exempt, 0016), so this guard reads its source:
every file write in plugin/ and commandset/ is inventoried here. The Python MCP server is held to the same rule: its
one write is the HTTP transport's bearer token, under %LOCALAPPDATA%\\Cemengal\\RevitMCP. Ported from the TS
guards/no-acc-writes.test.ts, with the Node-server pins turned into Python-server pins.
"""

import re

from ..paths import REPO
from .source import RepoSource as S

CSHARP = S.csharp("plugin", "commandset")
PROJECTS = S.files("plugin", (".csproj", ".props", ".targets")) + S.files("commandset", (".csproj", ".props", ".targets"))
# The Python server's own package. The shared service core is installed beside it (CEMENGAL/CEM_Workspace#68) and held to
# the same rule in its own repo (CEM_PythonExtended/software_mcp/tests/guards/test_core_writes_nothing.py).
PYTHON = S.files("server/cem_revit_mcp", (".py",))

# A file write: create, append, copy, move, replace or delete a file or folder, a Revit save, or pointing Revit at a
# shared parameter file it will write. Bitmap.Save(stream, ...) has arguments and is not matched.
WRITE_API = re.compile(
    r"\bFile\.(WriteAll\w*|AppendAll\w*|AppendText|Create\w*|Copy|Move|Replace|Delete|Open(?!Read))\s*\(|new\s+(StreamWriter|FileStream)\s*\(|\bDirectory\.(CreateDirectory|Move|Delete)\s*\(|\.SaveAs\s*\(|\.Save\s*\(\s*\)|SharedParametersFilename\s*=(?!=)"
)
# A path derived from where this code was loaded: the add-in folder, which is the ACC menu for colleagues.
OWN_FOLDER = re.compile(r"\.Assembly\.Location|GetExecutingAssembly\(\)\.Location|\.CodeBase\b|AppDomain\.CurrentDomain\.BaseDirectory|\bPathManager\.")
ACC_PATH = re.compile(r"ACCDocs[\\/]|05-CEMAIModeler|C:\\{1,2}DC\\{1,2}", re.I)

# Every C# file allowed to write, and why. Each writes only a path CemTempFolder gave it, or the user's own file.
WRITERS = {
    "commandset/Services/AnnotationComponents/TakeScreenshotEventHandler.cs": "take_screenshot's PNG copy, Screenshots kind",
    "commandset/Services/Core/CoreParamQueryEventHandlers.cs": "create_project_parameter's one-call shared parameter file",
    "commandset/Services/Core/CreateSharedParameterEventHandler.cs": "the fallback shared parameter file Revit keeps for the session",
    "commandset/Services/Family/FamilySessionEventHandlers.cs": "family_save_session: in place on the user's own path, else a copy in Families; family_open_session: a pathless family to Families, to activate it",
    "commandset/Commands/ExecuteDynamicCode/ExecuteCodeCommand.cs": "send_code_to_revit's exact code, code kind (0027)",
    "commandset/Services/Views/ExportViewImageEventHandler.cs": "export_view_image's PNG, images kind (Revit's export renamed to the new artefact name)",
}

# The secrets are not temporary artefacts: the socket's token (decision 0022), the service session
# (CEMENGAL/CEM_Workspace#21) and the remembered «Servicio» (#47) go to %LOCALAPPDATA%\Cemengal\RevitMCP, local and per
# user like %TEMP%, but never pruned while Revit runs, and ACL'd to the user and SYSTEM. Since CEMENGAL/CEM_Workspace#68
# no file of the add-in writes them: CEM_CSharpExtended's CemProtectedFolder does, under the folder the add-in names
# (SECRET_FOLDER, below), and is tested there. So the add-in itself has no writer left outside CemTempFolder.
SECRET_FOLDER = "plugin/Core/RevitServiceLink.cs"

# A file write in Python: open for writing, pathlib's writers, os/shutil/tempfile file operations, a log file handler.
PYTHON_WRITE_API = re.compile(
    r"\bopen\(([^,)]*,\s*)?(mode\s*=\s*)?[\"'][rbt]*[wax+]|\bos\.open\(|\.write_(text|bytes)\(|\bos\.(replace|rename|remove|unlink|makedirs|mkdir|rmdir)\(|\bshutil\.|\btempfile\.|\.(mkdir|touch|unlink|rmdir)\(|GENERIC_WRITE|\bwin32file\.|FileHandler|basicConfig\([^)]*filename"
)
# The Python server's only writer: the HTTP transport's bearer token, a secret like 0022's, ACL'd the same way.
PYTHON_WRITERS = {
    "server/cem_revit_mcp/http_token.py": "the HTTP transport's bearer token, %LOCALAPPDATA%\\Cemengal\\RevitMCP\\mcp-http-token",
}


def csharp_code(path) -> str:
    return S.code(path.read_text(encoding="utf-8-sig"))


def python_code(path) -> str:
    return S.python_code(path.read_text(encoding="utf-8"))


# 0031: no write under ACC


def test_no_source_or_project_file_holds_an_acc_path():
    offenders = [S.rel(f) for f in CSHARP + PROJECTS if ACC_PATH.search(csharp_code(f))]
    offenders += [S.rel(f) for f in PYTHON if ACC_PATH.search(python_code(f))]
    assert offenders == []


def test_nothing_writes_to_the_raw_temp_folder_the_desktop_or_documents_which_nothing_prunes():
    unpruned = re.compile(r"\bGetTemp(Path|FileName)\s*\(|SpecialFolder\.(Desktop|DesktopDirectory|MyDocuments|Personal)\b")
    assert [S.rel(f) for f in CSHARP if unpruned.search(csharp_code(f))] == []
    python_unpruned = re.compile(r"gettempdir|mkstemp|mkdtemp|\"TEMP\"|'TEMP'|\"TMP\"|Desktop|Documents|expanduser")
    assert [S.rel(f) for f in PYTHON if python_unpruned.search(python_code(f))] == []


def test_the_python_server_writes_only_its_inventoried_file():
    assert PYTHON, "the Python server's source was not found"
    writers = sorted(S.rel(f) for f in PYTHON if PYTHON_WRITE_API.search(python_code(f)))
    assert writers == sorted(PYTHON_WRITERS)


def test_the_python_server_never_derives_a_path_from_its_own_location():
    assert [S.rel(f) for f in PYTHON if re.search(r"__file__|sys\.argv\[0\]|sys\.executable|site-packages", python_code(f))] == []


def test_the_http_token_writer_writes_only_under_localappdata_cemengal_revitmcp():
    for path in PYTHON_WRITERS:
        text = S.python_code(S.read(path))
        assert re.search(r"LOCALAPPDATA[\s\S]*?\"Cemengal\"[\s\S]*?\"RevitMCP\"", text), path
        assert not re.search(r"gettempdir|ACCDocs|__file__", text), path


# 0031: no write beside the DLL


def test_no_file_that_derives_a_path_from_the_add_in_folder_writes_a_file():
    assert [S.rel(f) for f in CSHARP if OWN_FOLDER.search(csharp_code(f)) and WRITE_API.search(csharp_code(f))] == []


def test_path_manager_only_computes_paths():
    path_manager = S.code(S.read("plugin/Utils/PathManager.cs"))
    assert not WRITE_API.search(path_manager)
    assert not re.search(r"GetLogsDirectoryPath|createIfNotExists", path_manager)


def test_a_missing_registry_loads_an_empty_configuration_instead_of_being_created():
    assert re.search(r"Config\s*=\s*new FrameworkConfig\(\)", S.code(S.read("plugin/Configuration/ConfigurationManager.cs")))


def test_the_command_set_settings_page_is_read_only():
    page = S.code(S.read("plugin/UI/CommandSetSettingsPage.xaml.cs"))
    assert not WRITE_API.search(page)
    assert not re.search(r"JsonConvert\.Serialize", page)


# 0031: every write goes through CemTempFolder


def test_only_the_inventoried_files_write_and_each_takes_its_path_from_cem_temp_folder():
    writers = sorted(S.rel(f) for f in CSHARP if WRITE_API.search(csharp_code(f)))
    assert writers == sorted(WRITERS)
    for path in WRITERS:
        assert re.search(r"CemTempFolder\.(NewArtifactFile|ArtifactFolder)\(\s*McpLocalFiles\.App,", S.code(S.read(path))), path


def test_the_secrets_folder_is_the_librarys_under_localappdata_cemengal_revitmcp():
    # The folder's name is the add-in's one constant, the same as its %TEMP% folder's; the root (%LOCALAPPDATA%\Cemengal)
    # is the library's, read in the sibling repo.
    assert re.search(r"App = new CemServiceApp\(McpLocalFiles\.App,", S.code(S.read(SECRET_FOLDER)))
    users = sorted(S.rel(f) for f in CSHARP if re.search(r"new CemProtectedFolder\(|new CemServiceFiles\(", csharp_code(f)))
    assert users == ["plugin/Core/RevitServiceLink.cs", "plugin/Core/SocketService.cs"]
    for path in users:
        assert re.findall(r"new (?:CemProtectedFolder|CemServiceFiles)\(([^()]*)\)", S.code(S.read(path))) in (["App"], ["RevitServiceLink.App.Folder"]), path
    library = REPO.parent.parent / "CEM_CSharpExtended" / "CEM_CSharpExtended.Connection.Service" / "CemProtectedFolder.cs"
    folder = S.code(library.read_text(encoding="utf-8-sig"))
    assert re.search(r"this\(Environment\.GetFolderPath\(Environment\.SpecialFolder\.LocalApplicationData\), app\)", folder)
    assert re.search(r'RootFolderName = "Cemengal";', folder)
    assert not re.search(r"CemTempFolder|GetTempPath|ACCDocs", folder)


def test_both_projects_name_the_same_app_folder_revitmcp():
    for path in ("plugin/Utils/McpLocalFiles.cs", "commandset/Utils/McpLocalFiles.cs"):
        assert re.search(r"const string App = \"RevitMCP\";", S.code(S.read(path))), path


def test_the_action_log_is_todays_actions_jsonl_in_the_same_lines():
    logger = S.code(S.read("plugin/Utils/ActionLogger.cs"))
    assert re.search(r"CemTempFolder\.AppendLog\(\s*McpLocalFiles\.App,\s*\"actions\",[\s\S]*?\"\.jsonl\"\s*\)", logger)
    for key in ("ts", "tool", "input", "ok", "result"):
        assert f'["{key}"]' in logger, key


def test_the_plugin_log_is_todays_mcp_log():
    assert re.search(r"CemTempFolder\.AppendLog\(\s*McpLocalFiles\.App,\s*\"mcp\",", S.code(S.read("plugin/Utils/Logger.cs")))


def test_take_screenshot_saves_its_copy_in_the_screenshots_kind():
    assert re.search(
        r"CemTempFolder\.NewArtifactFile\(\s*McpLocalFiles\.App,\s*\"Screenshots\",\s*\"screenshot\",\s*\"\.png\"\s*\)",
        S.code(S.read("commandset/Services/AnnotationComponents/TakeScreenshotEventHandler.cs")),
    )


def test_create_project_parameter_restores_the_users_shared_parameter_file_in_finally():
    assert re.search(
        r"finally\s*\{\s*app\.SharedParametersFilename\s*=\s*original",
        S.code(S.read("commandset/Services/Core/CoreParamQueryEventHandlers.cs")),
    )


def test_create_shared_parameter_never_adds_definitions_to_a_team_file_on_acc():
    shared = S.code(S.read("commandset/Services/Core/CreateSharedParameterEventHandler.cs"))
    assert re.search(r"McpLocalFiles\.IsUnderAcc\(current\)\)\s*\{\s*string copy = CemTempFolder\.NewArtifactFile\(", shared)
    assert re.search(r"finally\s*\{\s*if \(accFile != null\)\s*\{\s*try \{ app\.SharedParametersFilename = accFile;", shared)


def test_family_save_session_never_saves_in_place_under_acc():
    session = S.code(S.read("commandset/Services/Family/FamilySessionEventHandlers.cs"))
    assert re.search(r"!McpLocalFiles\.IsUnderAcc\(savedPath\)\)\s*\{?\s*famDoc\.Save\(\)", session)
    assert re.search(r"CemTempFolder\.ArtifactFolder\(\s*McpLocalFiles\.App,\s*\"Families\"\s*\)", session)


# 0031: the helper ships with the add-in


def test_the_plugin_and_the_command_set_reference_cem_csharp_extended():
    for project in ("plugin/CEM_RevitMCP.csproj", "commandset/CEM_RevitMCP_CommandSet.csproj"):
        match = re.search(r"<ProjectReference Include=\"([^\"]*\\CEM_CSharpExtended\\CEM_CSharpExtended\.csproj)\"", S.read(project))
        assert match, project
        assert (REPO / project).parent.joinpath(match.group(1).replace("\\", "/")).resolve().exists(), project
