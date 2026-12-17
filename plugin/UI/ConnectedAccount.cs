using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

namespace CEM_RevitMCP.UI
{
    /// <summary>
    /// The CEM account this Revit is connected to the RevitMCP service with, and how the CEM_RevitMCP command words it
    /// (CEMENGAL/CEM_Workspace#21). Found live (2026-12-01): an admin read "with your CEM role's tools; read-only on this
    /// PC too" as read-only, so the dialog names the account and its role, read from CEM_API's <c>/auth/me</c> right
    /// after the login. A reconnect with the saved session has no login to ask, so it names the last sign-in instead of
    /// guessing a role. The token is never part of it.
    /// </summary>
    public sealed class ConnectedAccount
    {
        private const string ReadOnlyHere = "Without signing in, this PC's direct mode is read-only.";

        public ConnectedAccount(string email, string role)
        {
            Email = email;
            Role = role;
        }

        public string Email { get; }

        public string Role { get; }

        /// <summary>The account in CEM_API's <c>/auth/me</c> answer, or null when it is not a user with an email and a role.</summary>
        public static ConnectedAccount FromMe(string body)
        {
            if (string.IsNullOrWhiteSpace(body)) return null;
            try
            {
                if (!(JToken.Parse(body) is JObject me)) return null;
                string email = (me["email"] as JValue)?.Value as string;
                string role = (me["role"] as JValue)?.Value as string;
                return string.IsNullOrWhiteSpace(email) || string.IsNullOrWhiteSpace(role) ? null : new ConnectedAccount(email, role);
            }
            catch (JsonException)
            {
                return null;
            }
        }

        /// <summary>The "connected" dialog's text: the service, the account and its role, and what the direct mode is.</summary>
        public static string Message(string serviceUrl, ConnectedAccount account) =>
            account != null
                ? $"Connected to the RevitMCP service at {serviceUrl} as {account.Email} (role {account.Role}). {ReadOnlyHere}"
                : $"Connected to the RevitMCP service at {serviceUrl} with the session of your last sign-in, with that account's role. {ReadOnlyHere}";

        /// <summary>
        /// The same, naming this Revit as the person's MCP client lists it (CEMENGAL/CEM_Workspace#59): with several Revits
        /// connected, the client binds one by this label's session.
        /// </summary>
        public static string Message(string serviceUrl, ConnectedAccount account, string thisRevit) =>
            string.IsNullOrEmpty(thisRevit) ? Message(serviceUrl, account) : $"{Message(serviceUrl, account)} This Revit: {thisRevit}.";
    }
}
