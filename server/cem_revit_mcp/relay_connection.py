"""A Connection (tools/base.py) to one user's Revit, over the WebSocket its add-in keeps open to the service (#21).

The service sends each command as the JSON-RPC 2.0 request the local socket takes (connection.py), without `params.auth`:
the WebSocket itself was opened with the user's CEM_API session token, and the add-in answers with its local socket's
dispatch. As connection.py does: one call at a time per Revit (a lock), 120 s per call, the result or a RevitError with
Revit's message. A Revit that disconnects fails its pending call at once, and every later one.
"""

import asyncio
import json
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from .connection import RevitError
from .js_json import JsJson


class RelayConnection:
    TIMEOUT_SECONDS = 120  # connection.py's ATTEMPT_TIMEOUT

    def __init__(
        self,
        send: Callable[[str], Awaitable[None]],
        close: Callable[[int, str], Awaitable[None]],
        user_id: int,
        token: str,
    ):
        self._send = send
        self._close = close
        self.user_id = user_id
        self.token = token  # the session token the add-in attached with: re-checked before each call (service.py)
        self._lock = asyncio.Lock()
        self._pending: dict[str, asyncio.Future] = {}
        self._gone = False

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

    def deliver(self, text: str) -> None:
        """A message from the add-in: the answer to a pending call, or ignored."""
        try:
            response = json.loads(text)
        except ValueError:
            return
        if not isinstance(response, dict):
            return
        answer = self._pending.get(str(response.get("id")))
        if answer is not None and not answer.done():
            answer.set_result(response)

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
