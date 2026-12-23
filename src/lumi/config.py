"""Application settings read from ``LUMI_*`` environment variables."""

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from lumi.runtime import DEFAULT_PORT, app_root

ENGINE_CHOICES: tuple[str, ...] = ("gpu", "cpu", "cpu-light")


class ConfigError(ValueError):
    """An environment variable has an unusable value."""


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = DEFAULT_PORT
    data_dir: Path = field(default_factory=lambda: app_root() / "data")
    translator_provider: str = ""  # preset name(s), comma separated = failover order
    translator_base_url: str = "http://127.0.0.1:11434/v1"
    translator_model: str = ""
    translator_api_key: str = ""
    translator_timeout: float = 30.0
    speed_step: float = 0.1  # extra speed per line waiting beyond the first
    speed_cap: float = 1.5
    voice: str = ""  # empty: the first preset voice of the engine
    engine: str | None = None  # None: start without a speech engine
    # Screen capture and engine routes are for the computer running Lumi only, unless set.
    allow_remote_control: bool = False

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        """Build settings from ``env`` (default: the process environment)."""
        env = os.environ if env is None else env
        d = cls()

        def read(name: str, default, parse: Callable, valid: Callable, rule: str):
            raw = env.get(name)
            if raw is None:
                return default
            try:
                value = parse(raw)
            except ValueError:
                raise ConfigError(f"{name}={raw!r} is not valid: expected {rule}.") from None
            if not valid(value):
                raise ConfigError(f"{name}={raw!r} is not valid: expected {rule}.")
            return value

        remote_raw = env.get("LUMI_ALLOW_REMOTE_CONTROL", "0").strip().lower()
        if remote_raw not in ("0", "1", "true", "false"):
            raise ConfigError(f"LUMI_ALLOW_REMOTE_CONTROL={remote_raw!r} is not valid: expected 0/1/true/false.")

        engine = env.get("LUMI_ENGINE", "").strip() or None
        if engine is not None and engine not in ENGINE_CHOICES:
            raise ConfigError(
                f"LUMI_ENGINE={engine!r} is not valid: expected one of {', '.join(ENGINE_CHOICES)}."
            )

        return cls(
            host=env.get("LUMI_HOST", d.host),
            port=read("LUMI_PORT", d.port, int, lambda v: 1 <= v <= 65535, "a port from 1 to 65535"),
            data_dir=Path(env.get("LUMI_DATA_DIR", str(d.data_dir))),
            translator_provider=env.get("LUMI_TRANSLATOR_PROVIDER", d.translator_provider),
            translator_base_url=env.get("LUMI_TRANSLATOR_BASE_URL", d.translator_base_url),
            translator_model=env.get("LUMI_TRANSLATOR_MODEL", d.translator_model),
            translator_api_key=env.get("LUMI_TRANSLATOR_API_KEY", d.translator_api_key),
            translator_timeout=read(
                "LUMI_TRANSLATOR_TIMEOUT", d.translator_timeout, float, lambda v: v > 0, "a number > 0"
            ),
            speed_step=read("LUMI_SPEED_STEP", d.speed_step, float, lambda v: v >= 0, "a number >= 0"),
            speed_cap=read("LUMI_SPEED_CAP", d.speed_cap, float, lambda v: 1.0 <= v <= 2.0, "a number from 1.0 to 2.0"),
            voice=env.get("LUMI_VOICE", d.voice),
            engine=engine,
            allow_remote_control=remote_raw in ("1", "true"),
        )
