"""HTTP and WebSocket API plus the wiring of all stages."""

import asyncio
import logging
import os
import threading
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path

from typing import Any

from fastapi import Body, Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from lumi import __version__
from lumi.capture.grabber import CaptureError, WindowsGrabber
from lumi.capture.sources import WindowsSourceLister
from lumi.capture_service import CaptureService, NoFrameError
from lumi.audio_config import AudioConfigError, DuckConfig
from lumi.components import ComponentError, ComponentManager
from lumi.config import ENGINE_CHOICES, ConfigError, Settings
from lumi.ducking import Ducker
from lumi.engine_config import EngineConfigError, EngineConfigStore
from lumi.engine_host import EngineBusyError, EngineHost
from lumi.events import SkippedEvent
from lumi.hub import EventHub
from lumi.local_llm import LocalLlm, LocalLlmError
from lumi.ocr.engines import EngineRegistry, OcrUnavailableError
from lumi.ocr_source import OcrSource
from lumi.pipeline import Pipeline
from lumi.providers import UnconfiguredTranslator, build_translator, provider_status
from lumi.profiles import Profile, ProfileError, ProfileManager, ProfileStore
from lumi.regions import RegionError, regions_from_data
from lumi.speech_queue import AudioPlayer, SpeechQueue
from lumi.translator import TranslationError, Translator

logger = logging.getLogger(__name__)

LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")
WEB_DIR = Path(__file__).parent / "web"
MAX_TEXT_CHARS = 2000


class TextIn(BaseModel):
    text: str


class SpeechEngineIn(BaseModel):
    profile: str


class SourceIn(BaseModel):
    source_id: str


class EngineIn(BaseModel):
    api_key: str | None = None
    model: str = ""
    base_url: str = ""


class DefaultProviderIn(BaseModel):
    default_provider: str


class DuckingIn(BaseModel):
    enabled: bool
    level: int


class LocalLlmIn(BaseModel):
    model: str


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
) -> FastAPI:
    """``translator`` is the default translator; None builds it from the engine settings.
    ``translator_factory(provider, model)`` builds the translator a profile asks for; without
    one, translators are built from ``base_env`` (default: the process environment) overlaid
    with the saved engine settings."""
    base_env = os.environ if base_env is None else base_env

    def effective_env() -> dict:
        return {**base_env, **(engine_config.as_env() if engine_config is not None else {})}

    def build(provider: str, model: str) -> Translator:
        env = effective_env()
        if provider:
            env["LUMI_TRANSLATOR_PROVIDER"] = provider
        if model:
            env["LUMI_TRANSLATOR_MODEL"] = model
        return build_translator(Settings.from_env(env), env)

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
    router = SpeechRouter(hub.publish)
    pipeline = Pipeline(default_holder["translator"], router, hub.publish, glossary={}, context_lines=3)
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
        chosen = translator_for(profile)  # may raise: nothing is changed then
        pipeline.configure(chosen, profile.glossary, profile.never_translate, profile.context_lines)
        capture.set_regions(profile.regions)
        ocr_source.configure(profile.regions, profile.poll_ms, profile.stable_ms)

    profiles = ProfileManager(ProfileStore(settings.data_dir), apply_profile)

    def refresh_translators() -> str | None:
        """After the engine settings changed: rebuild translators and re-apply the profile."""
        translators.clear()
        default_holder["translator"] = build_default()
        try:
            profiles.reapply()
        except ProfileError as exc:
            return str(exc)
        return None

    def engines_view() -> dict:
        env = effective_env()
        return {
            "translators": provider_status(env),
            "default_provider": env.get("LUMI_TRANSLATOR_PROVIDER", ""),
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

    def on_ready(synthesizer, profile: str) -> None:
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
        )
        queue.start()
        router.attach(queue)

    host = EngineHost(
        engine_factory,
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
        if settings.engine:
            host.load(settings.engine)
        yield
        ocr_source.stop()
        pipeline.stop()
        router.detach()

    app = FastAPI(title="Lumi", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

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
        if body.profile not in ENGINE_CHOICES:
            raise HTTPException(400, f"Unknown engine {body.profile!r}.")
        try:
            host.load(body.profile)
        except EngineBusyError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"loading": body.profile}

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
        return {"active": profiles.active().id, "profiles": [{"id": p.id, "name": p.name} for p in profiles.list()]}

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

    @app.put("/api/engines", dependencies=local_only)
    def put_default_provider(body: DefaultProviderIn) -> dict:
        engine_call(lambda: engine_config.set_default(body.default_provider))
        warning = refresh_translators()
        return {**engines_view(), "warning": warning}

    @app.put("/api/engines/{name}", dependencies=local_only)
    def put_engine(name: str, body: EngineIn) -> dict:
        engine_call(lambda: engine_config.set_provider(name, body.api_key, body.model, body.base_url))
        warning = refresh_translators()
        item = next(t for t in provider_status(effective_env()) if t["name"] == name.strip().lower())
        return {**item, "warning": warning}

    @app.delete("/api/engines/{name}", dependencies=local_only)
    def delete_engine(name: str) -> dict:
        engine_call(lambda: engine_config.remove_provider(name))
        return {**engines_view(), "warning": refresh_translators()}

    @app.post("/api/engines/{name}/test", dependencies=local_only)
    def test_engine(name: str) -> dict:
        started = time.perf_counter()
        try:
            if translator_factory is None:
                raise TranslationError("Saving engine settings is not enabled.")
            text = translator_factory(name, "").translate("Hello.", {}, [])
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

    @app.get("/api/local-llm", dependencies=local_only)
    def get_local_llm() -> dict:
        return local_llm_call(lambda llm: llm.status())

    @app.post("/api/local-llm", dependencies=local_only)
    def start_local_llm(body: LocalLlmIn) -> dict:
        def start(llm: LocalLlm) -> dict:
            llm.start(body.model)
            if engine_config is not None and not engine_config.default_provider():
                engine_config.set_default("local")  # the user asked for local translation and has no other default
                refresh_translators()
            return llm.status()

        return local_llm_call(start)

    @app.delete("/api/local-llm", dependencies=local_only)
    def stop_local_llm() -> dict:
        def stop(llm: LocalLlm) -> dict:
            llm.stop()
            llm.forget()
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
