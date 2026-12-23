import json

import pytest

from lumi.components import ComponentManager, ComponentSpec, Part
from lumi.local_llm import LocalLlm, LocalLlmError


class FakeProcess:
    def __init__(self):
        self.stopped = False
        self.exit_code = None

    def poll(self):
        return self.exit_code

    def terminate(self):
        self.stopped, self.exit_code = True, 0

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.terminate()


def install(tmp_path):
    """A manager whose server and model components look installed."""
    root = tmp_path / "components"
    for component_id, relative in (("llama-server", "server/llama-server.exe"), ("translate-demo", "model.gguf")):
        target = root / component_id / "files" / relative
        target.parent.mkdir(parents=True)
        target.write_bytes(b"x")
        (root / component_id / ".complete").write_text("{}")
    part = Part("p", "u", "0" * 64, 1, "file", "t")
    specs = [ComponentSpec("llama-server", "Server", "d", (part,)), ComponentSpec("translate-demo", "Demo model", "d", (part,))]
    return ComponentManager(root, specs)


def make(tmp_path, healthy=True):
    launched = []
    process = FakeProcess()

    def launcher(command, log_path):
        launched.append(command)
        return process

    llm = LocalLlm(install(tmp_path), tmp_path / "data", launcher=launcher, health=lambda: healthy, timeout=2)
    (tmp_path / "data").mkdir()
    return llm, launched, process


def wait_for(llm, state):
    import time

    for _ in range(100):
        if llm.status()["state"] == state:
            return
        time.sleep(0.02)
    raise AssertionError(llm.status())


def test_lists_only_installed_models(tmp_path):
    llm, _, _ = make(tmp_path)
    assert llm.status()["models"] == [{"id": "translate-demo", "title": "Demo model"}]


def test_start_runs_the_server_on_the_local_port_and_becomes_running(tmp_path):
    llm, launched, _ = make(tmp_path)
    llm.start("translate-demo")
    wait_for(llm, "running")
    command = launched[0]
    assert command[0].endswith("llama-server.exe") and "--no-webui" in command
    assert command[command.index("--host") + 1] == "127.0.0.1"
    assert json.loads((tmp_path / "data" / "local_llm.json").read_text())["model"] == "translate-demo"


def test_start_without_installed_files_is_refused(tmp_path):
    llm, _, _ = make(tmp_path)
    with pytest.raises(LocalLlmError):
        llm.start("translate-missing")


def test_server_that_exits_while_loading_is_reported_failed(tmp_path):
    llm, _, process = make(tmp_path, healthy=False)
    process.exit_code = 1
    llm.start("translate-demo")
    wait_for(llm, "failed")
    assert "local_llm.log" in llm.status()["error"]


def test_stop_ends_the_process_and_forget_clears_the_choice(tmp_path):
    llm, _, process = make(tmp_path)
    llm.start("translate-demo")
    wait_for(llm, "running")
    llm.stop()
    llm.forget()
    assert process.stopped and llm.status()["state"] == "stopped"
    assert not (tmp_path / "data" / "local_llm.json").exists()


def test_remembered_model_is_started_again(tmp_path):
    llm, launched, _ = make(tmp_path)
    (tmp_path / "data" / "local_llm.json").write_text(json.dumps({"model": "translate-demo"}))
    llm.start_remembered()
    assert len(launched) == 1


def test_remembered_model_that_is_gone_is_ignored(tmp_path):
    llm, launched, _ = make(tmp_path)
    (tmp_path / "data" / "local_llm.json").write_text(json.dumps({"model": "translate-gone"}))
    llm.start_remembered()
    assert launched == []
