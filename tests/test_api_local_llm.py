import pytest
from fastapi.testclient import TestClient

from lumi.api import create_app
from lumi.config import Settings
from lumi.engine_config import EngineConfigStore
from tests.test_api_engines import Player, Synth
from tests.test_local_llm import make, wait_for


@pytest.fixture
def setup(tmp_path):
    llm, launched, process = make(tmp_path)
    store = EngineConfigStore(tmp_path / "engines.json")
    app = create_app(Settings(data_dir=tmp_path), None, lambda profile: Synth(), Player(), engine_config=store, base_env={}, local_llm=llm)
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        yield client, llm, store


def test_status_lists_installed_models(setup):
    client, _, _ = setup
    body = client.get("/api/local-llm").json()
    assert body["state"] == "stopped" and body["models"][0]["id"] == "translate-demo"


def test_start_makes_local_the_default_translator_when_none_is_set(setup):
    client, llm, store = setup
    assert client.post("/api/local-llm", json={"model": "translate-demo"}).status_code == 200
    wait_for(llm, "running")
    assert store.default_provider() == "local"


def test_start_keeps_an_existing_default(setup):
    client, _, store = setup
    store.set_provider("custom", None, "m", "http://127.0.0.1:9/v1")
    store.set_default("custom")
    client.post("/api/local-llm", json={"model": "translate-demo"})
    assert store.default_provider() == "custom"


def test_unknown_model_gives_409_and_stop_works(setup):
    client, _, _ = setup
    assert client.post("/api/local-llm", json={"model": "translate-none"}).status_code == 409
    assert client.delete("/api/local-llm").json()["state"] == "stopped"
