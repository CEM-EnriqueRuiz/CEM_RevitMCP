"""The HTTP transport's bearer token: %LOCALAPPDATA%\\Cemengal\\RevitMCP\\mcp-http-token, per user, per start.

The socket's own token (decision 0022) keeps every other Windows account away from Revit. An HTTP endpoint on
127.0.0.1 is reachable by any local account, so it carries its own secret with the same protections, written the same
way as the plugin writes 0022's:
- 32 bytes from a CSPRNG, as 64 hex characters, new at each start;
- the folder and the file get a protected ACL: inheritance off, full control for the current user and SYSTEM only;
- a folder owned by another account (which could re-ACL it) is refused;
- a new temp file gets its ACL before its content, then one replacing move puts it in place;
- the parent, the folder and the file are refused if any is a junction or link, before and after the write;
- on shutdown the file is deleted, if it still holds this run's token.
This is the server's only file write (tests/guards/test_no_acc_writes.py): never under ACC, never beside the package.
"""

import os
import secrets
import sys
import time
from pathlib import Path


class McpHttpToken:
    FILE_NAME = "mcp-http-token"
    _REPARSE_POINT = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT
    _REPLACE_BACKOFF_S = (0.02, 0.05, 0.1, 0.2, 0.4, 0.6)

    def __init__(self, folder: Path | None = None):
        self.folder = Path(folder) if folder else self.default_folder()
        self.path = self.folder / self.FILE_NAME

    @staticmethod
    def default_folder() -> Path:
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(local, "Cemengal", "RevitMCP")

    def issue(self) -> str:
        """Writes a new token and returns it. Raises PermissionError when the folder is unsafe."""
        token = secrets.token_hex(32)
        self._refuse_reparse_points()
        self.folder.mkdir(parents=True, exist_ok=True)
        self._refuse_reparse_points()
        self._acl.refuse_foreign_owner(self.folder)
        self._acl.protect(self.folder, folder=True)
        temp = self.folder / f"{self.FILE_NAME}.{secrets.token_hex(8)}.tmp"
        os.close(os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600))
        try:
            self._acl.protect(temp, folder=False)
            with open(temp, "wb") as file:
                file.write(token.encode("ascii"))
                file.flush()
                os.fsync(file.fileno())
            self._replace(temp)
        except BaseException:
            if temp.exists():
                os.remove(temp)
            raise
        self._refuse_reparse_points()
        return token

    def revoke(self, token: str) -> None:
        """Deletes the file if it still holds `token` (a newer server may have replaced it)."""
        try:
            if self.path.read_text(encoding="ascii").strip() == token:
                os.remove(self.path)
        except OSError:
            pass

    def _replace(self, temp: Path) -> None:
        # A reader holding the file (a client reading its token, a scanner) can block the move for a moment.
        for attempt, wait in enumerate((0.0, *self._REPLACE_BACKOFF_S)):
            time.sleep(wait)
            try:
                os.replace(temp, self.path)
                return
            except PermissionError:
                if attempt == len(self._REPLACE_BACKOFF_S):
                    raise

    def _refuse_reparse_points(self) -> None:
        for path in (self.folder.parent, self.folder, self.path):
            try:
                attributes = getattr(os.lstat(path), "st_file_attributes", 0)
            except FileNotFoundError:
                continue
            if attributes & self._REPARSE_POINT or path.is_symlink():
                raise PermissionError(f"Refusing to write the MCP HTTP token through a junction or link: {path}")

    @property
    def _acl(self) -> "_WindowsAcl | _PosixAcl":
        return _WindowsAcl() if sys.platform == "win32" else _PosixAcl()


class _WindowsAcl:
    """The protected DACL of 0022: the current user's SID and LocalSystem, full control, nothing inherited."""

    def __init__(self):
        import win32api
        import win32security

        self.win32security = win32security
        process = win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32security.TOKEN_QUERY)
        self.user = win32security.GetTokenInformation(process, win32security.TokenUser)[0]
        self.system = win32security.CreateWellKnownSid(win32security.WinLocalSystemSid)
        self.administrators = win32security.CreateWellKnownSid(win32security.WinBuiltinAdministratorsSid)

    def protect(self, path: Path, folder: bool) -> None:
        import ntsecuritycon

        ws = self.win32security
        dacl = ws.ACL()
        inherit = (ntsecuritycon.OBJECT_INHERIT_ACE | ntsecuritycon.CONTAINER_INHERIT_ACE) if folder else 0
        for sid in (self.user, self.system):
            dacl.AddAccessAllowedAceEx(ws.ACL_REVISION_DS, inherit, ntsecuritycon.FILE_ALL_ACCESS, sid)
        ws.SetNamedSecurityInfo(
            str(path),
            ws.SE_FILE_OBJECT,
            ws.DACL_SECURITY_INFORMATION | ws.PROTECTED_DACL_SECURITY_INFORMATION,
            None,
            None,
            dacl,
            None,
        )

    def refuse_foreign_owner(self, path: Path) -> None:
        """An owner can always change the ACL: the folder must be the user's, SYSTEM's or Administrators' (what an
        elevated process creates), as the plugin requires."""
        ws = self.win32security
        owner = ws.GetNamedSecurityInfo(str(path), ws.SE_FILE_OBJECT, ws.OWNER_SECURITY_INFORMATION).GetSecurityDescriptorOwner()
        allowed = {ws.ConvertSidToStringSid(sid) for sid in (self.user, self.system, self.administrators)}
        if ws.ConvertSidToStringSid(owner) not in allowed:
            raise PermissionError(f"Refusing the MCP HTTP token folder: another account owns {path}")


class _PosixAcl:
    """Elsewhere: the user only (mode 700/600), and a folder the user owns."""

    def protect(self, path: Path, folder: bool) -> None:
        os.chmod(path, 0o700 if folder else 0o600)

    def refuse_foreign_owner(self, path: Path) -> None:
        if os.stat(path).st_uid != os.getuid():
            raise PermissionError(f"Refusing the MCP HTTP token folder: another account owns {path}")
