using System;
using CEM_CSharpExtended.Api;

namespace CEM_RevitMCP.Configuration
{
    /// <summary>
    /// Where the RevitMCP service and CEM_API's login are (CEMENGAL/CEM_Workspace#21).
    /// <list type="bullet">
    /// <item>The service: the build decides, and nothing else (the user, 2026-11-30). A Release build points at
    /// production, <c>https://vpn.cemengal.app</c>: the NES service through the VPN only (CEMENGAL/CEM_Workspace#41),
    /// CEM_APIProxy's Caddy on the tailnet, which terminates TLS with a real certificate and forwards
    /// <c>/revit/mcp</c> and <c>/revit/connect</c>; Claude Code's <c>cem-revitmcp</c>. A Debug build points at the same
    /// service on this machine, <c>http://localhost:7445</c> (<c>cem-revitmcp-local</c>). https:// is accepted for any
    /// host; plain http:// (and so ws://) only for this machine, localhost or 127.0.0.1, where nothing crosses a
    /// network.</item>
    /// <item>CEM_API, which the login dialog signs in to: its own address rule, the one every add-in that calls CEM_API
    /// follows (<see cref="ConnectionSettings.Resolve"/>, stamped by CEM_CSharpExtended's CemConnection.props). It does
    /// not move with the service: a Release build still signs in at <c>https://cemengal.app</c>.</item>
    /// </list>
    /// </summary>
    public static class ServiceAddress
    {
        public const string ProductionUrl = "https://vpn.cemengal.app";
        public const string DevelopmentUrl = "http://localhost:7445";
        public const string ConnectPath = "/revit/connect";

#if CEM_SERVICE_DEVELOPMENT
        public const string BuiltInUrl = DevelopmentUrl;
#else
        public const string BuiltInUrl = ProductionUrl;
#endif

        /// <summary>The service's address: the build's, checked.</summary>
        public static string ServiceUrl => Require(BuiltInUrl);

        /// <summary>CEM_API's address for the login: CEM_API_URL, else the build's stamp (Debug localhost, Release production).</summary>
        public static string CemApiUrl => ConnectionSettings.Resolve(typeof(ServiceAddress).Assembly, null);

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

        private static bool IsThisMachine(Uri uri) =>
            string.Equals(uri.Host, "localhost", StringComparison.OrdinalIgnoreCase) || uri.Host == "127.0.0.1";
    }
}
