import importlib.util
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("dev_script", Path(__file__).parent.parent / "scripts" / "dev.py")
dev = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dev)


@pytest.mark.parametrize("name", list(dev.COMMANDS))
def test_every_command_is_parsed_to_its_handler(name):
    assert dev.parse([name]).handler is dev.COMMANDS[name][0]


def test_test_command_passes_extra_arguments():
    args = dev.parse(["test", "--slow", "tests/test_api.py"])
    assert args.slow and args.rest == ["tests/test_api.py"]


def test_build_speech_skips_the_web_build(monkeypatch):
    calls = []
    monkeypatch.setattr(dev, "run", lambda command, **kwargs: calls.append(command) or 0)
    dev.main(["build-speech"])
    assert not any("npm" in str(part) for command in calls for part in command)
    assert any(command[-1] == "speech" for command in calls)


def test_unknown_command_is_rejected():
    with pytest.raises(SystemExit):
        dev.parse(["nope"])
