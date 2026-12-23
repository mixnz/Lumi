"""Where the application lives and which port it listens on."""

import socket
import sys
from pathlib import Path

# Registered-port range, below the dynamic ranges that Windows (49152+), Linux (32768+) and
# macOS (49152+) hand out to outgoing connections, and not used by common development tools
# (8000, 8080, 3000, 5173, 8765, 11434, 1234 ...).
DEFAULT_PORT = 18765


def app_root() -> Path:
    """The folder of the packaged program; the current folder when run from source.

    ``data/`` (settings, profiles, saved keys) and ``models/`` live here, so a portable copy of
    the folder keeps everything and an update only has to replace the program files.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path.cwd()


def _can_bind(host: str, port: int) -> bool:
    try:
        with socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET) as sock:
            sock.bind((host, port))
    except OSError:
        return False
    return True


def pick_port(host: str, preferred: int, tries: int = 100) -> int:
    """``preferred`` if it is free, else the next free port within ``tries`` ports, else a port
    chosen by the system. (Another program can still take it before the server binds.)"""
    for port in range(preferred, min(preferred + tries, 65536)):
        if _can_bind(host, port):
            return port
    with socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET) as sock:
        sock.bind((host, 0))
        return sock.getsockname()[1]
