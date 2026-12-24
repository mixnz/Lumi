"""Route dependencies shared by the routers."""

from fastapi import Depends, HTTPException, Request
from starlette.requests import HTTPConnection

from lumi.config import Settings

LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")


def may_control(settings: Settings, connection: HTTPConnection) -> bool:
    """Whether this request or WebSocket may see and control the owner's screen and setup."""
    host = connection.client.host if connection.client else ""
    return settings.allow_remote_control or host in LOOPBACK_HOSTS


def local_only(settings: Settings) -> list:
    """Screen capture shows the owner's screen: allow these routes only from this computer."""

    def require_local(request: Request) -> None:
        if not may_control(settings, request):
            raise HTTPException(403, "This is only allowed from the computer running Lumi.")

    return [Depends(require_local)]
