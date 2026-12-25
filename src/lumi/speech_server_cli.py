"""Run the speech server in a terminal: ``python -X utf8 -m lumi.speech_server_cli``.

Without ``--profile`` it asks which engine to run (CPU-light is the default); ``--yes`` answers every
question with its default, for runs nobody watches. The game PC pairs with the 6-digit code printed here.
"""

import argparse
import logging
import os
import socket
import sys
import threading
import time
import traceback
from collections.abc import Callable
from pathlib import Path

import uvicorn

from lumi import __version__
from lumi.runtime import app_root
from lumi.speech.remote.speech_discovery import ZeroconfAnnouncer
from lumi.speech.remote.speech_pairing import PairingStore
from lumi.speech.remote.speech_server import PAIRED_EVENT, ServerEngine, create_speech_app

DEFAULT_PORT = 8765
PROFILES = (
    ("cpu-light", "CPU-light: small model, fast on a weak CPU, lower quality"),
    ("cpu", "CPU: full quality, needs a stronger CPU"),
    ("gpu", "GPU: NVIDIA graphics card with PyTorch"),
)


def choose_profile(ask: Callable[[str], str], say: Callable[[str], None], downloaded: Callable[[str], bool]) -> str:
    """Show the engines and read the choice (a number or a name; empty = CPU-light)."""
    say("Which speech engine should this server run?")
    for number, (name, text) in enumerate(PROFILES, 1):
        say(f"  {number}. {text}" + ("" if downloaded(name) else "  [model not downloaded yet]"))
    names = [name for name, _ in PROFILES]
    while True:
        answer = ask("Choose 1-3 [1]: ").strip().lower()
        if not answer:
            return names[0]
        if answer in names:
            return answer
        if answer.isdigit() and 1 <= int(answer) <= len(names):
            return names[int(answer) - 1]
        say("Please type 1, 2, 3 or an engine name.")


def confirm_download(profile: str, ask: Callable[[str], str], assume_yes: bool) -> bool:
    if assume_yes:
        return True
    return ask(f"The {profile} model is not downloaded. Download it now? [Y/n]: ").strip().lower() in ("", "y", "yes")


VIRTUAL_ADAPTERS = ("docker", "br-", "veth", "virbr")  # container adapters are not reachable from the game PC


def lan_addresses() -> list[str]:
    """IPv4 addresses of this machine's network adapters, home/office LAN ones first.

    Asked from the adapters, not from the host name: on Ubuntu the host name maps to 127.0.1.1.
    """
    import ifaddr

    from lumi.speech.remote.speech_discovery import preferred_address

    found: list[str] = []
    try:
        adapters = ifaddr.get_adapters()
    except OSError:
        return found
    for adapter in adapters:
        if adapter.nice_name.lower().startswith(VIRTUAL_ADAPTERS):
            continue
        for ip in adapter.ips:
            address = ip.ip
            if ip.is_IPv4 and isinstance(address, str) and not address.startswith(("127.", "169.254.")) and address not in found:
                found.append(address)
    ordered: list[str] = []
    while found:
        best = preferred_address(found)
        ordered.append(best)
        found.remove(best)
    return ordered


SPEECH_COMPONENT = "speech-cpu"


def prepare_runtime(profile: str, manager, ask: Callable[[str], str], say: Callable[[str], None], assume_yes: bool) -> bool:
    """In the packaged program the speech runtime is a download. Returns whether the engine can run.

    ``manager`` is a ``ComponentManager`` (``None`` when running from source, where it is installed with uv).
    """
    if manager is None:
        return True
    if profile == "gpu":
        say("The GPU engine is not part of this package. Choose CPU-light or CPU.")
        return False
    manager.activate_all()
    return download_component(manager, SPEECH_COMPONENT, "speech runtime", ask, say, assume_yes)


def download_component(manager, component: str, what: str, ask: Callable[[str], str], say: Callable[[str], None], assume_yes: bool) -> bool:
    """Installs a component after asking. Returns whether it is there."""
    if manager.path(component) is not None:
        return True
    size = next((c["size_mb"] for c in manager.list() if c["id"] == component), 0)
    question = f"The {what} is not installed (about {size} MB to download). Download it now? [Y/n]: "
    if not assume_yes and ask(question).strip().lower() not in ("", "y", "yes"):
        return False
    say(f"Downloading the {what}...")
    manager.install(component, wait=True)
    state = next((c for c in manager.list() if c["id"] == component), {})
    if state.get("state") != "ready":
        say(f"Download failed: {state.get('error') or 'unknown error'}")
        return False
    return True


def info_lines(version: str, profile: str, state: str, error: str | None, addresses: list[str], port: int, code: str) -> list[str]:
    """What the person at this terminal needs: the engine state, where to connect and the pairing code."""
    engine = {"loading": "loading (the first start downloads the model)...", "ready": "ready", "failed": f"FAILED: {error}"}[state]
    lines = [f"Lumi speech server {version} ({profile}), port {port}", f"  Speech engine: {engine}"]
    lines += [f"  Address for the game PC: {address}:{port}" for address in addresses] or ["  Address: (none found, use this machine's IP)"]
    lines += [f"  Pairing code: {code}   (a new code is made after each pairing)", "Press Enter to clear this window and show this again. Ctrl+C stops the server."]
    return lines


def watch_keyboard(read: Callable[[], str], on_enter: Callable[[], None]) -> None:
    """Calls ``on_enter`` for every Enter pressed; returns when there is no keyboard (closed input)."""
    while True:
        try:
            read()
        except (EOFError, OSError):
            return
        on_enter()


def clear_screen() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def build_synthesizer(profile: str):
    import importlib.util

    if profile != "gpu" and importlib.util.find_spec("vieneu") is None:
        raise RuntimeError("The speech engine package 'vieneu' is not installed here.")
    from lumi.speech.engine import VieneuSynthesizer

    return VieneuSynthesizer(profile)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="lumi-speech", description="Lumi speech server")
    parser.add_argument("--profile", choices=[name for name, _ in PROFILES], help="engine to run (asked when missing)")
    parser.add_argument("--host", default="0.0.0.0", help="address to listen on (default: all)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--name", default=socket.gethostname(), help="name shown to the game PC")
    parser.add_argument("--yes", action="store_true", help="never ask: CPU-light, download when needed")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if getattr(sys, "frozen", False):
        os.environ.setdefault("HF_HOME", str(app_root() / "models"))
    from lumi.speech.model_pins import is_downloaded

    manager = None
    if getattr(sys, "frozen", False):
        from lumi.components import ComponentManager, load_manifest

        manager = ComponentManager(app_root() / "components", load_manifest())
    profile = args.profile
    if profile is None:
        profile = PROFILES[0][0] if args.yes else choose_profile(input, print, is_downloaded)
    if not prepare_runtime(profile, manager, input, print, args.yes):
        print("Cannot run without the speech runtime. Bye.")
        return
    if not is_downloaded(profile) and not confirm_download(profile, input, args.yes):
        print("Cannot run without the model. Bye.")
        return
    data_dir = Path(os.environ.get("LUMI_DATA_DIR") or app_root() / "data")
    addresses = lan_addresses()
    lock = threading.Lock()  # one block of lines at a time, so a request line never splits the info block

    def say(lines: list[str]) -> None:
        with lock:
            print("\n".join(lines), flush=True)

    def show_info() -> None:
        say(info_lines(__version__, profile, engine.state, engine.error, addresses, args.port, pairing.code))

    def log_event(line: str) -> None:
        say([f"{time.strftime('%H:%M:%S')}  {line}"])
        if line == PAIRED_EVENT:
            show_info()  # the code changed: show the new one

    pairing = PairingStore(data_dir / "speech_server.json")
    engine = ServerEngine(build_synthesizer, profile, on_done=show_info)  # the model download buries the first block
    engine.start()
    app = create_speech_app(engine, pairing, args.name, log_event)
    show_info()

    def refresh() -> None:
        clear_screen()
        show_info()

    threading.Thread(target=watch_keyboard, args=(input, refresh), name="lumi-speech-keys", daemon=True).start()
    announcer = ZeroconfAnnouncer(args.name, args.port, profile, addresses)
    announcer.start()  # the game PC's "find servers" button sees this machine
    try:
        uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    finally:
        announcer.stop()


def _run() -> None:
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception:
        traceback.print_exc()
        if getattr(sys, "frozen", False):  # a double-clicked window would close before the message can be read
            try:
                input("Press Enter to close this window.")
            except EOFError:
                pass
        sys.exit(1)


if __name__ == "__main__":
    _run()
