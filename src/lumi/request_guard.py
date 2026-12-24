"""Keeps other web sites away from the local server, for HTTP requests and WebSockets alike.

The client address alone does not protect it: a page open in the owner's browser also connects
from this computer. Two headers the browser sets, and a page cannot forge, tell them apart:

- ``Host`` must be an IP address or a name of this computer. A site that points its own name at
  127.0.0.1 (DNS rebinding) sends that name.
- ``Origin``, sent with requests made by a page, must be the address the request goes to.
"""

import ipaddress
import socket
from urllib.parse import urlsplit

from starlette.responses import JSONResponse

REFUSED = "This request did not come from the Lumi page."


def own_names(configured_host: str) -> frozenset[str]:
    """The names (not IP addresses) under which this computer may be asked."""
    machine = socket.gethostname()
    names = ("localhost", machine, f"{machine}.local", socket.getfqdn(), configured_host)
    return frozenset(name.casefold().rstrip(".") for name in names if name)


def _is_own_host(header: str, names: frozenset[str]) -> bool:
    try:
        name = urlsplit("//" + header).hostname or ""
    except ValueError:
        return False
    try:
        ipaddress.ip_address(name)
    except ValueError:
        return name.rstrip(".") in names
    return True


class RequestGuard:
    """ASGI middleware: answers 403 (closes a WebSocket) when ``Host`` or ``Origin`` is foreign."""

    def __init__(self, app, names: frozenset[str]) -> None:
        self._app = app
        self._names = names

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] not in ("http", "websocket") or self._allowed(dict(scope["headers"])):
            await self._app(scope, receive, send)
        elif scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
        else:
            await JSONResponse({"detail": REFUSED}, status_code=403)(scope, receive, send)

    def _allowed(self, headers: dict[bytes, bytes]) -> bool:
        host = headers.get(b"host", b"").decode("latin-1")
        if not _is_own_host(host, self._names):
            return False
        origin = headers.get(b"origin")
        if origin is None:  # not a page: a script or a terminal tool
            return True
        return urlsplit(origin.decode("latin-1")).netloc.casefold() == host.casefold()
