using System;
using System.Diagnostics;
using System.Text.RegularExpressions;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

namespace CEM_RevitMCP.Core
{
    /// <summary>
    /// This Revit's session on the RevitMCP service (CEMENGAL/CEM_Workspace#59): one person may have several Revits
    /// attached, one per session. The id is made once per Revit process and kept across reconnects and new sign-ins, so a
    /// reconnect replaces only this Revit's link on the service (4409), never another Revit's. The label (machine, Revit's
    /// process id, active document) is what the person's MCP client lists to choose a Revit (<c>revit_sessions</c>); it
    /// goes to the service in a <c>session/label</c> JSON-RPC notification (no id: nothing answers it) when the link
    /// attaches and whenever the active document changes, in the body because a document title is not ASCII. None of it is
    /// a secret: the service only ever shows a person their own sessions. Plain values, no Revit API: the link reads the
    /// active document.
    /// </summary>
    public static class ServiceSession
    {
        public const string LabelMethod = "session/label";
        // \A...\z, as the service's fullmatch: .NET's $ also matches before a trailing \n (#59 fix batch).
        private static readonly Regex SessionId = new Regex(@"\A[0-9a-f]{32}\z", RegexOptions.CultureInvariant);

        /// <summary>This Revit process's session id: 32 lowercase hex characters, the same until Revit closes.</summary>
        public static string Id { get; } = Guid.NewGuid().ToString("N");

        public static string Machine => Environment.MachineName;

        public static int ProcessId
        {
            get
            {
                using (var self = Process.GetCurrentProcess()) return self.Id;
            }
        }

        /// <summary>Whether <paramref name="value"/> is a session id as the service accepts it.</summary>
        public static bool IsId(string value) => value != null && SessionId.IsMatch(value);

        /// <summary>The <c>session/label</c> notification for this Revit, with no id; <paramref name="document"/> null when none is open.</summary>
        public static string LabelNotification(string machine, int processId, string document)
        {
            var label = new JObject
            {
                ["jsonrpc"] = "2.0",
                ["method"] = LabelMethod,
                ["params"] = new JObject
                {
                    ["machine"] = machine,
                    ["pid"] = processId,
                    ["document"] = string.IsNullOrEmpty(document) ? null : document,
                },
            };
            return label.ToString(Formatting.None);
        }

        /// <summary>How the connected dialog names this Revit: "NUCBOX · pid 1234 · Torre.rvt (session 0123abcd)".</summary>
        public static string Describe(string machine, int processId, string document, string id) =>
            $"{machine} · pid {processId} · {(string.IsNullOrEmpty(document) ? "no document" : document)} (session {Short(id)})";

        private static string Short(string id) => string.IsNullOrEmpty(id) ? "?" : id.Substring(0, Math.Min(8, id.Length));
    }
}
