"""The paired recognition server."""

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from lumi.listen.remote import listen_address
from lumi.speech.remote.remote_speech import RemoteConfigStore, RemoteSpeechError, fetch_info, pair_with
from lumi.speech.remote.speech_discovery import LISTEN_SERVICE_TYPE, Discovery, ZeroconfDiscovery

logger = logging.getLogger(__name__)


class ListenPairIn(BaseModel):
    address: str
    code: str


def build_router(store: RemoteConfigStore, listen, local: list, discovery: Discovery | None = None) -> APIRouter:
    """``listen`` is the ``ListenSource``; it loads again after the pairing changed."""
    router = APIRouter(dependencies=local)

    def view() -> dict:
        config = store.get()
        return {"paired": config is not None, "name": config.name if config else "", "url": config.url if config else ""}

    @router.get("/api/listen-server")
    def get_listen_server() -> dict:
        return view()

    @router.get("/api/listen-server/discover")
    def get_listen_server_discover() -> list[dict]:
        """Recognition servers announcing themselves on this network (listens for a few seconds)."""
        try:
            found = (discovery or ZeroconfDiscovery(LISTEN_SERVICE_TYPE)).browse()
        except Exception as exc:  # noqa: BLE001 - no network or no multicast: the user types the address instead
            logger.warning("Looking for recognition servers failed: %s", exc)
            found = []
        return [{"name": item.name, "address": item.address, "profile": item.profile} for item in found]

    @router.post("/api/listen-server/pair")
    def post_listen_server_pair(body: ListenPairIn) -> dict:
        try:
            store.save(pair_with(listen_address(body.address), body.code))
        except (ValueError, KeyError, RemoteSpeechError) as exc:
            raise HTTPException(400, str(exc)) from exc
        listen.forget()
        return view()

    @router.get("/api/listen-server/status")
    def get_listen_server_status() -> dict:
        config = store.get()
        if config is None:
            raise HTTPException(400, "No server address.")
        try:
            info = fetch_info(config.url)
        except (ValueError, RemoteSpeechError):
            return {"reachable": False}
        return {"reachable": True, "state": info.get("state"), "model": info.get("model"), "error": info.get("error")}

    @router.delete("/api/listen-server")
    def delete_listen_server() -> dict:
        store.clear()
        listen.forget()
        return view()

    return router
