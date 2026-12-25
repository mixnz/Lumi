import sys
import types

from fastapi.testclient import TestClient

from lumi import listen_server_cli as cli
from lumi.api import create_app
from lumi.config import Settings
from lumi.speech.remote.speech_discovery import (
    LISTEN_SERVICE_TYPE,
    SERVICE_TYPE,
    FoundServer,
    ZeroconfAnnouncer,
    ZeroconfDiscovery,
)


class Discovery:
    def __init__(self, found=(), fail=False):
        self.found, self.fail = list(found), fail

    def browse(self, seconds=3.0):
        if self.fail:
            raise OSError("no multicast")
        return self.found


def app(tmp_path, discovery):
    built = create_app(Settings(data_dir=tmp_path), None, lambda profile: None, None, listen_discovery=discovery)
    return TestClient(built, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))


def fake_zeroconf(monkeypatch):
    """A stand-in for the ``zeroconf`` package that records the service types asked for."""
    used = []

    class Zeroconf:
        def register_service(self, info):
            used.append(("announce", info))

        def unregister_service(self, info):
            pass

        def close(self):
            pass

    class ServiceInfo:
        def __init__(self, type_, name, **options):
            self.type_, self.name, self.options = type_, name, options

    class ServiceBrowser:
        def __init__(self, zc, type_, listener):
            used.append(("browse", type_))

        def cancel(self):
            pass

    module = types.SimpleNamespace(Zeroconf=Zeroconf, ServiceInfo=ServiceInfo, ServiceBrowser=ServiceBrowser)
    monkeypatch.setitem(sys.modules, "zeroconf", module)
    return used


def test_the_two_kinds_of_server_have_their_own_service_names():
    assert LISTEN_SERVICE_TYPE != SERVICE_TYPE
    assert LISTEN_SERVICE_TYPE.endswith("._tcp.local.")


def test_the_game_pc_looks_for_the_kind_it_asks_for(monkeypatch):
    used = fake_zeroconf(monkeypatch)
    ZeroconfDiscovery(LISTEN_SERVICE_TYPE).browse(0)
    ZeroconfDiscovery().browse(0)
    assert used == [("browse", LISTEN_SERVICE_TYPE), ("browse", SERVICE_TYPE)]


def test_the_recognition_server_announces_itself_with_its_model(monkeypatch):
    used = fake_zeroconf(monkeypatch)
    announcer = cli.announcer_for("gpu-box", 8766, "small.en", ["192.168.1.9"])
    announcer.start()
    info = used[0][1]
    assert info.type_ == LISTEN_SERVICE_TYPE
    assert info.options["port"] == 8766
    assert info.options["properties"] == {"name": "gpu-box", "profile": "small.en"}
    announcer.stop()


def test_a_server_only_this_machine_reaches_is_not_announced():
    assert cli.announcer_for("gpu-box", 8766, "small.en", ["127.0.0.1"]) is None
    assert cli.announcer_for("gpu-box", 8766, "small.en", []) is None
    assert isinstance(cli.announcer_for("gpu-box", 8766, "small.en", ["10.0.0.2"]), ZeroconfAnnouncer)


def test_found_recognition_servers_are_listed(tmp_path):
    with app(tmp_path, Discovery([FoundServer("gpu-box", "192.168.1.9:8766", "small.en")])) as client:
        assert client.get("/api/listen-server/discover").json() == [
            {"name": "gpu-box", "address": "192.168.1.9:8766", "profile": "small.en"}
        ]


def test_a_network_without_multicast_gives_an_empty_list(tmp_path):
    with app(tmp_path, Discovery(fail=True)) as client:
        assert client.get("/api/listen-server/discover").json() == []
