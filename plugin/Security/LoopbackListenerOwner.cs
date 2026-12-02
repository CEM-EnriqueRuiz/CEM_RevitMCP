using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Principal;

namespace CEM_RevitMCP.Security
{
    /// <summary>
    /// Who listens on a port of this machine (CEMENGAL/CEM_Workspace#21, SEC-3). A Debug add-in attaches to the RevitMCP
    /// service on <c>http://localhost:7445</c> in the clear: whatever listens there receives the CEM session token and
    /// sends Revit commands. Before the token goes, every listener that a loopback connection to that port could reach
    /// (127.x, ::1, or any address) must belong to the Windows user running Revit; any other owner, one whose owner cannot
    /// be read, or no listener at all is refused, and the reason says which. A Release build reaches the service over
    /// https only and never needs this.
    /// </summary>
    public static class LoopbackListenerOwner
    {
        /// <summary>Throws <see cref="InvalidOperationException"/>, saying why, unless this user owns every listener.</summary>
        public static void RequireCurrentUser(int port) =>
            Check(port, ListenerProcesses(port), ProcessUser, WindowsIdentity.GetCurrent().User);

        /// <summary>The decision, over the listeners' process ids and how to read a process's user.</summary>
        public static void Check(int port, ICollection<int> pids, Func<int, SecurityIdentifier> userOf, SecurityIdentifier me)
        {
            if (pids.Count == 0)
                throw new InvalidOperationException($"nothing listens on this machine's port {port}");
            foreach (int pid in pids)
            {
                SecurityIdentifier owner = userOf(pid);
                if (owner == null)
                    throw new InvalidOperationException(
                        $"the owner of the listener on port {port} (process {pid}) cannot be checked; the CEM session is not sent to it");
                if (!owner.Equals(me))
                    throw new InvalidOperationException(
                        $"the listener on port {port} (process {pid}) belongs to another Windows user ({owner.Value}); the CEM session is not sent to it");
            }
        }

        /// <summary>The processes listening on <paramref name="port"/> on a loopback or any address, IPv4 and IPv6.</summary>
        public static ICollection<int> ListenerProcesses(int port)
        {
            var pids = new HashSet<int>();
            foreach (byte[] row in Rows(AfInet, Ipv4RowSize))
            {
                // dwLocalAddr in network byte order: its first byte is the address's first octet.
                bool any = row[4] == 0 && row[5] == 0 && row[6] == 0 && row[7] == 0;
                if ((any || row[4] == 127) && PortOf(row, 8) == port)
                    pids.Add(BitConverter.ToInt32(row, 20));
            }
            foreach (byte[] row in Rows(AfInet6, Ipv6RowSize))
            {
                bool any = row.Take(16).All(b => b == 0);
                bool loopback = row.Take(15).All(b => b == 0) && row[15] == 1;
                if ((any || loopback) && PortOf(row, 20) == port)
                    pids.Add(BitConverter.ToInt32(row, 52));
            }
            return pids;
        }

        /// <summary>The user a process runs as, or null when it cannot be read.</summary>
        public static SecurityIdentifier ProcessUser(int pid)
        {
            IntPtr process = OpenProcess(ProcessQueryLimitedInformation, false, pid);
            if (process == IntPtr.Zero) return null;
            try
            {
                if (!OpenProcessToken(process, TokenQuery, out IntPtr token)) return null;
                try
                {
                    using (var identity = new WindowsIdentity(token))
                        return identity.User;
                }
                finally
                {
                    CloseHandle(token);
                }
            }
            catch (Exception)
            {
                return null;
            }
            finally
            {
                CloseHandle(process);
            }
        }

        private const int AfInet = 2;
        private const int AfInet6 = 23;
        private const int TcpTableOwnerPidListener = 3;
        private const int Ipv4RowSize = 24;  // MIB_TCPROW_OWNER_PID
        private const int Ipv6RowSize = 56;  // MIB_TCP6ROW_OWNER_PID
        private const uint ProcessQueryLimitedInformation = 0x1000;
        private const uint TokenQuery = 0x0008;

        private const uint ErrorInsufficientBuffer = 122;

        // dwLocalPort holds the port in network byte order in its first two bytes.
        private static int PortOf(byte[] row, int offset) => (row[offset] << 8) | row[offset + 1];

        // Each row of the listeners' table for one address family, copied out of it.
        private static List<byte[]> Rows(int family, int rowSize)
        {
            for (int attempt = 0; attempt < 5; attempt++)
            {
                int size = 0;
                GetExtendedTcpTable(IntPtr.Zero, ref size, false, family, TcpTableOwnerPidListener, 0);
                IntPtr table = Marshal.AllocHGlobal(size);
                try
                {
                    uint error = GetExtendedTcpTable(table, ref size, false, family, TcpTableOwnerPidListener, 0);
                    if (error == ErrorInsufficientBuffer) continue;  // the table grew in between
                    if (error != 0)
                        throw new InvalidOperationException($"the listeners on this machine cannot be read (error {error})");
                    int count = Marshal.ReadInt32(table);
                    var rows = new List<byte[]>(count);
                    for (int i = 0; i < count; i++)
                    {
                        var row = new byte[rowSize];
                        Marshal.Copy(IntPtr.Add(table, 4 + i * rowSize), row, 0, rowSize);
                        rows.Add(row);
                    }
                    return rows;
                }
                finally
                {
                    Marshal.FreeHGlobal(table);
                }
            }
            throw new InvalidOperationException("the listeners on this machine cannot be read (the table kept changing)");
        }

        [DllImport("iphlpapi.dll", SetLastError = true)]
        private static extern uint GetExtendedTcpTable(IntPtr table, ref int size, bool order, int family, int tableClass, uint reserved);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern IntPtr OpenProcess(uint access, bool inherit, int pid);

        [DllImport("advapi32.dll", SetLastError = true)]
        private static extern bool OpenProcessToken(IntPtr process, uint access, out IntPtr token);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool CloseHandle(IntPtr handle);
    }
}
