import json
import os

import pytest

from lumi import listen_server_cli as cli
from lumi.components import MANIFEST, load_manifest


class Manager:
    """Stands in for ``ComponentManager``: installs what it is asked to, unless told to fail."""

    def __init__(self, installed=(), fails=False):
        self.installed = list(installed)
        self.asked = []
        self.fails = fails

    def activate_all(self):
        pass

    def path(self, component_id):
        return "folder" if component_id in self.installed else None

    def install(self, component_id, wait=False):
        self.asked.append(component_id)
        if not self.fails:
            self.installed.append(component_id)

    def list(self):
        return [
            {"id": name, "size_mb": 100, "state": "ready" if name in self.installed else "failed", "error": "no network"}
            for name in ("listen-server", "listen-cuda")
        ]


def answers(*values):
    queue = list(values)
    return lambda question: queue.pop(0)


def quiet(line):
    pass


@pytest.mark.parametrize("answer, expected", [("", "small.en"), ("2", "base.en"), ("turbo", "turbo")])
def test_the_model_menu_takes_a_number_a_name_or_the_default(answer, expected):
    assert cli.choose_model(answers(answer), quiet, lambda name: True, "small.en") == expected


def test_the_model_menu_asks_again_after_nonsense():
    assert cli.choose_model(answers("9", "1"), quiet, lambda name: True, "base.en") == "small.en"


def test_auto_takes_the_gpu_only_when_there_is_one():
    assert cli.pick_device("auto", lambda: 1) == "cuda"
    assert cli.pick_device("auto", lambda: 0) == "cpu"
    assert cli.pick_device("cpu", lambda: 1) == "cpu"
    assert cli.pick_device("cuda", lambda: 0) == "cuda"


def test_from_source_nothing_is_downloaded():
    assert cli.prepare_device("auto", None, answers(), quiet, False, count=lambda: 1) == "cuda"


def test_a_gpu_machine_downloads_the_runtime_and_the_cuda_libraries():
    manager = Manager()
    assert cli.prepare_device("auto", manager, answers("y", "y"), quiet, False, count=lambda: 1) == "cuda"
    assert manager.asked == ["listen-server", "listen-cuda"]


def test_a_machine_without_a_gpu_downloads_no_cuda_libraries():
    manager = Manager()
    assert cli.prepare_device("auto", manager, answers(), quiet, True, count=lambda: 0) == "cpu"
    assert manager.asked == ["listen-server"]


def test_refusing_the_cuda_libraries_falls_back_to_the_cpu():
    manager = Manager(installed=["listen-server"])
    assert cli.prepare_device("auto", manager, answers("n"), quiet, False, count=lambda: 1) == "cpu"
    assert manager.asked == []


def test_refusing_the_cuda_libraries_stops_a_server_asked_to_use_the_gpu():
    manager = Manager(installed=["listen-server"])
    assert cli.prepare_device("cuda", manager, answers("n"), quiet, False, count=lambda: 1) is None


@pytest.mark.parametrize("manager, ask", [(Manager(), answers("n")), (Manager(fails=True), answers("y"))])
def test_without_the_runtime_there_is_no_server(manager, ask):
    assert cli.prepare_device("auto", manager, ask, quiet, False, count=lambda: 0) is None


def test_the_defaults_ask_about_the_model_and_find_the_device():
    args = cli.parse_args([])
    assert (args.model, args.device, args.yes, args.port) == (None, "auto", False, 8766)


def test_cuda_libraries_are_put_on_the_path(tmp_path, monkeypatch):
    folder = tmp_path / "lib" / "nvidia" / "cublas" / "bin"
    folder.mkdir(parents=True)
    (folder / "cublas64_12.dll").write_bytes(b"")
    monkeypatch.setenv("PATH", "old")
    cli.add_cuda_to_path([tmp_path / "lib"])
    assert os.environ["PATH"] == f"{folder}{os.pathsep}old"


def test_the_app_does_not_offer_the_server_components():
    ids = {spec.id for spec in load_manifest()}
    assert not ids & {"listen-server", "listen-cuda"}
    assert "listen-whisper" in ids


def test_the_server_components_hold_no_model_and_no_voice_detector():
    specs = {spec.id: spec for spec in load_manifest(server=True)}
    assert set(specs) == {"listen-server", "listen-cuda"}
    names = [part.name for part in specs["listen-server"].parts]
    assert any(name.startswith("faster_whisper-") for name in names)
    assert not any(name.startswith(("onnxruntime", "sherpa")) for name in names)
    assert any(part.name.startswith("nvidia_cublas") for part in specs["listen-cuda"].parts)


def test_the_manifest_is_valid_json():
    assert json.loads(MANIFEST.read_text(encoding="utf-8"))["components"]
