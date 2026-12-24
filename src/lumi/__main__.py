"""Run Lumi: ``python -X utf8 -m lumi`` (or the packaged ``lumi.exe``) serves the web page.

The default port is checked first; if another program uses it, the next free one is taken.
"""

import dataclasses
import importlib.util
import logging
import os
import sys
import threading
import traceback
import webbrowser

import uvicorn

from lumi import __version__
from lumi.api import create_app
from lumi import components
from lumi.components import ComponentManager, load_manifest
from lumi.config import ConfigError, Settings
from lumi.engine_config import EngineConfigStore
from lumi.audio_config import DuckConfig
from lumi.ducking import NullDucker, VolumeDucker
from lumi.local_llm import LocalLlm
from lumi.ocr.read_log import log_reads_to
from lumi.player import SoundDevicePlayer
from lumi.runtime import app_root, pick_port


def _build_synthesizer(profile: str):
    if profile != "gpu" and importlib.util.find_spec("vieneu") is None:
        raise RuntimeError("The speech component is not installed: open Engines and install 'Vietnamese speech on the CPU'.")
    from lumi.tts.engine import VieneuSynthesizer

    return VieneuSynthesizer(profile)


def _prepare_environment() -> None:
    """A packaged copy keeps downloaded speech models beside the program (portable)."""
    if getattr(sys, "frozen", False):
        os.environ.setdefault("HF_HOME", str(app_root() / "models"))
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


def _open_browser(url: str) -> None:
    try:
        webbrowser.open(url)
    except Exception:  # no browser available: the address is printed anyway
        pass


def _build_ducker(settings, duck_config):
    if sys.platform != "win32":
        return NullDucker()
    from lumi.ducking_windows import WindowsVolumeBackend

    ducker = VolumeDucker(
        WindowsVolumeBackend(),
        enabled=duck_config.enabled,
        level=lambda: duck_config.level() / 100,
        state_path=settings.data_dir / "ducking_state.json",
    )
    ducker.start()
    return ducker


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    _prepare_environment()
    settings = Settings.from_env()
    log_reads_to(settings.data_dir / "ocr_reads.log")
    port = pick_port(settings.host, settings.port)
    if port != settings.port:
        print(f"Port {settings.port} is in use by another program; using {port} instead.", flush=True)
    settings = dataclasses.replace(settings, port=port)

    manager = ComponentManager(app_root() / "components", load_manifest())
    components.configure(manager)
    manager.activate_all()  # makes the installed components' packages importable

    local_llm = LocalLlm(manager, settings.data_dir)
    local_llm.start_remembered()  # the translation model that was running last time
    duck_config = DuckConfig(settings.data_dir / "audio.json")
    ducker = _build_ducker(settings, duck_config)
    app = create_app(
        settings,
        None,
        _build_synthesizer,
        SoundDevicePlayer(),
        engine_config=EngineConfigStore(settings.data_dir / "engines.json"),
        component_manager=manager,
        local_llm=local_llm,
        ducker=ducker,
        duck_config=duck_config,
    )
    url = f"http://{'127.0.0.1' if settings.host in ('0.0.0.0', '::') else settings.host}:{port}"
    print(f"Lumi {__version__} is running at {url}", flush=True)
    print(f"Settings and keys are saved in: {settings.data_dir}", flush=True)
    print("Close this window or press Ctrl+C to stop.", flush=True)
    if os.environ.get("LUMI_NO_BROWSER", "0") not in ("1", "true") and "--no-browser" not in sys.argv:
        threading.Timer(1.5, _open_browser, args=(url,)).start()
    try:
        uvicorn.run(app, host=settings.host, port=port, log_level="info")
    finally:
        local_llm.stop_all()
        if isinstance(ducker, VolumeDucker):
            ducker.stop()  # gives the other programs their volume back


def _run() -> None:
    try:
        main()
    except KeyboardInterrupt:
        pass
    except ConfigError as exc:
        print(f"Configuration error: {exc}")
        _wait_before_closing()
        sys.exit(2)
    except Exception:
        traceback.print_exc()
        _wait_before_closing()
        sys.exit(1)


def _wait_before_closing() -> None:
    """A double-clicked program would close its window before the message can be read."""
    if getattr(sys, "frozen", False):
        try:
            input("Press Enter to close this window.")
        except EOFError:
            pass


if __name__ == "__main__":
    _run()
