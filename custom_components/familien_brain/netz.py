"""Webseiten und Bilder holen, nur per https und nur aus dem öffentlichen Netz."""

from __future__ import annotations

import ipaddress
from urllib.parse import urljoin, urlsplit

import aiohttp
from aiohttp.abc import AbstractResolver, ResolveResult

from homeassistant.core import HomeAssistant

KOPF = {"User-Agent": "Mozilla/5.0 (compatible; HomeAssistant)", "Accept-Language": "de"}


class NetzFehler(Exception):
    """Seite nicht erreichbar oder nicht erlaubt."""


class _NurOeffentlich(AbstractResolver):
    """Löst Namen auf und verwirft Adressen im eigenen Netz."""

    def __init__(self) -> None:
        self._r = aiohttp.ThreadedResolver()

    async def resolve(self, host: str, port: int = 0, family: int = 0) -> list[ResolveResult]:
        gut = [x for x in await self._r.resolve(host, port, family) if ipaddress.ip_address(x["host"].split("%")[0]).is_global]
        if not gut:
            raise OSError(f"{host} liegt nicht im öffentlichen Netz")
        return gut

    async def close(self) -> None:
        await self._r.close()


def erlaubt(url: str) -> bool:
    """https, ein richtiger Name, kein eigener Port und keine Zugangsdaten."""
    try:
        u = urlsplit(url)
        port = u.port
    except ValueError:
        return False
    host = u.hostname or ""
    if u.scheme != "https" or port not in (None, 443) or u.username or "." not in host:
        return False
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return not host.endswith((".local", ".internal", ".lan", ".home", ".home.arpa", ".localhost"))
    return False


async def hole(hass: HomeAssistant, url: str, mb: float = 8, cookies: dict[str, str] | None = None) -> tuple[bytes, str, str]:
    """Inhalt, Art und endgültige Adresse. Weiterleitungen werden einzeln geprüft."""
    try:
        async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(resolver=_NurOeffentlich()), timeout=aiohttp.ClientTimeout(total=40), headers=KOPF, cookies=cookies) as s:
            for _ in range(6):
                if not erlaubt(url):
                    raise NetzFehler("Diese Adresse ist nicht erlaubt.")
                async with s.get(url, allow_redirects=False) as r:
                    if r.status in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                        url = urljoin(url, r.headers["Location"])
                        continue
                    if r.status != 200:
                        raise NetzFehler(f"Die Seite antwortet mit {r.status}.")
                    teile, n = [], 0
                    async for t in r.content.iter_chunked(65536):
                        n += len(t)
                        if n > mb * 1_048_576:
                            raise NetzFehler("Die Seite ist zu groß.")
                        teile.append(t)
                    return b"".join(teile), r.content_type, url
    except (aiohttp.ClientError, TimeoutError, OSError) as e:
        raise NetzFehler("Die Seite ist nicht erreichbar.") from e
    raise NetzFehler("Die Seite leitet im Kreis.")
