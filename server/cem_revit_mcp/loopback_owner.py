"""Who listens on a port of this machine (CEMENGAL/CEM_Workspace#21, fix batch 2, SEC-4).

The `cem-revitmcp-local` bridge (hub_bridge.py) sends the add-in's CEM session to the RevitMCP service on plain
http://localhost:7445: whatever listens there receives it. Before it goes, every listener a loopback connection to that
port could reach (127.x, ::1, or any address; IPv4 and IPv6) must belong to the Windows user running the bridge; any
other owner, one whose owner cannot be read, or no listener at all is refused, and the reason says which. It is the
add-in's own rule for its link (plugin/Security/LoopbackListenerOwner.cs, SEC-3): the listeners from the owning-PID
listener table (GetExtendedTcpTable), each process's user from its token. An https service needs no check: its
certificate says who answers.
"""

import ctypes
import struct
from collections.abc import Callable, Collection
from ctypes import wintypes


class ListenerNotOwned(Exception):
    """Why the session is not sent to the listener on a port; never names the session."""


class LoopbackListenerOwner:
    AF_INET = 2
    AF_INET6 = 23
    TCP_TABLE_OWNER_PID_LISTENER = 3
    IPV4_ROW = 24  # MIB_TCPROW_OWNER_PID
    IPV6_ROW = 56  # MIB_TCP6ROW_OWNER_PID
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    TOKEN_QUERY = 0x0008
    TOKEN_USER = 1
    ERROR_INSUFFICIENT_BUFFER = 122

    @classmethod
    def require_current_user(cls, port: int) -> None:
        """Raises ListenerNotOwned, saying why, unless this user owns every listener on `port`."""
        cls.check(port, cls.listener_processes(port), cls.process_user, cls.current_user())

    @staticmethod
    def check(port: int, pids: Collection[int], user_of: Callable[[int], str | None], me: str | None) -> None:
        """The decision, over the listeners' process ids and how to read a process's user (a SID string)."""
        if not pids:
            raise ListenerNotOwned(f"nothing listens on this machine's port {port}")
        for pid in sorted(pids):
            owner = user_of(pid)
            if owner is None or me is None:
                raise ListenerNotOwned(
                    f"the owner of the listener on port {port} (process {pid}) cannot be checked; the CEM session is not sent to it"
                )
            if owner != me:
                raise ListenerNotOwned(
                    f"the listener on port {port} (process {pid}) belongs to another Windows user ({owner}); the CEM session is not sent to it"
                )

    @classmethod
    def listener_processes(cls, port: int) -> set[int]:
        """The processes listening on `port` on a loopback or any address, IPv4 and IPv6."""
        pids = set()
        for row in cls._rows(cls.AF_INET, cls.IPV4_ROW):
            # dwLocalAddr in network byte order: its first byte is the address's first octet.
            address = row[4:8]
            if (address == bytes(4) or address[0] == 127) and cls._port(row, 8) == port:
                pids.add(struct.unpack_from("<I", row, 20)[0])
        for row in cls._rows(cls.AF_INET6, cls.IPV6_ROW):
            address = row[0:16]
            if address in (bytes(16), bytes(15) + b"\x01") and cls._port(row, 20) == port:
                pids.add(struct.unpack_from("<I", row, 52)[0])
        return pids

    @classmethod
    def process_user(cls, pid: int) -> str | None:
        """The user a process runs as (its SID string), or None when it cannot be read."""
        process = _kernel32.OpenProcess(cls.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not process:
            return None
        try:
            return cls._token_user(process)
        finally:
            _kernel32.CloseHandle(process)

    @classmethod
    def current_user(cls) -> str | None:
        return cls._token_user(_kernel32.GetCurrentProcess())

    @classmethod
    def _token_user(cls, process) -> str | None:
        token = wintypes.HANDLE()
        if not _advapi32.OpenProcessToken(process, cls.TOKEN_QUERY, ctypes.byref(token)):
            return None
        try:
            size = wintypes.DWORD()
            _advapi32.GetTokenInformation(token, cls.TOKEN_USER, None, 0, ctypes.byref(size))
            if not size.value:
                return None
            buffer = ctypes.create_string_buffer(size.value)
            if not _advapi32.GetTokenInformation(token, cls.TOKEN_USER, buffer, size, ctypes.byref(size)):
                return None
            sid = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_void_p))[0]  # TOKEN_USER.User.Sid
            text = wintypes.LPWSTR()
            if not _advapi32.ConvertSidToStringSidW(sid, ctypes.byref(text)):
                return None
            try:
                return text.value
            finally:
                _kernel32.LocalFree(text)
        finally:
            _kernel32.CloseHandle(token)

    @staticmethod
    def _port(row: bytes, offset: int) -> int:
        # dwLocalPort holds the port in network byte order in its first two bytes.
        return (row[offset] << 8) | row[offset + 1]

    @classmethod
    def _rows(cls, family: int, row_size: int) -> list[bytes]:
        """Each row of the listeners' table for one address family, copied out of it."""
        for _ in range(5):
            size = wintypes.DWORD()
            _iphlpapi.GetExtendedTcpTable(None, ctypes.byref(size), False, family, cls.TCP_TABLE_OWNER_PID_LISTENER, 0)
            table = ctypes.create_string_buffer(size.value)
            error = _iphlpapi.GetExtendedTcpTable(table, ctypes.byref(size), False, family, cls.TCP_TABLE_OWNER_PID_LISTENER, 0)
            if error == cls.ERROR_INSUFFICIENT_BUFFER:
                continue  # the table grew in between
            if error:
                raise ListenerNotOwned(f"the listeners on this machine cannot be read (error {error})")
            raw = table.raw
            count = struct.unpack_from("<I", raw, 0)[0]
            return [raw[4 + i * row_size : 4 + (i + 1) * row_size] for i in range(count)]
        raise ListenerNotOwned("the listeners on this machine cannot be read (the table kept changing)")


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
_iphlpapi = ctypes.WinDLL("iphlpapi", use_last_error=True)

_kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL
_kernel32.GetCurrentProcess.argtypes = []
_kernel32.GetCurrentProcess.restype = wintypes.HANDLE
_kernel32.LocalFree.argtypes = [ctypes.c_void_p]
_kernel32.LocalFree.restype = ctypes.c_void_p
_advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
_advapi32.OpenProcessToken.restype = wintypes.BOOL
_advapi32.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
_advapi32.GetTokenInformation.restype = wintypes.BOOL
_advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
_advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL
_iphlpapi.GetExtendedTcpTable.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), wintypes.BOOL, wintypes.ULONG, ctypes.c_int, wintypes.ULONG]
_iphlpapi.GetExtendedTcpTable.restype = wintypes.DWORD
