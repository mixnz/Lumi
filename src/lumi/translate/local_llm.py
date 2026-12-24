"""Translate on this PC: run a downloaded translation model in ``llama-server``.

The ``llama-server`` component holds the program; a ``translate-*`` component holds one model
(``model.gguf``). Lumi starts the server on a fixed local port, waits until it answers, and the
translator entry of that model (``translate/providers.py``) talks to it like to any OpenAI-compatible server.
Every model has its own server and port, so several can run together. The models that were
running are remembered and started again when Lumi starts.
"""

import json
import logging
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import httpx

from lumi.components import ComponentManager

logger = logging.getLogger(__name__)

PORT = 18780
SERVER_COMPONENT = "llama-server"
MODEL_PREFIX = "translate-"
START_TIMEOUT = 240.0  # loading a model from disk can take a while


class LocalLlmError(RuntimeError):
    pass


def _check_health(port: int) -> bool:
    try:
        return httpx.get(f"http://127.0.0.1:{port}/health", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


_job = None  # the Windows job that ends the server with Lumi, even when the console window is closed


def _end_with_lumi(process) -> None:
    """Put ``process`` in a job object that kills it when Lumi exits (Windows only; best effort)."""
    global _job
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD), ("c", ctypes.c_size_t),
                    ("d", ctypes.c_size_t), ("e", wintypes.DWORD), ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("Basic", Basic), ("io", ctypes.c_uint64 * 6), ("p", ctypes.c_size_t * 4)]

    kernel = ctypes.windll.kernel32
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    if _job is None:
        _job = kernel.CreateJobObjectW(None, None)
        info = Extended()
        info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        kernel.SetInformationJobObject(wintypes.HANDLE(_job), 9, ctypes.byref(info), ctypes.sizeof(info))
    kernel.AssignProcessToJobObject(wintypes.HANDLE(_job), wintypes.HANDLE(int(process._handle)))


def _launch(command: list[str], log_path: Path):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    process = subprocess.Popen(command, stdout=log_path.open("wb"), stderr=subprocess.STDOUT, creationflags=flags)
    try:
        _end_with_lumi(process)
    except Exception:  # noqa: BLE001 - only a safety net
        logger.warning("Could not tie the translation server to Lumi's lifetime.")
    return process


class LocalLlm:
    """Runs one ``llama-server`` per translation model, each on its own port, so several can work at once."""

    def __init__(
        self,
        manager: ComponentManager,
        data_dir: Path,
        launcher: Callable = _launch,
        health: Callable[[int], bool] = _check_health,
        timeout: float = START_TIMEOUT,
    ) -> None:
        self._manager = manager
        self._data_dir = data_dir
        self._launcher = launcher
        self._health = health
        self._timeout = timeout
        self._lock = threading.Lock()
        self._processes: dict[str, object] = {}
        self._states: dict[str, dict] = {}

    # ------------------------------------------------------------------ queries
    def _known_ids(self) -> list[str]:
        return sorted(item["id"] for item in self._manager.list() if item["id"].startswith(MODEL_PREFIX))

    def port_for(self, model_id: str) -> int:
        """A fixed port per model, so a translator can be set up before its server runs."""
        ids = self._known_ids()
        return PORT + (ids.index(model_id) if model_id in ids else len(ids))

    def models(self) -> list[dict]:
        """The translation models that are installed, with what their servers are doing."""
        found = []
        for item in self._manager.list():
            if item["id"].startswith(MODEL_PREFIX) and item["state"] == "ready":
                with self._lock:
                    state = dict(self._states.get(item["id"], {"state": "stopped", "error": ""}))
                found.append({"id": item["id"], "title": item["title"], "port": self.port_for(item["id"]), **state})
        return found

    def status(self) -> dict:
        return {"models": self.models()}

    # ------------------------------------------------------------------ control
    def _set(self, model_id: str, **values) -> None:
        with self._lock:
            self._states.setdefault(model_id, {"state": "stopped", "error": ""}).update(values)

    def _paths(self, model_id: str) -> tuple[Path, Path]:
        server_dir = self._manager.files_dir(SERVER_COMPONENT)
        model_dir = self._manager.files_dir(model_id) if model_id.startswith(MODEL_PREFIX) else None
        if server_dir is None or model_dir is None:
            raise LocalLlmError("Install the translation program and a model first.")
        server, model = server_dir / "server" / "llama-server.exe", model_dir / "model.gguf"
        if not server.exists() or not model.exists():
            raise LocalLlmError("The installed files are incomplete; remove the component and install it again.")
        return server, model

    def start(self, model_id: str) -> None:
        """Start (or restart) the server of ``model_id``; returns at once, ``models`` tells when it is ready."""
        server, model = self._paths(model_id)
        self._end(model_id)
        port = self.port_for(model_id)
        command = [
            str(server), "-m", str(model), "-ngl", "99", "-c", "4096", "--host", "127.0.0.1",
            "--port", str(port), "--no-webui", "--alias", model_id,
        ]
        try:
            process = self._launcher(command, self._data_dir / f"{model_id}.log")
        except OSError as exc:
            raise LocalLlmError(f"Cannot start the translation server: {exc}") from exc
        with self._lock:
            self._processes[model_id] = process
            self._states[model_id] = {"state": "starting", "error": ""}
        self._remember()
        threading.Thread(target=self._wait_ready, args=(process, model_id, port), name="local-llm-start", daemon=True).start()

    def _wait_ready(self, process, model_id: str, port: int) -> None:
        deadline = time.monotonic() + self._timeout
        while time.monotonic() < deadline:
            if self._processes.get(model_id) is not process:
                return  # stopped or replaced meanwhile
            if process.poll() is not None:
                self._set(model_id, state="failed", error=f"The server stopped while loading the model (see data/{model_id}.log).")
                return
            if self._health(port):
                self._set(model_id, state="running")
                logger.info("Local translation server ready with %s", model_id)
                return
            time.sleep(0.5)
        self._set(model_id, state="failed", error="The server did not become ready in time.")

    def _end(self, model_id: str) -> None:
        with self._lock:
            process = self._processes.pop(model_id, None)
            self._states[model_id] = {"state": "stopped", "error": ""}
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()

    def stop(self, model_id: str) -> None:
        self._end(model_id)
        self._remember()

    def stop_all(self) -> None:
        """Stop every server at exit; the models that were running are kept for the next start."""
        with self._lock:
            ids = list(self._processes)
        for model_id in ids:
            self._end(model_id)

    # ------------------------------------------------------------------ remembering
    def _remember(self) -> None:
        with self._lock:
            running = sorted(self._processes)
        self._data_dir.mkdir(parents=True, exist_ok=True)
        (self._data_dir / "local_llm.json").write_text(json.dumps({"models": running}), encoding="utf-8")

    def start_remembered(self) -> None:
        """Start the models that were running when Lumi last closed, those still installed."""
        try:
            data = json.loads((self._data_dir / "local_llm.json").read_text(encoding="utf-8"))
            wanted = [m for m in data.get("models", []) if isinstance(m, str)]
        except (OSError, ValueError):
            return
        for model_id in wanted:
            try:
                self.start(model_id)
            except LocalLlmError as exc:
                logger.info("Local translation %s not restarted: %s", model_id, exc)
