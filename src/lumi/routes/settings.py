"""Settings of this computer: hotkeys, the in-game subtitle, lowering the other programs, developer mode."""

from collections.abc import Callable
from dataclasses import asdict

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from lumi.speech.audio_config import AudioConfigError, DuckConfig
from lumi.developer import DeveloperConfig
from lumi.hotkeys import HotkeyConfig, HotkeyError, HotkeySettings
from lumi.overlay.overlay_config import OverlayConfig, OverlayConfigError, OverlaySettings


class HotkeysIn(BaseModel):
    cycle: str
    scan: str
    seconds: int


class DuckingIn(BaseModel):
    enabled: bool
    level: int


class DeveloperIn(BaseModel):
    enabled: bool


class OverlayIn(BaseModel):
    enabled: bool
    font_size: int
    background: int
    offset: int = 0


def build_router(
    hotkey_config: HotkeyConfig,
    apply_hotkeys: Callable[[], dict[str, str | None]],
    overlay_config: OverlayConfig,
    duck_config: DuckConfig,
    developer_config: DeveloperConfig,
    apply_developer: Callable[[], None],
    local: list,
) -> APIRouter:
    router = APIRouter(dependencies=local)

    def hotkeys_view(problems: dict[str, str | None] | None = None) -> dict:
        found = asdict(hotkey_config.get())
        found["errors"] = problems if problems is not None else {"cycle": None, "scan": None}
        return found

    @router.get("/api/hotkeys")
    def get_hotkeys() -> dict:
        return hotkeys_view()

    @router.put("/api/hotkeys")
    def put_hotkeys(body: HotkeysIn) -> dict:
        try:
            hotkey_config.save(HotkeySettings(body.cycle, body.scan, body.seconds))
        except HotkeyError as exc:
            raise HTTPException(400, str(exc)) from exc
        return hotkeys_view(apply_hotkeys())

    @router.get("/api/overlay")
    def get_overlay() -> dict:
        return asdict(overlay_config.get())

    @router.put("/api/overlay")
    def put_overlay(body: OverlayIn) -> dict:
        try:
            overlay_config.save(OverlaySettings(body.enabled, body.font_size, body.background, body.offset))
        except OverlayConfigError as exc:
            raise HTTPException(400, str(exc)) from exc
        return get_overlay()

    @router.get("/api/ducking")
    def get_ducking() -> dict:
        return {"enabled": duck_config.enabled(), "level": duck_config.level()}

    @router.put("/api/ducking")
    def put_ducking(body: DuckingIn) -> dict:
        try:
            duck_config.save(body.enabled, body.level)
        except AudioConfigError as exc:
            raise HTTPException(400, str(exc)) from exc
        return get_ducking()

    @router.get("/api/developer")
    def get_developer() -> dict:
        return {"enabled": developer_config.enabled()}

    @router.put("/api/developer")
    def put_developer(body: DeveloperIn) -> dict:
        developer_config.save(body.enabled)
        apply_developer()
        return get_developer()

    return router
