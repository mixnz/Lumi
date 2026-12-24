"""Profiles: one saved setup for a game or app (source, regions, glossary, never-translate words, translator, OCR timing)."""

import json
import os
import re
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from lumi.translate.glossary import GlossaryError, validate_glossary
from lumi.languages import DEFAULT_LANGUAGE, LANGUAGES
from lumi.listen.base import RECOGNIZERS
from lumi.translate.providers import PRESETS
from lumi.screen.regions import Region, RegionError, regions_from_data

MAX_NAME_CHARS = 40
MAX_SOURCE_CHARS = 300
MAX_TERMS = 200
MAX_TERM_CHARS = 60
DEFAULT_NAME = "Default"
INPUT_KINDS = ("screen", "audio")
_ID = re.compile(r"^[0-9a-f]{8}$")


class ProfileError(ValueError):
    """A profile or a profile operation is not valid."""


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    source: str = ""  # what to capture: "monitor:<n>" or "window:<title>" ("" = not chosen yet)
    regions: list[Region] = field(default_factory=list)
    glossary: dict[str, str] = field(default_factory=dict)
    never_translate: list[str] = field(default_factory=list)  # kept exactly as in the source
    translator_provider: str = ""  # "" = the application default; else preset name(s)
    translator_model: str = ""
    source_language: str = "en"  # what is read from the screen (languages.LANGUAGES)
    context_lines: int = 3
    poll_ms: int = 200  # how often the OCR source looks at the screen
    stable_ms: int = 350  # how long a region must stay unchanged before it is read
    fast_poll_ms: int = 75  # how often it looks while a region holds text (poll_ms otherwise)
    input_kind: str = "screen"  # what is read: "screen" or "audio" (the sound of a window); saved as "input"
    skip_backlog: bool = False  # far behind: show old lines without speaking them
    captions_only: bool = False  # sound: show the English as heard; no translation, no speech
    recognizer: str = "parakeet"  # sound: which speech recognizer hears it

    def to_dict(self) -> dict:
        data = asdict(self)
        data.pop("id")
        data["input"] = data.pop("input_kind")
        data["regions"] = [r.to_dict() for r in self.regions]
        return data


def _language(value: object) -> str:
    if not isinstance(value, str) or value not in LANGUAGES:
        raise ProfileError("source_language must be one of: " + ", ".join(LANGUAGES) + ".")
    return value


def _number(data: dict, key: str, default: int, low: int, high: int) -> int:
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ProfileError(f"{key} must be a whole number from {low} to {high}.")
    return value


def _terms(value: object) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(t, str) for t in value):
        raise ProfileError("never_translate must be a list of text.")
    clean, seen = [], set()
    for term in (t.strip() for t in value):
        if not term or term.casefold() in seen:
            continue
        if len(term) > MAX_TERM_CHARS:
            raise ProfileError(f"A never-translate word is longer than {MAX_TERM_CHARS} characters.")
        seen.add(term.casefold())
        clean.append(term)
    if len(clean) > MAX_TERMS:
        raise ProfileError(f"At most {MAX_TERMS} never-translate words are allowed.")
    return clean


def _provider(value: object) -> str:
    if not isinstance(value, str):
        raise ProfileError("translator_provider must be text.")
    names = [n.strip().lower() for n in value.split(",") if n.strip()]
    unknown = [n for n in names if n not in PRESETS]
    if unknown:
        raise ProfileError(f"Unknown translator provider {unknown[0]!r}; known: {', '.join(sorted(PRESETS))}.")
    return ",".join(names)


def _input(value: object) -> str:
    if value not in INPUT_KINDS:
        raise ProfileError(f"input must be one of: {', '.join(INPUT_KINDS)}.")
    return value


def _recognizer(value: object) -> str:
    if value not in RECOGNIZERS:
        raise ProfileError(f"recognizer must be one of: {', '.join(RECOGNIZERS)}.")
    return value


def _flag(data: dict, key: str) -> bool:
    value = data.get(key, False)
    if not isinstance(value, bool):
        raise ProfileError(f"{key} must be true or false.")
    return value


def _source(value: object) -> str:
    if not isinstance(value, str) or len(value) > MAX_SOURCE_CHARS:
        raise ProfileError(f"source must be text of at most {MAX_SOURCE_CHARS} characters.")
    value = value.strip()
    if value and not value.startswith(("monitor:", "window:")):
        raise ProfileError("source must start with monitor: or window:.")
    return value


def profile_from_data(data: object, profile_id: str) -> Profile:
    """Validate parsed JSON into a profile; missing keys take their defaults."""
    if not isinstance(data, dict):
        raise ProfileError("A profile must be an object.")
    name = data.get("name")
    name = name.strip() if isinstance(name, str) else ""
    if not 1 <= len(name) <= MAX_NAME_CHARS:
        raise ProfileError(f"A profile name must be 1-{MAX_NAME_CHARS} characters.")
    model = data.get("translator_model", "")
    if not isinstance(model, str) or len(model.strip()) > 100:
        raise ProfileError("translator_model must be text of at most 100 characters.")
    try:
        regions = regions_from_data(data.get("regions", []))
        glossary = validate_glossary(data.get("glossary", {}))
    except (RegionError, GlossaryError) as exc:
        raise ProfileError(str(exc)) from exc
    return Profile(
        id=profile_id,
        name=name,
        source=_source(data.get("source", "")),
        regions=regions,
        glossary=glossary,
        never_translate=_terms(data.get("never_translate", [])),
        translator_provider=_provider(data.get("translator_provider", "")),
        translator_model=model.strip(),
        source_language=_language(data.get("source_language", DEFAULT_LANGUAGE)),
        context_lines=_number(data, "context_lines", 3, 0, 10),
        poll_ms=_number(data, "poll_ms", 200, 100, 2000),
        stable_ms=_number(data, "stable_ms", 350, 100, 3000),
        fast_poll_ms=_number(data, "fast_poll_ms", 75, 50, 1000),
        input_kind=_input(data.get("input", "screen")),
        skip_backlog=_flag(data, "skip_backlog"),
        captions_only=_flag(data, "captions_only"),
        recognizer=_recognizer(data.get("recognizer", "parakeet")),
    )


class ProfileStore:
    """Profiles as ``<data_dir>/profiles/<id>.json`` plus ``<data_dir>/active_profile.txt``."""

    def __init__(self, data_dir: Path) -> None:
        self._dir = data_dir / "profiles"
        self._active_file = data_dir / "active_profile.txt"
        if not self._ids():
            self.create(DEFAULT_NAME)

    def _ids(self) -> list[str]:
        return sorted(p.stem for p in self._dir.glob("*.json") if _ID.match(p.stem)) if self._dir.exists() else []

    def _path(self, profile_id: str) -> Path:
        if not isinstance(profile_id, str) or not _ID.match(profile_id):
            raise ProfileError("Unknown profile.")
        return self._dir / f"{profile_id}.json"

    def get(self, profile_id: str) -> Profile:
        path = self._path(profile_id)
        if not path.exists():
            raise ProfileError("Unknown profile.")
        try:
            return profile_from_data(json.loads(path.read_text(encoding="utf-8")), profile_id)
        except json.JSONDecodeError as exc:
            raise ProfileError(f"Profile file {path.name} is not valid JSON.") from exc

    def list(self) -> list[Profile]:
        profiles = []
        for profile_id in self._ids():
            try:
                profiles.append(self.get(profile_id))
            except ProfileError:
                continue  # a broken file must not hide the other profiles
        return sorted(profiles, key=lambda p: p.name.casefold())

    def check_name(self, name: str, own_id: str | None) -> None:
        if any(p.name.casefold() == name.casefold() and p.id != own_id for p in self.list()):
            raise ProfileError(f"A profile named {name!r} already exists.")

    def _write(self, profile: Profile) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        path = self._path(profile.id)
        temp = path.with_name(path.name + ".tmp")
        temp.write_text(json.dumps(profile.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, path)

    def save(self, profile: Profile) -> Profile:
        clean = profile_from_data(profile.to_dict(), profile.id)
        self.check_name(clean.name, clean.id)
        self._write(clean)
        return clean

    def create(self, name: str, copy_from: str | None = None) -> Profile:
        base = self.get(copy_from) if copy_from else Profile(id="", name="")
        profile = profile_from_data({**base.to_dict(), "name": name}, uuid.uuid4().hex[:8])
        self.check_name(profile.name, None)
        self._write(profile)
        return profile

    def delete(self, profile_id: str) -> None:
        path = self._path(profile_id)
        if not path.exists():
            raise ProfileError("Unknown profile.")
        if len(self._ids()) <= 1:
            raise ProfileError("The last profile cannot be deleted.")
        path.unlink()

    def active_id(self) -> str:
        try:
            wanted = self._active_file.read_text(encoding="utf-8").strip()
        except OSError:
            wanted = ""
        try:
            return self.get(wanted).id  # only this one is read: this runs on many requests
        except ProfileError:
            return self.list()[0].id  # nothing chosen yet, or that profile is gone or broken

    def set_active(self, profile_id: str) -> None:
        self.get(profile_id)
        self._active_file.parent.mkdir(parents=True, exist_ok=True)
        self._active_file.write_text(profile_id, encoding="utf-8")


class ProfileManager:
    """Profile operations plus applying the active profile to the running application.

    ``apply(profile)`` may raise ``ProfileError`` (for example a provider without a key);
    the change is then rejected and nothing is saved or switched.
    """

    def __init__(
        self, store: ProfileStore, apply: Callable[[Profile], None], on_switch: Callable[[], None] = lambda: None
    ) -> None:
        """``on_switch()`` runs when another profile becomes the active one (not when it is only applied again)."""
        self._store = store
        self._apply = apply
        self._on_switch = on_switch
        self.startup_error: str | None = None
        active = self.active()
        try:
            self._apply(active)
        except ProfileError as exc:  # e.g. a provider whose key is no longer set: still open the page
            self.startup_error = str(exc)
            self._apply(replace(active, translator_provider="", translator_model=""))

    def list(self) -> list[Profile]:
        return self._store.list()

    def reapply(self) -> None:
        """Apply the active profile again (for example after the engine settings changed)."""
        self._apply(self.active())

    def get(self, profile_id: str) -> Profile:
        return self._store.get(profile_id)

    def active(self) -> Profile:
        return self._store.get(self._store.active_id())

    def create(self, name: str, copy_from: str | None = None) -> Profile:
        return self._store.create(name, copy_from)

    def activate(self, profile_id: str) -> Profile:
        profile = self._store.get(profile_id)
        switching = profile_id != self._store.active_id()
        self._apply(profile)
        self._store.set_active(profile_id)
        if switching:
            self._on_switch()
        return profile

    def update(self, profile_id: str, data: object) -> Profile:
        profile = profile_from_data(data, profile_id)
        self._store.get(profile_id)  # must exist
        self._store.check_name(profile.name, profile_id)
        if profile_id == self.active().id:
            self._apply(profile)
        return self._store.save(profile)

    def delete(self, profile_id: str) -> None:
        was_active = profile_id == self.active().id
        self._store.delete(profile_id)
        if was_active:
            self._on_switch()  # the store already points at another profile
            self.activate(self._store.list()[0].id)


__all__ = ["Profile", "ProfileError", "ProfileManager", "ProfileStore", "profile_from_data"]
