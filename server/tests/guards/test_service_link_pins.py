"""Pins the Revit add-in's link to the RevitMCP service (CEMENGAL/CEM_Workspace#21) in its C# source.

The C# runs only inside Revit (exempt, 0016), so these pins read the source:
1. the service's address: https:// for any host, plain http:// (and so ws://) only for this machine (localhost, 127.0.0.1);
   a Release build points at production over https, through the VPN (https://vpn.cemengal.app, CEMENGAL/CEM_Workspace#41),
   a Debug build at the service on this machine;
2. the link starts only from the RevitAuth-gated command, after the licence, and so does the login dialog; the
   session token is saved only there, from that dialog, and the dialog signs in with CEM_API's own login
   (CemApiClient.LoginAsync, root 0023);
3. the session file goes with the link: deleted when it ends (Stop, an expired session, Revit closing), and the
   token never reaches a log.
Each check is a function over text; the tests at the end prove each one catches a violation on a synthetic snippet.
"""

import re

import pytest

from .source import RepoSource as S

SETTINGS = "plugin/Configuration/ServiceAddress.cs"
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
        # CEMENGAL/CEM_Workspace#41: production through the VPN only (CEM_APIProxy's Caddy); no old public address kept.
        if not re.search(r'ProductionUrl = "https://vpn\.cemengal\.app";', text):
            wrong.append("production is not https://vpn.cemengal.app")
        if not re.search(r'DevelopmentUrl = "http://(?:localhost|127\.0\.0\.1):\d+";', text):
            wrong.append("development is not this machine")
        if not re.search(r"#if CEM_SERVICE_DEVELOPMENT\s*public const string BuiltInUrl = DevelopmentUrl;\s*#else\s*public const string BuiltInUrl = ProductionUrl;", text):
            wrong.append("a Release build does not point at production")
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
        if not re.search(r"Require\(BuiltInUrl\)", text):
            wrong.append("the configured address is not checked")
        return wrong

    @staticmethod
    def starters(sources: dict[str, str]) -> list[str]:
        wrong = []
        for name, pattern in (
            ("ServiceLink.Start", r"\.Start\(\s*base\.Application,\s*local\.Executor"),
            ("LoginWindow.Ask", r"LoginWindow\.Ask\("),
            ("McpSessionToken.Save", r"McpSessionToken\.Save\("),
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
        if not re.search(r"LoginWindow\.Answer login = LoginWindow\.Ask\([^;]*out token\);[\s\S]*?if \(login == LoginWindow\.Answer\.ReadOnly\) break;\s*McpSessionToken\.Save\(token\);", command):
            wrong.append("the saved session is not the one the login dialog returned")
        login = sources.get(LOGIN, "")
        if not re.search(r"new CemApiClient\(_cemApiUrl\)[\s\S]*?\.LoginAsync\(email, _password\.Password\)[\s\S]*?Token = client\.AccessToken;", login):
            wrong.append("the login dialog does not sign in with CemApiClient.LoginAsync")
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


def test_the_service_is_https_or_this_machine_only_and_a_release_build_is_production():
    assert Link.addresses(code(SETTINGS)) == []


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
        ('"https://vpn.cemengal.app"', '"https://cemengal.app"'),
        ('"http://localhost:7445"', '"http://nes:7445"'),
        ("public const string BuiltInUrl = ProductionUrl;", "public const string BuiltInUrl = DevelopmentUrl;"),
        ("uri.Scheme == Uri.UriSchemeHttp && IsThisMachine(uri)", "uri.Scheme == Uri.UriSchemeHttp"),
        ('|| uri.Host == "127.0.0.1";', '|| uri.Host.StartsWith("127.");'),
        ('? "wss" : "ws"', '? "ws" : "ws"'),
        ("var uri = new Uri(Require(serviceUrl));", "var uri = new Uri(serviceUrl);"),
    ],
    ids=["production-http", "production-public-door", "dev-off-machine", "release-dev", "http-anywhere", "loopback-widened",
         "no-wss", "uri-unchecked"],
)
def test_the_address_check_catches_a_service_reached_in_the_clear(old, new):
    text = code(SETTINGS)
    assert old in text
    assert Link.addresses(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "change",
    [
        lambda s: {**s, "plugin/Core/Application.cs": s["plugin/Core/Application.cs"] + "\nvoid X() { ServiceLink.Instance.Start(base.Application, local.Executor, u, t, out d); }"},
        lambda s: {**s, "plugin/UI/Other.cs": "var a = LoginWindow.Ask(u, r, out t);"},
        lambda s: {**s, "plugin/UI/Other.cs": "McpSessionToken.Save(t);"},
        lambda s: {**s, COMMAND: s[COMMAND].replace("McpSessionToken.Save(token);", "McpSessionToken.Save(other);")},
        lambda s: {**s, LOGIN: s[LOGIN].replace(".LoginAsync(email, _password.Password)", ".PostStringAsync(\"/auth/token\", body)")},
        lambda s: {**s, LOGIN: s[LOGIN] + "\nvar h = new HttpClient();"},
    ],
    ids=["start-at-start-up", "login-elsewhere", "save-elsewhere", "save-other-token", "login-not-cem-api", "own-http"],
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
        if not re.search(r"outcome == ServiceLink\.Outcome\.Connected\s*\?\s*ConnectedAccount\.Message\(serviceUrl, account\)", command):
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
        ("ConnectedAccount.Message(serviceUrl, account)", '"Open Server: connected, read-only on this PC too."'),
    ],
)
def test_the_account_pin_catches_a_dialog_without_the_account(old, new):
    text = code(COMMAND)
    assert old in text
    assert Account.dialog(text.replace(old, new)) != []
