import asyncio
import json

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from arai.server.app import Server

TOKEN = "t" * 32
ORIGIN = "http://tauri.localhost"


@pytest.fixture
async def address(tmp_path):
    server = Server(tmp_path / "data", TOKEN)
    stop = asyncio.Event()
    port = asyncio.get_running_loop().create_future()
    task = asyncio.create_task(server.run(0, port.set_result, stop))
    yield f"ws://127.0.0.1:{await port}"
    stop.set()
    await task


async def request(window, method, **params):
    await window.send(json.dumps({"id": 1, "method": method, "params": params}))
    while True:
        message = json.loads(await asyncio.wait_for(window.recv(), 5))
        if message.get("id") == 1:
            return message


async def test_website_and_wrong_token_are_refused(address):
    with pytest.raises(InvalidStatus):
        await connect(address, origin="https://evil.example")
    for first in ('{"token": "wrong"}', "nonsense", '{"token": 5}'):
        async with connect(address, origin=ORIGIN) as window:
            await window.send(first)
            with pytest.raises(ConnectionClosed):
                await asyncio.wait_for(window.recv(), 5)


async def test_requests_events_and_errors(address):
    async with connect(address, origin=ORIGIN) as one, connect(address, origin=ORIGIN) as two:
        for window in (one, two):
            await window.send(json.dumps({"token": TOKEN}))
            assert json.loads(await window.recv())["event"] == "ready"
        added = await request(one, "memory.add", text="Likes chess")
        assert added["result"]["text"] == "Likes chess"
        assert json.loads(await two.recv())["event"] == "memory.changed"
        assert "empty" in (await request(one, "memory.add", text=" "))["error"]
        assert "error" in await request(one, "no.such.method")
        assert "error" in await request(one, "memory.add", wrong=1)
        bad = await request(one, "settings.update", changes={"ollama_url": "http://evil.example"})
        assert "must be on this PC" in bad["error"]
        overview = (await request(one, "overview"))["result"]
        assert overview["state"]["state"] == "idle" and "key" not in json.dumps(
            overview["settings"]
        )
