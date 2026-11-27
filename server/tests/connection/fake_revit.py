"""A stand-in for the plugin's SocketService on an ephemeral loopback port, for the connection tests.

It answers Unauthorized (-33200, no detail) unless `auth` is the expected token, and records what it received and how
many sockets were opened. `answer=False` never answers (the timeout path); `close=True` closes without answering;
`error` (code, message) answers that JSON-RPC error to an authorised request; `chunks` splits each answer into that many writes, to prove the client buffers until the JSON parses.
"""

import asyncio
import json

from cem_revit_mcp.connection import AUTH_PARAM, UNAUTHORIZED


class FakeRevit:
    def __init__(self, token, answer=True, close=False, chunks=1, delay=0.0, host="127.0.0.1", port=0, error=None):
        self.expected = token
        self.answer = answer
        self.close = close
        self.chunks = chunks
        self.delay = delay
        self.error = error
        self.host = host
        self.port = port
        self.requests = []
        self.connections = 0
        self.open_now = 0
        self.most_open = 0
        self._server = None

    async def __aenter__(self):
        self._server = await asyncio.start_server(self._serve, self.host, self.port)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *exc):
        self._server.close()
        await self._server.wait_closed()

    async def _serve(self, reader, writer):
        self.connections += 1
        self.open_now += 1
        self.most_open = max(self.most_open, self.open_now)
        try:
            buffer = b""
            while True:
                data = await reader.read(65536)
                if not data:
                    return
                buffer += data
                try:
                    request = json.loads(buffer)
                except ValueError:
                    continue
                buffer = b""
                self.requests.append(request)
                if self.delay:
                    await asyncio.sleep(self.delay)
                if self.close:
                    return
                if not self.answer:
                    continue
                if request.get("params", {}).get(AUTH_PARAM) == self.expected:
                    result = {"method": request["method"]}
                    if request["method"] == "where":
                        result["localAddress"] = writer.get_extra_info("sockname")[0]
                    if request["method"] == "unicode":
                        result = {"text": "Revisión ñ € 漢字 " + "x" * 200_000}
                    response = {"jsonrpc": "2.0", "id": request["id"], "result": result}
                    if self.error:
                        response = {"jsonrpc": "2.0", "id": request["id"], "error": {"code": self.error[0], "message": self.error[1]}}
                else:
                    response = {"jsonrpc": "2.0", "id": request["id"], "error": {"code": UNAUTHORIZED, "message": "Unauthorized"}}
                payload = json.dumps(response, ensure_ascii=False).encode("utf-8")
                step = max(1, len(payload) // self.chunks)
                for i in range(0, len(payload), step):
                    writer.write(payload[i : i + step])
                    await writer.drain()
                    if self.chunks > 1:
                        await asyncio.sleep(0.01)
        finally:
            self.open_now -= 1
            writer.close()
