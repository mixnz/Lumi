import json
import time

import pytest

from lumi.components import ComponentManager, ComponentSpec, Part
from lumi.translate.local_llm import PORT, LocalLlm, LocalLlmError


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


MODELS = ("translate-demo", "translate-other")


def install(tmp_path):
    """A manager whose server and two model components look installed."""
    root = tmp_path / "components"
    wanted = [("llama-server", "server/llama-server.exe")] + [(m, "model.gguf") for m in MODELS]
    for component_id, relative in wanted:
        target = root / component_id / "files" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"x")
        (root / component_id / ".complete").write_text("{}")
    part = Part("p", "u", "0" * 64, 1, "file", "t")
    specs = [ComponentSpec("llama-server", "Server", "d", (part,))]
    specs += [ComponentSpec(m, m.replace("translate-", "Model "), "d", (part,)) for m in MODELS]
    return ComponentManager(root, specs)


def make(tmp_path, healthy=True):
    launched, processes = [], []

    def launcher(command, log_path):
        launched.append(command)
        processes.append(FakeProcess())
        return processes[-1]

    llm = LocalLlm(install(tmp_path), tmp_path / "data", launcher=launcher, health=lambda port: healthy, timeout=2)
    (tmp_path / "data").mkdir(exist_ok=True)
    return llm, launched, processes


def state_of(llm, model_id):
    return next(m for m in llm.models() if m["id"] == model_id)["state"]


def wait_for(llm, model_id, state):
    for _ in range(100):
        if state_of(llm, model_id) == state:
            return
        time.sleep(0.02)
    raise AssertionError(llm.models())


def test_lists_every_installed_model_with_its_own_port(tmp_path):
    llm, _, _ = make(tmp_path)
    found = llm.models()
    assert [(m["id"], m["title"], m["state"]) for m in found] == [
        ("translate-demo", "Model demo", "stopped"),
        ("translate-other", "Model other", "stopped"),
    ]
    assert found[0]["port"] == PORT and found[1]["port"] == PORT + 1


def test_start_runs_a_server_for_that_model_on_its_port(tmp_path):
    llm, launched, _ = make(tmp_path)
    llm.start("translate-other")
    wait_for(llm, "translate-other", "running")
    command = launched[0]
    assert command[0].endswith("llama-server.exe") and "--no-webui" in command
    assert command[command.index("--host") + 1] == "127.0.0.1"
    assert command[command.index("--port") + 1] == str(PORT + 1)
    assert command[command.index("--alias") + 1] == "translate-other"
    assert state_of(llm, "translate-demo") == "stopped"


def test_several_models_run_at_the_same_time_and_stop_one_by_one(tmp_path):
    llm, launched, processes = make(tmp_path)
    llm.start("translate-demo")
    llm.start("translate-other")
    wait_for(llm, "translate-demo", "running")
    wait_for(llm, "translate-other", "running")
    assert len(launched) == 2 and not any(p.stopped for p in processes)
    llm.stop("translate-demo")
    assert processes[0].stopped and not processes[1].stopped
    assert state_of(llm, "translate-demo") == "stopped" and state_of(llm, "translate-other") == "running"


def test_start_without_installed_files_is_refused(tmp_path):
    llm, _, _ = make(tmp_path)
    with pytest.raises(LocalLlmError):
        llm.start("translate-missing")


def test_a_server_that_exits_while_loading_is_reported_failed_for_that_model_only(tmp_path):
    llm, _, processes = make(tmp_path, healthy=False)
    llm.start("translate-demo")
    processes[0].exit_code = 1
    wait_for(llm, "translate-demo", "failed")
    assert "translate-demo.log" in next(m for m in llm.models() if m["id"] == "translate-demo")["error"]
    assert state_of(llm, "translate-other") == "stopped"


def test_the_running_models_are_remembered_and_started_again(tmp_path):
    llm, _, _ = make(tmp_path)
    llm.start("translate-demo")
    llm.start("translate-other")
    llm.stop("translate-other")
    assert json.loads((tmp_path / "data" / "local_llm.json").read_text())["models"] == ["translate-demo"]
    llm.stop_all()
    assert json.loads((tmp_path / "data" / "local_llm.json").read_text())["models"] == ["translate-demo"]  # exit keeps them
    again, launched, _ = make(tmp_path)
    again.start_remembered()
    assert len(launched) == 1 and launched[0][launched[0].index("--alias") + 1] == "translate-demo"


def test_a_remembered_model_that_is_gone_is_ignored(tmp_path):
    llm, launched, _ = make(tmp_path)
    (tmp_path / "data" / "local_llm.json").write_text(json.dumps({"models": ["translate-gone"]}))
    llm.start_remembered()
    assert launched == []
