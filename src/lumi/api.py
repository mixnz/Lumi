"""The application: builds every stage, wires them together and mounts the routes (``routes/``)."""

import asyncio
import logging
import os
from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI

from lumi.speech.audio_config import DuckConfig
from lumi.screen.grabber import WindowsGrabber
from lumi.screen.sources import WindowsSourceLister
from lumi.screen.capture_service import CaptureService
from lumi.components import ComponentManager
from lumi.config import Settings
from lumi.developer import DeveloperConfig, overlay_rows
from lumi.speech.ducking import Ducker
from lumi.translate.engine_config import EngineConfigStore
from lumi.events import AudioEvent, CaptionEvent, HearingEvent, SkippedEvent, SubtitleEvent
from lumi.hotkeys import HotkeyConfig
from lumi.hub import EventHub
from lumi.languages import get_language
from lumi.listen.remote import loader as listen_loader
from lumi.listen.source import AUDIO_SOURCE, ListenSource
from lumi.translate.local_llm import LocalLlm
from lumi.screen.manual_scan import ManualScan
from lumi.ocr.engines import EngineRegistry
from lumi.ocr.readings.read_log import write_reads_to
from lumi.timing import write_timing_to
from lumi.screen.ocr_source import OcrSource
from lumi.overlay.overlay import SubtitleOverlay
from lumi.overlay.overlay_config import OverlayConfig
from lumi.overlay.overlay_marker import RegionMarker
from lumi.pipeline import Pipeline
from lumi.profiles import Profile, ProfileError, ProfileManager, ProfileStore
from lumi.request_guard import RequestGuard, own_names
from lumi.routes import capture as capture_routes
from lumi.routes import engines as engine_routes
from lumi.routes import page as page_routes
from lumi.routes import profiles as profile_routes
from lumi.routes import settings as settings_routes
from lumi.routes import listen as listen_routes
from lumi.speech.remote.remote_speech import RemoteConfigStore
from lumi.routes import speech as speech_routes
from lumi.routes.guards import local_only
from lumi.speech.speech_control import SpeechControl
from lumi.speech.remote.speech_discovery import Discovery
from lumi.speech.speech_queue import BACKLOG_LINES, AudioPlayer
from lumi.state_monitor import ChangeCounter, StateMonitor
from lumi.translate.translation_cache import TranslationCache
from lumi.translate.translator import Translator
from lumi.translate.translators import TranslatorHub
from lumi.watch import AUDIO, WatchSwitch, overlay_locator
from lumi.web_page import WEB_DIR, FreshStaticFiles

logger = logging.getLogger(__name__)


def _real_hotkeys(on_hotkey):
    from lumi.hotkeys import WindowsHotkeys

    return WindowsHotkeys(on_hotkey)


def _real_overlay_window():
    from lumi.screen.win32 import ensure_dpi_aware
    from lumi.overlay.overlay_window import LayeredWindow

    ensure_dpi_aware()
    return LayeredWindow()


def _real_listen_source(submit, load_models):
    from lumi.listen.loopback_windows import LoopbackCapture
    from lumi.screen import win32

    def pid_of(source_id: str) -> int | None:
        return win32.window_pid(int(source_id.partition(":")[2]))

    return ListenSource(LoopbackCapture(), load_models, submit, pid_of)


def _source_area(source_id: str):
    from lumi.screen.win32 import ensure_dpi_aware, source_screen_area

    ensure_dpi_aware()  # real pixels, also before the first subtitle window exists
    return source_screen_area(source_id)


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
    listen_discovery: Discovery | None = None,
    info_func: Callable[[str], dict] | None = None,
    listen_factory: Callable[[Callable], ListenSource] | None = None,
) -> FastAPI:
    """``translator``, ``translator_factory`` and ``base_env``: see ``TranslatorHub``.

    ``listen_factory(submit)`` builds the source that hears a window.
    """
    cache = TranslationCache(settings.data_dir / "translations.db")
    translators = TranslatorHub(
        cache, os.environ if base_env is None else base_env, translator, translator_factory, engine_config, local_llm
    )
    if capture is None:
        capture = CaptureService(WindowsGrabber(), WindowsSourceLister(), EngineRegistry.default())
    hub = EventHub()
    window_factory = overlay_window_factory or _real_overlay_window
    overlay_config = OverlayConfig(settings.data_dir / "overlay.json")
    listen_store = RemoteConfigStore(settings.data_dir / "listen_remote.json")

    def submit_heard(*line) -> None:
        pipeline.submit(*line)  # built below

    if listen_factory is None:
        listen = _real_listen_source(submit_heard, listen_loader(listen_store))
    else:
        listen = listen_factory(submit_heard)
    overlay = SubtitleOverlay(overlay_config, overlay_locator(capture.screen_boxes, listen, _source_area), window_factory)
    marker = RegionMarker(capture.screen_boxes, window_factory)

    def show_caption(text: str, final: bool) -> None:
        hub.publish(CaptionEvent(text, final))
        overlay.caption(AUDIO_SOURCE, text, final)

    listen.caption = show_caption
    listen.hearing = lambda text: hub.publish(HearingEvent(text))
    hotkey_config = HotkeyConfig(settings.data_dir / "hotkeys.json")
    duck_config = duck_config or DuckConfig(settings.data_dir / "audio.json")

    developer_config = DeveloperConfig(settings.data_dir / "developer.json")

    def apply_developer() -> None:
        write_reads_to(settings.data_dir / "ocr_reads.log" if developer_config.enabled() else None)

    write_timing_to(settings.data_dir / "timing.log")

    def publish(event: object) -> None:
        hub.publish(event)
        if isinstance(event, SubtitleEvent) and not event.error and event.source:
            shown = "\u2028".join(overlay_rows(event)) if developer_config.enabled() else None
            overlay.show(event.source, event.vietnamese, event.spoken, shown)
        elif isinstance(event, SkippedEvent):
            overlay.speech_failed(event.text)

    speech = SpeechControl(
        settings, engine_factory, player, publish, hub.publish, overlay.speech_line,
        on_audio=lambda line: hub.publish(AudioEvent(line)),
        ducker=ducker, remote_synth_factory=remote_synth_factory, pair_func=pair_func,
        discovery=discovery, info_func=info_func,
    )
    pipeline = Pipeline(translators.default, speech.router, publish, glossary={}, context_lines=3)
    ocr_source = OcrSource(capture.grabber, capture.engines, pipeline.submit, developer_config.enabled)

    watch = WatchSwitch(ocr_source, listen)

    def apply_profile(profile: Profile) -> None:
        language = get_language(profile.source_language)
        # a read-only language needs no translator, so a missing one must not block the profile
        chosen = translators.for_profile(profile) if language.translate else translators.default  # may raise: nothing changes
        pipeline.configure(chosen, profile.glossary, profile.never_translate, profile.context_lines, language.translate)
        speech.router.max_waiting = BACKLOG_LINES if profile.skip_backlog else None
        listen.captions_only = profile.captions_only
        listen.recognizer = profile.recognizer
        watch.select(profile.input_kind)
        if profile.input_kind == AUDIO:
            capture.stop()  # nothing is read from the screen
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

    def drop_waiting_lines() -> None:
        """Another profile: what the old one still had to say is out of date."""
        listen.reset()  # before the pipeline, so nothing heard earlier is submitted after it was cleared
        pipeline.clear()  # first, so nothing reaches the speech queue after it was emptied
        speech.router.clear()
        overlay.clear()

    profiles = ProfileManager(ProfileStore(settings.data_dir), apply_profile, on_switch=drop_waiting_lines)

    def refresh_translators() -> str | None:
        """After the engine settings changed: rebuild translators and re-apply the profile."""
        translators.rebuild()
        try:
            profiles.reapply()
        except ProfileError as exc:
            return str(exc)
        return translators.config_warning()

    def read_state() -> dict:
        """What the page shows and cannot learn from its own requests."""
        status = capture.status()
        frame = status["frame"]
        return {
            "watch": watch.status(),
            "capture": {
                "running": status["running"],
                "source_id": status["source_id"],
                "frame": {"width": frame["width"], "height": frame["height"]} if frame else None,
            },
            "local_models": [
                {"id": m["id"], "state": m["state"], "error": m["error"]} for m in (local_llm.models() if local_llm else [])
            ],
            "components": [
                {"id": c["id"], "state": c["state"]} for c in (component_manager.list() if component_manager else [])
            ],
        }

    monitor = StateMonitor(read_state, hub.publish, lambda: hub.has_state_clients)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        hub.bind_loop(asyncio.get_running_loop())
        apply_developer()
        pipeline.start()
        overlay.start()
        marker.start()
        hotkeys.start()
        for hotkey, problem in apply_hotkeys().items():
            if problem:
                logger.warning("Hotkey %s: %s", hotkey, problem)
        speech.load_remembered()
        watcher = asyncio.create_task(monitor.run())
        yield
        watcher.cancel()
        watch.stop()
        hotkeys.stop()
        marker.stop()
        overlay.stop()
        pipeline.stop()
        speech.stop()
        cache.close()
        write_reads_to(None)
        write_timing_to(None)

    app = FastAPI(title="Lumi", lifespan=lifespan)
    app.add_middleware(ChangeCounter, monitor=monitor)
    app.add_middleware(RequestGuard, names=own_names(settings.host))  # the last one added runs first
    app.mount("/static", FreshStaticFiles(directory=WEB_DIR), name="static")

    local = local_only(settings)
    app.include_router(page_routes.build_router(settings, hub, pipeline, profiles, speech, watch, monitor))
    app.include_router(speech_routes.build_router(speech, local))
    app.include_router(listen_routes.build_router(listen_store, listen, local, listen_discovery))
    app.include_router(profile_routes.build_router(profiles, local))
    app.include_router(
        engine_routes.build_router(
            translators, engine_config, local_llm, component_manager, cache, capture, refresh_translators, local
        )
    )
    app.include_router(settings_routes.build_router(
        hotkey_config, apply_hotkeys, overlay_config, duck_config, developer_config, apply_developer, local
    ))
    app.include_router(capture_routes.build_router(capture, watch, local))
    return app
