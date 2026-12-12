"""FastAPI server: REST + WebSockets from shared/contracts.md, in one process.

Run from the repo root:
    ..\\.venv\\Scripts\\python.exe -m uvicorn server.main:app --port 8000

Until Dev A's sim is ready, the State is a deterministic mock (server/mock_state.py).
"""
import asyncio
import contextlib
import json

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from server.mock_state import TICK_S, MockEvening

SEND_TIMEOUT_S = 0.4  # a dashboard slower than this is dropped, so it cannot hold back the 2 Hz tick


class Hub:
    """Everything the server keeps in memory. Only the event loop touches it, so no locks."""

    def __init__(self):
        self.evening = MockEvening()
        self.alerts = []         # Alert (contract #6), shown in State.alerts
        self.dashboards = set()  # open /ws/dashboard sockets
        self.state = self.build_state()

    def build_state(self):
        return self.evening.state(tiers={}, alerts=self.alerts)

    async def tick(self):
        self.evening.step()
        self.state = self.build_state()
        text = json.dumps(self.state)  # serialize once, send the same text to every dashboard
        await asyncio.gather(*(self._send(ws, text) for ws in list(self.dashboards)))

    async def _send(self, ws, text):
        try:
            await asyncio.wait_for(ws.send_text(text), SEND_TIMEOUT_S)
        except Exception:  # closed, broken or too slow: forget it; the page has to reconnect
            self.dashboards.discard(ws)

    async def run(self):
        loop = asyncio.get_running_loop()
        next_at = loop.time()
        while True:
            # Fixed schedule, so a tick that takes a few ms does not slow the rate below 2 Hz;
            # after a long stall (laptop asleep) we start again from now instead of bursting.
            next_at = max(next_at + TICK_S, loop.time())
            await asyncio.sleep(next_at - loop.time())
            await self.tick()


def create_app():
    """One app = one Hub. Tests build a fresh app each; uvicorn uses `app` below."""
    hub = Hub()

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        task = asyncio.create_task(hub.run())
        yield
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    app = FastAPI(title="MOVE, PLEASE! server", lifespan=lifespan)
    app.state.hub = hub
    # /ops and /sponsor run on :3000 (next dev) and fetch from :8000. WebSockets ignore CORS.
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"],
                       allow_methods=["*"], allow_headers=["*"])

    @app.get("/api/state")
    async def get_state():
        return hub.state

    @app.websocket("/ws/dashboard")
    async def ws_dashboard(ws: WebSocket):
        await ws.accept()
        try:
            await ws.send_text(json.dumps(hub.state))  # first State right away, not at the next tick
            # Registered only after that first send: from here on only hub.tick() sends on this
            # socket, so two coroutines never write to it at the same time.
            hub.dashboards.add(ws)
            while True:
                await ws.receive_text()  # the dashboard sends nothing; this waits for the close
        except WebSocketDisconnect:
            pass
        finally:
            hub.dashboards.discard(ws)

    return app


app = create_app()
