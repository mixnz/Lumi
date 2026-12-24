"""Pairing a game PC with a speech server: a one-time code is exchanged for a long token.

The server keeps only hashes of the tokens it gave out, in a JSON file beside its other data.
"""

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from collections.abc import Callable
from pathlib import Path

MAX_WRONG_CODES = 5
LOCKOUT_S = 60.0


class PairingError(Exception):
    """The code is wrong, or pairing is locked for a while (``locked`` tells which)."""

    def __init__(self, message: str, locked: bool = False) -> None:
        super().__init__(message)
        self.locked = locked


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


class PairingStore:
    def __init__(
        self,
        path: Path,
        clock: Callable[[], float] = time.monotonic,
        code_factory: Callable[[], str] = new_code,
        token_factory: Callable[[], str] = lambda: secrets.token_urlsafe(32),
        on_new_code: Callable[[str], None] = lambda code: None,
    ) -> None:
        self._path = path
        self._clock = clock
        self._code_factory = code_factory
        self._token_factory = token_factory
        self._on_new_code = on_new_code
        self._lock = threading.Lock()
        self._hashes = self._load()
        self._code = code_factory()
        self._wrong = 0
        self._locked_until = 0.0

    @property
    def code(self) -> str:
        """The code to type on the game PC (a new one after every successful pairing)."""
        with self._lock:
            return self._code

    def pair(self, code: str) -> str:
        """Give a new token for the right code. Five wrong codes in a row lock pairing for a minute."""
        with self._lock:
            now = self._clock()
            if now < self._locked_until:
                raise PairingError("Too many wrong codes. Try again in a minute.", locked=True)
            if not isinstance(code, str) or not hmac.compare_digest(code.strip(), self._code):
                self._wrong += 1
                if self._wrong >= MAX_WRONG_CODES:
                    self._wrong, self._locked_until = 0, now + LOCKOUT_S
                    raise PairingError("Too many wrong codes. Try again in a minute.", locked=True)
                raise PairingError("The code is wrong.")
            self._wrong = 0
            token = self._token_factory()
            self._hashes.append(_hash(token))
            self._save()
            self._code = self._code_factory()
            code_now = self._code
        self._on_new_code(code_now)
        return token

    def check(self, token: str | None) -> bool:
        if not token:
            return False
        digest = _hash(token)
        with self._lock:
            return any(hmac.compare_digest(digest, known) for known in self._hashes)

    def _load(self) -> list[str]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        hashes = data.get("tokens") if isinstance(data, dict) else None
        return [h for h in hashes if isinstance(h, str)] if isinstance(hashes, list) else []

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_name(self._path.name + ".tmp")
        temp.write_text(json.dumps({"tokens": self._hashes}), encoding="utf-8")
        os.replace(temp, self._path)
