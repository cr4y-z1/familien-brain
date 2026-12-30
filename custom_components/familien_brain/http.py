"""Fotos und Datensicherung über HTTP."""

from __future__ import annotations

import secrets
from typing import TYPE_CHECKING

from aiohttp import web

from homeassistant.components.http import KEY_HASS, HomeAssistantView

from .const import DOMAIN
from .store import SpeicherFehler, bildart

if TYPE_CHECKING:
    from . import Brain

MAX_BILD = 20_000_000


def _brain(request: web.Request) -> Brain:
    b = request.app[KEY_HASS].data.get(DOMAIN)
    if b is None:
        raise web.HTTPServiceUnavailable
    return b


async def _koerper(request: web.Request) -> bytes:
    """Bild lesen, ohne mehr als erlaubt in den Speicher zu holen."""
    if (request.content_length or 0) > MAX_BILD:
        raise web.HTTPRequestEntityTooLarge(max_size=MAX_BILD, actual_size=request.content_length or 0)
    teile, n = [], 0
    async for t in request.content.iter_chunked(65536):
        n += len(t)
        if n > MAX_BILD:
            raise web.HTTPRequestEntityTooLarge(max_size=MAX_BILD, actual_size=n)
        teile.append(t)
    return b"".join(teile)


class BildHochladen(HomeAssistantView):
    """Ein Foto dauerhaft ablegen."""

    url = "/api/familien_brain/bild"
    name = "api:familien_brain:bild"

    async def post(self, request: web.Request) -> web.Response:
        """Foto annehmen."""
        b = _brain(request)
        try:
            return self.json({"id": await b.speicher.bild_speichern(await _koerper(request))})
        except SpeicherFehler as e:
            return self.json({"code": e.code}, 507 if e.code == "quota_exceeded" else 400)


class BildZeigen(HomeAssistantView):
    """Ein Foto ausliefern. <img> kann keine Anmeldung mitschicken, deshalb gilt ein Schlüssel, den nur angemeldete Seiten kennen."""

    url = "/api/familien_brain/bild/{kennung}"
    name = "api:familien_brain:bild:zeigen"
    requires_auth = False

    async def get(self, request: web.Request, kennung: str) -> web.Response:
        """Foto liefern."""
        b = _brain(request)
        if not secrets.compare_digest(request.query.get("t", "").encode(), b.schluessel.encode()):
            raise web.HTTPForbidden
        daten = await b.speicher.bild_lesen(kennung)
        if daten is None or (art := bildart(daten)) is None:
            raise web.HTTPNotFound
        return web.Response(body=daten, content_type=art, headers={"Cache-Control": "private, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff"})


class KIBild(HomeAssistantView):
    """Ein Foto nur für die nächste Anfrage an die KI; es wird nicht gespeichert."""

    url = "/api/familien_brain/ki_bild"
    name = "api:familien_brain:ki_bild"

    async def post(self, request: web.Request) -> web.Response:
        """Foto merken."""
        b = _brain(request)
        daten = await _koerper(request)
        if (art := bildart(daten)) is None:
            return self.json({"code": "image_rejected"}, 400)
        return self.json({"id": b.ki_bild(art, daten)})


class Sicherung(HomeAssistantView):
    """Alle Daten als ZIP; die Adresse gibt es nur unterschrieben aus den Einstellungen."""

    url = "/api/familien_brain/sicherung"
    name = "api:familien_brain:sicherung"

    async def get(self, request: web.Request) -> web.Response:
        """Sicherung bauen."""
        from .daten import packe  # noqa: PLC0415

        if not request["hass_user"].is_admin:
            raise web.HTTPForbidden
        b = _brain(request)
        inhalt = await b.hass.async_add_executor_job(packe, dict(b.speicher.daten), list(b.entry.options.get("laeden") or []), b.speicher.ordner)
        return web.Response(body=inhalt, content_type="application/zip", headers={"Content-Disposition": 'attachment; filename="familien-brain-sicherung.zip"'})
