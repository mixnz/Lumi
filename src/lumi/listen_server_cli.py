"""Run the recognition server in a terminal: ``python -X utf8 -m lumi.listen_server_cli``.

The game PC pairs with the 6-digit code printed here. Install on Linux: ``deploy/linux/install-listen.sh``.
"""

import argparse
import logging
import os
import socket
import sys
import threading
from pathlib import Path

import numpy as np
import uvicorn

from lumi import __version__
from lumi.listen.base import RATE
from lumi.listen.remote import DEFAULT_PORT
from lumi.listen.server import create_listen_app
from lumi.listen.whisper import WhisperRecognizer
from lumi.runtime import app_root
from lumi.speech.remote.speech_pairing import PairingStore
from lumi.speech.remote.speech_server import ServerEngine
from lumi.speech_server_cli import lan_addresses, watch_keyboard

# name: (Hugging Face repository, pinned revision); about 0.2, 0.4 and 0.9 GB of GPU memory
MODELS = {
    "small.en": ("Systran/faster-whisper-small.en", "d1d751a5f8271d482d14ca55d9e2deeebbae577f"),
    "base.en": ("Systran/faster-whisper-base.en", "3d3d5dee26484f91867d81cb899cfcf72b96be6c"),
    "turbo": ("dropbox-dash/faster-whisper-large-v3-turbo", "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"),
}


def build_recognizer(model: str, device: str) -> WhisperRecognizer:
    repository, revision = MODELS[model]
    compute = "int8_float32" if device == "cuda" else "int8"  # works on old cards that have no fast float16
    recognizer = WhisperRecognizer.load(repository, device=device, compute_type=compute, revision=revision)
    recognizer.recognize(np.zeros(RATE, np.float32))  # fails here, not on the first line, when the GPU cannot
    return recognizer


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="lumi-listen", description="Lumi recognition server")
    parser.add_argument("--model", choices=list(MODELS), default="small.en")
    parser.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    parser.add_argument("--host", default="0.0.0.0", help="address to listen on (default: all)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--name", default=socket.gethostname(), help="name shown to the game PC")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    data_dir = Path(os.environ.get("LUMI_DATA_DIR") or app_root() / "data")
    addresses = lan_addresses() if args.host == "0.0.0.0" else [args.host]

    def show_info() -> None:
        state = f"FAILED: {engine.error}" if engine.state == "failed" else engine.state
        lines = [f"Lumi recognition server {__version__} ({args.model}, {args.device}), port {args.port}", f"  Model: {state}"]
        lines += [f"  Address for the game PC: {address}:{args.port}" for address in addresses]
        lines.append(f"  Pairing code: {pairing.code}   (a new code is made after each pairing)")
        print("\n".join(lines), flush=True)

    def log_event(line: str) -> None:
        print(line, flush=True)
        show_info()

    pairing = PairingStore(data_dir / "listen_server.json")
    engine = ServerEngine(lambda model: build_recognizer(model, args.device), args.model, on_done=show_info)
    engine.start()
    app = create_listen_app(engine, pairing, args.name, log_event)
    show_info()
    threading.Thread(target=watch_keyboard, args=(input, show_info), name="lumi-listen-keys", daemon=True).start()
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
