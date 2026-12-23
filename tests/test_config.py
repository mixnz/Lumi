import pytest

from lumi.config import ConfigError, Settings
from lumi.runtime import DEFAULT_PORT


def test_defaults():
    s = Settings.from_env({})
    assert s.host == "127.0.0.1"
    assert s.port == DEFAULT_PORT
    assert s.translator_base_url == "http://127.0.0.1:11434/v1"
    assert s.speed_step == 0.1
    assert s.speed_cap == 1.5
    assert s.engine is None


def test_overrides():
    s = Settings.from_env(
        {
            "LUMI_PORT": "9000",
            "LUMI_TRANSLATOR_MODEL": "m1",
            "LUMI_SPEED_CAP": "1.3",
            "LUMI_ENGINE": "cpu-light",
        }
    )
    assert (s.port, s.translator_model, s.speed_cap, s.engine) == (9000, "m1", 1.3, "cpu-light")


@pytest.mark.parametrize(
    "env",
    [
        {"LUMI_PORT": "0"},
        {"LUMI_PORT": "abc"},
        {"LUMI_SPEED_CAP": "0.9"},
        {"LUMI_SPEED_STEP": "-1"},
        {"LUMI_ENGINE": "banana"},
    ],
)
def test_invalid_values_raise(env):
    with pytest.raises(ConfigError):
        Settings.from_env(env)
