"""Pins the Revit add-in's link to the RevitMCP service (CEMENGAL/CEM_Workspace#21) in its C# source.

The C# runs only inside Revit (exempt, 0016), so these pins read the source:
1. the service's address: https:// for any host, plain http:// (and so ws://) only for this machine (localhost, 127.0.0.1).
   Since CEMENGAL/CEM_Workspace#47 the person chooses it in the sign-in window, from a fixed list of two, whatever the
   build: «NES (VPN)», the default, the service over https through the VPN (https://vpn.cemengal.app,
   CEMENGAL/CEM_Workspace#41) with its sign-in at https://cemengal.app; «Este equipo», the service on this machine with
   its sign-in at this machine's CEM_API. No build symbol, no CemConnection.props stamp and no typed address choose them;
2. the link starts only from the RevitAuth-gated command, after the licence, and so does the login dialog; the
   session token and the choice are saved only there, from that dialog, and the dialog signs in with CEM_API's own login
   (CemApiClient.LoginAsync, root 0023) at the chosen entry's sign-in address, the remembered choice's service then
   carrying that session;
3. the session file goes with the link: deleted when it ends (Stop, an expired session, Revit closing), and the
   token never reaches a log.
Each check is a function over text; the tests at the end prove each one catches a violation on a synthetic snippet.
"""

import re

import pytest

from .source import RepoSource as S

SETTINGS = "plugin/Configuration/ServiceAddress.cs"
CHOICE = "plugin/Configuration/ServiceChoice.cs"
PROJECT = "plugin/CEM_RevitMCP.csproj"
RELAY = "plugin/Core/ServiceLink.cs"
COMMAND = "plugin/Core/MCPServiceConnection.cs"
LOGIN = "plugin/UI/LoginWindow.cs"


def code(path: str) -> str:
    return S.code(S.read(path))


def plugin() -> dict[str, str]:
    return {S.rel(f): S.code(f.read_text(encoding="utf-8-sig")) for f in S.csharp("plugin")}


class Link:
    @staticmethod
    def addresses(text: str) -> list[str]:
        wrong = []
        # CEMENGAL/CEM_Workspace#41: NES through the VPN only (CEM_APIProxy's Caddy); no old public address kept.
        if not re.search(r'NesServiceUrl = "https://vpn\.cemengal\.app";', text):
            wrong.append("NES's service is not https://vpn.cemengal.app")
        # CEMENGAL/CEM_Workspace#47 (the user, 2026-12-09): NES signs in at CEM_API's own address, the same CEM_APIAuth
        # whose /auth/me the NES service asks.
        if not re.search(r'NesSignInUrl = "https://cemengal\.app";', text):
            wrong.append("NES's sign-in is not https://cemengal.app")
        if not re.search(r'ThisComputerServiceUrl = "http://(?:localhost|127\.0\.0\.1):\d+";', text):
            wrong.append("this computer's service is not this machine")
        if not re.search(r'ThisComputerSignInUrl = "https://(?:localhost|127\.0\.0\.1)(?::\d+)?";', text):
            wrong.append("this computer's sign-in is not this machine's CEM_API over https")
        if re.search(r"#if\b|#else\b", text):
            wrong.append("a build symbol chooses an address")
        if not re.search(
            r"uri\.Scheme == Uri\.UriSchemeHttps \|\| uri\.Scheme == Uri\.UriSchemeHttp && IsThisMachine\(uri\)", text
        ):
            wrong.append("plain http is allowed off this machine")
        if not re.search(r'string\.Equals\(uri\.Host, "localhost", StringComparison\.OrdinalIgnoreCase\) \|\| uri\.Host == "127\.0\.0\.1";', text):
            wrong.append("this machine is not exactly localhost or 127.0.0.1")
        if not re.search(r'Scheme = uri\.Scheme == Uri\.UriSchemeHttps \? "wss" : "ws"', text):
            wrong.append("https does not become wss")
        if not re.search(r"var uri = new Uri\(Require\(serviceUrl\)\);", text):
            wrong.append("the WebSocket address is not checked")
        return wrong

    @staticmethod
    def choices(text: str) -> list[str]:
        """CEMENGAL/CEM_Workspace#47: a fixed list of two, each service paired with the CEM_API that signs in for it."""
        wrong = []
        entries = re.findall(r"new ServiceChoice\(([^;]*?)\);", text)
        expected = [
            '"nes", "NES (VPN)", ServiceAddress.NesServiceUrl, ServiceAddress.NesSignInUrl',
            '"local", "Este equipo", ServiceAddress.ThisComputerServiceUrl, ServiceAddress.ThisComputerSignInUrl',
        ]
        if [" ".join(e.split()) for e in entries] != expected:
            wrong.append(f"the list is not NES (VPN) then Este equipo, each with its own sign-in: {entries}")
        if not re.search(r"private ServiceChoice\(", text):
            wrong.append("an entry can be made outside the list")
        if not re.search(r"Choices = Array\.AsReadOnly\(new\[\] \{ Nes, ThisComputer \}\);", text):
            wrong.append("the list is not exactly the two entries, read-only")
        if not re.search(r"public static ServiceChoice Default => Nes;", text):
            wrong.append("the default is not NES")
        if not re.search(r"ServiceUrl = ServiceAddress\.Require\(serviceUrl\);", text):
            wrong.append("an entry's service address is not checked")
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
        return wrong

    @staticmethod
    def starters(sources: dict[str, str]) -> list[str]:
        wrong = []
        for name, pattern in (
            ("ServiceLink.Start", r"\.Start\(\s*base\.Application,\s*local\.Executor"),
            ("LoginWindow.Ask", r"LoginWindow\.Ask\("),
            ("McpSessionToken.Save", r"McpSessionToken\.Save\("),
            ("McpSessionToken.Clear", r"McpSessionToken\.Clear\("),
            ("ServiceChoiceFile.Save", r"ServiceChoiceFile\.Save\("),
        ):
            sites = sorted(p for p, t in sources.items() if re.search(pattern, t))
            if sites != [COMMAND]:
                wrong.append(f"{name} is called from {sites}, not only from {COMMAND}")
        relay_users = sorted(p for p, t in sources.items() if re.search(r"\bServiceLink\b", t) and p != RELAY)
        if relay_users != [COMMAND]:
            wrong.append(f"ServiceLink is named outside its command: {relay_users}")
        command = sources.get(COMMAND, "")
        at = command.find("protected override void ExecuteAuthorized()")
        if at < 0 or any(m.start() < at for m in re.finditer(r"local\.Start\(|LoginWindow\.Ask\(", command)):
            wrong.append("the service link or the login runs outside ExecuteAuthorized")
        if not re.search(r"LoginWindow\.Answer login = LoginWindow\.Ask\([^;]*out ServiceChoice chosen, [^;]*out token\);[\s\S]*?if \(login == LoginWindow\.Answer\.ReadOnly\) break;[\s\S]*?ServiceChoiceFile\.Save\(chosen\);\s*remembered = service = chosen;\s*McpSessionToken\.Save\(token\);", command):
            wrong.append("the saved session and choice are not the ones the login dialog returned, the choice first")
        login = sources.get(LOGIN, "")
        if not re.search(r"ServiceChoice service = Selected;[\s\S]*?new CemApiClient\(service\.SignInUrl\)[\s\S]*?\.LoginAsync\(email, _password\.Password\)[\s\S]*?Token = client\.AccessToken;[\s\S]*?Chosen = service;", login):
            wrong.append("the login dialog does not sign in with CemApiClient.LoginAsync at the chosen entry's sign-in")
        if re.search(r"HttpClient|WebRequest|ClientWebSocket", login):
            wrong.append("the login dialog has a request layer of its own")
        return wrong

    @staticmethod
    def session(relay: str) -> list[str]:
        wrong = []
        end = S.between(relay, "private void End(", "private async Task<Link> OpenAsync(")
        if not re.search(r"McpSessionToken\.Delete\(token\);", end):
            wrong.append("the session file outlives the link")
        if not re.search(r"public override void Stop\(\)\s*\{\s*UnhookShutdown\(\);\s*End\(", relay):
            wrong.append("Stop does not end the link")
        if not re.search(r"HookShutdown\(uiApp\);", S.between(relay, "public Outcome Start(", "public override void Stop()")):
            wrong.append("Revit's closing does not end the link")
        if not re.search(r"received\.CloseCode == CloseSignIn\)\s*\{\s*End\(", relay):
            wrong.append("an expired session does not end the link")
        if not re.search(r"public const int CloseSignIn = 4401;", relay):
            wrong.append("the service's sign-in close code is not 4401")
        for call in re.findall(r"_logger\.\w+\(([^;]*)\);", relay):
            if re.search(r"\btoken\b|_token", call):
                wrong.append(f"a log line names the session token: {call[:60]}")
        if not re.search(r'SetRequestHeader\("Authorization", "Bearer " \+ token\)', relay):
            wrong.append("the link is not opened with the session as a bearer")
        # Found live: Start called Stop first, which deleted the very session file it then reconnected with.
        start = S.between(relay, "public Outcome Start(", "public override void Stop()")
        if re.search(r"\bStop\(\);", start) or not re.search(r"End\([^;]*,\s*token\);", start):
            wrong.append("restarting the link deletes the session it restarts with")
        if not re.search(r"if \(token != keep\) McpSessionToken\.Delete\(token\);", end):
            wrong.append("ending the link for a new sign-in deletes the new session")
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
        if not re.search(r"if \(login == LoginWindow\.Answer\.Cancel\)\s*\{\s*if \(startedHere\) local\.Stop\(\);\s*return;\s*\}", command):
            wrong.append("a cancelled login does not leave things as they were")
        return wrong


def test_the_service_is_https_or_this_machine_only_and_each_choice_has_its_fixed_address():
    assert Link.addresses(code(SETTINGS)) == []


def test_the_choice_is_a_fixed_list_of_two_nes_first_each_service_with_its_sign_in():
    assert Link.choices(code(CHOICE)) == []


def test_the_build_chooses_neither_the_service_nor_its_sign_in():
    assert Link.build(S.read(PROJECT), plugin()) == []


def test_only_the_gated_command_signs_in_saves_the_session_and_starts_the_link():
    assert Link.starters(plugin()) == []


def test_the_session_file_goes_with_the_link_and_never_reaches_a_log():
    assert Link.session(code(RELAY)) == []


def test_only_close_server_closes_and_a_dismissed_choice_changes_nothing():
    assert Link.choice(code(COMMAND)) == []


@pytest.mark.parametrize(
    "old, new",
    [
        ("if (picked != TaskDialogResult.CommandLink1) return;", ""),
        ("if (picked == TaskDialogResult.CommandLink2)", "if (picked != TaskDialogResult.CommandLink1)"),
        ("if (startedHere) local.Stop();", ""),
    ],
    ids=["dismissal-signs-in", "dismissal-closes", "cancel-goes-on"],
)
def test_the_choice_check_catches_a_dismissal_that_acts(old, new):
    text = code(COMMAND)
    assert old in text
    assert Link.choice(text.replace(old, new)) != []


# Each check catches a violation (synthetic snippets; no repo file is changed)


def test_the_repo_sources_are_what_the_synthetic_cases_start_from():
    assert Link.addresses(code(SETTINGS)) == [] and Link.session(code(RELAY)) == []


@pytest.mark.parametrize(
    "old, new",
    [
        ('"https://vpn.cemengal.app"', '"http://vpn.cemengal.app"'),
        ('"https://vpn.cemengal.app"', '"https://cemengal.app/revit"'),
        ('NesSignInUrl = "https://cemengal.app"', 'NesSignInUrl = "https://vpn.cemengal.app"'),
        ('"http://localhost:7445"', '"http://nes:7445"'),
        ('"https://localhost:443"', '"http://localhost:443"'),
        ('"https://localhost:443"', '"https://dev.example.com"'),
        ('public const string NesServiceUrl = "https://vpn.cemengal.app";',
         '#if DEBUG\n        public const string NesServiceUrl = "http://localhost:7445";\n#else\n        public const string NesServiceUrl = "https://vpn.cemengal.app";\n#endif'),
        ("uri.Scheme == Uri.UriSchemeHttp && IsThisMachine(uri)", "uri.Scheme == Uri.UriSchemeHttp"),
        ('|| uri.Host == "127.0.0.1";', '|| uri.Host.StartsWith("127.");'),
        ('? "wss" : "ws"', '? "ws" : "ws"'),
        ("var uri = new Uri(Require(serviceUrl));", "var uri = new Uri(serviceUrl);"),
    ],
    ids=["nes-http", "nes-public-door", "nes-sign-in-moved", "local-off-machine", "local-sign-in-http", "local-sign-in-off-machine",
         "build-chooses", "http-anywhere", "loopback-widened", "no-wss", "uri-unchecked"],
)
def test_the_address_check_catches_a_service_reached_in_the_clear(old, new):
    text = code(SETTINGS)
    assert old in text
    assert Link.addresses(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("ServiceAddress.NesServiceUrl, ServiceAddress.NesSignInUrl", "ServiceAddress.NesServiceUrl, ServiceAddress.ThisComputerSignInUrl"),
        ("ServiceAddress.ThisComputerServiceUrl, ServiceAddress.ThisComputerSignInUrl", "ServiceAddress.ThisComputerServiceUrl, ServiceAddress.NesSignInUrl"),
        ("new[] { Nes, ThisComputer }", "new[] { ThisComputer, Nes }"),
        ("new[] { Nes, ThisComputer }", "new[] { Nes, ThisComputer, new ServiceChoice(\"typed\", \"Otro\", url, url) }"),
        ("public static ServiceChoice Default => Nes;", "public static ServiceChoice Default => ThisComputer;"),
        ("private ServiceChoice(", "public ServiceChoice("),
        ("ServiceUrl = ServiceAddress.Require(serviceUrl);", "ServiceUrl = serviceUrl;"),
    ],
    ids=["nes-signs-in-locally", "local-signs-in-at-nes", "local-first", "typed-entry", "default-local", "open-constructor",
         "service-unchecked"],
)
def test_the_choice_check_catches_a_list_that_is_not_the_fixed_pairs(old, new):
    text = code(CHOICE)
    assert old in text, old
    assert Link.choices(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "change",
    [
        lambda p, s: (p.replace("</Project>", "<PropertyGroup><DefineConstants>$(DefineConstants);CEM_SERVICE_DEVELOPMENT</DefineConstants></PropertyGroup></Project>"), s),
        lambda p, s: (p.replace("</Project>", '<Import Project="..\\..\\..\\CEM_CSharpExtended\\build\\CemConnection.props"/></Project>'), s),
        lambda p, s: (p, {**s, LOGIN: s[LOGIN] + "\nvar u = ConnectionSettings.Resolve(typeof(LoginWindow).Assembly, null);"}),
        lambda p, s: (p, {**s, SETTINGS: s[SETTINGS] + "\n#if CEM_SERVICE_DEVELOPMENT\n#endif"}),
    ],
    ids=["build-symbol", "stamp-imported", "stamp-read", "symbol-in-source"],
)
def test_the_build_check_catches_a_build_that_chooses_an_address(change):
    project, sources = change(S.read(PROJECT), plugin())
    assert Link.build(project, sources) != []


@pytest.mark.parametrize(
    "change",
    [
        lambda s: {**s, "plugin/Core/Application.cs": s["plugin/Core/Application.cs"] + "\nvoid X() { ServiceLink.Instance.Start(base.Application, local.Executor, u, t, out d); }"},
        lambda s: {**s, "plugin/UI/Other.cs": "var a = LoginWindow.Ask(u, r, out t);"},
        lambda s: {**s, "plugin/UI/Other.cs": "McpSessionToken.Save(t);"},
        lambda s: {**s, COMMAND: s[COMMAND].replace("McpSessionToken.Save(token);", "McpSessionToken.Save(other);")},
        lambda s: {**s, LOGIN: s[LOGIN].replace(".LoginAsync(email, _password.Password)", ".PostStringAsync(\"/auth/token\", body)")},
        lambda s: {**s, LOGIN: s[LOGIN] + "\nvar h = new HttpClient();"},
        lambda s: {**s, LOGIN: s[LOGIN].replace("new CemApiClient(service.SignInUrl)", "new CemApiClient(ServiceChoice.Nes.SignInUrl)")},
        lambda s: {**s, LOGIN: s[LOGIN].replace("Chosen = service;", "Chosen = Selected;")},
        lambda s: {**s, "plugin/UI/Other.cs": "ServiceChoiceFile.Save(ServiceChoice.ThisComputer);"},
        lambda s: {**s, COMMAND: s[COMMAND].replace("ServiceChoiceFile.Save(chosen);\n", "")},
        lambda s: {**s, COMMAND: s[COMMAND].replace("remembered = service = chosen;", "remembered = chosen;")},
        lambda s: {**s, "plugin/UI/Other.cs": "McpSessionToken.Clear();"},
    ],
    ids=["start-at-start-up", "login-elsewhere", "save-elsewhere", "save-other-token", "login-not-cem-api", "own-http",
         "sign-in-fixed", "chosen-reread", "choice-saved-elsewhere", "choice-not-saved", "choice-not-kept",
         "session-cleared-elsewhere"],
)
def test_the_starter_check_catches_a_link_off_the_gated_path(change):
    assert Link.starters(change(plugin())) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("McpSessionToken.Delete(token);\n            _logger.Info", "_logger.Info"),
        ("UnhookShutdown();\n            End(", "UnhookShutdown();\n            Noop("),
        ("            HookShutdown(uiApp);\n", ""),
        ('_logger.Info("Attached to the RevitMCP service at {0}", _uri);', '_logger.Info("Attached with {0}", _token);'),
        ("public const int CloseSignIn = 4401;", "public const int CloseSignIn = 4000;"),
        ("if (token != keep) McpSessionToken.Delete(token);", "McpSessionToken.Delete(token);"),
    ],
    ids=["file-kept", "stop-keeps-link", "closing-ignored", "token-logged", "close-code", "restart-deletes-new"],
)
def test_the_session_check_catches_a_session_left_behind(old, new):
    text = code(RELAY)
    assert old in text, old
    assert Link.session(text.replace(old, new)) != []


# SEC-3 and QA-3 (fix batch 1): the session goes in the clear only to this user's own listener, and the sign-in service
# being unavailable never costs the session.


class Batch1:
    @staticmethod
    def owner_check(relay: str) -> list[str]:
        wrong = []
        opening = S.between(relay, "private async Task<Link> OpenAsync(", "private async Task RunAsync(")
        check = re.search(r'if \(uri\.Scheme == "ws"\) LoopbackListenerOwner\.RequireCurrentUser\(uri\.Port\);', opening)
        header = opening.find('SetRequestHeader("Authorization"')
        if check is None:
            wrong.append("a ws:// link sends the session without checking who listens")
        elif header < 0 or check.start() > header:
            wrong.append("the listener's owner is checked after the session is set")
        return wrong

    @staticmethod
    def owner_rule(owner: str) -> list[str]:
        wrong = []
        check = S.between(owner, "public static void Check(", "public static ICollection<int> ListenerProcesses(")
        for pattern, why in (
            (r"if \(pids\.Count == 0\)\s*throw new InvalidOperationException", "no listener is not refused"),
            (r"if \(owner == null\)\s*throw new InvalidOperationException", "an owner that cannot be read is not refused"),
            (r"if \(!owner\.Equals\(me\)\)\s*throw new InvalidOperationException", "another user's listener is not refused"),
        ):
            if not re.search(pattern, check):
                wrong.append(why)
        if not re.search(r"RequireCurrentUser\(int port\) =>\s*Check\(port, ListenerProcesses\(port\), ProcessUser, WindowsIdentity\.GetCurrent\(\)\.User\);", owner):
            wrong.append("the check is not made against the current Windows user")
        return wrong

    @staticmethod
    def keeps_session(relay: str) -> list[str]:
        wrong = []
        if not re.search(r"if \(tried\.Refused && !EndsTheSession\(tried\.CloseCode\)\)\s*\{\s*_logger\.Warning\([^\n]*\);\s*continue;\s*\}\s*again = tried;", relay):
            wrong.append("a reconnect refused for another reason than 4401/4409 ends the link")
        if not re.search(r"private static bool EndsTheSession\(int\? closeCode\) => closeCode == CloseSignIn \|\| closeCode == CloseReplaced;", relay):
            wrong.append("something other than 4401 and 4409 ends the session")
        if not re.search(r"public const int CloseTryAgain = 4503;", relay):
            wrong.append("the service's try-again close code is not 4503")
        return wrong


OWNER = "plugin/Security/LoopbackListenerOwner.cs"


def test_a_plain_ws_link_sends_the_session_only_to_this_users_listener():
    assert Batch1.owner_check(code(RELAY)) == []
    assert Batch1.owner_rule(code(OWNER)) == []


def test_the_sign_in_service_unavailable_keeps_the_session_and_retries():
    assert Batch1.keeps_session(code(RELAY)) == []


def test_the_add_ins_try_again_code_is_the_services():
    from cem_revit_mcp.service import RevitMcpService

    assert f"public const int CloseTryAgain = {RevitMcpService.CLOSE_UNAVAILABLE};" in code(RELAY)
    assert f"public const int CloseSignIn = {RevitMcpService.CLOSE_SIGN_IN};" in code(RELAY)


@pytest.mark.parametrize(
    "old, new",
    [
        ('            if (uri.Scheme == "ws") LoopbackListenerOwner.RequireCurrentUser(uri.Port);\n', ""),
        ('if (uri.Scheme == "ws") LoopbackListenerOwner', 'if (uri.Scheme == "wss") LoopbackListenerOwner'),
    ],
    ids=["no-check", "wrong-scheme"],
)
def test_the_owner_pin_catches_a_session_sent_unchecked(old, new):
    text = code(RELAY)
    assert old in text
    assert Batch1.owner_check(text.replace(old, new)) != []


def test_the_owner_pin_catches_the_check_after_the_header():
    text = code(RELAY)
    line = '            if (uri.Scheme == "ws") LoopbackListenerOwner.RequireCurrentUser(uri.Port);\n'
    moved = text.replace(line, "").replace("socket.Options.KeepAliveInterval", line.strip() + "\n            socket.Options.KeepAliveInterval")
    assert Batch1.owner_check(moved) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("if (!owner.Equals(me))", "if (owner == null && !owner.Equals(me))"),
        ("if (pids.Count == 0)", "if (pids.Count < 0)"),
        ("if (owner == null)\n", "if (false)\n"),
        ("WindowsIdentity.GetCurrent().User", "new SecurityIdentifier(\"S-1-5-18\")"),
    ],
    ids=["any-owner", "no-listener-ok", "unreadable-ok", "not-current-user"],
)
def test_the_owner_rule_pin_catches_a_loosened_rule(old, new):
    text = code(OWNER)
    assert old in text, old
    assert Batch1.owner_rule(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("continue;\n                        }\n                        again = tried;", "}\n                        again = tried;"),
        ("closeCode == CloseSignIn || closeCode == CloseReplaced;", "closeCode != null;"),
        ("public const int CloseTryAgain = 4503;", "public const int CloseTryAgain = 1011;"),
    ],
    ids=["refusal-ends", "any-close-ends", "code-changed"],
)
def test_the_keep_pin_catches_a_session_lost_to_an_outage(old, new):
    text = code(RELAY)
    assert old in text, old
    assert Batch1.keeps_session(text.replace(old, new)) != []


# The "connected" dialog names the account and its role (found live 2026-12-01: an admin read the old wording as
# read-only). The role comes from CEM_API's /auth/me through CemApiClient, after the login, never from the add-in alone.
# The login spells no CEM_API route: it calls CemApiClient.GetMeAsync (root 0023, CEMENGAL/CEM_Workspace#21).


class Account:
    @staticmethod
    def login(login: str) -> list[str]:
        wrong = []
        if not re.search(r"Token = client\.AccessToken;\s*Account = await MeAsync\(client\);", login):
            wrong.append("the login does not ask /auth/me for the account right after signing in")
        if not re.search(r"ConnectedAccount\.FromMe\(await client\.GetMeAsync\(\)\)", login):
            wrong.append("the account is not read from CEM_API's /auth/me through CemApiClient.GetMeAsync")
        return wrong

    @staticmethod
    def dialog(command: str) -> list[str]:
        wrong = []
        if not re.search(r"LoginWindow\.Ask\([^;]*out account, out token\);", command):
            wrong.append("the command does not keep the account the login returned")
        # CEMENGAL/CEM_Workspace#59: the dialog also names this Revit, as the person's MCP client lists it.
        if not re.search(r"outcome == ServiceLink\.Outcome\.Connected\s*\?\s*ConnectedAccount\.Message\(serviceUrl, account, link\.ThisRevit\)", command):
            wrong.append("the connected dialog does not name the account and role")
        if "read-only on this PC too" in command:
            wrong.append("the ambiguous 'read-only on this PC too' wording is back")
        return wrong


def test_the_connected_dialog_names_the_account_and_role_from_auth_me():
    assert Account.login(code(LOGIN)) == []
    assert Account.dialog(code(COMMAND)) == []


@pytest.mark.parametrize(
    "old, new",
    [
        ("Account = await MeAsync(client);", ""),
        ("client.GetMeAsync()", 'client.GetStringAsync("/auth/whoami")'),
        ("client.GetMeAsync()", 'client.GetStringAsync("/auth/me")'),
    ],
    ids=["no-ask", "other-route", "route-spelled"],
)
def test_the_account_pin_catches_a_login_that_does_not_ask_auth_me(old, new):
    text = code(LOGIN)
    assert old in text
    assert Account.login(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("out account, out token);", "out _, out token);"),
        ("ConnectedAccount.Message(serviceUrl, account, link.ThisRevit)", '"Open Server: connected, read-only on this PC too."'),
        ("ConnectedAccount.Message(serviceUrl, account, link.ThisRevit)", "ConnectedAccount.Message(serviceUrl, account)"),
    ],
)
def test_the_account_pin_catches_a_dialog_without_the_account(old, new):
    text = code(COMMAND)
    assert old in text
    assert Account.dialog(text.replace(old, new)) != []


# CEMENGAL/CEM_Workspace#47: the sign-in window's «Servicio» choice, a fixed list never typed, held while the sign-in
# runs; the command uses the remembered choice, and 'Sign in' always reaches the window, where the choice is.


class Choice:
    @staticmethod
    def window(login: str) -> list[str]:
        wrong = []
        if not re.search(r"_service = new ComboBox \{ IsEditable = false, ItemsSource = ServiceChoice\.All,", login):
            wrong.append("the «Servicio» list is not the fixed list, or it can be typed in")
        if re.findall(r"new TextBox\b", login) != ["new TextBox"] or not re.search(r"_email = new TextBox\b", login):
            wrong.append("the window has a text box other than the email (a typed address)")
        if not re.search(r"_service\.SelectedItem = service \?\? ServiceChoice\.Default;", login):
            wrong.append("the window does not open on the remembered choice, or NES")
        sign_in = S.between(login, "private async void OnSignIn(")
        if not re.search(r"ServiceChoice service = Selected;\s*_signIn\.IsEnabled = false;\s*_service\.IsEnabled = false;", sign_in):
            wrong.append("the choice can change while the sign-in runs")
        if not re.search(r"public static Answer Ask\(ServiceChoice service, string reason, out ServiceChoice chosen, out ConnectedAccount account, out string token\)", login):
            wrong.append("the window does not return the choice it signed in for")
        if not re.search(r"chosen = answer == Answer\.SignedIn \? window\.Chosen : null;", login):
            wrong.append("a choice is returned without a sign-in")
        return wrong

    @staticmethod
    def command(command: str) -> list[str]:
        wrong = []
        if not re.search(r"ServiceChoice remembered = ServiceChoiceFile\.Read\(\);\s*ServiceChoice service = remembered \?\? ServiceChoice\.Default;", command):
            wrong.append("the command does not start from the remembered choice, or NES")
        starts = re.findall(r"link\.Start\(base\.Application, local\.Executor, ([^,]+), token, out detail\)", command)
        if not starts or any(s != "service.ServiceUrl" for s in starts):
            wrong.append(f"the link does not go to the chosen service: {starts}")
        if not re.search(r"LoginWindow\.Ask\(service, detail, out ServiceChoice chosen, out account, out token\);", command):
            wrong.append("the window does not open on the remembered choice")
        if not re.search(r"if \(token != null && startedHere\)\s*\{\s*StartLocal\(\);\s*outcome = link\.Start\(", command):
            wrong.append("'Sign in' reconnects with the saved session instead of opening the window")
        if re.search(r"ServiceAddress\.(Nes|ThisComputer)\w*Url|ServiceChoice\.(Nes|ThisComputer)\b", command):
            wrong.append("the command names a service of its own instead of the person's choice")
        return wrong


def test_the_window_offers_the_fixed_list_never_a_typed_address_and_holds_the_choice_while_signing_in():
    assert Choice.window(code(LOGIN)) == []


def test_the_command_uses_the_remembered_choice_and_sign_in_always_reaches_the_window():
    assert Choice.command(code(COMMAND)) == []


@pytest.mark.parametrize(
    "old, new",
    [
        ("new ComboBox { IsEditable = false,", "new ComboBox { IsEditable = true,"),
        ("ItemsSource = ServiceChoice.All,", "ItemsSource = new[] { ServiceChoice.Nes },"),
        ("private readonly TextBox _email", "private readonly TextBox _address = new TextBox();\n        private readonly TextBox _email"),
        ("_service.SelectedItem = service ?? ServiceChoice.Default;", "_service.SelectedItem = ServiceChoice.ThisComputer;"),
        ("_service.IsEnabled = false;\n", ""),
        ("chosen = answer == Answer.SignedIn ? window.Chosen : null;", "chosen = window.Selected;"),
    ],
    ids=["typed", "other-list", "address-box", "not-remembered", "changes-mid-sign-in", "chosen-without-sign-in"],
)
def test_the_window_check_catches_a_choice_that_is_not_the_fixed_one(old, new):
    text = code(LOGIN)
    assert old in text, old
    assert Choice.window(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("ServiceChoice service = remembered ?? ServiceChoice.Default;", "ServiceChoice service = ServiceChoice.Default;"),
        ("local.Executor, service.ServiceUrl, token, out detail);\n                }\n                while",
         "local.Executor, ServiceAddress.NesServiceUrl, token, out detail);\n                }\n                while"),
        ("LoginWindow.Ask(service, detail,", "LoginWindow.Ask(ServiceChoice.Default, detail,"),
        ("if (token != null && startedHere)", "if (token != null)"),
    ],
    ids=["choice-ignored", "service-fixed", "window-not-remembered", "sign-in-reconnects"],
)
def test_the_command_check_catches_a_service_that_is_not_the_persons_choice(old, new):
    text = code(COMMAND)
    assert old in text, old
    assert Choice.command(text.replace(old, new)) != []


# CEMENGAL/CEM_Workspace#47 fix batch (QA-1, QA-4, SEC-1, I-2): a saved session only ever sits beside the entry it was
# issued for. It is reused only when service.json names an entry; with none (a session saved before #47, or an unreadable
# file) it is deleted, unsent. After a sign-in for another entry (or with none remembered), it goes first, and the
# command stops with a message while it cannot; then the choice, then the new session. The bridge's reading of the
# session file is unchanged. The primitives (McpSessionToken.Clear, ProtectedTokenFile.DeleteAny) run in
# tests/plugin/test_service_choice.py.
# Fix batch (QA-2, SEC-2): a protected file is read only through the path its writer accepts: ServiceChoiceFile reads
# through ProtectedTokenFile.ReadAccepted, which refuses what Write refuses (a reparse point at Cemengal, RevitMCP or the
# file, before and after the read; a folder of another owner) and bounds the size. Its junction cases run in
# tests/plugin/test_service_choice.py; the owner check, which needs another account, is pinned here.
# Last fix (QA-8, SEC-3): the delete too. The three-level rule is one private check, RefuseLinkedPath, which Write,
# ReadAccepted and DeleteAny all call, before and after; no copy of it anywhere else in ProtectedTokenFile.

MEMORY = "plugin/Security/ServiceChoiceFile.cs"
TOKEN_BASE = "plugin/Security/ProtectedTokenFile.cs"
ACCEPTED = ("protected static string ReadAccepted(", "protected static bool FixedTimeEquals(")
DELETE = ("protected static bool DeleteAny(", "protected static string ReadAccepted(")
LINKED = ("private static void RefuseLinkedPath(", "protected static bool DeleteAny(")


class Session:
    @staticmethod
    def rule(command: str) -> list[str]:
        wrong = []
        if not re.search(
            r"ServiceChoice remembered = ServiceChoiceFile\.Read\(\);\s*ServiceChoice service = remembered \?\? ServiceChoice\.Default;\s*"
            r"if \(remembered == null\) McpSessionToken\.Clear\(\);\s*string token = remembered != null \? McpSessionToken\.Read\(\) : null;",
            command,
        ):
            wrong.append("a saved session is reused, or kept, with no remembered entry beside it")
        if len(re.findall(r"McpSessionToken\.Read\(", command)) != 1:
            wrong.append("the command reads the saved session elsewhere")
        if not re.search(
            r"if \(login == LoginWindow\.Answer\.ReadOnly\) break;\s*"
            r"if \(chosen != remembered && !McpSessionToken\.Clear\(\)\)\s*\{\s*TaskDialog\.Show\(\"revitMCP\",[^;]*\);\s*"
            r"if \(startedHere\) local\.Stop\(\);\s*return;\s*\}\s*"
            r"ServiceChoiceFile\.Save\(chosen\);\s*remembered = service = chosen;\s*McpSessionToken\.Save\(token\);",
            command,
        ):
            wrong.append("a session of another entry is not gone, or the command goes on silently, before the new entry and its session are saved")
        return wrong

    @staticmethod
    def reader(memory: str, base: str) -> list[str]:
        wrong = []
        if not re.search(r"internal static ServiceChoice Read\(string folder\) => Parse\(ReadAccepted\(folder, FileName, MaxBytes\)\);", memory):
            wrong.append("the remembered file is not read through the path its writer accepts")
        if re.search(r"\bFile\.|\bFileInfo\b|\bDirectory\.|McpLocalFiles\.", memory):
            wrong.append("the remembered file is read by a path of its own")
        accepted = S.between(base, *ACCEPTED)
        if not re.search(
            r"string file = Path\.Combine\(folder, name\);\s*RefuseLinkedPath\(file\);\s*"
            r"if \(!File\.Exists\(file\) \|\| new FileInfo\(file\)\.Length > maxBytes\) return null;\s*"
            r"RefuseForeignOwner\(folder\);\s*string text = File\.ReadAllText\(file\);\s*"
            r"RefuseLinkedPath\(file\);\s*return text;",
            accepted,
        ):
            wrong.append("the reader does not refuse what the writer refuses (a reparse point at each level, a foreign owner) or read a bounded file")
        if len(re.findall(r"File\.ReadAllText\(", accepted)) != 1 or not re.search(r"catch\s*\{\s*return null;\s*\}", accepted):
            wrong.append("the reader reads twice, or an error escapes it")
        return wrong

    @staticmethod
    def linked(base: str) -> list[str]:
        wrong = []
        if not re.search(
            r"private static void RefuseLinkedPath\(string file\)\s*\{\s*string folder = Path\.GetDirectoryName\(file\);\s*"
            r"McpLocalFiles\.RefuseReparsePoint\(Path\.GetDirectoryName\(folder\), folder, file\);\s*\}",
            base,
        ):
            wrong.append("the protected path's rule does not refuse a reparse point at Cemengal, RevitMCP and the file")
        if len(re.findall(r"McpLocalFiles\.RefuseReparsePoint\(", base)) != 1:
            wrong.append("the protected path's rule is copied instead of called")
        delete = S.between(base, *DELETE)
        if not re.search(
            r"try\s*\{\s*RefuseLinkedPath\(file\);\s*if \(File\.Exists\(file\)\) File\.Delete\(file\);\s*"
            r"RefuseLinkedPath\(file\);\s*return !File\.Exists\(file\);\s*\}\s*catch\s*\{\s*return false;\s*\}",
            delete,
        ):
            wrong.append("the delete does not go only through the path the writer accepts, or answers true when refused")
        write = S.between(base, "protected static void Write(", "private static ")
        if not re.search(
            r"RefuseLinkedPath\(file\);\s*Directory\.CreateDirectory\(folder\);\s*RefuseLinkedPath\(file\);[\s\S]*?ReplaceWithRetry[\s\S]*?RefuseLinkedPath\(file\);",
            write,
        ):
            wrong.append("the writer does not apply the protected path's rule before and after")
        return wrong


def test_a_saved_session_only_ever_sits_beside_the_entry_it_was_issued_for():
    assert Session.rule(code(COMMAND)) == []


def test_the_remembered_choice_is_read_only_through_the_path_its_writer_accepts():
    assert Session.reader(code(MEMORY), code(TOKEN_BASE)) == []


def test_write_read_and_delete_share_one_rule_for_the_protected_path():
    assert Session.linked(code(TOKEN_BASE)) == []


@pytest.mark.parametrize(
    "old, new",
    [
        ("string token = remembered != null ? McpSessionToken.Read() : null;", "string token = McpSessionToken.Read();"),
        ("if (remembered == null) McpSessionToken.Clear();\n", ""),
        ("McpSessionToken.Save(token);\n                    StartLocal();", "McpSessionToken.Save(token);\n                    token = McpSessionToken.Read();\n                    StartLocal();"),
        ("if (chosen != remembered && !McpSessionToken.Clear())", "McpSessionToken.Clear();\n                    if (false)"),
        ("if (chosen != remembered && !McpSessionToken.Clear())", "if (chosen == null && !McpSessionToken.Clear())"),
        ("if (login == LoginWindow.Answer.ReadOnly) break;", "if (login == LoginWindow.Answer.ReadOnly) break;\n                    ServiceChoiceFile.Save(chosen);"),
        ("TaskDialog.Show(\"revitMCP\",\n                            $\"No se ha conectado", "_logger.Info(\n                            $\"No se ha conectado"),
        ("if (startedHere) local.Stop();\n                        return;\n                    }\n                    ServiceChoiceFile", "if (startedHere) local.Stop();\n                    }\n                    ServiceChoiceFile"),
        ("ServiceChoiceFile.Save(chosen);\n                    remembered = service = chosen;\n                    McpSessionToken.Save(token);",
         "McpSessionToken.Save(token);\n                    ServiceChoiceFile.Save(chosen);\n                    remembered = service = chosen;"),
        ("remembered = service = chosen;", "service = chosen;"),
    ],
    ids=["reused-without-entry", "kept-without-entry", "read-elsewhere", "clear-not-checked", "same-entry-assumed",
         "choice-before-clear", "goes-on-silently", "goes-on-after-message", "session-before-choice", "remembered-stale"],
)
def test_the_session_check_catches_a_session_beside_another_entry(old, new):
    text = code(COMMAND)
    assert old in text, old
    assert Session.rule(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "path, old, new",
    [
        (MEMORY, "Parse(ReadAccepted(folder, FileName, MaxBytes))", "Parse(File.ReadAllText(Path.Combine(folder, FileName)))"),
        (MEMORY, "private ServiceChoiceFile() { }", "private ServiceChoiceFile() { }\n        private static bool Linked(string f) => McpLocalFiles.IsReparsePoint(f);"),
        (TOKEN_BASE, "RefuseLinkedPath(file);\n                if", "McpLocalFiles.RefuseReparsePoint(file);\n                if"),
        (TOKEN_BASE, "RefuseLinkedPath(file);\n                return text;", "return text;"),
        (TOKEN_BASE, "RefuseForeignOwner(folder);\n                string text", "string text"),
        (TOKEN_BASE, " || new FileInfo(file).Length > maxBytes", ""),
        (TOKEN_BASE, "string text = File.ReadAllText(file);", "string text = File.ReadAllText(file); text = File.ReadAllText(file);"),
        (TOKEN_BASE, "catch\n            {\n                return null;", "catch (IOException)\n            {\n                return null;"),
    ],
    ids=["own-read", "own-check", "parent-not-checked", "not-checked-after", "owner-not-checked", "unbounded", "read-twice",
         "error-escapes"],
)
def test_the_reader_check_catches_a_read_the_writer_would_refuse(path, old, new):
    texts = {MEMORY: code(MEMORY), TOKEN_BASE: code(TOKEN_BASE)}
    span = S.between(texts[TOKEN_BASE], *ACCEPTED) if path == TOKEN_BASE else texts[MEMORY]
    assert span.count(old) == 1, old
    texts[path] = texts[path].replace(span, span.replace(old, new))
    assert Session.reader(texts[MEMORY], texts[TOKEN_BASE]) != []


@pytest.mark.parametrize(
    "span, old, new",
    [
        (LINKED, "McpLocalFiles.RefuseReparsePoint(Path.GetDirectoryName(folder), folder, file);", "McpLocalFiles.RefuseReparsePoint(folder, file);"),
        (LINKED, "McpLocalFiles.RefuseReparsePoint(Path.GetDirectoryName(folder), folder, file);", "McpLocalFiles.RefuseReparsePoint(file);"),
        (DELETE, "RefuseLinkedPath(file);\n                if (File.Exists", "McpLocalFiles.RefuseReparsePoint(file);\n                if (File.Exists"),
        (DELETE, "RefuseLinkedPath(file);\n                if (File.Exists",
         "McpLocalFiles.RefuseReparsePoint(Path.GetDirectoryName(Path.GetDirectoryName(file)), Path.GetDirectoryName(file), file);\n                if (File.Exists"),
        (DELETE, "RefuseLinkedPath(file);\n                if (File.Exists", "if (File.Exists"),
        (DELETE, "RefuseLinkedPath(file);\n                return", "return"),
        (DELETE, "catch\n            {\n                return false;", "catch\n            {\n                return true;"),
        (("protected static void Write(", "private static "), "RefuseLinkedPath(file);\n            Directory.CreateDirectory", "Directory.CreateDirectory"),
    ],
    ids=["folder-and-file-only", "file-only", "delete-file-only", "delete-own-copy", "delete-unchecked", "delete-not-rechecked",
         "delete-refusal-true", "write-unchecked-before"],
)
def test_the_shared_rule_check_catches_a_level_left_out_or_a_copy(span, old, new):
    base = code(TOKEN_BASE)
    part = S.between(base, *span)
    assert part.count(old) == 1, old
    assert Session.linked(base.replace(part, part.replace(old, new))) != []


# CEMENGAL/CEM_Workspace#59: several Revits per person. The link names this Revit's session on connect, so a reconnect
# replaces only its own; this Revit's own copy of the session is written only when its link attaches, from the gated
# Start, and goes with the link.


class Sessions:
    @staticmethod
    def check(relay: str, sources: dict[str, str]) -> list[str]:
        wrong = []
        start = S.between(relay, "public Outcome Start(", "public override void Stop()")
        end = S.between(relay, "private void End(", "private async Task<Link> OpenAsync(")
        if not re.search(r"_uri = ServiceAddress\.ConnectUri\(serviceUrl, ServiceSession\.Id\);", start):
            wrong.append("the link does not name this Revit's session")
        if not re.search(r"HookShutdown\(uiApp\);[\s\S]*McpSessionToken\.SaveOwn\(ServiceSession\.Id, token\);", start):
            wrong.append("this Revit's own session copy is not written only once its link attached")
        if not re.search(r"McpSessionToken\.DeleteOwn\(ServiceSession\.Id\);", end):
            wrong.append("this Revit's own session copy outlives its link")
        for path, text in sources.items():
            if path != RELAY and re.search(r"McpSessionToken\.(SaveOwn|DeleteOwn)\(", text):
                wrong.append(f"{path} writes or deletes a Revit's own session copy")
        if "another Revit of the same user" in relay:
            wrong.append("4409 is still worded as another Revit taking over")
        return wrong


def test_the_link_names_its_session_and_keeps_its_own_session_copy_only_while_attached():
    assert Sessions.check(code(RELAY), plugin()) == []


@pytest.mark.parametrize(
    "change",
    [
        lambda r, s: (r.replace("ServiceAddress.ConnectUri(serviceUrl, ServiceSession.Id)", "ServiceAddress.ConnectUri(serviceUrl)"), s),
        lambda r, s: (r.replace("                McpSessionToken.SaveOwn(ServiceSession.Id, token);\n", ""), s),
        lambda r, s: (r.replace("McpSessionToken.DeleteOwn(ServiceSession.Id);", ""), s),
        lambda r, s: (r, {**s, "plugin/UI/Other.cs": "McpSessionToken.SaveOwn(id, t);"}),
        lambda r, s: (r + "\n// another Revit of the same user\n", s),
    ],
    ids=["no-session", "own-copy-never-written", "own-copy-kept", "own-copy-elsewhere", "4409-wording"],
)
def test_the_session_pin_catches_a_link_that_mixes_revits(change):
    relay, sources = change(code(RELAY), plugin())
    assert Sessions.check(relay, sources) != []
