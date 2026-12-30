"""Datenspeicher: eine Datei je Sammlung in .storage/familien_brain, dazu die Fotos."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import re
import secrets
import string
import time
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.json import json_bytes
from homeassistant.helpers.storage import Store

from .const import DOMAIN, SAMMLUNGEN

ZEICHEN = string.ascii_letters + string.digits
KENNUNG = re.compile(r"^[^/\x00-\x1f]{1,200}$")
BILD_ID = re.compile(r"^[\w-]{6,80}$")
MAX_DOKUMENT = 900_000
MAX_ANZAHL = 5000
MAX_BILDER = 2_000_000_000


class SpeicherFehler(Exception):
    """Schreiben abgelehnt; code versteht die App."""

    def __init__(self, code: str, text: str) -> None:
        """Code merken."""
        super().__init__(text)
        self.code = code


def neue_id(n: int = 20) -> str:
    """Zufällige Kennung."""
    return "".join(secrets.choice(ZEICHEN) for _ in range(n))


def bildart(daten: bytes) -> str | None:
    """Bildformat am Anfang der Datei erkennen."""
    if daten.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if daten.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if daten[:4] == b"RIFF" and daten[8:12] == b"WEBP":
        return "image/webp"
    if daten[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return None


class Speicher:
    """Dokumente wie in der App: Sammlung, Kennung, Felder. Gelesene Dokumente nie verändern, immer neu setzen."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Speicher anlegen."""
        self.hass = hass
        self.daten: dict[str, dict[str, dict[str, Any]]] = {n: {} for n in SAMMLUNGEN}
        self._dateien = {n: Store[dict[str, Any]](hass, 1, f"{DOMAIN}/{n}") for n in SAMMLUNGEN}
        self._hoerer: dict[str, set[Callable[[dict[str, Any]], None]]] = {n: set() for n in SAMMLUNGEN}
        self.geladen = False
        self.ordner = Path(hass.config.path(DOMAIN, "bilder"))

    async def laden(self) -> None:
        """Alles einlesen."""
        self.geladen = True
        for n, datei in self._dateien.items():
            self.daten[n] = (await datei.async_load()) or {}
        await self.hass.async_add_executor_job(lambda: self.ordner.mkdir(parents=True, exist_ok=True))

    async def sichern(self) -> None:
        """Ausstehendes sofort schreiben."""
        for n, datei in self._dateien.items():
            await datei.async_save(self.daten[n])

    async def entfernen(self) -> None:
        """Alles löschen, wenn die Integration entfernt wird."""
        for datei in self._dateien.values():
            await datei.async_remove()

    # Lesen
    def alle(self, sammlung: str) -> list[dict[str, Any]]:
        """Alle Dokumente mit ihrer Kennung."""
        return [{**d, "id": i} for i, d in self.daten[sammlung].items()]

    def hole(self, sammlung: str, kennung: str) -> dict[str, Any] | None:
        """Ein Dokument mit seiner Kennung."""
        d = self.daten[sammlung].get(kennung)
        return None if d is None else {**d, "id": kennung}

    def einstellung(self, kennung: str) -> dict[str, Any]:
        """Dokument aus settings, leer wenn es fehlt."""
        return dict(self.daten["settings"].get(kennung) or {})

    # Schreiben
    def _pruefe(self, sammlung: str, kennung: str) -> None:
        if sammlung not in self.daten or not KENNUNG.match(kennung):
            raise SpeicherFehler("invalid_argument", "Unbekannter Speicherort")

    @callback
    def setze(self, sammlung: str, kennung: str, daten: dict[str, Any]) -> None:
        """Dokument anlegen oder ersetzen."""
        self._pruefe(sammlung, kennung)
        d = {k: v for k, v in daten.items() if k != "id"}
        if len(json_bytes(d)) > MAX_DOKUMENT:
            raise SpeicherFehler("quota_exceeded", "Eintrag zu groß")
        if kennung not in self.daten[sammlung] and len(self.daten[sammlung]) >= MAX_ANZAHL:
            raise SpeicherFehler("quota_exceeded", "Zu viele Einträge")
        self.daten[sammlung][kennung] = d
        self._melde(sammlung, {"neu": {kennung: d}})

    @callback
    def aendere(self, sammlung: str, kennung: str, felder: dict[str, Any]) -> None:
        """Einzelne Felder ändern."""
        self._pruefe(sammlung, kennung)
        alt = self.daten[sammlung].get(kennung)
        if alt is None:
            raise SpeicherFehler("not_found", "Eintrag nicht vorhanden")
        self.setze(sammlung, kennung, {**alt, **felder})

    @callback
    def neu(self, sammlung: str, daten: dict[str, Any]) -> str:
        """Dokument mit neuer Kennung anlegen."""
        kennung = neue_id()
        self.setze(sammlung, kennung, daten)
        return kennung

    @callback
    def loesche(self, sammlung: str, kennung: str) -> bool:
        """Dokument löschen."""
        self._pruefe(sammlung, kennung)
        if self.daten[sammlung].pop(kennung, None) is None:
            return False
        self._melde(sammlung, {"weg": [kennung]})
        return True

    @callback
    def ersetze(self, sammlung: str, dokumente: dict[str, dict[str, Any]], leeren: bool) -> None:
        """Viele Dokumente auf einmal übernehmen."""
        for i, d in dokumente.items():
            self._pruefe(sammlung, i)
            if not isinstance(d, dict):
                raise SpeicherFehler("invalid_argument", "Kein Dokument")
        neu = {i: {k: v for k, v in d.items() if k != "id"} for i, d in dokumente.items()}
        self.daten[sammlung] = neu if leeren else {**self.daten[sammlung], **neu}
        self._melde(sammlung, {"alle": self.daten[sammlung]})

    @callback
    def _melde(self, sammlung: str, was: dict[str, Any]) -> None:
        self._dateien[sammlung].async_delay_save(lambda: self.daten[sammlung], 2)
        for h in list(self._hoerer[sammlung]):
            h(was)

    @callback
    def beobachte(self, sammlung: str, hoerer: Callable[[dict[str, Any]], None]) -> Callable[[], None]:
        """Bei jeder Änderung Bescheid geben."""
        self._hoerer[sammlung].add(hoerer)
        return lambda: self._hoerer[sammlung].discard(hoerer)

    # Fotos
    def _bild_schreiben(self, kennung: str, daten: bytes) -> None:
        self.ordner.mkdir(parents=True, exist_ok=True)
        if sum(f.stat().st_size for f in self.ordner.iterdir()) + len(daten) > MAX_BILDER:
            raise SpeicherFehler("quota_exceeded", "Der Speicher für Fotos ist voll")
        (self.ordner / kennung).write_bytes(daten)

    async def bild_speichern(self, daten: bytes, kennung: str | None = None) -> str:
        """Foto ablegen und Kennung liefern."""
        if bildart(daten) is None:
            raise SpeicherFehler("image_rejected", "Kein Bild")
        kennung = kennung or neue_id(24)
        if not BILD_ID.match(kennung):
            raise SpeicherFehler("invalid_argument", "Ungültige Kennung")
        await self.hass.async_add_executor_job(self._bild_schreiben, kennung, daten)
        return kennung

    async def bild_lesen(self, kennung: str) -> bytes | None:
        """Foto lesen."""
        if not BILD_ID.match(kennung):
            return None

        def lies() -> bytes | None:
            p = self.ordner / kennung
            return p.read_bytes() if p.is_file() else None

        return await self.hass.async_add_executor_job(lies)

    async def aufraeumen(self) -> int:
        """Fotos löschen, auf die seit zwei Tagen kein Eintrag mehr zeigt."""
        gebraucht: set[str] = set()

        def sammle(x: Any) -> None:
            if isinstance(x, str):
                gebraucht.add(x)
            elif isinstance(x, dict):
                for y in x.values():
                    sammle(y)
            elif isinstance(x, list):
                for y in x:
                    sammle(y)

        sammle(self.daten)

        def weg() -> int:
            n = 0
            for f in self.ordner.iterdir():
                if f.is_file() and f.name not in gebraucht and f.stat().st_mtime < time.time() - 2 * 86400:
                    f.unlink()
                    n += 1
            return n

        return await self.hass.async_add_executor_job(weg)
