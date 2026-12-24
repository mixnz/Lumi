"""Translation: the saved entries, the local models, the cache, and the optional downloads."""

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from lumi.screen.capture_service import CaptureService
from lumi.components import ComponentError, ComponentManager
from lumi.translate.engine_config import EngineConfigError, EngineConfigStore
from lumi.translate.local_llm import LocalLlm, LocalLlmError
from lumi.translate.translation_cache import TranslationCache
from lumi.translate.translators import TranslatorHub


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


def build_router(
    translators: TranslatorHub,
    engine_config: EngineConfigStore | None,
    local_llm: LocalLlm | None,
    component_manager: ComponentManager | None,
    cache: TranslationCache,
    capture: CaptureService,
    refresh_translators: Callable[[], str | None],
    local: list,
) -> APIRouter:
    """``refresh_translators()`` rebuilds them after a change and returns a warning, if any."""
    router = APIRouter(dependencies=local)

    def engines_view() -> dict:
        return {
            "translators": translators.providers(),
            "entries": translators.entry_items(),
            "ocr": capture.engine_availability(),
        }

    def engine_call(action: Callable[[], Any]) -> Any:
        if engine_config is None:
            raise HTTPException(501, "Saving engine settings is not enabled.")
        try:
            return action()
        except EngineConfigError as exc:
            raise HTTPException(400, str(exc)) from exc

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

    @router.get("/api/engines")
    def get_engines() -> dict:
        return engines_view()

    @router.post("/api/engines/entries")
    def add_entry(body: EntryIn) -> dict:
        engine_call(lambda: engine_config.add_entry(body.provider, body.label, body.api_key, body.model, body.base_url))
        return {**engines_view(), "warning": refresh_translators()}

    @router.put("/api/engines/entries/{entry_id}")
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

    @router.delete("/api/engines/entries/{entry_id}")
    def delete_entry(entry_id: str) -> dict:
        if entry_id.startswith("local:"):
            raise HTTPException(400, "A model of this PC is removed in the list of components.")
        engine_call(lambda: engine_config.remove_entry(entry_id))
        return {**engines_view(), "warning": refresh_translators()}

    @router.post("/api/engines/entries/{entry_id}/test")
    def test_entry(entry_id: str) -> dict:
        return translators.test_entry(entry_id)

    @router.get("/api/cache")
    def get_cache() -> dict:
        return {"entries": cache.count()}

    @router.delete("/api/cache")
    def clear_cache() -> dict:
        cache.clear()
        return {"entries": cache.count()}

    @router.get("/api/local-llm")
    def get_local_llm() -> dict:
        return local_llm_call(lambda llm: llm.status())

    @router.post("/api/local-llm/{model_id}")
    def start_local_llm(model_id: str) -> dict:
        def start(llm: LocalLlm) -> dict:
            llm.start(model_id)
            if engine_config is not None and not engine_config.any_enabled([m["id"] for m in llm.models()]):
                engine_config.set_local_flags(model_id, enabled=True)  # the first thing the user turns on is meant to translate
                refresh_translators()
            return llm.status()

        return local_llm_call(start)

    @router.delete("/api/local-llm/{model_id}")
    def stop_local_llm(model_id: str) -> dict:
        def stop(llm: LocalLlm) -> dict:
            llm.stop(model_id)
            return llm.status()

        return local_llm_call(stop)

    @router.get("/api/components")
    def get_components() -> dict:
        return {"components": component_manager.list() if component_manager is not None else []}

    @router.post("/api/components/{component_id}/install", status_code=202)
    def install_component(component_id: str) -> dict:
        component_call(lambda manager: manager.install(component_id))
        return {"components": component_manager.list()}

    @router.delete("/api/components/{component_id}")
    def remove_component(component_id: str) -> dict:
        component_call(lambda manager: manager.remove(component_id))
        return {"components": component_manager.list()}

    return router
