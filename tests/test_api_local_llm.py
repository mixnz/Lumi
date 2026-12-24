import pytest
from fastapi.testclient import TestClient

from lumi.api import create_app
from lumi.config import Settings
from lumi.translate.engine_config import EngineConfigStore
from tests.test_api_engines import Player, Synth
from tests.test_local_llm import make, wait_for


@pytest.fixture
def setup(tmp_path):
    llm, launched, processes = make(tmp_path)
    store = EngineConfigStore(tmp_path / "engines.json")
    app = create_app(Settings(data_dir=tmp_path), None, lambda profile: Synth(), Player(), engine_config=store, base_env={}, local_llm=llm)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        yield client, llm, store


def local_entries(client):
    return {e["model"]: e for e in client.get("/api/engines").json()["entries"] if e["kind"] == "local"}


def test_every_installed_model_is_an_entry_with_its_own_ticks(setup):
    client, _, _ = setup
    found = local_entries(client)
    assert set(found) == {"translate-demo", "translate-other"}
    assert all(e["enabled"] is False and e["cache"] is True and e["state"] == "stopped" for e in found.values())
    assert client.get("/api/local-llm").json()["models"][0]["id"] == "translate-demo"


def test_the_first_model_started_is_switched_on_to_translate_the_next_one_is_not(setup):
    client, llm, store = setup
    assert client.post("/api/local-llm/translate-demo").status_code == 200
    assert client.post("/api/local-llm/translate-other").status_code == 200
    wait_for(llm, "translate-demo", "running")
    wait_for(llm, "translate-other", "running")
    assert store.local_flags("translate-demo")["enabled"] and not store.local_flags("translate-other")["enabled"]
    assert {m: e["state"] for m, e in local_entries(client).items()} == {"translate-demo": "running", "translate-other": "running"}


def test_models_are_switched_on_and_cached_one_by_one(setup):
    client, _, store = setup
    assert client.put("/api/engines/entries/local:translate-other", json={"enabled": True, "cache": False}).status_code == 200
    found = local_entries(client)
    assert (found["translate-other"]["enabled"], found["translate-other"]["cache"]) == (True, False)
    assert (found["translate-demo"]["enabled"], found["translate-demo"]["cache"]) == (False, True)
    assert client.put("/api/engines/entries/local:translate-gone", json={"enabled": True}).status_code == 404


def test_testing_a_model_asks_its_own_server_not_the_others(setup):
    client, _, _ = setup
    result = client.post("/api/engines/entries/local:translate-other/test").json()
    assert result["ok"] is False and "needs" not in result["error"]  # built fine; nobody answers on its port yet


def test_unknown_model_gives_409_and_stop_works_per_model(setup):
    client, llm, _ = setup
    assert client.post("/api/local-llm/translate-none").status_code == 409
    client.post("/api/local-llm/translate-demo")
    client.post("/api/local-llm/translate-other")
    states = {m["id"]: m["state"] for m in client.delete("/api/local-llm/translate-demo").json()["models"]}
    assert states["translate-demo"] == "stopped" and states["translate-other"] in ("starting", "running")
