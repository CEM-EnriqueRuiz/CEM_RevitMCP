using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text;
using System.Threading;
using CEM_RevitMCP.Utils;
using Microsoft.Win32.SafeHandles;

namespace CEM_RevitMCP.Security
{
    /// <summary>
    /// A secret in <c>%LOCALAPPDATA%\Cemengal\RevitMCP</c> that only the user and SYSTEM can read (decision 0022, SEC-5):
    /// what the listener's token (<see cref="McpAuthToken"/>) and the service session (<see cref="McpSessionToken"/>,
    /// CEMENGAL/CEM_Workspace#21) share. The remembered «Servicio» (<see cref="ServiceChoiceFile"/>,
    /// CEMENGAL/CEM_Workspace#47) is no secret, but it decides where the person's password goes, so it is written the same
    /// way. A file is written atomically through a protected temp file, never through a
    /// junction or link, never into a folder another account owns, and compared in constant time. Its content is never
    /// logged, traced or put in an error.
    /// </summary>
    public abstract class ProtectedTokenFile
    {
        private const int MoveFileReplaceExisting = 0x1;
        private const int MoveFileWriteThrough = 0x8;
        private const int FileRenameInfoEx = 22;
        private const int FileRenameFlagReplaceIfExists = 0x1;
        private const int FileRenameFlagPosixSemantics = 0x2;
        private const uint AccessDelete = 0x00010000;
        private const uint AccessSynchronize = 0x00100000;
        private const uint ShareAll = 0x7;
        private const uint OpenExisting = 3;
        private const uint FlagOpenReparsePoint = 0x00200000;
        private const int ErrorInvalidFunction = 1;
        private const int ErrorAccessDenied = 5;
        private const int ErrorSharingViolation = 32;
        private const int ErrorNotSupported = 50;
        private const int ErrorInvalidParameter = 87;
        private const int PosixUnsupported = -1;

        // The waits between attempts while a reader that does not share delete holds the file: about 1.3 s in all.
        private static readonly int[] ReplaceBackoffMs = { 5, 10, 20, 40, 80, 160, 250, 250, 250, 250 };

        /// <summary><c>%LOCALAPPDATA%\Cemengal\RevitMCP</c>: local and per user, never ACC, never pruned like %TEMP%.</summary>
        public static string Folder =>
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Cemengal", McpLocalFiles.App);

        /// <summary>Deletes <paramref name="file"/> when it still holds <paramref name="content"/> (best effort).</summary>
        protected static void DeleteIfHolds(string file, string content)
        {
            try
            {
                if (!McpLocalFiles.IsReparsePoint(file) && File.Exists(file) && FixedTimeEquals(File.ReadAllText(file).Trim(), content))
                    File.Delete(file);
            }
            catch
            {
                // The next write replaces it.
            }
        }

        // The path a protected file's writer accepts, the one rule Write, ReadAccepted and DeleteAny all apply: no junction
        // or link at the folder's parent (Cemengal), the folder (RevitMCP) or the file, any of which would send the write,
        // the read or the delete somewhere else (CEMENGAL/CEM_Workspace#47, QA-8, SEC-3). Throws when one is there.
        private static void RefuseLinkedPath(string file)
        {
            string folder = Path.GetDirectoryName(file);
            McpLocalFiles.RefuseReparsePoint(Path.GetDirectoryName(folder), folder, file);
        }

        /// <summary>
        /// Deletes <paramref name="file"/> whatever it holds, only through the path its writer accepts (no junction or
        /// link at Cemengal, RevitMCP or the file, before and after); true only when no file is left there, false when
        /// it cannot be deleted or the path is refused (CEMENGAL/CEM_Workspace#47: a session must be gone before a
        /// session of another service is saved, and the command stops while it is not).
        /// </summary>
        protected static bool DeleteAny(string file)
        {
            try
            {
                RefuseLinkedPath(file);
                if (File.Exists(file)) File.Delete(file);
                RefuseLinkedPath(file);
                return !File.Exists(file);
            }
            catch
            {
                return false;
            }
        }

        /// <summary>
        /// A protected file is read only through the path its writer accepts (CEMENGAL/CEM_Workspace#47, QA-2, SEC-2):
        /// the text of <paramref name="name"/> in <paramref name="folder"/> when no junction or link stands at the
        /// folder's parent, the folder or the file, before and after the read, as <see cref="Write"/> refuses; when the
        /// folder belongs to this user, SYSTEM or the Administrators, as <see cref="Write"/> requires; and when the file is
        /// at most <paramref name="maxBytes"/> long. Null otherwise, or when it cannot be read.
        /// </summary>
        protected static string ReadAccepted(string folder, string name, long maxBytes)
        {
            try
            {
                string file = Path.Combine(folder, name);
                RefuseLinkedPath(file);
                if (!File.Exists(file) || new FileInfo(file).Length > maxBytes) return null;
                RefuseForeignOwner(folder);
                string text = File.ReadAllText(file);
                RefuseLinkedPath(file);
                return text;
            }
            catch
            {
                return null;
            }
        }

        // net48 has no CryptographicOperations.FixedTimeEquals: every byte of the expected value is compared, whatever
        // the candidate holds.
        protected static bool FixedTimeEquals(string candidate, string expected)
        {
            if (candidate == null || expected == null) return false;
            byte[] given = Encoding.UTF8.GetBytes(candidate);
            byte[] wanted = Encoding.UTF8.GetBytes(expected);
            int diff = given.Length ^ wanted.Length;
            for (int i = 0; i < wanted.Length; i++)
                diff |= wanted[i] ^ (i < given.Length ? given[i] : 0);
            return diff == 0;
        }

        // A new temp file in the protected folder, its ACL set before its content, then one move that replaces the old
        // file: a reader sees the old file or the new one, never a partial or an inherited ACL. A junction or link at a
        // folder or at the file (planted to send the secret somewhere readable) is refused before and after. The folder
        // is a parameter only so tests/plugin/test_runtime.py can write into a scratch one.
        protected static void Write(string folder, string name, string content)
        {
            string file = Path.Combine(folder, name);
            string temp = Path.Combine(folder, name + "." + Guid.NewGuid().ToString("N") + ".tmp");

            RefuseLinkedPath(file);
            Directory.CreateDirectory(folder);
            RefuseLinkedPath(file);
            RefuseForeignOwner(folder);
            new DirectoryInfo(folder).SetAccessControl(ProtectedFolder());

            try
            {
                // Created empty (it inherits the protected folder's ACL), protected by path (a write handle has no
                // WRITE_DAC), and only then given the content.
                using (new FileStream(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None)) { }
                new FileInfo(temp).SetAccessControl(ProtectedFile());
                using (var stream = new FileStream(temp, FileMode.Open, FileAccess.Write, FileShare.None))
                {
                    byte[] bytes = new UTF8Encoding(false).GetBytes(content);
                    stream.Write(bytes, 0, bytes.Length);
                    stream.Flush(true);
                }
                ReplaceWithRetry(temp, file);
            }
            finally
            {
                try { if (File.Exists(temp)) File.Delete(temp); } catch { /* an orphan temp file in our own folder */ }
            }

            RefuseLinkedPath(file);
        }

        // Puts the temp file in place in one rename, so a reader still sees the old file or the new one. A reader
        // holding the file used to make the plain replace fail with ERROR_ACCESS_DENIED (QA, 2026-11-02):
        // - POSIX semantics first (Windows 10 1709+, NTFS): the rename replaces the file even while a reader that shares
        //   delete holds it, as the Python client's read does; that reader keeps the old content.
        // - Where they are not supported, MoveFileEx(REPLACE_EXISTING | WRITE_THROUGH), as before.
        // - A reader that does not share delete (some scanners) still blocks either one for as long as it holds the
        //   file, so ERROR_ACCESS_DENIED and ERROR_SHARING_VIOLATION are retried within a bound (about 1.3 s); after
        //   that, or on any other error, the write fails and says why.
        private static void ReplaceWithRetry(string temp, string file)
        {
            for (int attempt = 0; ; attempt++)
            {
                int error = ReplacePosix(temp, file);
                if (error == PosixUnsupported)
                    error = MoveFileEx(temp, file, MoveFileReplaceExisting | MoveFileWriteThrough) ? 0 : Marshal.GetLastWin32Error();
                if (error == 0) return;
                if ((error != ErrorAccessDenied && error != ErrorSharingViolation) || attempt >= ReplaceBackoffMs.Length)
                    throw new IOException($"Could not put the MCP file in place at {file} (Win32 error {error}).");
                Thread.Sleep(ReplaceBackoffMs[attempt]);
            }
        }

        // SetFileInformationByHandle(FileRenameInfoEx, REPLACE_IF_EXISTS | POSIX_SEMANTICS) on a handle to the temp file.
        // Returns 0, a Win32 error, or PosixUnsupported when this Windows or file system has no POSIX rename.
        private static int ReplacePosix(string temp, string file)
        {
            using (var handle = CreateFile(temp, AccessDelete | AccessSynchronize, ShareAll, IntPtr.Zero, OpenExisting,
                       FlagOpenReparsePoint, IntPtr.Zero))
            {
                if (handle.IsInvalid) return Marshal.GetLastWin32Error();

                // FILE_RENAME_INFO: Flags (padded to a pointer), RootDirectory, FileNameLength, then the full target path.
                byte[] name = Encoding.Unicode.GetBytes(file);
                int nameOffset = 2 * IntPtr.Size + 4;
                int size = nameOffset + name.Length + 2;
                IntPtr info = Marshal.AllocHGlobal(size);
                try
                {
                    for (int i = 0; i < size; i++) Marshal.WriteByte(info, i, 0);
                    Marshal.WriteInt32(info, 0, FileRenameFlagReplaceIfExists | FileRenameFlagPosixSemantics);
                    Marshal.WriteInt32(info, 2 * IntPtr.Size, name.Length);
                    Marshal.Copy(name, 0, info + nameOffset, name.Length);
                    if (SetFileInformationByHandle(handle, FileRenameInfoEx, info, size)) return 0;
                    int error = Marshal.GetLastWin32Error();
                    return error == ErrorInvalidFunction || error == ErrorNotSupported || error == ErrorInvalidParameter
                        ? PosixUnsupported
                        : error;
                }
                finally
                {
                    Marshal.FreeHGlobal(info);
                }
            }
        }

        // A folder another account created could always be re-ACL'd by it (an owner keeps that right), so it is refused.
        // The owner is the user, or SYSTEM or the Administrators group (what an elevated process creates).
        private static void RefuseForeignOwner(string folder)
        {
            var owner = new DirectoryInfo(folder).GetAccessControl().GetOwner(typeof(SecurityIdentifier)) as SecurityIdentifier;
            using (var user = WindowsIdentity.GetCurrent())
            {
                if (owner != null && (owner.Equals(user.User) || owner.IsWellKnown(WellKnownSidType.LocalSystemSid) ||
                                      owner.IsWellKnown(WellKnownSidType.BuiltinAdministratorsSid)))
                    return;
            }
            throw new UnauthorizedAccessException($"{folder} belongs to another account: delete it, then start the MCP service again.");
        }

        // Only the user and SYSTEM, nothing inherited from the profile (which grants Administrators).
        private static DirectorySecurity ProtectedFolder()
        {
            var security = new DirectorySecurity();
            security.SetAccessRuleProtection(true, false);
            foreach (var sid in AllowedAccounts())
                security.AddAccessRule(new FileSystemAccessRule(sid, FileSystemRights.FullControl,
                    InheritanceFlags.ContainerInherit | InheritanceFlags.ObjectInherit, PropagationFlags.None, AccessControlType.Allow));
            return security;
        }

        private static FileSecurity ProtectedFile()
        {
            var security = new FileSecurity();
            security.SetAccessRuleProtection(true, false);
            foreach (var sid in AllowedAccounts())
                security.AddAccessRule(new FileSystemAccessRule(sid, FileSystemRights.FullControl, AccessControlType.Allow));
            return security;
        }

        private static SecurityIdentifier[] AllowedAccounts()
        {
            using (var user = WindowsIdentity.GetCurrent())
                return new[] { user.User, new SecurityIdentifier(WellKnownSidType.LocalSystemSid, null) };
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool MoveFileEx(string existingFileName, string newFileName, int flags);

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern SafeFileHandle CreateFile(string fileName, uint access, uint share, IntPtr security,
            uint disposition, uint flags, IntPtr template);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool SetFileInformationByHandle(SafeFileHandle file, int informationClass, IntPtr information,
            int size);
    }
}
