import hashlib
import io
import sys
import zipfile

import pytest
from fastapi.testclient import TestClient

from lumi.api import create_app
from lumi.components import ComponentManager, ComponentSpec, Part
from lumi.config import Settings
from tests.test_api_engines import Player, Synth


def wheel_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("lumi_api_demo/__init__.py", "")
    return buffer.getvalue()


def fetch_from(data: bytes):
    def fetch(url, destination, progress):
        destination.write_bytes(data)
        progress(len(data))

    return fetch


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))
    data = wheel_bytes()
    part = Part("d-1-py3-none-any.whl", "https://x/d.whl", hashlib.sha256(data).hexdigest(), len(data), "wheel")
    manager = ComponentManager(tmp_path / "components", [ComponentSpec("demo", "Demo", "A demo", (part,))], fetch=fetch_from(data))
    app = create_app(Settings(data_dir=tmp_path), None, lambda profile: Synth(), Player(), component_manager=manager)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as test_client:
        yield test_client


def test_lists_components(client):
    items = client.get("/api/components").json()["components"]
    assert items[0]["id"] == "demo" and items[0]["state"] == "missing" and "size_mb" in items[0]


def test_install_then_remove(client):
    assert client.post("/api/components/demo/install").status_code == 202
    for _ in range(100):
        state = client.get("/api/components").json()["components"][0]["state"]
        if state != "installing":
            break
    assert state == "ready"
    after = client.delete("/api/components/demo").json()["components"][0]
    assert after["state"] == "missing"


def test_unknown_component_is_404(client):
    assert client.post("/api/components/nope/install").status_code == 404
    assert client.delete("/api/components/nope").status_code == 404


def test_without_a_manager_the_list_is_empty_and_changes_are_refused(tmp_path):
    app = create_app(Settings(data_dir=tmp_path), None, lambda profile: Synth(), Player())
    client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))
    assert client.get("/api/components").json() == {"components": []}
    assert client.post("/api/components/demo/install").status_code == 404
