using System;
using System.IO;
using CEM_RevitMCP.Utils;

namespace CEM_RevitMCP.Security
{
    /// <summary>
    /// The CEM session this Revit signed in to the service with (CEMENGAL/CEM_Workspace#21): the CEM_API session token the
    /// login dialog obtained, in <c>%LOCALAPPDATA%\Cemengal\RevitMCP\session-token</c>, readable only by the user and
    /// SYSTEM (<see cref="ProtectedTokenFile"/>). The add-in attaches to the service with it; Claude Code's
    /// <c>cem-revitmcp</c> entries read it as their bearer at each request (<c>python -m cem_revit_mcp --transport bridge</c>), so the same
    /// person drives the same Revit. It is deleted when the link closes and replaced at the next sign-in; an expired one
    /// makes the service close the link with 4401, and the ribbon command asks for the login again.
    /// Several Revits per person (CEMENGAL/CEM_Workspace#59): each attached Revit also keeps its own copy,
    /// <c>session-token.&lt;session id&gt;</c>, written when its link attaches and deleted when it ends, and the bridge reads
    /// the newest of them; so closing the Revit that signed in last (which deletes the shared file) leaves the others
    /// reachable. <see cref="Clear"/> removes them all.
    /// </summary>
    public sealed class McpSessionToken : ProtectedTokenFile
    {
        private const string FileName = "session-token";

        private McpSessionToken() { }

        public static string FilePath => Path.Combine(Folder, FileName);

        /// <summary>Writes the session token; throws when the file cannot be written safely.</summary>
        public static void Save(string token)
        {
            if (string.IsNullOrWhiteSpace(token)) throw new ArgumentException("An empty session token", nameof(token));
            Write(Folder, FileName, token.Trim());
        }

        /// <summary>The saved session token, or null when there is none (or it cannot be read safely).</summary>
        public static string Read()
        {
            try
            {
                string file = FilePath;
                if (McpLocalFiles.IsReparsePoint(file) || !File.Exists(file)) return null;
                string token = File.ReadAllText(file).Trim();
                return token.Length == 0 ? null : token;
            }
            catch
            {
                return null;
            }
        }

        /// <summary>Deletes the file when it still holds <paramref name="token"/>: a newer sign-in's is left alone.</summary>
        public static void Delete(string token)
        {
            if (token != null) DeleteIfHolds(FilePath, token);
        }

        /// <summary>
        /// Deletes the saved session whatever it holds; true only when none is left. A session only ever sits beside the
        /// entry it was issued for (CEMENGAL/CEM_Workspace#47), so one of another entry goes before a new one is saved.
        /// </summary>
        public static bool Clear() => ClearIn(Folder);

        /// <summary>This Revit's own copy of its session (#59), written when its link attaches; throws when it cannot be written safely.</summary>
        public static void SaveOwn(string sessionId, string token)
        {
            if (string.IsNullOrWhiteSpace(token)) throw new ArgumentException("An empty session token", nameof(token));
            Write(Folder, OwnFileName(sessionId), token.Trim());
        }

        /// <summary>Deletes this Revit's own copy of its session (#59), whatever it holds: its link ended.</summary>
        public static void DeleteOwn(string sessionId) => DeleteAny(Path.Combine(Folder, OwnFileName(sessionId)));

        // session-token.<32 hex>: the only names the bridge reads beside session-token, and the only ones Clear removes
        // (never a temp file of Write, session-token.<guid>.tmp).
        internal static string OwnFileName(string sessionId)
        {
            if (!Core.ServiceSession.IsId(sessionId)) throw new ArgumentException("Not a session id", nameof(sessionId));
            return FileName + "." + sessionId;
        }

        // The shared file and every Revit's own copy in <paramref name="folder"/>; true only when none is left. The folder
        // is a parameter only so tests/plugin/test_session_token.py can clear a scratch one.
        internal static bool ClearIn(string folder)
        {
            bool cleared = DeleteAny(Path.Combine(folder, FileName));
            string[] own;
            try
            {
                own = Directory.Exists(folder) ? Directory.GetFiles(folder, FileName + ".*") : new string[0];
            }
            catch
            {
                return false;
            }
            foreach (string file in own)
            {
                string name = Path.GetFileName(file);
                if (name.Length == FileName.Length + 33 && Core.ServiceSession.IsId(name.Substring(FileName.Length + 1)))
                    cleared &= DeleteAny(file);
            }
            return cleared;
        }
    }
}
