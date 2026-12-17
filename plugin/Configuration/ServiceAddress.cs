using System;

namespace CEM_RevitMCP.Configuration
{
    /// <summary>
    /// The addresses of the sign-in window's «Servicio» list (CEMENGAL/CEM_Workspace#47, <see cref="ServiceChoice"/>):
    /// each RevitMCP service and the CEM_API that signs in for it, written here once, in pairs.
    /// <list type="bullet">
    /// <item>NES (VPN): the service at <c>https://vpn.cemengal.app</c>, through the VPN only (CEMENGAL/CEM_Workspace#41),
    /// CEM_APIProxy's Caddy on its VPN door, reached from the office network or the office router's WireGuard
    /// (CEMENGAL/CEM_Workspace#51), which terminates TLS with a real certificate and forwards <c>/revit/mcp</c> and
    /// <c>/revit/connect</c>; Claude Code's <c>cem-revitmcp</c>. Its sign-in is CEM_API at <c>https://cemengal.app</c>, the
    /// same CEM_APIAuth whose <c>/auth/me</c> the NES service asks (the user, 2026-12-09).</item>
    /// <item>Este equipo: the service on this machine, <c>http://localhost:7445</c> (<c>cem-revitmcp-local</c>), and the
    /// development CEM_API on this machine, <c>https://localhost:443</c>.</item>
    /// </list>
    /// Neither the build nor a variable chooses them (the user, 2026-12-09, reversing «the build decides» of 2026-11-30 for
    /// the service): no <c>#if</c>, no CemConnection.props stamp, no <c>CEM_API_URL</c>, so a person's password and token go
    /// only to an address someone reviewed here. A service is https:// for any host, or plain http:// (and so ws://) only
    /// for this machine, localhost or 127.0.0.1, where nothing crosses a network; a sign-in is https:// (CemApiClient
    /// refuses anything else).
    /// </summary>
    public static class ServiceAddress
    {
        public const string NesServiceUrl = "https://vpn.cemengal.app";
        public const string NesSignInUrl = "https://cemengal.app";
        public const string ThisComputerServiceUrl = "http://localhost:7445";
        public const string ThisComputerSignInUrl = "https://localhost:443";
        public const string ConnectPath = "/revit/connect";

        /// <summary>
        /// <paramref name="url"/> without its trailing slash when it is https:// (any host), or http:// on localhost or
        /// 127.0.0.1; an absolute address with no user name or password. Anything else is refused.
        /// </summary>
        public static string Require(string url)
        {
            string trimmed = (url ?? "").Trim().TrimEnd('/');
            if (!Uri.TryCreate(trimmed, UriKind.Absolute, out Uri uri) || !string.IsNullOrEmpty(uri.UserInfo) ||
                !(uri.Scheme == Uri.UriSchemeHttps || uri.Scheme == Uri.UriSchemeHttp && IsThisMachine(uri)))
                throw new InvalidOperationException(
                    "The RevitMCP service address must be https://, or http:// on this machine only (localhost, 127.0.0.1).");
            return trimmed;
        }

        /// <summary>The add-in's WebSocket address on that service: wss:// for https://, ws:// for a loopback http://.</summary>
        public static Uri ConnectUri(string serviceUrl)
        {
            var uri = new Uri(Require(serviceUrl));
            return new UriBuilder(uri) { Scheme = uri.Scheme == Uri.UriSchemeHttps ? "wss" : "ws", Path = ConnectPath }.Uri;
        }

        /// <summary>
        /// The add-in's WebSocket address naming this Revit's session (CEMENGAL/CEM_Workspace#59): <c>?session=&lt;id&gt;</c>, a
        /// 32-hex id (<see cref="Core.ServiceSession"/>), so the service keeps one link per Revit and a reconnect replaces
        /// only its own.
        /// </summary>
        public static Uri ConnectUri(string serviceUrl, string sessionId)
        {
            if (!Core.ServiceSession.IsId(sessionId))
                throw new InvalidOperationException("A RevitMCP session id is 32 lowercase hex characters.");
            return new UriBuilder(ConnectUri(serviceUrl)) { Query = "session=" + sessionId }.Uri;
        }

        private static bool IsThisMachine(Uri uri) =>
            string.Equals(uri.Host, "localhost", StringComparison.OrdinalIgnoreCase) || uri.Host == "127.0.0.1";
    }
}
