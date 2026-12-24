import numpy as np
import pytest
from fastapi.testclient import TestClient

from lumi.speech.remote.remote_speech import (
    FallbackSynthesizer, RemoteConfig, RemoteConfigStore, RemoteSpeechError, RemoteSynthesizer, normalize_address, pair_with,
)
from lumi.speech.remote.speech_pairing import MAX_WRONG_CODES, LOCKOUT_S, PairingError, PairingStore
from lumi.speech.remote.speech_server import ServerEngine, create_speech_app
from lumi.speech.remote.speech_wav import decode_wav, encode_wav


class FakeSynth:
    def __init__(self, rate=24000, fail=False):
        self.sample_rate, self.fail, self.calls = rate, fail, []

    def list_preset_voices(self):
        return [("Voice A", "a"), ("Voice B", "b")]

    def synthesize(self, text, voice_key):
        self.calls.append((text, voice_key))
        if self.fail:
            raise RuntimeError("engine broke")
        return (0.5 * np.sin(np.linspace(0, 200, self.sample_rate // 10))).astype(np.float32)


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def ready_engine(synth=None, profile="cpu-light"):
    engine = ServerEngine(lambda profile: synth or FakeSynth(), profile)
    engine.start()
    engine.join(2)
    return engine


@pytest.fixture
def server(tmp_path):
    pairing = PairingStore(tmp_path / "pairing.json", code_factory=lambda: "123456")
    app = create_speech_app(ready_engine(), pairing, "Kitchen PC")
    return TestClient(app), pairing


def test_wav_round_trip_keeps_the_audio_and_the_rate():
    audio = np.linspace(-1, 1, 500).astype(np.float32)
    decoded, rate = decode_wav(encode_wav(audio, 16000))
    assert rate == 16000 and len(decoded) == 500 and np.abs(decoded - audio).max() < 1e-3
    with pytest.raises(ValueError):
        decode_wav(b"not a wav")


def test_the_right_code_gives_a_token_and_a_new_code_is_made(tmp_path):
    codes = iter(["111111", "222222"])
    store = PairingStore(tmp_path / "p.json", code_factory=lambda: next(codes))
    token = store.pair("111111")
    assert store.check(token) and not store.check("nope") and not store.check(None)
    assert store.code == "222222"
    with pytest.raises(PairingError):
        store.pair("111111")  # the first code is used up


def test_tokens_are_kept_hashed_and_survive_a_restart(tmp_path):
    path = tmp_path / "p.json"
    token = PairingStore(path, code_factory=lambda: "123456").pair("123456")
    assert token not in path.read_text(encoding="utf-8")
    assert PairingStore(path).check(token)


def test_five_wrong_codes_lock_pairing_for_a_minute_even_for_the_right_one(tmp_path):
    clock = Clock()
    store = PairingStore(tmp_path / "p.json", clock=clock, code_factory=lambda: "123456")
    for _ in range(MAX_WRONG_CODES - 1):
        with pytest.raises(PairingError) as wrong:
            store.pair("000000")
        assert not wrong.value.locked
    with pytest.raises(PairingError) as locked:
        store.pair("000000")
    assert locked.value.locked
    with pytest.raises(PairingError):
        store.pair("123456")
    clock.now = LOCKOUT_S + 1
    assert store.check(store.pair("123456"))


def test_info_is_open_and_the_rest_needs_a_token(server):
    client, pairing = server
    info = client.get("/info").json()
    assert info["name"] == "Kitchen PC" and info["state"] == "ready" and info["profile"] == "cpu-light" and info["sample_rate"] == 24000
    assert "token" not in str(info)
    assert client.get("/voices").status_code == 401
    assert client.post("/synthesize", json={"text": "Xin chào", "voice": "a"}).status_code == 401
    assert client.get("/voices", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_pairing_over_http_then_voices_and_audio(server):
    client, _ = server
    assert client.post("/pair", json={"code": "000000"}).status_code == 403
    token = client.post("/pair", json={"code": "123456"}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/voices", headers=headers).json() == [{"label": "Voice A", "key": "a"}, {"label": "Voice B", "key": "b"}]
    response = client.post("/synthesize", json={"text": "Xin chào", "voice": "b"}, headers=headers)
    audio, rate = decode_wav(response.content)
    assert response.headers["content-type"] == "audio/wav" and rate == 24000 and len(audio) == 2400


def test_synthesize_refuses_bad_requests_and_reports_engine_trouble(tmp_path):
    pairing = PairingStore(tmp_path / "p.json", code_factory=lambda: "123456")
    broken = TestClient(create_speech_app(ready_engine(FakeSynth(fail=True)), pairing, "x"))
    token = broken.post("/pair", json={"code": "123456"}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert broken.post("/synthesize", json={"text": "  ", "voice": "a"}, headers=headers).status_code == 400
    assert broken.post("/synthesize", json={"text": "hi", "voice": "zzz"}, headers=headers).status_code == 400
    assert broken.post("/synthesize", json={"text": "x" * 5000, "voice": "a"}, headers=headers).status_code == 400
    assert broken.post("/synthesize", json={"text": "hi", "voice": "a"}, headers=headers).status_code == 500


def test_while_the_engine_loads_or_failed_the_server_says_so(tmp_path):
    pairing = PairingStore(tmp_path / "p.json", code_factory=lambda: "123456")
    loading = ServerEngine(lambda profile: FakeSynth(), "cpu-light")  # never started: still loading
    client = TestClient(create_speech_app(loading, pairing, "x"))
    token = client.post("/pair", json={"code": "123456"}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/info").json()["state"] == "loading"
    assert client.post("/synthesize", json={"text": "hi", "voice": "a"}, headers=headers).status_code == 503

    def boom(profile):
        raise RuntimeError("model missing")

    failed = ServerEngine(boom, "cpu")
    failed.start()
    failed.join(2)
    info = TestClient(create_speech_app(failed, pairing, "x")).get("/info").json()
    assert info["state"] == "failed" and "model missing" in info["error"]


def test_the_client_pairs_and_speaks_through_the_server(server, tmp_path):
    client, pairing = server
    config = pair_with("ignored", "123456", client=client)
    assert config.name == "Kitchen PC" and pairing.check(config.token)
    remote = RemoteSynthesizer(config, client=client)
    assert remote.list_preset_voices() == [("Voice A", "a"), ("Voice B", "b")]
    audio = remote.synthesize("Xin chào", "a")
    assert len(audio) == 2400 and remote.sample_rate == 24000
    store = RemoteConfigStore(tmp_path / "remote.json")
    assert store.get() is None
    store.save(config)
    assert store.get() == config
    store.clear()
    assert store.get() is None


def test_the_client_reports_a_wrong_code_a_bad_token_and_an_unreachable_server(server):
    client, _ = server
    with pytest.raises(RemoteSpeechError, match="wrong"):
        pair_with("x", "000000", client=client)
    with pytest.raises(RemoteSpeechError):
        RemoteSynthesizer(RemoteConfig("http://testserver", "bad", "x"), client=client).list_preset_voices()
    with pytest.raises(RemoteSpeechError, match="Cannot reach"):
        pair_with("127.0.0.1:1", "123456", timeout=0.5)


@pytest.mark.parametrize(
    ("given", "expected"),
    [("192.168.1.5", "http://192.168.1.5:8765"), ("host:9000", "http://host:9000"), ("http://host:9000/", "http://host:9000"), (" HOST ", "http://HOST:8765")],
)
def test_addresses_are_made_complete(given, expected):
    assert normalize_address(given) == expected


@pytest.mark.parametrize("bad", ["", "  ", "ftp://host", "host/path"])
def test_unusable_addresses_are_refused(bad):
    with pytest.raises(ValueError):
        normalize_address(bad)


class FakeRemote:
    def __init__(self, fail=False):
        self.fail, self.calls, self.sample_rate = fail, 0, 22050

    def list_preset_voices(self):
        if self.fail:
            raise RemoteSpeechError("down")
        return [("R", "r")]

    def synthesize(self, text, voice_key):
        self.calls += 1
        if self.fail:
            raise RemoteSpeechError("down")
        return np.ones(10, dtype=np.float32)


def test_the_fallback_uses_the_server_while_it_works():
    local = FakeSynth(rate=16000)
    fallback = FallbackSynthesizer(FakeRemote(), lambda: local)
    fallback.synthesize("hi", "r")
    assert fallback.sample_rate == 22050 and local.calls == []


def test_a_failing_server_hands_the_line_to_a_loaded_local_engine_with_the_same_voice_name_or_the_first():
    local, clock = FakeSynth(rate=16000), Clock()
    fallback = FallbackSynthesizer(FakeRemote(fail=True), lambda: local, clock)
    fallback.synthesize("one", "b")
    fallback.synthesize("two", "unknown")
    assert local.calls == [("one", "b"), ("two", "a")] and fallback.sample_rate == 16000
    assert [key for _, key in fallback.list_preset_voices()] == ["a", "b"]


def test_without_a_loaded_local_engine_the_line_fails_and_no_engine_is_loaded():
    asked = []
    fallback = FallbackSynthesizer(FakeRemote(fail=True), lambda: asked.append(1))
    with pytest.raises(RemoteSpeechError):
        fallback.synthesize("hi", "r")
    with pytest.raises(RemoteSpeechError):
        fallback.list_preset_voices()
    assert asked  # the getter only looks, it is the owner's job never to load inside it


def test_a_failed_server_is_left_alone_for_a_while_and_tried_again_later():
    remote, local, clock = FakeRemote(fail=True), FakeSynth(), Clock()
    fallback = FallbackSynthesizer(remote, lambda: local, clock)
    fallback.synthesize("one", "a")
    fallback.synthesize("two", "a")
    assert remote.calls == 1  # the second line did not wait for another timeout
    clock.now = 16.0
    fallback.synthesize("three", "a")
    assert remote.calls == 2


def test_a_new_code_is_announced_after_each_pairing(tmp_path):
    announced = []
    codes = iter(["111111", "222222"])
    store = PairingStore(tmp_path / "p.json", code_factory=lambda: next(codes), on_new_code=announced.append)
    store.pair("111111")
    assert announced == ["222222"]


def test_the_menu_takes_a_number_or_a_name_and_defaults_to_cpu_light():
    from lumi.speech_server_cli import choose_profile

    def run(*answers):
        replies, shown = iter(answers), []
        return choose_profile(lambda prompt: next(replies), shown.append, lambda name: name == "cpu-light"), shown

    assert run("")[0] == "cpu-light"
    assert run("2")[0] == "cpu" and run("gpu")[0] == "gpu"
    profile, shown = run("9", "x", "3")
    assert profile == "gpu" and sum("Please type" in line for line in shown) == 2
    assert any("model not downloaded" in line for line in run("")[1]) and not any("cpu-light" in line and "not downloaded" in line for line in run("")[1])


def test_the_download_question_defaults_to_yes_and_is_skipped_with_yes():
    from lumi.speech_server_cli import confirm_download

    assert confirm_download("cpu", lambda p: "", False) and confirm_download("cpu", lambda p: "Y", False)
    assert not confirm_download("cpu", lambda p: "n", False)
    assert confirm_download("cpu", lambda p: 1 / 0, True)


def test_the_command_line_options_have_defaults():
    from lumi.speech_server_cli import parse_args

    args = parse_args([])
    assert args.profile is None and args.port == 8765 and args.host == "0.0.0.0" and not args.yes
    assert parse_args(["--profile", "cpu-light", "--port", "9000", "--yes"]).port == 9000


def test_a_lan_address_is_preferred_over_a_vpn_or_link_local_one():
    from lumi.speech.remote.speech_discovery import preferred_address

    assert preferred_address(["100.93.1.2", "192.168.1.9"]) == "192.168.1.9"
    assert preferred_address(["169.254.3.3", "172.20.0.4", "100.1.1.1"]) == "172.20.0.4"
    assert preferred_address(["100.1.1.1", "169.254.3.3"]) == "100.1.1.1"


class FakeManager:
    def __init__(self, installed=False, fails=False):
        self.installed, self.fails, self.activated, self.installs = installed, fails, 0, 0

    def activate_all(self):
        self.activated += 1

    def path(self, component_id):
        return "folder" if self.installed else None

    def list(self):
        state = "ready" if self.installed else "failed" if self.fails and self.installs else "missing"
        return [{"id": "speech-cpu", "size_mb": 40, "state": state, "error": "no network"}]

    def install(self, component_id, wait=False):
        self.installs += 1
        self.installed = not self.fails


def test_from_source_nothing_is_downloaded_and_the_package_asks_before_downloading_the_runtime():
    from lumi.speech_server_cli import prepare_runtime

    shown = []
    assert prepare_runtime("cpu", None, lambda p: 1 / 0, shown.append, False)
    declined = FakeManager()
    assert not prepare_runtime("cpu-light", declined, lambda p: "n", shown.append, False) and declined.installs == 0
    accepted = FakeManager()
    assert prepare_runtime("cpu-light", accepted, lambda p: "", shown.append, False) and accepted.installs == 1
    unattended = FakeManager()
    assert prepare_runtime("cpu", unattended, lambda p: 1 / 0, shown.append, True) and unattended.installs == 1
    ready = FakeManager(installed=True)
    assert prepare_runtime("cpu", ready, lambda p: 1 / 0, shown.append, False) and ready.installs == 0 and ready.activated == 1


def test_the_package_refuses_gpu_and_reports_a_failed_download():
    from lumi.speech_server_cli import prepare_runtime

    shown = []
    assert not prepare_runtime("gpu", FakeManager(), lambda p: "", shown.append, True)
    assert not prepare_runtime("cpu", FakeManager(fails=True), lambda p: "", shown.append, True)
    assert any("not part of this package" in line for line in shown) and any("no network" in line for line in shown)


def test_the_info_block_shows_the_state_addresses_and_code_and_the_enter_key_repeats_it():
    from lumi.speech_server_cli import info_lines, watch_keyboard

    text = "\n".join(info_lines("1.0", "cpu-light", "loading", None, ["192.168.1.9"], 8765, "123456"))
    assert "loading" in text and "192.168.1.9:8765" in text and "123456" in text and "Press Enter" in text
    assert "FAILED: no model" in "\n".join(info_lines("1.0", "cpu", "failed", "no model", [], 8765, "1"))
    presses, keys = [], iter(["", "x"])

    def read():
        try:
            return next(keys)
        except StopIteration:
            raise EOFError from None

    watch_keyboard(read, lambda: presses.append(1))
    assert presses == [1, 1]  # and it returns by itself when the input is closed


def test_the_server_reports_each_request_as_one_line(tmp_path):
    lines = []
    pairing = PairingStore(tmp_path / "p.json", code_factory=lambda: "123456")
    client = TestClient(create_speech_app(ready_engine(), pairing, "x", lines.append))
    client.post("/pair", json={"code": "000000"})
    token = client.post("/pair", json={"code": "123456"}).json()["token"]
    client.post("/synthesize", json={"text": "Hello   there\nfriend", "voice": "a"}, headers={"Authorization": f"Bearer {token}"})
    assert lines[0].startswith("Pairing refused") and lines[1] == "A game PC paired with this server."
    assert lines[2].startswith("Spoke 0.1 s of audio") and lines[2].endswith('"Hello there friend"')


def test_the_engine_tells_when_it_is_done_loading_or_failing():
    done = []
    ServerEngine(lambda profile: FakeSynth(), "cpu", lambda: done.append("ok")).start()
    engine = ServerEngine(lambda profile: 1 / 0, "cpu", lambda: done.append("failed"))
    engine.start()
    engine.join(2)
    import time

    time.sleep(0.2)
    assert sorted(done) == ["failed", "ok"]


def test_addresses_come_from_the_adapters_without_loopback_or_container_ones(monkeypatch):
    import ifaddr

    from lumi.speech_server_cli import lan_addresses

    def adapter(name, *addresses):
        ips = [type("Ip", (), {"ip": a, "is_IPv4": isinstance(a, str)})() for a in addresses]
        return type("Adapter", (), {"nice_name": name, "ips": ips})()

    monkeypatch.setattr(
        ifaddr, "get_adapters",
        lambda: [
            adapter("lo", "127.0.0.1"), adapter("docker0", "172.17.0.1"), adapter("tailscale0", "100.100.1.1"),
            adapter("Local Area Connection", "10.0.0.5", ("fe80::1", 0, 0)), adapter("eth1", "169.254.1.1"),
        ],
    )
    assert lan_addresses() == ["10.0.0.5", "100.100.1.1"]


def test_an_address_on_a_network_this_machine_is_on_wins():
    import ipaddress

    from lumi.speech.remote.speech_discovery import preferred_address

    here = [ipaddress.ip_network("192.168.50.0/24")]
    assert preferred_address(["10.77.0.1", "192.168.50.9", "100.1.1.1"], here) == "192.168.50.9"
    assert preferred_address(["10.77.0.1", "192.168.1.9"], here) == "10.77.0.1"  # none shared: the usual order
