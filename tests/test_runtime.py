import socket
import sys
from pathlib import Path

from lumi.config import Settings
from lumi.runtime import DEFAULT_PORT, app_root, pick_port


def _busy(port):
    sock = socket.socket()
    sock.bind(("127.0.0.1", port))
    sock.listen()
    return sock


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_the_default_port_is_outside_the_common_development_ports():
    common = {80, 443, 3000, 3306, 4200, 5000, 5173, 5432, 8000, 8080, 8443, 8765, 8888, 9000, 11434, 1234}
    assert DEFAULT_PORT not in common and 1024 < DEFAULT_PORT < 32768  # below every OS's dynamic range
    assert Settings().port == DEFAULT_PORT


def test_a_free_preferred_port_is_used():
    port = _free_port()
    assert pick_port("127.0.0.1", port) == port


def test_a_busy_port_moves_to_the_next_free_one():
    port = _free_port()
    blocker = _busy(port)
    try:
        chosen = pick_port("127.0.0.1", port)
        assert chosen != port and port < chosen <= port + 100
    finally:
        blocker.close()


def test_when_the_whole_range_is_busy_the_system_picks_a_port():
    port = _free_port()
    blockers = [_busy(port)]
    try:
        chosen = pick_port("127.0.0.1", port, tries=1)
        assert chosen not in (0, port)
    finally:
        for b in blockers:
            b.close()


def test_app_root_is_the_executable_folder_when_frozen(monkeypatch, tmp_path):
    assert app_root() == Path.cwd()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Lumi" / "lumi.exe"))
    assert app_root() == tmp_path / "Lumi"
    assert Settings().data_dir == tmp_path / "Lumi" / "data"
