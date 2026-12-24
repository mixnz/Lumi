"""The Host and Origin checks that keep other web sites away from the local server."""

import socket

import pytest
from starlette.websockets import WebSocketDisconnect

from test_api_local_only import make_client

PAGE = {"Host": "127.0.0.1:18765"}


@pytest.fixture
def client(tmp_path):
    with make_client(tmp_path, "127.0.0.1") as found:
        yield found
        found.delete("/api/watch", headers=PAGE)


@pytest.mark.parametrize(
    "host",
    [
        "127.0.0.1:18765",
        "localhost:18765",
        "[::1]:18765",
        "192.168.1.20:18765",
        socket.gethostname() + ":18765",
        socket.gethostname().upper() + ".local",
    ],
)
def test_the_names_of_this_computer_are_accepted(client, host):
    assert client.get("/api/profile", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("host", ["evil.example", "evil.example:18765", "127.0.0.1.evil.example", ""])
def test_a_foreign_host_name_is_refused(client, host):
    """A web site that points its own name at 127.0.0.1 (DNS rebinding) sends that name as Host."""
    assert client.get("/api/profile", headers={"Host": host}).status_code == 403


@pytest.mark.parametrize("origin", ["http://evil.example", "http://127.0.0.1:8000", "null"])
def test_a_request_from_another_web_page_is_refused(client, origin):
    response = client.post("/api/watch", headers={**PAGE, "Origin": origin})
    assert response.status_code == 403
    assert client.get("/api/watch", headers=PAGE).json()["watching"] is False


def test_the_own_page_may_send_requests(client):
    response = client.post("/api/watch", headers={**PAGE, "Origin": "http://127.0.0.1:18765"})
    assert response.status_code == 200


@pytest.mark.parametrize("headers", [{**PAGE, "Origin": "http://evil.example"}, {"Host": "evil.example"}])
def test_another_web_page_cannot_listen_to_the_events(client, headers):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws", headers=headers) as ws:
            ws.receive_json()


def test_the_own_page_can_listen_to_the_events(client):
    with client.websocket_connect("/ws", headers={**PAGE, "Origin": "http://127.0.0.1:18765"}) as ws:
        assert ws.receive_json()["type"] == "engine"
