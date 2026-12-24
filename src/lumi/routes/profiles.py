"""Profiles and the regions of the active one."""

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Body, HTTPException
from pydantic import BaseModel

from lumi.languages import LANGUAGES
from lumi.profiles import Profile, ProfileError, ProfileManager
from lumi.screen.regions import RegionError, regions_from_data


class ProfileCreate(BaseModel):
    name: str
    copy_from: str | None = None


def build_router(profiles: ProfileManager, local: list) -> APIRouter:
    router = APIRouter()

    def profile_doc(profile: Profile) -> dict:
        return {"id": profile.id, **profile.to_dict()}

    def profile_call(action: Callable[[], Any]) -> Any:
        try:
            return action()
        except ProfileError as exc:
            raise HTTPException(404 if str(exc) == "Unknown profile." else 400, str(exc)) from exc

    @router.get("/api/profiles")
    def get_profiles() -> dict:
        return {
            "active": profiles.active().id,
            "profiles": [{"id": p.id, "name": p.name} for p in profiles.list()],
            "languages": [{"code": lang.code, "title": lang.title} for lang in LANGUAGES.values()],
        }

    @router.get("/api/profile")
    def get_active_profile() -> dict:
        return profile_doc(profiles.active())

    @router.get("/api/profiles/{profile_id}")
    def get_profile(profile_id: str) -> dict:
        return profile_doc(profile_call(lambda: profiles.get(profile_id)))

    @router.post("/api/profiles", status_code=201, dependencies=local)
    def post_profile(body: ProfileCreate) -> dict:
        return profile_doc(profile_call(lambda: profiles.create(body.name, body.copy_from)))

    @router.put("/api/profiles/{profile_id}", dependencies=local)
    def put_profile(profile_id: str, body: Any = Body()) -> dict:
        return profile_doc(profile_call(lambda: profiles.update(profile_id, body)))

    @router.post("/api/profiles/{profile_id}/activate", dependencies=local)
    def activate_profile(profile_id: str) -> dict:
        return profile_doc(profile_call(lambda: profiles.activate(profile_id)))

    @router.delete("/api/profiles/{profile_id}", dependencies=local)
    def delete_profile(profile_id: str) -> dict:
        profile_call(lambda: profiles.delete(profile_id))
        return {"active": profiles.active().id}

    @router.get("/api/regions", dependencies=local)
    def get_regions() -> list[dict]:
        return [r.to_dict() for r in profiles.active().regions]

    @router.put("/api/regions", dependencies=local)
    def put_regions(body: Any = Body()) -> list[dict]:
        try:
            regions = [r.to_dict() for r in regions_from_data(body)]
        except RegionError as exc:
            raise HTTPException(400, str(exc)) from exc
        active = profiles.active()
        saved = profile_call(lambda: profiles.update(active.id, {**active.to_dict(), "regions": regions}))
        return [r.to_dict() for r in saved.regions]

    return router
