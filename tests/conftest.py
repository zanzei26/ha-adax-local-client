"""Felles fixtures: falske Adax-ovner på 127.0.0.x:80 som signerer som ekte ovner."""

from __future__ import annotations

import base64
from collections.abc import AsyncIterator, Awaitable, Callable
import hashlib
import json

from aiohttp import web
import pytest
import pytest_socket

pytest_plugins = ["pytest_homeassistant_custom_component"]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Last custom_components/ i testene."""
    return


def make_heater_app(password: str, state: dict, hits: list[str] | None = None) -> web.Application:
    """Minimal ovn: info uten auth, stat/set_temp med SHA1-signatur som på ekte ovner."""

    async def client(request: web.Request) -> web.Response:
        if hits is not None:
            hits.append(request.query.get("command", ""))
        q = request.query
        command = q["command"]
        if command == "info":
            return web.json_response([{"errorTypeId": 0}, {"fw": "2.0.x"}])
        raw = command + q.get("value", "") + q["time"] + password
        expected = base64.b64encode(hashlib.sha1(raw.encode("ascii")).digest()).decode()
        if request.headers.get("Authorization") != "Basic " + expected:
            return web.Response(text=json.dumps([{"errorTypeId": 10001}]))
        if command == "set_temp":
            state["targTemp"] = int(q["value"])
        return web.Response(text=json.dumps([{"errorTypeId": 0}, dict(state)]))

    app = web.Application()
    app.router.add_post("/client", client)
    return app


StartHeater = Callable[..., Awaitable[web.AppRunner]]


@pytest.fixture
async def heaters() -> AsyncIterator[StartHeater]:
    """Start falske ovner: `await heaters(ip, localPassword, state)`. Krever port 80."""
    # pytest-homeassistant tillater bare 127.0.0.1; ovnene trenger hele 127.0.0.0/24.
    pytest_socket._remove_restrictions()
    runners: list[web.AppRunner] = []

    async def start(
        ip: str, password: str, state: dict, hits: list[str] | None = None
    ) -> web.AppRunner:
        runner = web.AppRunner(make_heater_app(password, state, hits))
        await runner.setup()
        await web.TCPSite(runner, ip, 80).start()
        runners.append(runner)
        return runner

    yield start
    for runner in runners:
        await runner.cleanup()
