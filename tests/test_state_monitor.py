"""The page is told about changes of state instead of asking for them."""

import asyncio

from lumi.state_monitor import StateMonitor
from test_api_local_only import make_client

PAGE = "ws://127.0.0.1/ws"


def read_state(ws, predicate=lambda state: True, limit=20):
    for _ in range(limit):
        event = ws.receive_json()
        if event["type"] == "state" and predicate(event):
            return event
    raise AssertionError("expected state not received")


def test_only_changes_are_published():
    values, sent = [1, 1, 2], []
    monitor = StateMonitor(lambda: {"value": values.pop(0)}, sent.append, lambda: True)

    async def run():
        for _ in range(3):
            await monitor.check()

    asyncio.run(run())
    assert [event["value"] for event in sent] == [1, 2]
    assert sent[0]["type"] == "state"


def test_nothing_is_read_while_nobody_listens():
    reads, listening, sent = [], [False], []
    monitor = StateMonitor(lambda: reads.append(1) or {"value": 1}, sent.append, lambda: listening[0])

    async def run():
        await monitor.check()
        listening[0] = True
        await monitor.check()

    asyncio.run(run())
    assert len(reads) == 1 and len(sent) == 1


def test_a_new_listener_gets_the_state_and_then_every_change(tmp_path):
    with make_client(tmp_path, "127.0.0.1") as client:
        with client.websocket_connect(PAGE) as ws:
            first = read_state(ws)
            assert first["watch"] == {"watching": False, "error": None}
            assert first["capture"] == {"running": False, "source_id": None, "frame": None}
            assert first["local_models"] == [] and first["components"] == []
            client.post("/api/watch")
            started = read_state(ws, lambda s: s["watch"]["watching"])
            assert started["revision"] != first["revision"]
            client.delete("/api/watch")
            read_state(ws, lambda s: not s["watch"]["watching"])


def test_a_refused_or_reading_request_is_not_a_change(tmp_path):
    with make_client(tmp_path, "127.0.0.1") as client:
        with client.websocket_connect(PAGE) as ws:
            before = read_state(ws)["revision"]
            client.get("/api/profile")
            client.post("/api/profiles", json={"name": ""})  # 400
            client.post("/api/profiles", json={"name": "Other"})
            after = read_state(ws, lambda s: s["revision"] != before)["revision"]
            assert int(after.rsplit("-", 1)[1]) == int(before.rsplit("-", 1)[1]) + 1


def test_another_computer_gets_the_subtitles_but_not_the_state(tmp_path):
    """The state shows what only this computer may read (capture source, errors, local models)."""
    with make_client(tmp_path, "203.0.113.7") as client:
        with client.websocket_connect(PAGE) as ws:
            client.post("/api/text", json={"text": "Hello."})
            seen = []
            while "subtitle" not in seen and len(seen) < 10:
                seen.append(ws.receive_json()["type"])
    assert "subtitle" in seen and "state" not in seen


def test_another_computer_gets_the_state_when_remote_control_is_allowed(tmp_path):
    with make_client(tmp_path, "203.0.113.7", allow_remote=True) as client:
        with client.websocket_connect(PAGE) as ws:
            read_state(ws)
