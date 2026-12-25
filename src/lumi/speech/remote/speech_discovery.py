"""Finding speech and recognition servers on the local network (mDNS / DNS-SD, one service name each).

The server announces itself; the game PC browses for a few seconds when the user asks. Both sides sit
behind small interfaces so tests use fakes. ``zeroconf`` is imported only when it is used.
"""

import logging
import socket
import time
from dataclasses import dataclass
from typing import Protocol

logger = logging.getLogger(__name__)

SERVICE_TYPE = "_lumi-speech._tcp.local."
LISTEN_SERVICE_TYPE = "_lumi-listen._tcp.local."  # the recognition server; its "profile" is the model
BROWSE_SECONDS = 3.0


@dataclass(frozen=True)
class FoundServer:
    name: str
    address: str  # host:port, ready for ``normalize_address``
    profile: str


class Discovery(Protocol):
    def browse(self, seconds: float = BROWSE_SECONDS) -> list[FoundServer]: ...


class Announcer(Protocol):
    def start(self) -> None: ...

    def stop(self) -> None: ...


def local_networks() -> list:
    """The IPv4 networks this machine is attached to (empty when they cannot be listed)."""
    import ipaddress

    import ifaddr

    networks = []
    try:
        for adapter in ifaddr.get_adapters():
            for ip in adapter.ips:
                if ip.is_IPv4 and isinstance(ip.ip, str):
                    networks.append(ipaddress.ip_network(f"{ip.ip}/{ip.network_prefix}", strict=False))
    except (OSError, ValueError):
        pass
    return networks


def preferred_address(addresses: list[str], networks: list | None = None) -> str:
    """The address most likely to work from here: one on a network this machine is on, then a home/office LAN
    one, then VPN ones, link-local last."""
    import ipaddress

    def rank(address: str) -> int:
        parts = address.split(".")
        try:
            if any(ipaddress.ip_address(address) in network for network in networks or []):
                return -1
        except ValueError:
            pass
        if address.startswith(("192.168.", "10.")) or (address.startswith("172.") and parts[1].isdigit() and 16 <= int(parts[1]) <= 31):
            return 0
        return 2 if address.startswith("169.254.") else 1

    return min(addresses, key=rank)


def _text(value: bytes | str | None) -> str:
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else (value or "")


class ZeroconfDiscovery:
    """Browses the network for ``seconds`` and returns the servers that answered."""

    def __init__(self, service_type: str = SERVICE_TYPE) -> None:
        self._type = service_type

    def browse(self, seconds: float = BROWSE_SECONDS) -> list[FoundServer]:
        from zeroconf import ServiceBrowser, Zeroconf

        names: set[str] = set()

        class Listener:
            def add_service(self, zc, type_, name):
                names.add(name)

            def update_service(self, zc, type_, name):
                names.add(name)

            def remove_service(self, zc, type_, name):
                names.discard(name)

        found: list[FoundServer] = []
        networks = local_networks()
        zc = Zeroconf()
        try:
            browser = ServiceBrowser(zc, self._type, Listener())
            time.sleep(seconds)
            browser.cancel()
            for service in sorted(names):
                info = zc.get_service_info(self._type, service, timeout=1000)
                if info is None or not info.parsed_addresses():
                    continue
                properties = info.properties
                host = preferred_address(info.parsed_addresses(), networks)
                found.append(
                    FoundServer(
                        name=_text(properties.get(b"name")) or service.split(".")[0],
                        address=f"{host}:{info.port}",
                        profile=_text(properties.get(b"profile")),
                    )
                )
        finally:
            zc.close()
        return found


class ZeroconfAnnouncer:
    """Announces the server on the network until ``stop()``. Failing to announce never stops the server."""

    def __init__(self, name: str, port: int, profile: str, addresses: list[str], service_type: str = SERVICE_TYPE) -> None:
        self._type = service_type
        self._name, self._port, self._profile, self._addresses = name, port, profile, addresses
        self._zc = None
        self._info = None

    def start(self) -> None:
        try:
            from zeroconf import ServiceInfo, Zeroconf

            label = "".join(ch for ch in self._name if ch.isalnum() or ch in "-_ ") or "lumi-speech"
            self._info = ServiceInfo(
                self._type,
                f"{label}.{self._type}",
                addresses=[socket.inet_aton(address) for address in self._addresses],
                port=self._port,
                properties={"name": self._name, "profile": self._profile},
            )
            self._zc = Zeroconf()
            self._zc.register_service(self._info)
        except Exception as exc:  # noqa: BLE001 - a network without multicast must not stop the server
            logger.warning("Could not announce the server on the network (%s); use its address by hand", exc)
            self._zc = None

    def stop(self) -> None:
        if self._zc is None:
            return
        try:
            self._zc.unregister_service(self._info)
        finally:
            self._zc.close()
            self._zc = None
