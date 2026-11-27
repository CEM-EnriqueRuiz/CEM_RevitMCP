"""The client of the Revit plugin's socket: JSON-RPC 2.0 to 127.0.0.1:8080, authenticated by the listener's token.

Ported from the TS server's ConnectionManager.ts and SocketClient.ts, with the same behaviour:
- 127.0.0.1, never "localhost": the plugin binds IPv4 loopback only (decision 0021);
- a new socket per call, and every call serialized by one global lock (a slow tool blocks the others, as before);
- a 5 s connect timeout and a 120 s timeout per attempt, a timed-out request never retried;
- the answer buffered until it parses as JSON;
- the token from %LOCALAPPDATA%\\Cemengal\\RevitMCP\\token sent as params.auth on every request, never logged; on
  Unauthorized (-33200, Revit restarted and wrote a new token) the file is read again and the request retried once,
  which is safe because a refused request never ran (decision 0022).
"""

import asyncio
import json
import os
import random
import sys
import time
import weakref
from pathlib import Path
from typing import Any

from .js_json import JsJson

# CEM divergence from upstream ("localhost"): the plugin listens on IPv4 loopback only (SocketService.BindAddress).
REVIT_HOST = "127.0.0.1"
REVIT_PORT = 8080
# Decision 0022: every request carries the listener's token as this param; the plugin refuses one without it.
AUTH_PARAM = "auth"
# RevitMCPSDK's JsonRPCErrorCodes.Unauthorized: the plugin's answer to a missing or wrong token.
UNAUTHORIZED = -33200


class RevitError(Exception):
    """A call that did not get a result from Revit: the message is what the tool reports after its own prefix."""


class RevitTokenFile:
    """The token the plugin writes at each listener start, readable only by the Revit user and SYSTEM (0022)."""

    # The last token read from each file; read again when Revit refuses it (the listener restarted).
    _tokens: dict[Path, str] = {}

    # Windows errors named as Node named them, so the readable message keeps its codes (ENOENT: Revit's MCP service is
    # not started; EPERM/EACCES: the server runs under another account, such as a sandbox).
    _WINDOWS_CODES = {2: "ENOENT", 3: "ENOENT", 5: "EPERM", 32: "EBUSY", 33: "EBUSY"}

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else self.default_path()

    @staticmethod
    def default_path() -> Path:
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(local, "Cemengal", "RevitMCP", "token")

    def read(self, fresh: bool = False) -> str:
        cached = self._tokens.get(self.path)
        if cached and not fresh:
            return cached
        token = ""
        reason = "it is empty"
        try:
            token = self.read_text(self.path)
        except OSError as error:
            reason = self.error_code(error)
        if not token:
            self._tokens.pop(self.path, None)
            raise RevitError(
                f"Cannot read the Revit MCP token at {self.path} ({reason}). Start the MCP service in Revit: it writes a "
                "new token each time it starts. The MCP server must run as the same Windows user as Revit; under "
                "another account (such as a sandbox) the file is unreadable by design and Revit refuses every call."
            )
        self._tokens[self.path] = token
        return token

    def refused(self) -> RevitError:
        return RevitError(
            f"Revit refused the request: the token in {self.path} does not match its MCP service. Restart the service "
            "in Revit, and run the MCP server as the same Windows user as Revit."
        )

    @classmethod
    def read_text(cls, path: Path) -> str:
        """The file's text, trimmed. On Windows it is opened sharing read, write AND delete, as Node's readFileSync
        did: the plugin's POSIX-semantics rename can then replace the file while this read holds it (0022 §3)."""
        if sys.platform == "win32":
            data = cls._read_sharing_delete(path)
        else:
            data = path.read_bytes()
        return data.decode("utf-8-sig", errors="replace").strip()

    @staticmethod
    def _read_sharing_delete(path: Path) -> bytes:
        import ctypes
        import msvcrt
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateFileW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
        ]
        kernel32.CreateFileW.restype = wintypes.HANDLE
        generic_read, share_all, open_existing = 0x80000000, 0x1 | 0x2 | 0x4, 3
        handle = kernel32.CreateFileW(str(path), generic_read, share_all, None, open_existing, 0, None)
        if handle in (None, wintypes.HANDLE(-1).value):
            code = ctypes.get_last_error()
            raise OSError(None, ctypes.FormatError(code).strip(), str(path), code)
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY)
        with os.fdopen(descriptor, "rb") as file:
            return file.read()

    @classmethod
    def error_code(cls, error: OSError) -> str:
        winerror = getattr(error, "winerror", None)
        if winerror in cls._WINDOWS_CODES:
            return cls._WINDOWS_CODES[winerror]
        if isinstance(error, FileNotFoundError):
            return "ENOENT"
        if isinstance(error, IsADirectoryError):
            return "EISDIR"
        if isinstance(error, PermissionError):
            return "EACCES"
        return "unreadable"


class RevitConnection:
    CONNECT_TIMEOUT = 5
    ATTEMPT_TIMEOUT = 120
    _READ_SIZE = 1 << 20

    # The one global lock, per event loop: never two Revit calls at once (the TS server's connection mutex).
    _locks: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock]" = weakref.WeakKeyDictionary()

    # token_file: only tests point it elsewhere.
    def __init__(self, host: str = REVIT_HOST, port: int = REVIT_PORT, token_file: RevitTokenFile | None = None):
        self.host = host
        self.port = port
        self.token_file = token_file or RevitTokenFile()

    async def call(self, command: str, params: dict | None = None) -> Any:
        """One command on a new socket: its result, or RevitError with a readable message."""
        async with self._lock():
            reader, writer = await self._connect()
            try:
                return await self._send_command(reader, writer, command, params or {})
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except OSError:
                    pass

    @classmethod
    def _lock(cls) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        lock = cls._locks.get(loop)
        if lock is None:
            lock = cls._locks[loop] = asyncio.Lock()
        return lock

    async def _connect(self):
        try:
            return await asyncio.wait_for(asyncio.open_connection(self.host, self.port), self.CONNECT_TIMEOUT)
        except (OSError, asyncio.TimeoutError):
            raise RevitError("connect to revit client failed") from None

    async def _send_command(self, reader, writer, command: str, params: dict) -> Any:
        response = await self._request(reader, writer, command, params, self.token_file.read(fresh=False))
        if self._error_code(response) == UNAUTHORIZED:
            # Revit restarted its listener, which wrote a new token: read the file again and retry once.
            response = await self._request(reader, writer, command, params, self.token_file.read(fresh=True))
            if self._error_code(response) == UNAUTHORIZED:
                raise self.token_file.refused()
        error = response.get("error")
        if error:
            message = error.get("message") if isinstance(error, dict) else None
            raise RevitError(message or "Unknown error from Revit")
        return response.get("result")

    @staticmethod
    def _error_code(response: dict) -> Any:
        error = response.get("error")
        return error.get("code") if isinstance(error, dict) else None

    async def _request(self, reader, writer, command: str, params: dict, token: str) -> dict:
        """One JSON-RPC round trip: the whole response, error or result."""
        request_id = f"{int(time.time() * 1000)}{random.randrange(1_000_000):06d}"
        request = {"jsonrpc": "2.0", "method": command, "params": {**params, AUTH_PARAM: token}, "id": request_id}
        writer.write(JsJson.dumps(request).encode("utf-8"))
        await writer.drain()
        try:
            return await asyncio.wait_for(self._read_response(reader, request_id, command), self.ATTEMPT_TIMEOUT)
        except asyncio.TimeoutError:
            raise RevitError(f"Command timed out after 2 minutes: {command}") from None

    async def _read_response(self, reader, request_id: str, command: str) -> dict:
        buffer = bytearray()
        while True:
            chunk = await reader.read(self._READ_SIZE)
            if not chunk:
                raise RevitError(f"Revit closed the connection before answering: {command}")
            buffer += chunk
            # A response is a JSON object: try to parse only once the data so far could be a whole one.
            if not buffer.rstrip().endswith(b"}"):
                continue
            try:
                response = json.loads(buffer.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                continue  # incomplete: wait for more data
            buffer.clear()
            if isinstance(response, dict) and str(response.get("id", "default")) == request_id:
                return response
