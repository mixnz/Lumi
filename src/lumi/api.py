"""HTTP and WebSocket API plus the wiring of all stages."""

import asyncio
import json
import logging
import os
import threading
import time
from collections.abc import Callable
from dataclasses import asdict
from contextlib import asynccontextmanager
from pathlib import Path

from typing import Any

from fastapi import Body, Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from lumi import __version__
from lumi.capture.grabber import CaptureError, WindowsGrabber
from lumi.capture.sources import WindowsSourceLister
from lumi.capture_service import CaptureService, NoFrameError
from lumi.audio_config import AudioConfigError, DuckConfig
from lumi.translation_cache import TranslationCache
from lumi.components import ComponentError, ComponentManager
from lumi.config import ENGINE_CHOICES, ConfigError, Settings
from lumi.ducking import Ducker
from lumi.engine_config import EngineConfigError, EngineConfigStore
from lumi.engine_host import EngineBusyError, EngineHost
from lumi.events import SkippedEvent, SubtitleEvent
from lumi.hub import EventHub
from lumi.local_llm import LocalLlm, LocalLlmError
from lumi.languages import LANGUAGES, get_language
from lumi.hotkeys import HotkeyConfig, HotkeyError, HotkeySettings
from lumi.manual_scan import ManualScan
from lumi.overlay import SubtitleOverlay
from lumi.overlay_marker import RegionMarker
from lumi.overlay_config import OverlayConfig, OverlayConfigError, OverlaySettings
from lumi.ocr.engines import EngineRegistry, OcrUnavailableError
from lumi.ocr_source import OcrSource
from lumi.pipeline import Pipeline
from lumi.providers import UnconfiguredTranslator, build_translator, provider_status
from lumi.profiles import Profile, ProfileError, ProfileManager, ProfileStore
from lumi.regions import RegionError, regions_from_data
from lumi.request_guard import RequestGuard, own_names
from lumi.remote_speech import (
    FallbackSynthesizer, RemoteConfigStore, RemoteSpeechError, RemoteSynthesizer, fetch_info, pair_with,
)
from lumi.speech_discovery import Discovery, ZeroconfDiscovery
from lumi.voice_choice import VoiceChoice
from lumi.speech_queue import AudioPlayer, SpeechQueue
from lumi.translator import TranslationError, Translator

logger = logging.getLogger(__name__)

LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")
WEB_DIR = Path(__file__).parent / "web"

ISLANDS_MARKER = "<!--ISLANDS-->"
VITE_DEV_URL = "http://127.0.0.1:5173"
ISLANDS_MISSING = (
    '<p class="message bad" role="alert">The web parts are not built. '
    "Run: uv run scripts/dev.py build-web</p>"
)


def islands_tags(web_dir: Path, dev: bool) -> str:
    """The tags that load the React parts: the Vite dev server in dev mode, the built bundle otherwise."""
    if dev:
        return (
            '<script type="module">import RefreshRuntime from "%s/@react-refresh";'
            "RefreshRuntime.injectIntoGlobalHook(window);window.$RefreshReg$=()=>{};"
            "window.$RefreshSig$=()=>(type)=>type;window.__vite_plugin_react_preamble_installed__=true;</script>"
            '<script type="module" src="%s/@vite/client"></script>'
            '<script type="module" src="%s/src/main.tsx"></script>'
        ) % (VITE_DEV_URL, VITE_DEV_URL, VITE_DEV_URL)
    if not (web_dir / "react" / "islands.js").is_file():
        return ISLANDS_MISSING
    return '<script type="module" src="/static/react/islands.js"></script>'


def render_index(web_dir: Path) -> str:
    html = (web_dir / "index.html").read_text(encoding="utf-8")
    return html.replace(ISLANDS_MARKER, islands_tags(web_dir, os.environ.get("LUMI_DEV") == "1"))
MAX_TEXT_CHARS = 2000


class FreshStaticFiles(StaticFiles):
    """Static files the browser must re-check each time, so a new version never meets an old page."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


class TextIn(BaseModel):
    text: str


class SpeechEngineIn(BaseModel):
    profile: str


class SpeechPairIn(BaseModel):
    address: str
    code: str


REMOTE_ENGINE = "remote"  # the speech engine of a paired speech server instead of one on this PC


class SourceIn(BaseModel):
    source_id: str


class EntryIn(BaseModel):
    provider: str
    label: str = ""
    api_key: str = ""
    model: str = ""
    base_url: str = ""


class EntryPatch(BaseModel):
    label: str | None = None
    api_key: str | None = None
    model: str | None = None
    base_url: str | None = None
    enabled: bool | None = None
    cache: bool | None = None


def _real_hotkeys(on_hotkey):
    from lumi.hotkeys import WindowsHotkeys

    return WindowsHotkeys(on_hotkey)


def _real_overlay_window():
    from lumi.capture.win32 import ensure_dpi_aware
    from lumi.overlay_window import LayeredWindow

    ensure_dpi_aware()
    return LayeredWindow()


class HotkeysIn(BaseModel):
    cycle: str
    scan: str
    seconds: int


class DuckingIn(BaseModel):
    enabled: bool
    level: int


class OverlayIn(BaseModel):
    enabled: bool
    font_size: int
    background: int
    offset: int = 0


class ProfileCreate(BaseModel):
    name: str
    copy_from: str | None = None


class SpeechRouter:
    """Sends lines to the current speech queue; reports a skip while no engine is ready."""

    def __init__(self, publish: Callable[[object], None]) -> None:
        self._publish = publish
        self._lock = threading.Lock()
        self._queue: SpeechQueue | None = None

    def attach(self, queue: SpeechQueue) -> None:
        with self._lock:
            self._queue = queue

    def detach(self) -> None:
        with self._lock:
            queue, self._queue = self._queue, None
        if queue is not None:
            queue.stop()

    def enqueue(self, text: str) -> None:
        with self._lock:
            queue = self._queue
        if queue is None:
            self._publish(SkippedEvent(text, "The speech engine is not ready."))
        else:
            queue.enqueue(text)

    @property
    def waiting(self) -> int:
        with self._lock:
            return self._queue.waiting if self._queue is not None else 0


def create_app(
    settings: Settings,
    translator: Translator | None,
    engine_factory: Callable[[str], object],
    player: AudioPlayer,
    capture: CaptureService | None = None,
    translator_factory: Callable[[str, str], Translator] | None = None,
    engine_config: EngineConfigStore | None = None,
    base_env: dict | None = None,
    component_manager: ComponentManager | None = None,
    local_llm: LocalLlm | None = None,
    ducker: Ducker | None = None,
    duck_config: DuckConfig | None = None,
    overlay_window_factory: Callable[[], Any] | None = None,
    hotkeys_factory: Callable[[Callable[[str], None]], Any] | None = None,
    remote_synth_factory: Callable[[Any], Any] | None = None,
    pair_func: Callable[[str, str], Any] | None = None,
    discovery: Discovery | None = None,
    info_func: Callable[[str], dict] | None = None,
) -> FastAPI:
    """``translator`` is the default translator; None builds it from the engine settings.
    ``translator_factory(provider, model)`` builds the translator a profile asks for; without
    one, translators are built from ``base_env`` (default: the process environment) overlaid
    with the saved engine settings."""
    base_env = os.environ if base_env is None else base_env

    def local_entries() -> list[dict]:
        """The models run on this PC as translator entries (their servers may or may not be running)."""
        found = []
        for model in local_llm.models() if local_llm is not None else []:
            flags = engine_config.local_flags(model["id"]) if engine_config is not None else {"enabled": False, "cache": True}
            found.append(
                {
                    "id": "local:" + model["id"], "label": model["title"], "provider": "local", "api_key": "",
                    "model": model["id"], "base_url": f"http://127.0.0.1:{model['port']}/v1", **flags,
                }
            )
        return found

    def effective_env() -> dict:
        env = {**base_env, **(engine_config.as_env() if engine_config is not None else {})}
        extra = local_entries()
        if extra:
            env["LUMI_TRANSLATOR_ENTRIES"] = json.dumps(json.loads(env.get("LUMI_TRANSLATOR_ENTRIES", "[]")) + extra)
        return env

    translation_cache = TranslationCache(settings.data_dir / "translations.db")

    def build(provider: str, model: str) -> Translator:
        env = effective_env()
        if provider:
            env["LUMI_TRANSLATOR_PROVIDER"] = provider
        if model:
            env["LUMI_TRANSLATOR_MODEL"] = model
        return build_translator(Settings.from_env(env), env, translation_cache)

    if translator_factory is None and engine_config is not None:
        translator_factory = build
    default_holder = {"translator": translator}

    def build_default() -> Translator:
        if translator is not None:
            return translator
        try:
            return translator_factory("", "") if translator_factory else UnconfiguredTranslator()
        except ConfigError:
            return UnconfiguredTranslator()

    default_holder["translator"] = build_default()
    if capture is None:
        capture = CaptureService(WindowsGrabber(), WindowsSourceLister(), EngineRegistry.default())
    hub = EventHub()
    overlay_config = OverlayConfig(settings.data_dir / "overlay.json")
    overlay = SubtitleOverlay(overlay_config, capture.screen_boxes, overlay_window_factory or _real_overlay_window)

    marker = RegionMarker(capture.screen_boxes, overlay_window_factory or _real_overlay_window)
    hotkey_config = HotkeyConfig(settings.data_dir / "hotkeys.json")

    def publish(event: object) -> None:
        hub.publish(event)
        if isinstance(event, SubtitleEvent) and not event.error and event.source:
            overlay.show(event.source, event.vietnamese, event.spoken)
        elif isinstance(event, SkippedEvent):
            overlay.speech_failed(event.text)

    router = SpeechRouter(publish)

    pipeline = Pipeline(default_holder["translator"], router, publish, glossary={}, context_lines=3)
    ocr_source = OcrSource(capture.grabber, capture.engines, pipeline.submit)
    translators: dict[tuple[str, str], Translator] = {}

    def translator_for(profile: Profile) -> Translator:
        if not profile.translator_provider and not profile.translator_model:
            return default_holder["translator"]
        if translator_factory is None:
            raise ProfileError("This setup cannot choose a translator per profile.")
        key = (profile.translator_provider, profile.translator_model)
        if key not in translators:
            try:
                translators[key] = translator_factory(*key)
            except ConfigError as exc:
                raise ProfileError(str(exc)) from exc
        return translators[key]

    def apply_profile(profile: Profile) -> None:
        language = get_language(profile.source_language)
        # a read-only language needs no translator, so a missing one must not block the profile
        chosen = translator_for(profile) if language.translate else default_holder["translator"]  # may raise: nothing is changed then
        pipeline.configure(chosen, profile.glossary, profile.never_translate, profile.context_lines, language.translate)
        capture.set_regions(profile.regions)
        capture.set_language(language.code)
        manual_scan.set_regions(profile.regions)
        keep = [*profile.never_translate, *profile.glossary]
        ocr_source.configure(
            profile.regions, profile.poll_ms, profile.stable_ms, profile.fast_poll_ms, language.code, keep
        )

    manual_scan = ManualScan(hotkey_config, ocr_source.scan, lambda: ocr_source.status()["watching"], marker)
    hotkeys = (hotkeys_factory or _real_hotkeys)(manual_scan.on_hotkey)

    def apply_hotkeys() -> dict[str, str | None]:
        current = hotkey_config.get()
        return hotkeys.apply({"cycle": current.cycle, "scan": current.scan})

    profiles = ProfileManager(ProfileStore(settings.data_dir), apply_profile)

    def refresh_translators() -> str | None:
        """After the engine settings changed: rebuild translators and re-apply the profile."""
        translators.clear()
        default_holder["translator"] = build_default()
        try:
            profiles.reapply()
        except ProfileError as exc:
            return str(exc)
        if translator is None and translator_factory is not None:
            try:
                translator_factory("", "")
            except ConfigError as exc:
                return str(exc)  # an entry that is switched on cannot be used yet
        return None

    def entry_items() -> list[dict]:
        """Saved keys and the models of this PC as one list: what is switched on, what is cached."""
        saved = [{**e, "kind": "cloud"} for e in (engine_config.public_entries() if engine_config is not None else [])]
        mine = []
        by_id = {m["id"]: m for m in (local_llm.models() if local_llm is not None else [])}
        for entry in local_entries():
            model = by_id[entry["model"]]
            mine.append(
                {
                    "id": entry["id"], "kind": "local", "label": entry["label"], "provider": "local", "model": entry["model"],
                    "base_url": "", "has_key": False, "key_hint": "", "enabled": entry["enabled"], "cache": entry["cache"],
                    "state": model["state"], "error": model["error"],
                }
            )
        return saved + mine

    def engines_view() -> dict:
        return {
            "translators": [t for t in provider_status(effective_env()) if t["name"] != "local"],
            "entries": entry_items(),
            "ocr": capture.engine_availability(),
        }

    def engine_call(action: Callable[[], Any]) -> Any:
        if engine_config is None:
            raise HTTPException(501, "Saving engine settings is not enabled.")
        try:
            return action()
        except EngineConfigError as exc:
            raise HTTPException(400, str(exc)) from exc

    def profile_doc(profile: Profile) -> dict:
        return {"id": profile.id, **profile.to_dict()}

    def guarded_update(**changes) -> Profile:
        active = profiles.active()
        try:
            return profiles.update(active.id, {**active.to_dict(), **changes})
        except ProfileError as exc:
            raise HTTPException(400, str(exc)) from exc

    def profile_call(action: Callable[[], Any]) -> Any:
        try:
            return action()
        except ProfileError as exc:
            raise HTTPException(404 if str(exc) == "Unknown profile." else 400, str(exc)) from exc

    voice_choice = VoiceChoice(settings.data_dir / "voice.json", (*ENGINE_CHOICES, REMOTE_ENGINE))
    remote_store = RemoteConfigStore(settings.data_dir / "speech_remote.json")
    loaded_local: dict[str, object | None] = {"engine": None}  # a local engine that is loaded stays the fallback of the server

    def build_engine(profile: str):
        if profile != REMOTE_ENGINE:
            loaded_local["engine"] = None  # the previous local engine is dropped, not kept beside the new one
            loaded_local["engine"] = engine_factory(profile)
            return loaded_local["engine"]
        config = remote_store.get()
        if config is None:
            raise RuntimeError("No speech server is paired. Pair one in the settings first.")
        remote = (remote_synth_factory or RemoteSynthesizer)(config)
        synthesizer = FallbackSynthesizer(remote, lambda: loaded_local["engine"])  # never loads a model itself
        synthesizer.list_preset_voices()  # checks the token and that the server is ready
        return synthesizer

    def on_ready(synthesizer, profile: str) -> None:
        voice_choice.set(profile)  # loaded again at the next start
        voice = settings.voice or synthesizer.list_preset_voices()[0][1]
        queue = SpeechQueue(
            synthesizer,
            player,
            voice,
            speed_step=settings.speed_step,
            speed_cap=settings.speed_cap,
            on_status=hub.publish,
            on_skipped=pipeline.report_skipped,
            ducker=ducker,
            on_line=overlay.speech_line,
        )
        queue.start()
        router.attach(queue)

    host = EngineHost(
        build_engine,
        on_ready=on_ready,
        on_unload=router.detach,
        on_change=lambda status: hub.publish({"type": "engine", **status}),
    )

    def require_local(request: Request) -> None:
        """Screen capture shows the owner's screen: allow it only from this computer."""
        if settings.allow_remote_control:
            return
        host = request.client.host if request.client else ""
        if host not in LOOPBACK_HOSTS:
            raise HTTPException(403, "This is only allowed from the computer running Lumi.")

    local_only = [Depends(require_local)]

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        hub.bind_loop(asyncio.get_running_loop())
        pipeline.start()
        overlay.start()
        marker.start()
        hotkeys.start()
        for hotkey, problem in apply_hotkeys().items():
            if problem:
                logging.getLogger(__name__).warning("Hotkey %s: %s", hotkey, problem)
        engine = settings.engine or voice_choice.get()
        if engine:
            host.load(engine)
        yield
        ocr_source.stop()
        hotkeys.stop()
        marker.stop()
        overlay.stop()
        pipeline.stop()
        router.detach()
        translation_cache.close()

    app = FastAPI(title="Lumi", lifespan=lifespan)
    app.add_middleware(RequestGuard, names=own_names(settings.host))
    app.mount("/static", FreshStaticFiles(directory=WEB_DIR), name="static")

    @app.get("/")
    def index() -> HTMLResponse:
        return HTMLResponse(render_index(WEB_DIR))

    @app.post("/api/text", status_code=202)
    def post_text(body: TextIn) -> dict:
        text = body.text.strip()
        if not text:
            raise HTTPException(400, "The text is empty.")
        if len(text) > MAX_TEXT_CHARS:
            raise HTTPException(400, f"The text is longer than {MAX_TEXT_CHARS} characters.")
        pipeline.submit(text)
        return {"queued": True}

    @app.get("/api/status")
    def get_status() -> dict:
        return {
            "version": __version__,
            "engine": host.status(),
            "profiles": list(ENGINE_CHOICES),
            "translator": {
                "base_url": settings.translator_base_url,
                "model": settings.translator_model,
                "configured": bool(settings.translator_model or settings.translator_provider),
            },
            "profile": {
                "id": profiles.active().id,
                "name": profiles.active().name,
                "startup_error": profiles.startup_error,
            },
            "watch": ocr_source.status(),
            "speech": {"waiting": router.waiting},
        }

    @app.post("/api/engine", status_code=202, dependencies=local_only)
    def post_engine(body: SpeechEngineIn) -> dict:
        if body.profile not in (*ENGINE_CHOICES, REMOTE_ENGINE):
            raise HTTPException(400, f"Unknown engine {body.profile!r}.")
        try:
            host.load(body.profile)
        except EngineBusyError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"loading": body.profile}

    def speech_server_view() -> dict:
        config = remote_store.get()
        return {
            "paired": config is not None,
            "name": config.name if config else None,
            "url": config.url if config else None,
            "active": host.status()["profile"] == REMOTE_ENGINE,
        }

    @app.get("/api/speech-server", dependencies=local_only)
    def get_speech_server() -> dict:
        return speech_server_view()

    @app.post("/api/speech-server/pair", dependencies=local_only)
    def post_speech_server_pair(body: SpeechPairIn) -> dict:
        try:
            config = (pair_func or pair_with)(body.address, body.code)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except RemoteSpeechError as exc:
            raise HTTPException(400, str(exc)) from exc
        remote_store.save(config)
        status = host.status()
        if status["profile"] == REMOTE_ENGINE and status["state"] in ("ready", "failed"):
            try:
                host.load(REMOTE_ENGINE)  # the new server is used at once
            except EngineBusyError:
                pass
        return speech_server_view()

    @app.get("/api/speech-server/discover", dependencies=local_only)
    def get_speech_server_discover() -> list[dict]:
        """Speech servers announcing themselves on this network (listens for a few seconds)."""
        try:
            found = (discovery or ZeroconfDiscovery()).browse()
        except Exception as exc:  # noqa: BLE001 - no network or no multicast: the user types the address instead
            logger.warning("Looking for speech servers failed: %s", exc)
            found = []
        return [{"name": item.name, "address": item.address, "profile": item.profile} for item in found]

    @app.get("/api/speech-server/status", dependencies=local_only)
    def get_speech_server_status(address: str = "") -> dict:
        """Whether a server answers and what it is doing; no ``address`` means the paired one."""
        config = remote_store.get()
        target = address or (config.url if config else "")
        if not target:
            raise HTTPException(400, "No server address.")
        try:
            info = (info_func or fetch_info)(target)
        except (RemoteSpeechError, ValueError) as exc:
            return {"reachable": False, "error": str(exc)}
        return {
            "reachable": True, "name": info.get("name"), "profile": info.get("profile"),
            "state": info.get("state"), "error": info.get("error"),
        }

    @app.delete("/api/speech-server", dependencies=local_only)
    def delete_speech_server() -> dict:
        if host.status()["profile"] == REMOTE_ENGINE:
            try:
                host.unload()  # the page shows "no engine" until another one is chosen
            except EngineBusyError as exc:
                raise HTTPException(409, str(exc)) from exc
        remote_store.clear()
        return speech_server_view()

    @app.get("/api/glossary")
    def get_glossary() -> dict:
        return profiles.active().glossary

    @app.put("/api/glossary")
    def put_glossary(body: dict) -> dict:
        return guarded_update(glossary=body).glossary

    @app.get("/api/never-translate")
    def get_never_translate() -> list[str]:
        return profiles.active().never_translate

    @app.put("/api/never-translate")
    def put_never_translate(body: Any = Body()) -> list[str]:
        return guarded_update(never_translate=body).never_translate

    @app.get("/api/profiles")
    def get_profiles() -> dict:
        return {
            "active": profiles.active().id,
            "profiles": [{"id": p.id, "name": p.name} for p in profiles.list()],
            "languages": [{"code": l.code, "title": l.title} for l in LANGUAGES.values()],
        }

    @app.get("/api/profile")
    def get_active_profile() -> dict:
        return profile_doc(profiles.active())

    @app.get("/api/profiles/{profile_id}")
    def get_profile(profile_id: str) -> dict:
        return profile_doc(profile_call(lambda: profiles.get(profile_id)))

    @app.post("/api/profiles", status_code=201, dependencies=local_only)
    def post_profile(body: ProfileCreate) -> dict:
        return profile_doc(profile_call(lambda: profiles.create(body.name, body.copy_from)))

    @app.put("/api/profiles/{profile_id}", dependencies=local_only)
    def put_profile(profile_id: str, body: Any = Body()) -> dict:
        return profile_doc(profile_call(lambda: profiles.update(profile_id, body)))

    @app.post("/api/profiles/{profile_id}/activate", dependencies=local_only)
    def activate_profile(profile_id: str) -> dict:
        return profile_doc(profile_call(lambda: profiles.activate(profile_id)))

    @app.delete("/api/profiles/{profile_id}", dependencies=local_only)
    def delete_profile(profile_id: str) -> dict:
        profile_call(lambda: profiles.delete(profile_id))
        return {"active": profiles.active().id}

    @app.get("/api/engines", dependencies=local_only)
    def get_engines() -> dict:
        return engines_view()

    @app.post("/api/engines/entries", dependencies=local_only)
    def add_entry(body: EntryIn) -> dict:
        engine_call(lambda: engine_config.add_entry(body.provider, body.label, body.api_key, body.model, body.base_url))
        return {**engines_view(), "warning": refresh_translators()}

    @app.put("/api/engines/entries/{entry_id}", dependencies=local_only)
    def patch_entry(entry_id: str, body: EntryPatch) -> dict:
        if entry_id.startswith("local:"):
            if local_llm is None or entry_id[6:] not in {m["id"] for m in local_llm.models()}:
                raise HTTPException(404, "There is no such model.")
            engine_call(lambda: engine_config.set_local_flags(entry_id[6:], body.enabled, body.cache))
        else:
            engine_call(
                lambda: engine_config.update_entry(
                    entry_id, body.label, body.api_key, body.model, body.base_url, body.enabled, body.cache
                )
            )
        return {**engines_view(), "warning": refresh_translators()}

    @app.delete("/api/engines/entries/{entry_id}", dependencies=local_only)
    def delete_entry(entry_id: str) -> dict:
        if entry_id.startswith("local:"):
            raise HTTPException(400, "A model of this PC is removed in the list of components.")
        engine_call(lambda: engine_config.remove_entry(entry_id))
        return {**engines_view(), "warning": refresh_translators()}

    @app.post("/api/engines/entries/{entry_id}/test", dependencies=local_only)
    def test_entry(entry_id: str) -> dict:
        started = time.perf_counter()
        try:
            env = effective_env()
            chosen = [e for e in json.loads(env.get("LUMI_TRANSLATOR_ENTRIES", "[]")) if e.get("id") == entry_id]
            if not chosen:
                raise TranslationError("There is no such entry.")
            env["LUMI_TRANSLATOR_ENTRIES"] = json.dumps([{**chosen[0], "enabled": True}])
            env.pop("LUMI_TRANSLATOR_PROVIDER", None)
            env.pop("LUMI_TRANSLATOR_MODEL", None)
            text = build_translator(Settings.from_env(env), env).translate("Hello.", {}, [])  # no cache: it must really ask
        except (ConfigError, TranslationError) as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "text": text, "ms": round((time.perf_counter() - started) * 1000)}

    def component_call(action):
        if component_manager is None:
            raise HTTPException(404, "Optional components are not enabled.")
        try:
            return action(component_manager)
        except KeyError:
            raise HTTPException(404, "Unknown component.") from None
        except ComponentError as exc:
            raise HTTPException(409, str(exc)) from None

    def local_llm_call(action):
        if local_llm is None:
            raise HTTPException(404, "Local translation is not enabled.")
        try:
            return action(local_llm)
        except LocalLlmError as exc:
            raise HTTPException(409, str(exc)) from None

    duck_config = duck_config or DuckConfig(settings.data_dir / "audio.json")

    def hotkeys_view(problems: dict[str, str | None] | None = None) -> dict:
        found = asdict(hotkey_config.get())
        found["errors"] = problems if problems is not None else {"cycle": None, "scan": None}
        return found

    @app.get("/api/hotkeys", dependencies=local_only)
    def get_hotkeys() -> dict:
        return hotkeys_view()

    @app.put("/api/hotkeys", dependencies=local_only)
    def put_hotkeys(body: HotkeysIn) -> dict:
        try:
            hotkey_config.save(HotkeySettings(body.cycle, body.scan, body.seconds))
        except HotkeyError as exc:
            raise HTTPException(400, str(exc)) from exc
        return hotkeys_view(apply_hotkeys())

    @app.get("/api/overlay", dependencies=local_only)
    def get_overlay() -> dict:
        return asdict(overlay_config.get())

    @app.put("/api/overlay", dependencies=local_only)
    def put_overlay(body: OverlayIn) -> dict:
        try:
            overlay_config.save(OverlaySettings(body.enabled, body.font_size, body.background, body.offset))
        except OverlayConfigError as exc:
            raise HTTPException(400, str(exc)) from exc
        return get_overlay()

    @app.get("/api/ducking", dependencies=local_only)
    def get_ducking() -> dict:
        return {"enabled": duck_config.enabled(), "level": duck_config.level()}

    @app.put("/api/ducking", dependencies=local_only)
    def put_ducking(body: DuckingIn) -> dict:
        try:
            duck_config.save(body.enabled, body.level)
        except AudioConfigError as exc:
            raise HTTPException(400, str(exc)) from exc
        return get_ducking()

    def cache_view() -> dict:
        return {"entries": translation_cache.count()}

    @app.get("/api/cache", dependencies=local_only)
    def get_cache() -> dict:
        return cache_view()

    @app.delete("/api/cache", dependencies=local_only)
    def clear_cache() -> dict:
        translation_cache.clear()
        return cache_view()

    @app.get("/api/local-llm", dependencies=local_only)
    def get_local_llm() -> dict:
        return local_llm_call(lambda llm: llm.status())

    @app.post("/api/local-llm/{model_id}", dependencies=local_only)
    def start_local_llm(model_id: str) -> dict:
        def start(llm: LocalLlm) -> dict:
            llm.start(model_id)
            if engine_config is not None and not engine_config.any_enabled([m["id"] for m in llm.models()]):
                engine_config.set_local_flags(model_id, enabled=True)  # the first thing the user turns on is meant to translate
                refresh_translators()
            return llm.status()

        return local_llm_call(start)

    @app.delete("/api/local-llm/{model_id}", dependencies=local_only)
    def stop_local_llm(model_id: str) -> dict:
        def stop(llm: LocalLlm) -> dict:
            llm.stop(model_id)
            return llm.status()

        return local_llm_call(stop)

    @app.get("/api/components", dependencies=local_only)
    def get_components() -> dict:
        return {"components": component_manager.list() if component_manager is not None else []}

    @app.post("/api/components/{component_id}/install", status_code=202, dependencies=local_only)
    def install_component(component_id: str) -> dict:
        component_call(lambda manager: manager.install(component_id))
        return {"components": component_manager.list()}

    @app.delete("/api/components/{component_id}", dependencies=local_only)
    def remove_component(component_id: str) -> dict:
        component_call(lambda manager: manager.remove(component_id))
        return {"components": component_manager.list()}

    @app.get("/api/watch", dependencies=local_only)
    def get_watch() -> dict:
        return ocr_source.status()

    @app.post("/api/watch", dependencies=local_only)
    def post_watch() -> dict:
        ocr_source.start()
        return ocr_source.status()

    @app.delete("/api/watch", dependencies=local_only)
    def delete_watch() -> dict:
        ocr_source.stop()
        return ocr_source.status()

    @app.get("/api/sources", dependencies=local_only)
    def get_sources() -> dict:
        return {
            "sources": [s.to_dict() for s in capture.list_sources()],
            "engines": capture.engine_availability(),
        }

    @app.get("/api/capture", dependencies=local_only)
    def get_capture() -> dict:
        return capture.status()

    @app.post("/api/capture", dependencies=local_only)
    def post_capture(body: SourceIn) -> dict:
        try:
            return capture.start(body.source_id)
        except CaptureError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/capture/snapshot", dependencies=local_only)
    def post_snapshot(body: SourceIn) -> dict:
        try:
            return capture.snapshot(body.source_id)
        except CaptureError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.delete("/api/capture", dependencies=local_only)
    def delete_capture() -> dict:
        return capture.stop()

    @app.get("/api/capture/preview", dependencies=local_only)
    def get_preview() -> Response:
        try:
            data = capture.preview_jpeg()
        except NoFrameError as exc:
            raise HTTPException(404, str(exc)) from exc
        return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/api/regions", dependencies=local_only)
    def get_regions() -> list[dict]:
        return [r.to_dict() for r in profiles.active().regions]

    @app.put("/api/regions", dependencies=local_only)
    def put_regions(body: Any = Body()) -> list[dict]:
        try:
            regions = regions_from_data(body)
        except RegionError as exc:
            raise HTTPException(400, str(exc)) from exc
        return [r.to_dict() for r in guarded_update(regions=[r.to_dict() for r in regions]).regions]

    @app.post("/api/ocr-test", dependencies=local_only)
    def post_ocr_test(body: Any = Body()) -> dict:
        try:
            (region,) = regions_from_data([body.get("region")] if isinstance(body, dict) else None)
            return capture.test_ocr(region)
        except (RegionError, ValueError) as exc:
            raise HTTPException(400, str(exc)) from exc
        except NoFrameError as exc:
            raise HTTPException(409, str(exc)) from exc
        except OcrUnavailableError as exc:
            raise HTTPException(503, str(exc)) from exc

    @app.websocket("/ws")
    async def websocket(ws: WebSocket) -> None:
        await ws.accept()
        queue = hub.subscribe()
        try:
            await ws.send_json({"type": "engine", **host.status()})

            async def pump() -> None:
                while True:
                    await ws.send_json(await queue.get())

            sender = asyncio.create_task(pump())
            receiver = asyncio.create_task(ws.receive_text())  # ends when the client leaves
            done, pending = await asyncio.wait({sender, receiver}, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            for task in done:
                if task.exception() and not isinstance(task.exception(), WebSocketDisconnect):
                    logger.debug("WebSocket closed: %r", task.exception())
        finally:
            hub.unsubscribe(queue)

    return app
