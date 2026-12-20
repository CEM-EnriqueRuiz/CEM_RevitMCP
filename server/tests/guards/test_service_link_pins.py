"""Pins what is Revit's own in the add-in's link to the RevitMCP service (CEMENGAL/CEM_Workspace#21), in its C# source.

Since CEMENGAL/CEM_Workspace#68 the link, the sign-in window, the per-user files and the list of services are
CEM_CSharpExtended's (CEM_CSharpExtended.Connection.Service), shared with the other applications' add-ins and tested
there by running them (CEM_CSharpExtended.Tests/Service: CemServiceLinkTests, CemServiceAppTests, CemServiceFilesTests,
CemServiceLoginDialogTests): https or this machine only, the listener's owner, the close codes, the reconnects, a session
only beside its service, the junctions, the fixed list. The add-in's C# runs only inside Revit (exempt, 0016), so these
pins read its source and hold what the library cannot know:
1. Revit's values for the library: its folder, its route, its port and its two names, the same as the service's own
   profile (server/cem_revit_mcp/profile.py), and 64 calls at once, so Revit keeps queuing its own commands;
2. one session for this Revit process, and the words a person reads for each way the link ends;
3. the link starts only from the RevitAuth-gated command, after the licence, and so does the sign-in window; the
   session is saved only there, the one that window returned, and the link goes to the service it was issued for;
4. only 'Close Server' closes; the connected dialog names the account; Revit's closing ends the link, and the link's
   handlers in Revit are added once and stay (QA-8 of #68);
5. no build symbol and no CemConnection.props stamp choose a service.
Each check is a function over text; the tests at the end prove each one catches a violation on a synthetic snippet.
"""

import re

import pytest

from .source import RepoSource as S

PROJECT = "plugin/CEM_RevitMCP.csproj"
LINK = "plugin/Core/RevitServiceLink.cs"
SOCKET = "plugin/Core/SocketService.cs"
COMMAND = "plugin/Core/MCPServiceConnection.cs"
LIBRARY = r"..\..\..\CEM_CSharpExtended\CEM_CSharpExtended.Connection.Service\CEM_CSharpExtended.Connection.Service.csproj"
# What the library replaced (#68): none of these comes back as a second copy in the add-in.
RETIRED = (
    "plugin/Core/ServiceLink.cs", "plugin/Core/ServiceSession.cs", "plugin/Security/ProtectedTokenFile.cs",
    "plugin/Security/McpSessionToken.cs", "plugin/Security/McpAuthToken.cs", "plugin/Security/ServiceChoiceFile.cs",
    "plugin/Security/LoopbackListenerOwner.cs", "plugin/Configuration/ServiceAddress.cs",
    "plugin/Configuration/ServiceChoice.cs", "plugin/UI/LoginWindow.cs", "plugin/UI/ConnectedAccount.cs",
)
ENDS = {
    "Stopped": "stopped",
    "SignedInAgain": "replaced by a new sign-in",
    "SessionExpired": "the CEM session expired: press CEM_RevitMCP and sign in again",
    "Replaced": "this Revit's session was attached again by a newer link to the service",
}


def code(path: str) -> str:
    return S.code(S.read(path))


def plugin() -> dict[str, str]:
    return {S.rel(f): S.code(f.read_text(encoding="utf-8-sig")) for f in S.csharp("plugin")}


class Link:
    @staticmethod
    def values(link: str) -> list[str]:
        """Revit's values for the library, and how many calls it takes at once."""
        wrong = []
        if not re.search(r'App = new CemServiceApp\(McpLocalFiles\.App, "/revit", 7445, "RevitMCP", "Revit"\);', link):
            wrong.append("Revit's folder, route, port or names are not the ones of the day before")
        if len(re.findall(r"new CemServiceApp\(", link)) != 1:
            wrong.append("there is more than one description of this application")
        if not re.search(r"public const int ConcurrentCalls = 64;", link):
            wrong.append("the link does not take 64 calls at once")
        if not re.search(r"new CemServiceLinkOptions\(RunAsync\)\s*\{\s*ConcurrentCalls = ConcurrentCalls,", link):
            wrong.append("the link is not given Revit's number of calls at once")
        if re.search(r"MaxMessageBytes\s*=", link):
            wrong.append("the add-in changes the largest message, which must be the service's")
        return wrong

    @staticmethod
    def session(link: str) -> list[str]:
        """One session and one link for the whole Revit process, the files of Revit's own folder, and Revit's words."""
        wrong = []
        if not re.search(r"private RevitServiceLink\(\)", link) or re.search(r"public RevitServiceLink\(", link):
            wrong.append("a second link can be made")
        if not re.search(r"Instance => _instance \?\? \(_instance = new RevitServiceLink\(\)\);", link):
            wrong.append("the link is not one per process")
        if len(re.findall(r"new CemServiceSession\(", link)) != 1 or not re.search(
            r"_link = new CemServiceLink\(App, new CemServiceSession\(\), Files, new CemServiceLinkOptions\(", link
        ):
            wrong.append("this Revit's session is not made once, with the link")
        if not re.search(r"Files = new CemServiceFiles\(App\);", link):
            wrong.append("the person's files are not in Revit's folder")
        words = dict(re.findall(r'case CemServiceLinkEnd\.(\w+): return "([^"]*)";', link))
        if words != ENDS:
            wrong.append(f"the words of the link's ends changed: {words}")
        if not re.search(r"EndedBecause => Words\(_link\.EndedBecause\);", link):
            wrong.append("the command is not told why the link ended in Revit's words")
        return wrong

    @staticmethod
    def running(link: str) -> list[str]:
        """Each request through the shared dispatch; the document as the label; Revit's closing and Stop end the link."""
        wrong = []
        if not re.search(r"RunAsync\(string request, CancellationToken stop\) => Task\.FromResult\(Dispatch\(request\)\);", link):
            wrong.append("a request of the service does not run through the shared dispatch")
        start = S.between(link, "public CemServiceLinkOutcome Start(", "public override void Stop()") if "public CemServiceLinkOutcome Start(" in link else ""
        if not re.search(r"_commandExecutor = executor \?\? throw new ArgumentNullException\(nameof\(executor\)\);", start):
            wrong.append("the link can start without the audited executor")
        if not re.search(
            r"_link\.SetDocumentAsync\(ActiveDocument\(uiApp\)\)[^;]*;\s*CemServiceLinkOutcome outcome = _link\.StartAsync\(signIn\)\.GetAwaiter\(\)\.GetResult\(\);\s*"
            r"if \(outcome != CemServiceLinkOutcome\.Connected\) return outcome;\s*HookShutdown\(uiApp\);\s*HookLabel\(uiApp\);",
            start,
        ):
            wrong.append("Start does not attach with the sign-in it was given, then hook Revit's closing and its documents")
        if not re.search(r"public override void Stop\(\) => _link\.StopAsync\(\)\.GetAwaiter\(\)\.GetResult\(\);", link):
            wrong.append("Stop does not end the link")
        if not re.search(r"class RevitServiceLink : JsonRpcEndpoint\b", link):
            wrong.append("Revit's closing does not stop the link (the parent's hook)")
        if not re.search(r"OnViewActivated\([^)]*\) =>\s*_ = _link\.SetDocumentAsync\(e\.Document\?\.Title\);", link) or not re.search(
            r"OnDocumentClosed\([^)]*\) =>\s*_ = _link\.SetDocumentAsync\(ActiveDocument\(_labelSource\)\);", link
        ):
            wrong.append("the service is not told the active document when it changes")
        if re.search(r"\.Token\b|Authorization|Bearer", link):
            wrong.append("the add-in handles the session itself")
        if re.search(r"Dispatcher|TaskDialog|MessageBox", link):
            wrong.append("the link touches the interface, and its end comes on another thread")
        return wrong

    @staticmethod
    def hooks(link: str) -> list[str]:
        """The link's handlers in Revit are added once per Revit session and stay: the link may end on a thread where Revit
        refuses to remove them, and one forgotten there is added again at the next sign-in (QA-8). The closing handler's
        own «once» is the parent's HookShutdown (test_socket_auth_pins.py)."""
        wrong = []
        if not re.search(
            r"private void HookLabel\(UIApplication uiApp\)\s*\{\s*if \(_labelSource != null\) return;\s*"
            r"uiApp\.ViewActivated \+= OnViewActivated;\s*uiApp\.Application\.DocumentClosed \+= OnDocumentClosed;\s*_labelSource = uiApp;\s*\}",
            link,
        ):
            wrong.append("the document handlers are not added only when they are not there yet")
        if sorted(re.findall(r"\.(ViewActivated|DocumentClosed|ApplicationClosing) \+=", link)) != ["DocumentClosed", "ViewActivated"]:
            wrong.append("a handler of Revit is added in more than one place")
        if len(re.findall(r"_labelSource\s*=(?!=)", link)) != 1:
            wrong.append("the link forgets that its document handlers are there")
        if re.search(r"-=|\bUnhook\w*\(", link):
            wrong.append("the link removes a handler, which Revit refuses on the thread where a link ends")
        return wrong

    @staticmethod
    def build(project: str, sources: dict[str, str]) -> list[str]:
        """CEMENGAL/CEM_Workspace#47: the build chooses neither the service nor its sign-in (shipping is CEM_RibbonUI's)."""
        wrong = []
        if "CEM_SERVICE_DEVELOPMENT" in project or any("CEM_SERVICE_DEVELOPMENT" in t for t in sources.values()):
            wrong.append("the CEM_SERVICE_DEVELOPMENT symbol is back")
        if re.search(r"<Import\s+Project=\"[^\"]*CemConnection\.props\"", project):
            wrong.append("the add-in carries CemConnection.props's build stamp again")
        stamped = sorted(p for p, t in sources.items() if re.search(r"ConnectionSettings\.(Resolve|BuiltInBaseUrl)\(", t))
        if stamped:
            wrong.append(f"an address comes from ConnectionSettings' build stamp: {stamped}")
        if any(re.search(r"#if\b|#else\b", sources.get(p, "")) for p in (LINK, COMMAND, SOCKET)):
            wrong.append("a build symbol chooses how the add-in links")
        if f'<ProjectReference Include="{LIBRARY}"' not in project:
            wrong.append("the add-in does not reference the shared service library")
        back = sorted(p for p in RETIRED if p in sources)
        if back:
            wrong.append(f"a copy of what the library gives is back: {back}")
        own = sorted(p for p, t in sources.items() if re.search(r"ClientWebSocket|new CemApiClient\(|HttpClient|WebRequest", t))
        if own:
            wrong.append(f"the add-in has a link or a request layer of its own: {own}")
        return wrong

    @staticmethod
    def starters(sources: dict[str, str]) -> list[str]:
        wrong = []
        for name, pattern in (
            ("RevitServiceLink.Start", r"\.Start\(\s*base\.Application,\s*local\.Executor"),
            ("CemServiceLoginDialog", r"CemServiceLoginDialog\b"),
            ("SaveSignIn", r"\.SaveSignIn\("),
            ("ReadSignIn", r"\.ReadSignIn\("),
        ):
            sites = sorted(p for p, t in sources.items() if re.search(pattern, t))
            if sites != [COMMAND]:
                wrong.append(f"{name} is used in {sites}, not only in {COMMAND}")
        for name, pattern in (("CemServiceFiles' Clear, Delete, SaveOwn or DeleteOwn", r"[Ff]iles\.(Clear|SaveOwn|DeleteOwn|Delete)\("), ("StartAsync", r"\.StartAsync\(")):
            sites = sorted(p for p, t in sources.items() if re.search(pattern, t) and p != LINK)
            if sites:
                wrong.append(f"{name} is called from {sites}")
        # The link itself, beyond its command: the local socket reads only the application's folder from it.
        users = sorted(p for p, t in sources.items() if re.search(r"\bRevitServiceLink\.Instance\b", t) and p != LINK)
        if users != [COMMAND]:
            wrong.append(f"the link is reached outside its command: {users}")
        socket = sources.get(SOCKET, "")
        if re.findall(r"RevitServiceLink\.(\w+(?:\.\w+)?)", socket) != ["App.Folder"]:
            wrong.append("the local socket uses more of the link than its folder")
        command = sources.get(COMMAND, "")
        at = command.find("protected override void ExecuteAuthorized()")
        if at < 0 or any(m.start() < at for m in re.finditer(r"local\.Start\(|link\.Start\(|CemServiceLoginDialog\.Ask\(", command)):
            wrong.append("the service link or the login runs outside ExecuteAuthorized")
        if not re.search(r"class MCPServiceConnection : AuthenticatedExternalCommand\b", command):
            wrong.append("the command is not behind the RevitAuth licence")
        if not re.search(
            r"if \(login\.Answer == CemServiceLoginAnswer\.ReadOnly\) break;\s*signIn = login\.SignIn;\s*account = login\.Account;\s*"
            r"try\s*\{\s*files\.SaveSignIn\(signIn\);\s*\}",
            command,
        ):
            wrong.append("the saved session is not the one the sign-in window returned")
        return wrong

    @staticmethod
    def choice(command: str) -> list[str]:
        """Found live: dismissing the 'not connected' choice closed the server. Only 'Close Server' closes it, only
        'Sign in' signs in; a dismissal changes nothing, and so does cancelling the login window."""
        wrong = []
        if not re.search(r"TaskDialogResult picked = choice\.Show\(\);", command):
            wrong.append("the choice's answer is not kept")
        if not re.search(r"if \(picked == TaskDialogResult\.CommandLink2\)\s*\{\s*link\.Stop\(\);\s*local\.Stop\(\);", command):
            wrong.append("the server closes on something other than 'Close Server'")
        if not re.search(r"if \(picked != TaskDialogResult\.CommandLink1\) return;", command):
            wrong.append("a dismissed choice does not leave things as they are")
        if not re.search(r"if \(login\.Answer == CemServiceLoginAnswer\.Cancel\)\s*\{\s*if \(startedHere\) local\.Stop\(\);\s*return;\s*\}", command):
            wrong.append("a cancelled login does not leave things as they were")
        if not re.search(r"MainContent = link\.EndedBecause \?\? \"\",", command):
            wrong.append("the choice does not say why the link ended")
        return wrong

    @staticmethod
    def service(command: str) -> list[str]:
        """The command uses the remembered service; 'Sign in' always reaches the window; a session of another service
        stops the command with a message (CEMENGAL/CEM_Workspace#47 and its fix batch)."""
        wrong = []
        if not re.search(
            r"CemServiceSignIn signIn = files\.ReadSignIn\(\);\s*CemServiceChoice service = files\.ReadChoice\(\) \?\? CemServiceChoice\.Default;", command
        ):
            wrong.append("the command does not start from the saved sign-in and the remembered service, or NES")
        if re.findall(r"link\.Start\(base\.Application, local\.Executor, ([^)]+)\)", command) != ["signIn", "signIn"]:
            wrong.append("the link does not go to the service of the sign-in")
        if not re.search(r"if \(signIn != null && startedHere\)\s*\{\s*StartLocal\(\);\s*outcome = link\.Start\(", command):
            wrong.append("'Sign in' reconnects with the saved session instead of opening the window")
        if not re.search(r"CemServiceLoginDialog\.Ask\(base\.Application\.MainWindowHandle, RevitServiceLink\.App, service, detail\);", command):
            wrong.append("the window does not open on the remembered service, with why the person signs in again")
        if not re.search(
            r"catch \(CemSavedSessionInUseException ex\)\s*\{\s*TaskDialog\.Show\(\"revitMCP\",[^;]*No se ha conectado[^;]*ex\.Path[^;]*\);\s*"
            r"if \(startedHere\) local\.Stop\(\);\s*return;\s*\}\s*service = signIn\.Service;\s*StartLocal\(\);\s*outcome = link\.Start\(",
            command,
        ):
            wrong.append("a session of another service that cannot be deleted does not stop the command with its message")
        if re.search(r"CemServiceChoice\.(Nes|ThisComputer|All|FromKey)\b", command):
            wrong.append("the command names a service of its own instead of the person's choice")
        return wrong

    @staticmethod
    def dialog(command: str) -> list[str]:
        wrong = []
        # CEMENGAL/CEM_Workspace#59: the dialog also names this Revit, as the person's MCP client lists it.
        if not re.search(
            r"outcome == CemServiceLinkOutcome\.Connected\s*\?\s*CemConnectedAccount\.Message\(RevitServiceLink\.App, serviceUrl, account, link\.ThisRevit\)", command
        ):
            wrong.append("the connected dialog does not name the account, its role and this Revit")
        if not re.search(r"string serviceUrl = service\.ServiceUrl\(RevitServiceLink\.App\);", command):
            wrong.append("the dialogs do not name the service's own address")
        if "read-only on this PC too" in command:
            wrong.append("the ambiguous 'read-only on this PC too' wording is back")
        for said in (
            "The MCP is on, read-only on this PC; this Revit is not connected to the RevitMCP service.",
            "Sign in and connect to the service",
            "Close Server",
            "Servidor abierto, solo lectura en este equipo: el servicio RevitMCP de {serviceUrl} no responde ({detail}). "
            "Vuelve a pulsar el botón para iniciar sesión o para elegir otro servicio.",
            "Open Server, read-only on this PC (default mode, not signed in).",
        ):
            if said not in command:
                wrong.append(f"a text the person reads changed: {said}")
        return wrong


def test_revit_gives_the_library_its_own_folder_route_port_and_names_and_64_calls_at_once():
    assert Link.values(code(LINK)) == []


def test_revits_values_are_the_services_own_profiles():
    from cem_revit_mcp.profile import REVIT

    folder, route, port, product, application = re.search(
        r'App = new CemServiceApp\(McpLocalFiles\.(\w+), "([^"]+)", (\d+), "([^"]+)", "([^"]+)"\);', code(LINK)
    ).groups()
    assert re.search(r'const string App = "RevitMCP";', code("plugin/Utils/McpLocalFiles.cs")) and folder == "App"
    assert REVIT.user_folder == ("Cemengal", "RevitMCP")
    assert (route, int(port)) == (REVIT.path_prefix, REVIT.default_port)
    assert (product, application) == (REVIT.service_label, REVIT.app)


def test_this_revit_is_one_session_and_each_end_of_the_link_keeps_its_words():
    assert Link.session(code(LINK)) == []


def test_a_request_runs_through_the_shared_dispatch_and_revits_closing_ends_the_link():
    assert Link.running(code(LINK)) == []


def test_the_links_handlers_in_revit_are_added_once_and_stay():
    assert Link.hooks(code(LINK)) == []


def test_the_build_chooses_neither_the_service_nor_its_sign_in_and_the_library_is_the_only_link():
    assert Link.build(S.read(PROJECT), plugin()) == []


def test_only_the_gated_command_signs_in_saves_the_session_and_starts_the_link():
    assert Link.starters(plugin()) == []


def test_only_close_server_closes_and_a_dismissed_choice_changes_nothing():
    assert Link.choice(code(COMMAND)) == []


def test_the_command_uses_the_remembered_service_and_sign_in_always_reaches_the_window():
    assert Link.service(code(COMMAND)) == []


def test_the_connected_dialog_names_the_account_and_the_texts_are_the_ones_of_the_day_before():
    assert Link.dialog(code(COMMAND)) == []


def test_the_add_ins_close_codes_are_the_services():
    # The library's link reads the service's close codes; both sides are the shared ones, so they are read here once.
    from pathlib import Path

    from cem_revit_mcp.service import RevitMcpService

    from ..paths import REPO

    link = S.code((Path(REPO).parent.parent / "CEM_CSharpExtended" / "CEM_CSharpExtended.Connection.Service" / "CemServiceLink.cs").read_text(encoding="utf-8-sig"))
    assert f"public const int CloseSignIn = {RevitMcpService.CLOSE_SIGN_IN};" in link
    assert f"public const int CloseReplaced = {RevitMcpService.CLOSE_REPLACED};" in link
    assert f"public const int CloseTooMany = {RevitMcpService.CLOSE_TOO_MANY};" in link
    assert f"public const int CloseTryAgain = {RevitMcpService.CLOSE_UNAVAILABLE};" in link


# Each check catches a violation (synthetic snippets; no repo file is changed)


@pytest.mark.parametrize(
    "old, new",
    [
        ('McpLocalFiles.App, "/revit"', '"Revit", "/revit"'),
        ('"/revit", 7445', '"/revitmcp", 7445'),
        ('"/revit", 7445', '"/revit", 7446'),
        ('"RevitMCP", "Revit");', '"Revit MCP", "Revit");'),
        ('"RevitMCP", "Revit");', '"RevitMCP", "Autodesk Revit");'),
        ("public static readonly CemServiceApp App", "public static readonly CemServiceApp Other = new CemServiceApp(\"X\", \"/x\", 1, \"X\", \"X\");\n        public static readonly CemServiceApp App"),
        ("ConcurrentCalls = 64;", "ConcurrentCalls = 1;"),
        ("ConcurrentCalls = ConcurrentCalls,", ""),
        ("ConcurrentCalls = ConcurrentCalls,", "ConcurrentCalls = ConcurrentCalls, MaxMessageBytes = int.MaxValue,"),
    ],
    ids=["folder", "route", "port", "product", "application", "second-app", "one-call", "default-calls", "any-size"],
)
def test_the_values_check_catches_another_application_or_a_link_that_refuses_revits_queue(old, new):
    text = code(LINK)
    assert old in text, old
    assert Link.values(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("private RevitServiceLink()", "public RevitServiceLink()"),
        ("_instance ?? (_instance = new RevitServiceLink())", "new RevitServiceLink()"),
        ("new CemServiceLink(App, new CemServiceSession(), Files,", "new CemServiceLink(App, Session(), Files,"),
        ("Files = new CemServiceFiles(App);", 'Files = new CemServiceFiles(new CemServiceApp("X", "/x", 1, "X", "X"));'),
        ('return "stopped";', 'return "closed";'),
        ('case CemServiceLinkEnd.SessionExpired: return "the CEM session expired: press CEM_RevitMCP and sign in again";', ""),
        ("EndedBecause => Words(_link.EndedBecause);", "EndedBecause => _link.EndedBecause?.ToString();"),
    ],
    ids=["public-constructor", "a-link-per-use", "session-per-start", "another-folder", "other-words", "an-end-without-words", "the-enums-name"],
)
def test_the_session_check_catches_a_second_session_or_other_words(old, new):
    text = code(LINK)
    assert old in text, old
    assert Link.session(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("Task.FromResult(Dispatch(request));", "Task.FromResult(_commandExecutor.ExecuteCommand(null));"),
        ("_commandExecutor = executor ?? throw new ArgumentNullException(nameof(executor));", "_commandExecutor = executor;"),
        ("            HookShutdown(uiApp);\n", ""),
        ("            HookLabel(uiApp);\n", ""),
        ("_link.StartAsync(signIn)", "_link.StartAsync(Files.ReadSignIn())"),
        ("public override void Stop() => _link.StopAsync().GetAwaiter().GetResult();", "public override void Stop() { }"),
        ("class RevitServiceLink : JsonRpcEndpoint", "class RevitServiceLink"),
        ("_ = _link.SetDocumentAsync(e.Document?.Title);", "_ = Task.CompletedTask;"),
        ("public bool IsRunning => _link.IsRunning;", 'public bool IsRunning => _link.IsRunning;\n        public string Session => Files.ReadSignIn().Token;'),
        ("Files = new CemServiceFiles(App);", 'Files = new CemServiceFiles(App);\n            _link.Ended += because => TaskDialog.Show("revitMCP", Words(because));'),
    ],
    ids=["own-dispatch", "no-executor", "closing-ignored", "documents-ignored", "another-sign-in", "stop-keeps-link",
         "no-closing-hook", "label-not-sent", "reads-the-session", "interface-from-another-thread"],
)
def test_the_running_check_catches_a_link_that_does_not_end_or_runs_elsewhere(old, new):
    text = code(LINK)
    assert old in text, old
    assert Link.running(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("            if (_labelSource != null) return;\n", ""),
        ("            _labelSource = uiApp;\n", ""),
        ("HookLabel(uiApp);\n            return outcome;", "HookLabel(uiApp);\n            uiApp.ViewActivated += OnViewActivated;\n            return outcome;"),
        ("HookLabel(uiApp);\n            return outcome;", "_labelSource = null;\n            HookLabel(uiApp);\n            return outcome;"),
        ("Files = new CemServiceFiles(App);", "Files = new CemServiceFiles(App);\n            _link.Ended += because => _labelSource = null;"),
        ("Files = new CemServiceFiles(App);", "Files = new CemServiceFiles(App);\n            _link.Ended += because => UnhookShutdown();"),
        ("public override void Stop() => _link", "public override void Stop() { _labelSource.ViewActivated -= OnViewActivated; } private void End() => _link"),
    ],
    ids=["added-each-time", "never-marked", "a-second-place", "forgotten-at-start", "forgotten-at-the-end",
         "closing-removed-at-the-end", "removed-on-stop"],
)
def test_the_hooks_check_catches_a_handler_added_again_or_removed(old, new):
    text = code(LINK)
    assert old in text, old
    assert Link.hooks(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "change",
    [
        lambda p, s: (p.replace("</Project>", "<PropertyGroup><DefineConstants>$(DefineConstants);CEM_SERVICE_DEVELOPMENT</DefineConstants></PropertyGroup></Project>"), s),
        lambda p, s: (p.replace("</Project>", '<Import Project="..\\..\\..\\CEM_CSharpExtended\\build\\CemConnection.props"/></Project>'), s),
        lambda p, s: (p, {**s, COMMAND: s[COMMAND] + "\nvar u = ConnectionSettings.Resolve(typeof(MCPServiceConnection).Assembly, null);"}),
        lambda p, s: (p, {**s, LINK: s[LINK] + "\n#if CEM_SERVICE_DEVELOPMENT\n#endif"}),
        lambda p, s: (p, {**s, LINK: s[LINK] + "\n#if DEBUG\n#endif"}),
        lambda p, s: (p.replace("CEM_CSharpExtended.Connection.Service.csproj", "CEM_CSharpExtended.Connection.Other.csproj"), s),
        lambda p, s: (p, {**s, "plugin/Core/ServiceLink.cs": "class ServiceLink {}"}),
        lambda p, s: (p, {**s, "plugin/UI/LoginWindow.cs": "class LoginWindow {}"}),
        lambda p, s: (p, {**s, "plugin/Core/Other.cs": "var socket = new ClientWebSocket();"}),
        lambda p, s: (p, {**s, "plugin/UI/Other.cs": "var client = new CemApiClient(url);"}),
    ],
    ids=["build-symbol", "stamp-imported", "stamp-read", "symbol-in-source", "debug-in-source", "library-not-referenced",
         "own-link-back", "own-window-back", "own-websocket", "own-sign-in"],
)
def test_the_build_check_catches_a_build_that_chooses_an_address_or_a_second_link(change):
    project, sources = change(S.read(PROJECT), plugin())
    assert Link.build(project, sources) != []


@pytest.mark.parametrize(
    "change",
    [
        lambda s: {**s, "plugin/Core/Application.cs": s["plugin/Core/Application.cs"] + "\nvoid X() { RevitServiceLink.Instance.Start(base.Application, local.Executor, s); }"},
        lambda s: {**s, "plugin/Core/Application.cs": s["plugin/Core/Application.cs"] + "\nvoid X() { var up = RevitServiceLink.Instance.IsRunning; }"},
        lambda s: {**s, "plugin/UI/Other.cs": "var a = CemServiceLoginDialog.Ask(owner, app);"},
        lambda s: {**s, "plugin/UI/Other.cs": "files.SaveSignIn(s);"},
        lambda s: {**s, "plugin/UI/Other.cs": "var s = files.ReadSignIn();"},
        lambda s: {**s, "plugin/UI/Other.cs": "files.Clear();"},
        lambda s: {**s, "plugin/UI/Other.cs": "link.StartAsync(s);"},
        lambda s: {**s, SOCKET: s[SOCKET].replace("RevitServiceLink.App.Folder", "RevitServiceLink.Instance.Files.Folder")},
        lambda s: {**s, COMMAND: s[COMMAND].replace("signIn = login.SignIn;", "signIn = files.ReadSignIn();")},
        lambda s: {**s, COMMAND: s[COMMAND].replace("files.SaveSignIn(signIn);", "files.SaveSignIn(other);")},
        lambda s: {**s, COMMAND: s[COMMAND].replace("class MCPServiceConnection : AuthenticatedExternalCommand", "class MCPServiceConnection : ExternalCommand")},
    ],
    ids=["start-at-start-up", "link-elsewhere", "login-elsewhere", "save-elsewhere", "read-elsewhere", "cleared-elsewhere",
         "started-under-the-adapter", "socket-holds-the-link", "saved-session-reread", "save-other-sign-in", "no-licence"],
)
def test_the_starter_check_catches_a_link_off_the_gated_path(change):
    assert Link.starters(change(plugin())) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("if (picked != TaskDialogResult.CommandLink1) return;", ""),
        ("if (picked == TaskDialogResult.CommandLink2)", "if (picked != TaskDialogResult.CommandLink1)"),
        ("if (startedHere) local.Stop();\n                        return;\n                    }\n                    if (login.Answer == CemServiceLoginAnswer.ReadOnly)",
         "return;\n                    }\n                    if (login.Answer == CemServiceLoginAnswer.ReadOnly)"),
        ('MainContent = link.EndedBecause ?? "",', 'MainContent = "",'),
    ],
    ids=["dismissal-signs-in", "dismissal-closes", "cancel-goes-on", "no-reason"],
)
def test_the_choice_check_catches_a_dismissal_that_acts(old, new):
    text = code(COMMAND)
    assert old in text, old
    assert Link.choice(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("CemServiceChoice service = files.ReadChoice() ?? CemServiceChoice.Default;", "CemServiceChoice service = CemServiceChoice.Default;"),
        ("outcome = link.Start(base.Application, local.Executor, signIn);\n                    detail = link.Detail;\n                }\n                while",
         "outcome = link.Start(base.Application, local.Executor, files.ReadSignIn());\n                    detail = link.Detail;\n                }\n                while"),
        ("RevitServiceLink.App, service, detail);", "RevitServiceLink.App, CemServiceChoice.Default, detail);"),
        ("RevitServiceLink.App, service, detail);", "RevitServiceLink.App, service, null);"),
        ("if (signIn != null && startedHere)", "if (signIn != null)"),
        ("catch (CemSavedSessionInUseException ex)", "catch (System.IO.FileNotFoundException ex)"),
        ('TaskDialog.Show("revitMCP",\n                            $"No se ha conectado', '_logger.Info(\n                            $"No se ha conectado'),
        ("if (startedHere) local.Stop();\n                        return;\n                    }\n                    service = signIn.Service;",
         "if (startedHere) local.Stop();\n                    }\n                    service = signIn.Service;"),
        ("service = signIn.Service;\n", ""),
        ("service = signIn.Service;", "service = CemServiceChoice.ThisComputer;"),
    ],
    ids=["choice-ignored", "another-sign-in", "window-not-remembered", "no-reason", "sign-in-reconnects", "another-failure",
         "goes-on-silently", "goes-on-after-message", "service-stale", "service-fixed"],
)
def test_the_service_check_catches_a_service_that_is_not_the_persons_choice(old, new):
    text = code(COMMAND)
    assert old in text, old
    assert Link.service(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("CemConnectedAccount.Message(RevitServiceLink.App, serviceUrl, account, link.ThisRevit)", '"Open Server: connected, read-only on this PC too."'),
        ("CemConnectedAccount.Message(RevitServiceLink.App, serviceUrl, account, link.ThisRevit)", "CemConnectedAccount.Message(RevitServiceLink.App, serviceUrl, account)"),
        ("CemConnectedAccount.Message(RevitServiceLink.App, serviceUrl, account, link.ThisRevit)", "CemConnectedAccount.Message(RevitServiceLink.App, serviceUrl, null, link.ThisRevit)"),
        ("service.ServiceUrl(RevitServiceLink.App);", 'service.Label;'),
        ("Close Server", "Server closed"),
        ("no responde ({detail})", "no responde"),
        ("(default mode, not signed in)", "(default)"),
    ],
    ids=["old-wording", "this-revit-missing", "account-missing", "no-address", "close-text", "unreachable-text", "default-text"],
)
def test_the_dialog_check_catches_a_dialog_without_the_account_or_another_text(old, new):
    text = code(COMMAND)
    assert old in text, old
    assert Link.dialog(text.replace(old, new)) != []
