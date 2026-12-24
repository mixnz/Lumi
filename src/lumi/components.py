"""Optional components that are downloaded after Lumi is installed (keeps the package small).

A component is a list of parts. A *wheel* part is a Python wheel from PyPI, unpacked into
``<root>/<id>/lib`` and put on ``sys.path``; a *file* part is saved as ``<root>/<id>/files/<target>``;
an *archive* part is a zip unpacked into ``<root>/<id>/files/<target>/``; a *syllables* part is a corpus counted
into the table that corrects Vietnamese marks, under ``files/`` (the corpus is not kept).
Every download is checked against a SHA-256 pinned in the manifest (``components.json``, made by
``packaging/components.py``). A component is installed in a temporary folder and renamed only when
all parts are verified, so a stopped download never leaves a half-installed component.
"""

import hashlib
import importlib
import json
import logging
import os
import shutil
import sys
import threading
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from lumi.ocr.text.syllables import build_table
from lumi.ocr.engines.vietocr_model import DECODER_FILE, ENCODER_FILE
from lumi.runtime import app_root

logger = logging.getLogger(__name__)

MANIFEST = Path(__file__).with_name("components.json")
CHUNK = 1 << 20
STALLS = 3  # a download is given up after this many drops in a row without a byte more
# Some hosts give one connection a crawl and the next full speed: a crawling one is made again.
SLOW_BYTES_PER_S = 200_000
SLOW_WINDOW_S = 10.0
SLOW_RECONNECTS = 5


class ComponentError(RuntimeError):
    pass


@dataclass(frozen=True)
class Part:
    name: str
    url: str
    sha256: str
    size: int
    kind: str  # "wheel", "file", "archive" or "syllables"
    target: str = ""  # file parts: path under files/; archive parts: folder under files/


@dataclass(frozen=True)
class ComponentSpec:
    id: str
    title: str
    description: str
    parts: tuple[Part, ...]
    requires: tuple[str, ...] = ()  # components installed first (their files are used by this one)

    @property
    def size(self) -> int:
        return sum(part.size for part in self.parts)


def load_manifest(path: Path = MANIFEST) -> list[ComponentSpec]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [
        ComponentSpec(
            item["id"],
            item["title"],
            item["description"],
            tuple(Part(**part) for part in item["parts"]),
            tuple(item.get("requires", ())),
        )
        for item in data["components"]
    ]


def download(url: str, destination: Path, progress: Callable[[int], None]) -> None:
    """Stream ``url`` into ``destination``; ``progress`` gets the bytes written so far. A dropped
    connection is taken up where it stopped (from the start when the server cannot)."""
    import httpx

    written = stalls = slow = 0
    while True:
        before, again = written, False
        headers = {"Range": f"bytes={written}-"} if written else {}
        try:
            with httpx.stream("GET", url, headers=headers, follow_redirects=True,
                              timeout=httpx.Timeout(30.0, read=60.0)) as response:
                response.raise_for_status()
                if response.status_code != 206:
                    written = 0
                resumable = response.status_code == 206 or response.headers.get("accept-ranges") == "bytes"
                since, mark = time.monotonic(), written
                with destination.open("ab" if written else "wb") as out:
                    for chunk in response.iter_bytes(CHUNK // 8):
                        out.write(chunk)
                        written += len(chunk)
                        progress(written)
                        took = time.monotonic() - since
                        if took >= SLOW_WINDOW_S:
                            again = resumable and slow < SLOW_RECONNECTS and written - mark < SLOW_BYTES_PER_S * took
                            if again:
                                slow += 1
                                break
                            since, mark = time.monotonic(), written
            if not again:
                return
        except httpx.TransportError:
            stalls = 0 if written > before else stalls + 1
            if stalls >= STALLS:
                raise
            logger.info("Download of %s dropped at %d bytes; going on", url, written)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _unpack_zip(source: Path, folder: Path) -> None:
    folder = folder.resolve()
    with zipfile.ZipFile(source) as archive:
        for member in archive.infolist():
            target = (folder / member.filename).resolve()
            if folder != target and folder not in target.parents:
                raise ComponentError(f"{source.name} contains a path outside its folder: {member.filename}")
        archive.extractall(folder)


_unpack_wheel = _unpack_zip


class ComponentManager:
    """Installs, removes and activates components under ``root``."""

    def __init__(self, root: Path, specs: list[ComponentSpec], fetch: Callable = download) -> None:
        self.root = root
        self._specs = {spec.id: spec for spec in specs}
        self._fetch = fetch
        self._lock = threading.Lock()
        self._jobs: dict[str, dict] = {}
        self._build_locks = {spec.id: threading.Lock() for spec in specs}  # one download of a component at a time
        self._activated: set[str] = set()

    # ------------------------------------------------------------------ queries
    def path(self, component_id: str) -> Path | None:
        """The installed component's folder, or ``None`` when it is not (completely) installed."""
        folder = self.root / component_id
        return folder if (folder / ".complete").exists() else None

    def files_dir(self, component_id: str) -> Path | None:
        folder = self.path(component_id)
        return folder / "files" if folder else None

    def list(self) -> list[dict]:
        with self._lock:
            result = []
            for spec in self._specs.values():
                job = self._jobs.get(spec.id, {})
                installed = self.path(spec.id) is not None
                state = job.get("state") if job.get("state") in ("installing", "failed") else ("ready" if installed else "missing")
                result.append(
                    {
                        "id": spec.id,
                        "title": spec.title,
                        "description": spec.description,
                        "size_mb": round((spec.size + sum(self._specs[r].size for r in spec.requires if self.path(r) is None and r in self._specs)) / 2**20),
                        "requires": list(spec.requires),
                        "state": state,
                        "progress": job.get("progress", 1.0 if installed else 0.0),
                        "error": job.get("error", ""),
                    }
                )
            return result

    # ----------------------------------------------------------------- activation
    def activate(self, component_id: str) -> bool:
        """Make an installed component's Python packages importable. Returns whether it is installed."""
        folder = self.path(component_id)
        if folder is None:
            return False
        lib = folder / "lib"
        if component_id not in self._activated and lib.exists():
            sys.path.insert(0, str(lib))
            for dll_dir in {path.parent for path in lib.rglob("*.dll")}:
                if hasattr(os, "add_dll_directory"):
                    os.add_dll_directory(str(dll_dir))
            self._activated.add(component_id)
            importlib.invalidate_caches()  # a package added after start-up must be found
        return True

    def activate_all(self) -> None:
        for component_id in self._specs:
            self.activate(component_id)

    # ----------------------------------------------------------------- installing
    def install(self, component_id: str, wait: bool = False) -> None:
        spec = self._specs.get(component_id)
        if spec is None:
            raise KeyError(component_id)
        with self._lock:
            if self._jobs.get(component_id, {}).get("state") == "installing":
                return
            if self.path(component_id) is not None:
                return
            self._jobs[component_id] = {"state": "installing", "progress": 0.0, "error": ""}
        thread = threading.Thread(target=self._run_with_requirements, args=(spec,), name=f"install-{component_id}", daemon=True)
        thread.start()
        if wait:
            thread.join()

    def _set(self, component_id: str, **values) -> None:
        with self._lock:
            self._jobs[component_id].update(values)

    def _run_with_requirements(self, spec: ComponentSpec) -> None:
        for name in spec.requires:
            needed = self._specs.get(name)
            if needed is None:
                continue
            self._run_once(needed)
            if self.path(name) is None:
                self._set(spec.id, state="failed", error=f"{needed.title}: {self._jobs[name].get('error', 'failed')}")
                return
        self._run_once(spec)

    def _run_once(self, spec: ComponentSpec) -> None:
        """Install ``spec`` unless it is there; another install that needs it waits here for it."""
        with self._build_locks[spec.id]:
            if self.path(spec.id) is not None:
                with self._lock:
                    self._jobs.pop(spec.id, None)  # "ready" comes from the folder
                return
            with self._lock:
                self._jobs[spec.id] = {"state": "installing", "progress": 0.0, "error": ""}
            self._run(spec)

    def _run(self, spec: ComponentSpec) -> None:
        staging = self.root / f"{spec.id}.partial"
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            shutil.rmtree(staging, ignore_errors=True)
            (staging / "lib").mkdir(parents=True)
            (staging / "files").mkdir()
            total = max(spec.size, 1)
            done = 0
            for part in spec.parts:
                temporary = staging / f"{part.name}.download"

                def progress(written: int, base: int = done) -> None:
                    self._set(spec.id, progress=min((base + written) / total, 0.99))

                self._fetch(part.url, temporary, progress)
                if _sha256(temporary) != part.sha256:
                    raise ComponentError(f"{part.name}: the download does not match its checksum.")
                if part.kind == "wheel":
                    _unpack_wheel(temporary, staging / "lib")
                elif part.kind == "syllables":

                    def counted(share: float, base: int = done + part.size, size: int = part.size) -> None:
                        # counting takes a while after the download: keep the bar moving
                        self._set(spec.id, progress=min((base + share * size) / (total + size), 0.99))

                    build_table(temporary, staging / "files", counted)
                elif part.kind == "archive":
                    _unpack_zip(temporary, staging / "files" / part.target)
                else:
                    destination = (staging / "files" / part.target).resolve()
                    if staging.resolve() not in destination.parents:
                        raise ComponentError(f"{part.name}: bad target path.")
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(temporary), destination)
                temporary.unlink(missing_ok=True)
                done += part.size
            (staging / ".complete").write_text(json.dumps({"id": spec.id}), encoding="utf-8")
            final = self.root / spec.id
            shutil.rmtree(final, ignore_errors=True)
            staging.rename(final)
            self.activate(spec.id)
            self._set(spec.id, state="ready", progress=1.0)
            logger.info("Component %s installed", spec.id)
        except Exception as exc:  # noqa: BLE001 - any failure leaves the component not installed
            shutil.rmtree(staging, ignore_errors=True)
            logger.warning("Component %s failed: %s", spec.id, exc)
            self._set(spec.id, state="failed", error=str(exc) or type(exc).__name__)

    def remove(self, component_id: str) -> None:
        if component_id not in self._specs:
            raise KeyError(component_id)
        with self._lock:
            if self._jobs.get(component_id, {}).get("state") == "installing":
                raise ComponentError("The component is being installed.")
            self._jobs.pop(component_id, None)
        shutil.rmtree(self.root / component_id, ignore_errors=True)
        # packages already imported stay loaded until Lumi restarts


# ------------------------------------------------------------------------- module level
_manager: ComponentManager | None = None


def configure(manager: ComponentManager | None) -> None:
    global _manager
    _manager = manager


def get_manager() -> ComponentManager | None:
    return _manager


OCR_COMPONENT = "ocr"
OCR_MODEL = "PP-OCRv6_rec_small.onnx"
VI_COMPONENT = "ocr-vi"


def ocr_vi_model_dir() -> Path | None:
    """The folder with the Vietnamese recognition model (and, beside it, the optional syllable table):
    the one named by ``LUMI_OCR_VI_MODEL``, else ``models/vietocr`` beside the program, else the
    ``ocr-vi`` component.

    ``None`` when no such folder has both model files.
    """
    named = os.environ.get("LUMI_OCR_VI_MODEL")
    folders = [Path(named)] if named else [app_root() / "models" / "vietocr"]
    if not named and _manager is not None and (files := _manager.files_dir(VI_COMPONENT)) is not None:
        folders.append(files)
    for folder in folders:
        if all((folder / name).is_file() for name in (ENCODER_FILE, DECODER_FILE)):
            if _manager is not None:
                _manager.activate(OCR_COMPONENT)  # ONNX Runtime comes with it in the packaged app
            return folder
    return None


def ocr_model_path() -> Path | None:
    """The text-recognition model, when the OCR component is installed (``None`` otherwise).

    ``LUMI_OCR_MODEL`` names a model file directly (development and tests).
    """
    override = os.environ.get("LUMI_OCR_MODEL")
    if override:
        return Path(override) if Path(override).exists() else None
    if _manager is None:
        return None
    files = _manager.files_dir(OCR_COMPONENT)
    if files is None:
        return None
    _manager.activate(OCR_COMPONENT)
    model = files / OCR_MODEL
    return model if model.exists() else None
