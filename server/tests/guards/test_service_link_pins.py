"""Pins what is Revit's own in the add-in's link to the RevitMCP service (CEMENGAL/CEM_Workspace#21), in its C# source.

Since CEMENGAL/CEM_Workspace#68 the link, the sign-in window, the per-user files and the list of services are
CEM_CSharpExtended's (CEM_CSharpExtended.Connection.Service), shared with the other applications' add-ins and tested
there by running them (CEM_CSharpExtended.Tests/Service: CemServiceLinkTests, CemServiceAppTests, CemServiceFilesTests,
CemServiceLoginDialogTests): https or this machine only, the listener's owner, the close codes, the reconnects, a session
only beside its service, the junctions, the fixed list. The add-in's C# runs only inside Revit (exempt, 0016), so these
pins read its source and hold what the library cannot know:
1. Revit's values for the library: its folder, its route, its port and its two names, the same as the service's own
   profile (server/cem_revit_mcp/profile.py), and 64 calls at once, so Revit keeps queuing its own commands;
2. one session for this Revit process, and why it is not attached, in the words a person reads;
3. the link starts only from the RevitAuth-gated command, after the licence, and so does the sign-in window; the
   session is saved only there, the one that window returned, and the link goes to the service it was issued for;
4. a press closes what is attached, whoever has the local port, and with the port alone only «Cerrar la conexión» closes
   (CEMENGAL/CEM_Workspace#76; what a press does first is ButtonPress, run by plugin/test_runtime.py); the connected
   dialog names the account; Revit's closing ends the link, also one that never attached, and the link's handlers in Revit
   are added once and stay (QA-8 of #68);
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
# The ends the person did not ask for.
ENDS = {
    "SessionExpired": "La sesión de CEM ha caducado.",
    "Replaced": "Una conexión más nueva de este mismo Revit ocupó su lugar.",
}
# Every text of the button's command, in its order; how a press ended is ButtonPress's (plugin/test_runtime.py).
DIALOGS = [
    "CEM_RevitMCP",
    "CEM_RevitMCP está abierto en solo lectura",
    "Este Revit no está conectado con el servicio RevitMCP. {link.NotConnectedBecause}",
    "Iniciar sesión",
    "Conecta este Revit con el servicio, con las herramientas del rol de su cuenta.",
    "Cerrar la conexión",
    "Cierra el puerto local: ningún agente podrá usar este Revit.",
    "No se ha conectado: la sesión guardada de otro servicio no se ha podido borrar ({ex.Path}). ",
    "Cierre el programa que la tenga abierta y vuelva a pulsar el botón.",
    "Error: {ex.Message}",
]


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
        # The last try first: it is newer than an end before it.
        if '''NotConnectedBecause =>
            _link.Detail != null ? $"El último intento no conectó ({_link.Detail})." : Words(_link.EndedBecause);''' not in link:
            wrong.append("the command is not told why this Revit is not attached: the last try, or else how the link ended")
        return wrong

    @staticmethod
    def running(link: str) -> list[str]:
        """Each request through the shared dispatch; the document as the label; Revit's closing and Stop end the link."""
        wrong = []
        if not re.search(r"RunAsync\(string request, CancellationToken stop\) => Task\.FromResult\(Dispatch\(request, stop\)\);", link):
            wrong.append("a request of the service does not run through the shared dispatch, with the link's stop")
        start = S.between(link, "public CemServiceLinkOutcome Start(", "public override void Stop()") if "public CemServiceLinkOutcome Start(" in link else ""
        if not re.search(r"_commandExecutor = executor \?\? throw new ArgumentNullException\(nameof\(executor\)\);", start):
            wrong.append("the link can start without the audited executor")
        # The closing first: a service that does not answer leaves the session saved, and closing Revit must delete it too
        # (CEMENGAL/CEM_Workspace#76; that StopAsync does is the library's CemServiceLinkTests).
        if not re.search(
            r"HookShutdown\(uiApp\);\s*_link\.SetDocumentAsync\(ActiveDocument\(uiApp\)\)[^;]*;\s*"
            r"CemServiceLinkOutcome outcome = _link\.StartAsync\(signIn\)\.GetAwaiter\(\)\.GetResult\(\);\s*"
            r"if \(outcome != CemServiceLinkOutcome\.Connected\) return outcome;\s*HookLabel\(uiApp\);",
            start,
        ):
            wrong.append("Start does not hook Revit's closing, attach with the sign-in it was given, then hook its documents")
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
    def press(command: str) -> list[str]:
        """CEMENGAL/CEM_Workspace#76: a second Revit has no local port, the first one's. What a press does first is
        ButtonPress's, over what this Revit really has; closing is in one place, and says so; the local port is tried once
        per press, and how it went is what the dialog says."""
        wrong = []
        if not re.search(r"ButtonStep step = ButtonPress\.First\(link\.IsRunning, local\.IsRunning\);\s*if \(step == ButtonStep\.Ask\)\s*\{", command):
            wrong.append("the press does not start from the link and the port this Revit has")
        if len(re.findall(r"link\.Stop\(\);", command)) != 1 or not re.search(
            r"if \(step == ButtonStep\.Close\)\s*\{\s*link\.Stop\(\);\s*local\.Stop\(\);\s*TaskDialog\.Show\(Title, ButtonPress\.Closed\);\s*return;\s*\}\s*"
            r"bool startedHere = step == ButtonStep\.SignIn;",
            command,
        ):
            wrong.append("closing does not end the link and the port in one place, and say it")
        if not re.search(r"if \(portTried \|\| local\.IsRunning\) return;\s*portTried = true;\s*local\.Initialize\(base\.Application\);\s*local\.Start\(\);", command):
            wrong.append("a press tries a port another Revit has more than once, loading every command again")
        if not re.search(r": ButtonPress\.NotConnected\(local\.IsRunning, outcome, serviceUrl, link\.Detail\)\);", command):
            wrong.append("a press that did not connect does not say what this Revit has")
        return wrong

    @staticmethod
    def choice(command: str) -> list[str]:
        """Found live: dismissing the 'not connected' choice closed the server. Only «Cerrar la conexión» closes it, only
        «Iniciar sesión» signs in; a dismissal changes nothing, and so does cancelling the login window."""
        wrong = []
        if not re.search(
            r"TaskDialogResult picked = choice\.Show\(\);\s*if \(picked == TaskDialogResult\.CommandLink2\) step = ButtonStep\.Close;\s*"
            r"else if \(picked != TaskDialogResult\.CommandLink1\) return;\s*\}",
            command,
        ) or len(re.findall(r"\bstep = ", command)) != 2:
            wrong.append("the server closes on something other than «Cerrar la conexión», or a dismissed choice acts")
        if not re.search(r"if \(login\.Answer == CemServiceLoginAnswer\.Cancel\)\s*\{\s*if \(startedHere\) local\.Stop\(\);\s*return;\s*\}", command):
            wrong.append("a cancelled login does not leave things as they were")
        if not re.search(r"MainContent = \$\"[^\"]*\{link\.NotConnectedBecause\}\"\.TrimEnd\(\),", command):
            wrong.append("the choice does not say why this Revit is not connected")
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
        # A second Revit is never asked first (its port is another's): after a try that did not connect, the window (#76).
        if not re.search(r"if \(signIn != null && startedHere && link\.Detail == null\)\s*\{\s*StartLocal\(\);\s*outcome = link\.Start\(", command):
            wrong.append("'Sign in', or a press after a try that did not connect, reconnects with the saved session instead of opening the window")
        if not re.search(r"CemServiceLoginDialog\.Ask\(base\.Application\.MainWindowHandle, RevitServiceLink\.App, service, link\.NotConnectedBecause\);", command):
            wrong.append("the window does not open on the remembered service, with why the person signs in again")
        if not re.search(
            r"catch \(CemSavedSessionInUseException ex\)\s*\{\s*TaskDialog\.Show\(Title,[^;]*No se ha conectado[^;]*ex\.Path[^;]*\);\s*"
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
        # CEMENGAL/CEM_Workspace#76: whatever the person reads is in Spanish, and the title is the button's name.
        said = re.findall(r'"((?:[^"\\]|\\.)*)"', command)
        if said != DIALOGS:
            wrong.append(f"a text the person reads changed: {[text for text in said if text not in DIALOGS] or said}")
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


def test_this_revit_is_one_session_and_says_why_it_is_not_attached():
    assert Link.session(code(LINK)) == []


def test_a_request_runs_through_the_shared_dispatch_and_revits_closing_ends_the_link():
    assert Link.running(code(LINK)) == []


def test_the_links_handlers_in_revit_are_added_once_and_stay():
    assert Link.hooks(code(LINK)) == []


def test_the_build_chooses_neither_the_service_nor_its_sign_in_and_the_library_is_the_only_link():
    assert Link.build(S.read(PROJECT), plugin()) == []


def test_only_the_gated_command_signs_in_saves_the_session_and_starts_the_link():
    assert Link.starters(plugin()) == []


def test_a_press_closes_what_is_attached_whoever_has_the_local_port():
    assert Link.press(code(COMMAND)) == []


def test_only_closing_the_connection_closes_and_a_dismissed_choice_changes_nothing():
    assert Link.choice(code(COMMAND)) == []


def test_the_command_uses_the_remembered_service_and_sign_in_always_reaches_the_window():
    assert Link.service(code(COMMAND)) == []


def test_the_connected_dialog_names_the_account_and_every_text_is_in_spanish():
    assert Link.dialog(code(COMMAND)) == []


def test_the_button_says_in_spanish_that_the_local_port_could_not_open():
    # SocketService.Start's exception, which the command shows after «Error: ».
    assert '$"El puerto local no se ha abierto: no se ha podido escribir su fichero de token {_token.FilePath} ({ex.Message})."' in code(SOCKET)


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
        ('return "La sesión de CEM ha caducado.";', 'return "expired";'),
        ('case CemServiceLinkEnd.SessionExpired: return "La sesión de CEM ha caducado.";', ""),
        (': Words(_link.EndedBecause);', ': _link.EndedBecause?.ToString();'),
        ('_link.Detail != null ? $"El último intento no conectó ({_link.Detail})." : Words(_link.EndedBecause);', "Words(_link.EndedBecause) ?? _link.Detail;"),
    ],
    ids=["public-constructor", "a-link-per-use", "session-per-start", "another-folder", "other-words", "an-end-without-words", "the-enums-name", "an-older-reason"],
)
def test_the_session_check_catches_a_second_session_or_other_words(old, new):
    text = code(LINK)
    assert old in text, old
    assert Link.session(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("Task.FromResult(Dispatch(request, stop));", "Task.FromResult(_commandExecutor.ExecuteCommand(null));"),
        ("Task.FromResult(Dispatch(request, stop));", "Task.FromResult(Dispatch(request, CancellationToken.None));"),
        ("_commandExecutor = executor ?? throw new ArgumentNullException(nameof(executor));", "_commandExecutor = executor;"),
        ("            HookShutdown(uiApp);\n", ""),
        ("            HookLabel(uiApp);\n", ""),
        ("_link.StartAsync(signIn)", "_link.StartAsync(Files.ReadSignIn())"),
        ("public override void Stop() => _link.StopAsync().GetAwaiter().GetResult();", "public override void Stop() { }"),
        ("class RevitServiceLink : JsonRpcEndpoint", "class RevitServiceLink"),
        ("_ = _link.SetDocumentAsync(e.Document?.Title);", "_ = Task.CompletedTask;"),
        ("public bool IsRunning => _link.IsRunning;", 'public bool IsRunning => _link.IsRunning;\n        public string Session => Files.ReadSignIn().Token;'),
        ("Files = new CemServiceFiles(App);", 'Files = new CemServiceFiles(App);\n            _link.Ended += because => TaskDialog.Show("CEM_RevitMCP", Words(because));'),
    ],
    ids=["own-dispatch", "stop-not-handed", "no-executor", "closing-ignored", "documents-ignored", "another-sign-in", "stop-keeps-link",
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
        ("ButtonPress.First(link.IsRunning, local.IsRunning);", "ButtonPress.First(link.IsRunning && local.IsRunning, local.IsRunning);"),
        ("ButtonPress.First(link.IsRunning, local.IsRunning);", "ButtonPress.First(link.IsRunning, true);"),
        ("                    link.Stop();\n", ""),
        ("                    local.Stop();\n                    TaskDialog.Show(Title, ButtonPress.Closed);", "                    TaskDialog.Show(Title, ButtonPress.Closed);"),
        ("TaskDialog.Show(Title, ButtonPress.Closed);\n", ""),
        ("if (portTried || local.IsRunning) return;", "if (local.IsRunning) return;"),
        ("ButtonPress.NotConnected(local.IsRunning, outcome,", "ButtonPress.NotConnected(true, outcome,"),
    ],
    ids=["only-with-its-own-port", "port-taken-for-granted", "link-left-on", "port-left-open", "closed-in-silence",
         "commands-loaded-again", "says-the-port-is-open"],
)
def test_the_press_check_catches_a_second_revit_that_does_not_close_or_claims_the_port(old, new):
    text = code(COMMAND)
    assert old in text, old
    assert Link.press(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("else if (picked != TaskDialogResult.CommandLink1) return;", ""),
        ("if (picked == TaskDialogResult.CommandLink2) step", "if (picked != TaskDialogResult.CommandLink1) step"),
        ("if (startedHere) local.Stop();\n                        return;\n                    }\n                    if (login.Answer == CemServiceLoginAnswer.ReadOnly)",
         "return;\n                    }\n                    if (login.Answer == CemServiceLoginAnswer.ReadOnly)"),
        ("{link.NotConnectedBecause}", ""),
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
        ("outcome = link.Start(base.Application, local.Executor, signIn);\n                }\n                while",
         "outcome = link.Start(base.Application, local.Executor, files.ReadSignIn());\n                }\n                while"),
        ("RevitServiceLink.App, service, link.NotConnectedBecause);", "RevitServiceLink.App, CemServiceChoice.Default, link.NotConnectedBecause);"),
        ("RevitServiceLink.App, service, link.NotConnectedBecause);", "RevitServiceLink.App, service, null);"),
        ("if (signIn != null && startedHere && link.Detail == null)", "if (signIn != null && link.Detail == null)"),
        ("if (signIn != null && startedHere && link.Detail == null)", "if (signIn != null && startedHere)"),
        ("catch (CemSavedSessionInUseException ex)", "catch (System.IO.FileNotFoundException ex)"),
        ('TaskDialog.Show(Title,\n                            $"No se ha conectado', '_logger.Info(\n                            $"No se ha conectado'),
        ("if (startedHere) local.Stop();\n                        return;\n                    }\n                    service = signIn.Service;",
         "if (startedHere) local.Stop();\n                    }\n                    service = signIn.Service;"),
        ("service = signIn.Service;\n", ""),
        ("service = signIn.Service;", "service = CemServiceChoice.ThisComputer;"),
    ],
    ids=["choice-ignored", "another-sign-in", "window-not-remembered", "no-reason", "sign-in-reconnects", "services-hidden", "another-failure",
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
        ("Cerrar la conexión", "Close Server"),
        ("No se ha conectado", "Not connected"),
        ('Title = "CEM_RevitMCP"', 'Title = "revitMCP"'),
    ],
    ids=["old-wording", "this-revit-missing", "account-missing", "no-address", "close-text", "not-saved-text", "title"],
)
def test_the_dialog_check_catches_a_dialog_without_the_account_or_another_text(old, new):
    text = code(COMMAND)
    assert old in text, old
    assert Link.dialog(text.replace(old, new)) != []
