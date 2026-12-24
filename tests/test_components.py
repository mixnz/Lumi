import hashlib
import io
import json
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest

from lumi import components
from lumi.components import ComponentManager, ComponentSpec, Part, load_manifest


def make_wheel(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return buffer.getvalue()


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Server:
    """Stands in for the network: maps a URL to bytes."""

    def __init__(self, contents: dict[str, bytes]):
        self.contents = contents
        self.requests: list[str] = []

    def __call__(self, url, destination: Path, progress):
        self.requests.append(url)
        data = self.contents[url]
        destination.write_bytes(data)
        progress(len(data))


def spec_for(wheel: bytes, model: bytes) -> ComponentSpec:
    return ComponentSpec(
        "demo",
        "Demo",
        "A demo component",
        (
            Part("pkg-1.0-py3-none-any.whl", "https://x/pkg.whl", digest(wheel), len(wheel), "wheel"),
            Part("model", "https://x/model.bin", digest(model), len(model), "file", "sub/model.bin"),
        ),
    )


@pytest.fixture
def parts():
    return make_wheel({"lumi_demo_pkg/__init__.py": "VALUE = 7\n"}), b"model-bytes"


def served(wheel, model):
    return Server({"https://x/pkg.whl": wheel, "https://x/model.bin": model})


def test_installs_verifies_and_unpacks_both_kinds(tmp_path, parts, monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))
    wheel, model = parts
    manager = ComponentManager(tmp_path, [spec_for(wheel, model)], fetch=served(wheel, model))
    assert manager.list()[0]["state"] == "missing"
    manager.install("demo", wait=True)
    assert manager.list()[0]["state"] == "ready"
    assert (tmp_path / "demo" / "lib" / "lumi_demo_pkg" / "__init__.py").exists()
    assert (manager.files_dir("demo") / "sub" / "model.bin").read_bytes() == model
    assert not (tmp_path / "demo.partial").exists()


def test_a_wrong_checksum_installs_nothing(tmp_path, parts):
    wheel, model = parts
    manager = ComponentManager(tmp_path, [spec_for(wheel, model)], fetch=served(wheel, b"tampered"))
    manager.install("demo", wait=True)
    item = manager.list()[0]
    assert item["state"] == "failed" and "checksum" in item["error"]
    assert manager.path("demo") is None
    assert not (tmp_path / "demo.partial").exists()


def test_a_network_error_is_reported_and_can_be_retried(tmp_path, parts, monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))
    wheel, model = parts
    calls = []
    good = served(wheel, model)

    def flaky(url, destination, progress):
        calls.append(url)
        if len(calls) == 1:
            raise OSError("connection reset")
        good(url, destination, progress)

    manager = ComponentManager(tmp_path, [spec_for(wheel, model)], fetch=flaky)
    manager.install("demo", wait=True)
    assert manager.list()[0]["state"] == "failed" and "connection reset" in manager.list()[0]["error"]
    manager.install("demo", wait=True)
    assert manager.list()[0]["state"] == "ready"


def test_a_wheel_with_a_path_outside_its_folder_is_refused(tmp_path):
    evil = make_wheel({"../escape.txt": "x"})
    spec = ComponentSpec("demo", "Demo", "", (Part("evil.whl", "https://x/e.whl", digest(evil), len(evil), "wheel"),))
    manager = ComponentManager(tmp_path, [spec], fetch=Server({"https://x/e.whl": evil}))
    manager.install("demo", wait=True)
    assert manager.list()[0]["state"] == "failed"
    assert not (tmp_path / "escape.txt").exists()


def test_activation_makes_the_package_importable(tmp_path, parts, monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))
    wheel, model = parts
    manager = ComponentManager(tmp_path, [spec_for(wheel, model)], fetch=served(wheel, model))
    manager.install("demo", wait=True)  # activates itself when done
    import importlib

    assert importlib.import_module("lumi_demo_pkg").VALUE == 7
    sys.modules.pop("lumi_demo_pkg", None)


def test_an_installed_component_is_found_after_a_restart(tmp_path, parts, monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))
    wheel, model = parts
    spec = spec_for(wheel, model)
    ComponentManager(tmp_path, [spec], fetch=served(wheel, model)).install("demo", wait=True)
    assert ComponentManager(tmp_path, [spec]).list()[0]["state"] == "ready"


def test_remove_deletes_the_component(tmp_path, parts, monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))
    wheel, model = parts
    manager = ComponentManager(tmp_path, [spec_for(wheel, model)], fetch=served(wheel, model))
    manager.install("demo", wait=True)
    manager.remove("demo")
    assert manager.list()[0]["state"] == "missing"
    assert not (tmp_path / "demo").exists()


def test_unknown_component_is_a_key_error(tmp_path):
    manager = ComponentManager(tmp_path, [])
    with pytest.raises(KeyError):
        manager.install("nope")
    with pytest.raises(KeyError):
        manager.remove("nope")


def test_installing_twice_runs_one_download(tmp_path, parts, monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))
    wheel, model = parts
    server = served(wheel, model)
    manager = ComponentManager(tmp_path, [spec_for(wheel, model)], fetch=server)
    manager.install("demo", wait=True)
    manager.install("demo", wait=True)
    assert server.requests.count("https://x/pkg.whl") == 1


def test_manifest_round_trip(tmp_path):
    path = tmp_path / "components.json"
    part = {"name": "a.whl", "url": "u", "sha256": "h", "size": 3, "kind": "wheel", "target": ""}
    path.write_text(json.dumps({"components": [{"id": "x", "title": "X", "description": "d", "parts": [part]}]}), encoding="utf-8")
    specs = load_manifest(path)
    assert specs[0].id == "x" and specs[0].size == 3 and specs[0].parts[0].kind == "wheel"
    assert load_manifest(tmp_path / "missing.json") == []


def test_ocr_model_path_follows_the_component(tmp_path, monkeypatch):
    monkeypatch.delenv("LUMI_OCR_MODEL", raising=False)
    part = Part(components.OCR_MODEL, "https://x/m", digest(b"m"), 1, "file", components.OCR_MODEL)
    manager = ComponentManager(tmp_path, [ComponentSpec("ocr", "OCR", "", (part,))], fetch=Server({"https://x/m": b"m"}))
    components.configure(manager)
    try:
        assert components.ocr_model_path() is None
        manager.install("ocr", wait=True)
        assert components.ocr_model_path() == tmp_path / "ocr" / "files" / components.OCR_MODEL
    finally:
        components.configure(None)


def test_model_override_from_the_environment(tmp_path, monkeypatch):
    model = tmp_path / "m.onnx"
    model.write_bytes(b"x")
    monkeypatch.setenv("LUMI_OCR_MODEL", str(model))
    assert components.ocr_model_path() == model
    monkeypatch.setenv("LUMI_OCR_MODEL", str(tmp_path / "none.onnx"))
    assert components.ocr_model_path() is None


def test_archive_part_is_unpacked_under_its_target_folder(tmp_path):
    bundle = make_wheel({"tool.exe": "binary", "sub/lib.dll": "dll"})
    spec = ComponentSpec("tool", "Tool", "d", (Part("tool.zip", "https://x/t.zip", digest(bundle), len(bundle), "archive", "bin"),))
    manager = ComponentManager(tmp_path, [spec], fetch=Server({"https://x/t.zip": bundle}))
    manager.install("tool", wait=True)
    assert (manager.files_dir("tool") / "bin" / "sub" / "lib.dll").read_text() == "dll"


def test_archive_with_a_path_outside_its_folder_is_refused(tmp_path):
    bundle = make_wheel({"../escape.txt": "x"})
    spec = ComponentSpec("tool", "Tool", "d", (Part("tool.zip", "https://x/t.zip", digest(bundle), len(bundle), "archive", "bin"),))
    manager = ComponentManager(tmp_path, [spec], fetch=Server({"https://x/t.zip": bundle}))
    manager.install("tool", wait=True)
    assert manager.list()[0]["state"] == "failed"
    assert not (tmp_path / "escape.txt").exists()


def test_required_component_is_installed_first(tmp_path):
    base, extra = b"base-bytes", b"extra-bytes"
    specs = [
        ComponentSpec("base", "Base", "d", (Part("b", "https://x/b", digest(base), len(base), "file", "b.bin"),)),
        ComponentSpec("extra", "Extra", "d", (Part("e", "https://x/e", digest(extra), len(extra), "file", "e.bin"),), ("base",)),
    ]
    server = Server({"https://x/b": base, "https://x/e": extra})
    manager = ComponentManager(tmp_path, specs, fetch=server)
    assert {c["id"]: c["requires"] for c in manager.list()}["extra"] == ["base"]
    manager.install("extra", wait=True)
    assert server.requests == ["https://x/b", "https://x/e"]
    assert [c["state"] for c in manager.list()] == ["ready", "ready"]


def test_failed_requirement_fails_the_component_that_needs_it(tmp_path):
    base, extra = b"base-bytes", b"extra-bytes"
    specs = [
        ComponentSpec("base", "Base", "d", (Part("b", "https://x/b", "0" * 64, len(base), "file", "b.bin"),)),
        ComponentSpec("extra", "Extra", "d", (Part("e", "https://x/e", digest(extra), len(extra), "file", "e.bin"),), ("base",)),
    ]
    manager = ComponentManager(tmp_path, specs, fetch=Server({"https://x/b": base, "https://x/e": extra}))
    manager.install("extra", wait=True)
    states = {c["id"]: c["state"] for c in manager.list()}
    assert states == {"base": "failed", "extra": "failed"}


def test_two_components_needing_the_same_one_download_it_once(tmp_path):
    def spec(name, requires=()):
        data = make_wheel({f"{name}.txt": name})
        return ComponentSpec(name, name, "", (Part(name, f"https://x/{name}", digest(data), len(data), "archive", "x"),), requires), data

    specs, contents = [], {}
    for name, requires in (("base", ()), ("first", ("base",)), ("second", ("base",))):
        found, data = spec(name, requires)
        specs.append(found)
        contents[f"https://x/{name}"] = data
    server = Server(contents)
    downloading, release = threading.Event(), threading.Event()

    def fetch(url, destination, progress):
        if url.endswith("/base"):
            downloading.set()
            release.wait(5)
        server(url, destination, progress)

    manager = ComponentManager(tmp_path, specs, fetch=fetch)
    manager.install("first")
    assert downloading.wait(3)
    manager.install("second")  # asked while the shared part is still being downloaded
    time.sleep(0.1)
    release.set()
    for thread in threading.enumerate():
        if thread.name.startswith("install-"):
            thread.join(3)
    assert {item["id"]: item["state"] for item in manager.list()} == {"base": "ready", "first": "ready", "second": "ready"}
    assert server.requests.count("https://x/base") == 1
