"""Global hotkeys (work while a game has the focus) and their settings in ``data/hotkeys.json``.

A hotkey is written like ``Ctrl+Alt+[``: modifiers (Ctrl, Alt, Shift, Win) and one key. Windows
delivers the press to this process even when another program is in front (``RegisterHotKey``).
"""

import json
import os
import queue
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

MOD = {"alt": 0x1, "ctrl": 0x2, "shift": 0x4, "win": 0x8}
MOD_NOREPEAT = 0x4000
_PUNCTUATION = {  # the key name -> its virtual-key code (US layout names)
    ";": 0xBA, "=": 0xBB, ",": 0xBC, "-": 0xBD, ".": 0xBE, "/": 0xBF, "`": 0xC0,
    "[": 0xDB, "\\": 0xDC, "]": 0xDD, "'": 0xDE,
}
_NAMED = {
    "space": 0x20, "tab": 0x09, "enter": 0x0D, "backspace": 0x08, "insert": 0x2D, "delete": 0x2E,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
}
SECONDS_RANGE = (2, 15)


class HotkeyError(ValueError):
    pass


def _key_code(key: str) -> int:
    lower = key.lower()
    if len(key) == 1 and key.isascii() and key.isalnum():
        return ord(key.upper())
    if key in _PUNCTUATION:
        return _PUNCTUATION[key]
    if lower in _NAMED:
        return _NAMED[lower]
    if lower.startswith("f") and lower[1:].isdigit() and 1 <= int(lower[1:]) <= 24:
        return 0x70 + int(lower[1:]) - 1
    raise HotkeyError(f"Unknown key {key!r}.")


def parse_hotkey(text: str) -> tuple[int, int]:
    """``"Ctrl+Alt+["`` -> ``(modifier bits, virtual-key code)``; raises ``HotkeyError``."""
    if not isinstance(text, str) or not text.strip():
        raise HotkeyError("Press a key combination.")
    parts = [p.strip() for p in text.strip().split("+")]
    *modifiers, key = parts
    bits = 0
    for name in modifiers:
        if name.lower() not in MOD:
            raise HotkeyError(f"Unknown modifier {name!r}.")
        bits |= MOD[name.lower()]
    code = _key_code(key)
    function_key = 0x70 <= code <= 0x87
    if not bits and not function_key:
        raise HotkeyError("Add Ctrl, Alt, Shift or Win (a letter alone would clash with typing).")
    return bits, code


def normalize_hotkey(text: str) -> str:
    """The canonical spelling of a valid hotkey, or ``""`` for an empty one."""
    if not text or not text.strip():
        return ""
    bits, _ = parse_hotkey(text)
    parts = text.strip().split("+")
    key = parts[-1].strip()
    names = [name.capitalize() if name != "ctrl" else "Ctrl" for name in ("ctrl", "alt", "shift", "win") if bits & MOD[name]]
    return "+".join([*names, key.upper() if len(key) == 1 else key.capitalize()])


@dataclass(frozen=True)
class HotkeySettings:
    cycle: str = "Ctrl+Alt+["  # switch between the manual regions
    scan: str = "Ctrl+Alt+]"  # read the selected manual region for ``seconds``
    seconds: int = 4


class HotkeyConfig:
    def __init__(self, path: Path) -> None:
        self._path = path

    def get(self) -> HotkeySettings:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data = data if isinstance(data, dict) else {}
        default = HotkeySettings()
        seconds = data.get("seconds", default.seconds)
        low, high = SECONDS_RANGE
        return HotkeySettings(
            cycle=self._text(data.get("cycle"), default.cycle),
            scan=self._text(data.get("scan"), default.scan),
            seconds=seconds if isinstance(seconds, int) and not isinstance(seconds, bool) and low <= seconds <= high else default.seconds,
        )

    @staticmethod
    def _text(value: object, default: str) -> str:
        if not isinstance(value, str):
            return default
        try:
            return normalize_hotkey(value)  # "" is kept: that hotkey is switched off
        except HotkeyError:
            return default

    def save(self, settings: HotkeySettings) -> HotkeySettings:
        low, high = SECONDS_RANGE
        if not isinstance(settings.seconds, int) or isinstance(settings.seconds, bool) or not low <= settings.seconds <= high:
            raise HotkeyError(f"The scan time must be a whole number of seconds from {low} to {high}.")
        clean = HotkeySettings(normalize_hotkey(settings.cycle), normalize_hotkey(settings.scan), settings.seconds)
        if clean.cycle and clean.cycle == clean.scan:
            raise HotkeyError("The two hotkeys must differ.")
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_name(self._path.name + ".tmp")
        temp.write_text(json.dumps(asdict(clean)), encoding="utf-8")
        os.replace(temp, self._path)
        return clean


class GlobalHotkeys(Protocol):
    def start(self) -> None: ...

    def apply(self, bindings: dict[str, str]) -> dict[str, str | None]:
        """Register ``bindings`` (name -> hotkey text, "" = off), replacing the earlier ones.

        Returns the problem per name (``None`` when it works)."""
        ...

    def stop(self) -> None: ...


WM_HOTKEY, WM_APP, WM_QUIT = 0x0312, 0x8000, 0x0012
ERROR_HOTKEY_ALREADY_REGISTERED = 1409


class WindowsHotkeys:
    """Registers the hotkeys on its own thread (a hotkey belongs to the thread that made it)."""

    def __init__(self, on_hotkey: Callable[[str], None]) -> None:
        self._on_hotkey = on_hotkey
        self._requests: queue.Queue[tuple[dict[str, str], dict, threading.Event]] = queue.Queue()
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._ids: dict[int, str] = {}

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="lumi-hotkeys", daemon=True)
            self._thread.start()
            self._ready.wait(3)

    def apply(self, bindings: dict[str, str]) -> dict[str, str | None]:
        if self._thread is None or not self._thread.is_alive():
            return {name: "The hotkey service is not running." for name in bindings}
        result: dict[str, str | None] = {}
        done = threading.Event()
        self._requests.put((dict(bindings), result, done))
        import ctypes

        ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_APP, 0, 0)
        if not done.wait(3):
            return {name: "The hotkey service did not answer." for name in bindings}
        return result

    def stop(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            import ctypes

            ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            self._thread.join(3)
        self._thread = None

    def _run(self) -> None:
        import ctypes
        import ctypes.wintypes as wt

        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        message = wt.MSG()
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # creates this thread's message queue
        self._thread_id = kernel32.GetCurrentThreadId()
        self._ready.set()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_HOTKEY:
                name = self._ids.get(message.wParam)
                if name:
                    try:
                        self._on_hotkey(name)
                    except Exception:
                        import logging

                        logging.getLogger(__name__).exception("A hotkey action failed")
            elif message.message == WM_APP:
                while not self._requests.empty():
                    bindings, result, done = self._requests.get_nowait()
                    result.update(self._register(bindings))
                    done.set()
        for hotkey_id in list(self._ids):
            user32.UnregisterHotKey(None, hotkey_id)

    def _register(self, bindings: dict[str, str]) -> dict[str, str | None]:
        import ctypes

        user32 = ctypes.windll.user32
        for hotkey_id in list(self._ids):
            user32.UnregisterHotKey(None, hotkey_id)
        self._ids = {}
        problems: dict[str, str | None] = {}
        for number, (name, text) in enumerate(bindings.items(), start=1):
            problems[name] = None
            if not text:
                continue
            try:
                bits, code = parse_hotkey(text)
            except HotkeyError as exc:
                problems[name] = str(exc)
                continue
            if user32.RegisterHotKey(None, number, bits | MOD_NOREPEAT, code):
                self._ids[number] = name
            elif ctypes.get_last_error() == ERROR_HOTKEY_ALREADY_REGISTERED or ctypes.windll.kernel32.GetLastError() == ERROR_HOTKEY_ALREADY_REGISTERED:
                problems[name] = "Another program already uses this key combination."
            else:
                problems[name] = "Windows would not register this key combination."
        return problems
