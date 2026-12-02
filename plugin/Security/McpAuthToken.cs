using System.IO;
using System.Security.Cryptography;
using System.Text;

namespace CEM_RevitMCP.Security
{
    /// <summary>
    /// The Revit socket's shared secret (decision 0022, SEC-5). The socket runs any C# through send_code_to_revit, and
    /// other local accounts (the Codex sandbox) can reach 127.0.0.1, so each listener start issues a fresh random token in
    /// <c>%LOCALAPPDATA%\Cemengal\RevitMCP\token</c>, readable only by the user and SYSTEM (<see cref="ProtectedTokenFile"/>).
    /// The Python server, running as the user, reads it and sends it as the <see cref="Param"/> param of every request;
    /// <see cref="Matches"/> checks it. The token is never logged, traced or put in an error.
    /// </summary>
    public sealed class McpAuthToken : ProtectedTokenFile
    {
        /// <summary>The JSON-RPC param that carries the token (server/cem_revit_mcp/connection.py, AUTH_PARAM).</summary>
        public const string Param = "auth";

        private const int TokenBytes = 32;

        // The token of the running listener; null when it is stopped, which refuses every request.
        private static volatile string _current;

        private McpAuthToken() { }

        public static string FilePath => Path.Combine(Folder, "token");

        /// <summary>
        /// Issues a new token and writes it, replacing the previous listener's. Throws when the file cannot be written
        /// safely; the listener must then not start.
        /// </summary>
        public static void Issue()
        {
            var bytes = new byte[TokenBytes];
            using (var rng = RandomNumberGenerator.Create()) rng.GetBytes(bytes);
            var hex = new StringBuilder(TokenBytes * 2);
            foreach (byte b in bytes) hex.Append(b.ToString("x2"));

            _current = null;
            Write(Folder, hex.ToString());
            _current = hex.ToString();
        }

        /// <summary>Forgets the token, and deletes its file when it still holds it (best effort).</summary>
        public static void Revoke()
        {
            string issued = _current;
            _current = null;
            if (issued == null) return;
            DeleteIfHolds(FilePath, issued);
        }

        /// <summary>True when <paramref name="candidate"/> is the running listener's token, compared in constant time.</summary>
        public static bool Matches(string candidate) => FixedTimeEquals(candidate, _current);

        // Issue passes Folder; tests/plugin/test_runtime.py calls it with a scratch folder.
        private static void Write(string folder, string token) => Write(folder, "token", token);
    }
}
