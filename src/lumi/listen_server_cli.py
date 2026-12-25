"""Run the recognition server in a terminal: ``python -X utf8 -m lumi.listen_server_cli``.

Without ``--model`` it asks which model to run; ``--yes`` answers every question with its default, for runs
nobody watches. The game PC pairs with the 6-digit code printed here.
Install on Linux: ``install-listen.sh``. Windows package: ``LumiListen``.
"""

import argparse
import importlib.util
import logging
import os
import socket
import sys
import threading
import traceback
from collections.abc import Callable
from pathlib import Path

import numpy as np
import uvicorn

from lumi import __version__
from lumi.listen.base import RATE
from lumi.listen.remote import DEFAULT_PORT
from lumi.listen.server import create_listen_app
from lumi.listen.whisper import WhisperRecognizer
from lumi.runtime import app_root
from lumi.speech.remote.speech_discovery import LISTEN_SERVICE_TYPE, ZeroconfAnnouncer
from lumi.speech.remote.speech_pairing import PairingStore
from lumi.speech.remote.speech_server import ServerEngine
from lumi.speech_server_cli import clear_screen, download_component, lan_addresses, watch_keyboard

# name: (Hugging Face repository, pinned revision, text of the menu)
MODELS = {
    "small.en": ("Systran/faster-whisper-small.en", "d1d751a5f8271d482d14ca55d9e2deeebbae577f",
                 "small.en: good quality, 0.5 GB to download; needs a GPU to keep up"),
    "base.en": ("Systran/faster-whisper-base.en", "3d3d5dee26484f91867d81cb899cfcf72b96be6c",
                "base.en: fastest, 0.2 GB to download; the choice without a GPU"),
    "turbo": ("dropbox-dash/faster-whisper-large-v3-turbo", "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
              "turbo: best quality and slowest, 1.6 GB to download; needs a GPU"),
}
DEFAULT_MODELS = {"cuda": "small.en", "cpu": "base.en"}
RUNTIME_COMPONENT = "listen-server"
CUDA_COMPONENT = "listen-cuda"


def choose_model(ask: Callable[[str], str], say: Callable[[str], None], downloaded: Callable[[str], bool], default: str) -> str:
    """Show the models and read the choice (a number or a name; empty = the default)."""
    names = list(MODELS)
    say("Which model should this server run?")
    for number, name in enumerate(names, 1):
        say(f"  {number}. {MODELS[name][2]}" + ("" if downloaded(name) else "  [not downloaded yet]"))
    while True:
        answer = ask(f"Choose 1-{len(names)} [{names.index(default) + 1}]: ").strip().lower()
        if not answer:
            return default
        if answer in names:
            return answer
        if answer.isdigit() and 1 <= int(answer) <= len(names):
            return names[int(answer) - 1]
        say("Please type 1, 2, 3 or a model name.")


def cuda_devices() -> int:
    import ctranslate2

    return ctranslate2.get_cuda_device_count()


def pick_device(asked: str, count: Callable[[], int]) -> str:
    if asked != "auto":
        return asked
    return "cuda" if count() > 0 else "cpu"


def add_cuda_to_path(folders: list[Path]) -> None:
    """CTranslate2 loads the CUDA libraries by name, so Windows must find their folders on ``PATH``."""
    found = sorted({str(path.parent) for folder in folders for path in folder.rglob("*.dll")})
    if found:
        os.environ["PATH"] = os.pathsep.join([*found, os.environ.get("PATH", "")])


def installed_cuda_folders() -> list[Path]:
    """The NVIDIA library packages installed beside this Python (running from source)."""
    spec = importlib.util.find_spec("nvidia")
    return [Path(folder) for folder in spec.submodule_search_locations or []] if spec else []


def prepare_device(
    asked: str, manager, ask: Callable[[str], str], say: Callable[[str], None], assume_yes: bool,
    count: Callable[[], int] = cuda_devices,
) -> str | None:
    """Download what is missing and return the device to run on, or ``None`` when the server cannot start.

    ``manager`` is a ``ComponentManager`` (``None`` when running from source, where everything is installed with uv).
    """
    if manager is None:
        return pick_device(asked, count)
    manager.activate_all()
    if not download_component(manager, RUNTIME_COMPONENT, "recognition runtime", ask, say, assume_yes):
        return None
    device = pick_device(asked, count)
    if device != "cuda":
        return device
    if download_component(manager, CUDA_COMPONENT, "NVIDIA CUDA libraries for the GPU", ask, say, assume_yes):
        return "cuda"
    return "cpu" if asked == "auto" else None


def is_downloaded(model: str) -> bool:
    from huggingface_hub import try_to_load_from_cache

    repository, revision, _ = MODELS[model]
    return isinstance(try_to_load_from_cache(repository, "model.bin", revision=revision), str)


def build_recognizer(model: str, device: str) -> WhisperRecognizer:
    repository, revision, _ = MODELS[model]
    compute = "int8_float32" if device == "cuda" else "int8"  # works on old cards that have no fast float16
    recognizer = WhisperRecognizer.load(repository, device=device, compute_type=compute, revision=revision)
    recognizer.recognize(np.zeros(RATE, np.float32))  # fails here, not on the first line, when the GPU cannot
    return recognizer


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="lumi-listen", description="Lumi recognition server")
    parser.add_argument("--model", choices=list(MODELS), help="model to run (asked when missing)")
    parser.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto", help="auto: the GPU when there is one")
    parser.add_argument("--host", default="0.0.0.0", help="address to listen on (default: all)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--name", default=socket.gethostname(), help="name shown to the game PC")
    parser.add_argument("--yes", action="store_true", help="never ask: the default model, download when needed")
    return parser.parse_args(argv)


def announcer_for(name: str, port: int, model: str, addresses: list[str]) -> ZeroconfAnnouncer | None:
    """What makes the game PC's "find servers" button see this machine; ``None`` when no other PC can reach it."""
    reachable = [address for address in addresses if not address.startswith("127.")]
    return ZeroconfAnnouncer(name, port, model, reachable, LISTEN_SERVICE_TYPE) if reachable else None


def _ask(question: str) -> str:
    try:
        return input(question)
    except EOFError:  # no keyboard (a service): take the default
        print()
        return ""


def main(argv: list[str] | None = None) -> None:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    os.environ.setdefault("HF_HUB_VERBOSITY", "error")  # no advice about tokens: the models are public
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    manager = None
    if getattr(sys, "frozen", False):
        os.environ.setdefault("HF_HOME", str(app_root() / "models"))  # before huggingface_hub is imported
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        from lumi.components import ComponentManager, load_manifest

        manager = ComponentManager(app_root() / "components", load_manifest(server=True))
    device = prepare_device(args.device, manager, _ask, print, args.yes)
    if device is None:
        print("Cannot run without these downloads. Bye.")
        return
    if sys.platform == "win32" and device == "cuda":
        add_cuda_to_path([manager.path(CUDA_COMPONENT) / "lib"] if manager else installed_cuda_folders())
    model = args.model
    if model is None:
        model = DEFAULT_MODELS[device] if args.yes else choose_model(_ask, print, is_downloaded, DEFAULT_MODELS[device])
    if not args.yes and not is_downloaded(model):
        if _ask(f"The {model} model is not downloaded. Download it now? [Y/n]: ").strip().lower() not in ("", "y", "yes"):
            print("Cannot run without the model. Bye.")
            return
    data_dir = Path(os.environ.get("LUMI_DATA_DIR") or app_root() / "data")
    addresses = lan_addresses() if args.host == "0.0.0.0" else [args.host]

    def show_info() -> None:
        state = {"loading": "loading (the first start downloads the model)...", "ready": "ready"}.get(
            engine.state, f"FAILED: {engine.error}"
        )
        lines = [f"Lumi recognition server {__version__} ({model}, {device}), port {args.port}", f"  Model: {state}"]
        lines += [f"  Address for the game PC: {address}:{args.port}" for address in addresses] or ["  Address: (none found, use this machine's IP)"]
        lines.append(f"  Pairing code: {pairing.code}   (a new code is made after each pairing)")
        lines.append("Press Enter to clear this window and show this again. Ctrl+C stops the server.")
        print("\n".join(lines), flush=True)

    def log_event(line: str) -> None:
        print(line, flush=True)
        show_info()

    def refresh() -> None:
        clear_screen()
        show_info()

    pairing = PairingStore(data_dir / "listen_server.json")
    engine = ServerEngine(lambda name: build_recognizer(name, device), model, on_done=show_info)
    engine.start()
    app = create_listen_app(engine, pairing, args.name, log_event)
    show_info()
    threading.Thread(target=watch_keyboard, args=(input, refresh), name="lumi-listen-keys", daemon=True).start()
    announcer = announcer_for(args.name, args.port, model, addresses)
    if announcer:
        announcer.start()
    try:
        uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    finally:
        if announcer:
            announcer.stop()


def _run() -> None:
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception:
        traceback.print_exc()
        if getattr(sys, "frozen", False):  # a double-clicked window would close before the message can be read
            _ask("Press Enter to close this window.")
        sys.exit(1)


if __name__ == "__main__":
    _run()
