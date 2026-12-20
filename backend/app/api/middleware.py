import asyncio
from collections import OrderedDict, deque
from time import monotonic
from uuid import uuid4

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class RequestBoundary:
    """Bound the JSON body before FastAPI parses it and label each response."""

    def __init__(self, app: ASGIApp, maximum: int = 32_768):
        self.app = app
        self.maximum = maximum

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        correlation = uuid4().hex

        async def labeled(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.extend([
                    (b"x-request-id", correlation.encode()),
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                ])
                if scope["path"].startswith("/api"):
                    headers.append((b"cache-control", b"no-store"))
                message["headers"] = headers
            await send(message)

        if scope["method"] in {"POST", "PATCH", "PUT"}:
            body = bytearray()
            try:
                async with asyncio.timeout(8):
                    while True:
                        chunk = await receive()
                        if chunk["type"] == "http.disconnect":
                            return
                        body.extend(chunk.get("body", b""))
                        if len(body) > self.maximum:
                            await JSONResponse({"detail": "Request body is too large."}, status_code=413)(
                                scope, receive, labeled,
                            )
                            return
                        if not chunk.get("more_body"):
                            break
            except TimeoutError:
                await JSONResponse({"detail": "Request body timed out."}, status_code=408)(scope, receive, labeled)
                return

            consumed = False

            async def buffered() -> Message:
                nonlocal consumed
                if not consumed:
                    consumed = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}
                return await receive()

            await self.app(scope, buffered, labeled)
        else:
            await self.app(scope, receive, labeled)


class RateLimit:
    """Bounded, in-process sliding windows. Run one worker or use an edge limiter."""

    def __init__(self):
        self.peers: OrderedDict[str, deque[float]] = OrderedDict()

    def allow(self, key: str, maximum: int) -> bool:
        now = monotonic()
        hits = self.peers.setdefault(key, deque())
        self.peers.move_to_end(key)
        while hits and hits[0] <= now - 60:
            hits.popleft()
        if len(hits) >= maximum:
            return False
        hits.append(now)
        if len(self.peers) > 4096:
            self.peers.popitem(last=False)
        return True
