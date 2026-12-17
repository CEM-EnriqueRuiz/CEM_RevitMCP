"""A Connection (tools/base.py) to one user's Revit, over the WebSocket its add-in keeps open to the service (#21).

The service sends each command as the JSON-RPC 2.0 request the local socket takes (connection.py), without `params.auth`:
the WebSocket itself was opened with the user's CEM_API session token, and the add-in answers with its local socket's
dispatch. As connection.py does: one call at a time per Revit (a lock), 120 s per call, the result or a RevitError with
Revit's message. A Revit that disconnects fails its pending call at once, and every later one.

Several Revits per person (CEMENGAL/CEM_Workspace#59): each link carries the session id its add-in named on connect (one
per Revit process; "legacy" for an add-in that names none) and the label its add-in tells in `session/label`
notifications (no id, never an answer): the machine, Revit's process id and the active document. The label is caller
text: only capped strings and a positive integer are kept, and it is escaped wherever it is logged (service.py).
"""

import asyncio
import json
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from .connection import RevitError
from .js_json import JsJson


class RelayConnection:
    TIMEOUT_SECONDS = 120  # connection.py's ATTEMPT_TIMEOUT
    LEGACY_SESSION = "legacy"  # an add-in from before #59 names no session: one per user, as before
    LABEL_METHOD = "session/label"
    LABEL_MAX = 200  # characters kept of the machine name and of the document title
    _SESSION_ID = re.compile(r"[0-9a-f]{32}")

    def __init__(
        self,
        send: Callable[[str], Awaitable[None]],
        close: Callable[[int, str], Awaitable[None]],
        user_id: int,
        token: str,
        session_id: str = LEGACY_SESSION,
    ):
        self._send = send
        self._close = close
        self.user_id = user_id
        self.token = token  # the session token the add-in attached with: re-checked before each call (service.py)
        self._lock = asyncio.Lock()
        self._pending: dict[str, asyncio.Future] = {}
        self._gone = False
        self.session_id = session_id
        self.attached_at = time.time()
        self._label: dict[str, Any] = {"machine": None, "pid": None, "document": None}

    @classmethod
    def is_session_id(cls, value: Any) -> bool:
        """The one session-id rule (#59), for the service and the bridge: 32 lowercase hex characters, the id an add-in
        names, or "legacy", the session of an add-in that names none."""
        return isinstance(value, str) and (cls._SESSION_ID.fullmatch(value) is not None or value == cls.LEGACY_SESSION)

    def label(self) -> dict[str, Any]:
        """What the add-in last told of this Revit: machine, process id and active document (None when not told)."""
        return dict(self._label)

    async def call(self, command: str, params: dict | None = None) -> Any:
        async with self._lock:
            if self._gone:
                raise RevitError("Revit disconnected from the service: press CEM_RevitMCP in Revit again")
            request_id = uuid.uuid4().hex
            answer = asyncio.get_running_loop().create_future()
            self._pending[request_id] = answer
            try:
                await self._send(JsJson.dumps({"jsonrpc": "2.0", "method": command, "params": params or {}, "id": request_id}))
                response = await asyncio.wait_for(answer, self.TIMEOUT_SECONDS)
            except asyncio.TimeoutError:
                raise RevitError(f"Command timed out after {self.TIMEOUT_SECONDS} s waiting for Revit: {command}") from None
            finally:
                self._pending.pop(request_id, None)
        error = response.get("error")
        if error:
            message = error.get("message") if isinstance(error, dict) else None
            raise RevitError(message or "Unknown error from Revit")
        return response.get("result")

    def deliver(self, text: str) -> bool:
        """A message from the add-in: the answer to a pending call, its label (True), or ignored."""
        try:
            response = json.loads(text)
        except ValueError:
            return False
        if not isinstance(response, dict):
            return False
        if "id" not in response:
            if response.get("method") == self.LABEL_METHOD:
                self._label = self._read_label(response.get("params"))
                return True
            return False
        answer = self._pending.get(str(response.get("id")))
        if answer is not None and not answer.done():
            answer.set_result(response)
        return False

    @classmethod
    def _read_label(cls, params: Any) -> dict[str, Any]:
        params = params if isinstance(params, dict) else {}

        def text(value: Any) -> str | None:
            return value[: cls.LABEL_MAX] if isinstance(value, str) and value else None

        pid = params.get("pid")
        return {
            "machine": text(params.get("machine")),
            "pid": pid if isinstance(pid, int) and not isinstance(pid, bool) and pid > 0 else None,
            "document": text(params.get("document")),
        }

    def disconnected(self) -> None:
        """The WebSocket closed: fail what is pending, refuse what comes."""
        self._gone = True
        for answer in self._pending.values():
            if not answer.done():
                answer.set_exception(RevitError("Revit disconnected from the service before answering"))

    async def close(self, code: int, reason: str) -> None:
        """Close the add-in's WebSocket (replaced by a newer one, or its session expired)."""
        self.disconnected()
        try:
            await self._close(code, reason)
        except Exception:  # already closed
            pass
