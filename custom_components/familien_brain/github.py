"""Dateien für Rudi und Willi aus einem GitHub-Repository holen, nur lesend. Aufbau der Dateien: AUSTAUSCH.md."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

import aiohttp

from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .hilfen import AufgabeFehler

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

API = "https://api.github.com"
REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}$")
MB = 1_048_576
FORMAT = 1


def lies_repo(s: Any) -> str:
    """„name/repository“ aus Kurzform oder Adresse; leer, wenn es keines ist."""
    r = re.sub(r"^(https?://)?(www\.)?github\.com/", "", str(s or "").strip()).strip("/").removesuffix(".git")
    return r if REPO.match(r) and r.split("/")[1] not in (".", "..") else ""


class GitHub:
    """Ein Repository. Nach stand() kommen alle Dateien aus demselben Commit."""

    def __init__(self, hass: HomeAssistant, o: dict[str, Any]) -> None:
        """o: repo, schluessel, adresse (nur für Tests)."""
        self.hass = hass
        self.repo = o["repo"]
        self._schluessel = o.get("schluessel") or ""
        self._adresse = o.get("adresse") or API
        self._commit = ""

    async def _hole(self, pfad: str, art: str, mb: float = 2) -> bytes:
        kopf = {"Accept": f"application/vnd.github.{art}", "User-Agent": "HomeAssistant", "X-GitHub-Api-Version": "2022-11-28"}
        if self._schluessel:
            kopf["Authorization"] = f"Bearer {self._schluessel}"
        try:
            async with async_get_clientsession(self.hass).get(f"{self._adresse}/repos/{self.repo}{pfad}", headers=kopf, timeout=aiohttp.ClientTimeout(total=120)) as r:
                if r.status == 401:
                    raise AufgabeFehler("GitHub lehnt den Zugangsschlüssel ab. Vielleicht ist er abgelaufen. Trag in den Einstellungen der Integration einen neuen ein.", "zugang", True)
                if r.status == 429 or (r.status == 403 and r.headers.get("X-RateLimit-Remaining") == "0"):
                    raise AufgabeFehler("GitHub nimmt gerade keine weiteren Anfragen an. Versuch es in einer Stunde noch einmal.", "limit")
                if r.status == 403:
                    raise AufgabeFehler("Der Zugangsschlüssel darf die Dateien im Repository nicht lesen. Er braucht das Recht „Contents: Read-only“.", "rechte", True)
                if r.status in (404, 409):
                    raise AufgabeFehler("Das gibt es bei GitHub nicht.", "leer" if r.status == 409 else "fehlt")
                if r.status != 200:
                    raise AufgabeFehler(f"GitHub antwortet mit {r.status}. Versuch es später noch einmal.", "netz")
                teile, n = [], 0
                async for t in r.content.iter_chunked(65536):
                    n += len(t)
                    if n > mb * MB:
                        raise AufgabeFehler("Die Datei bei GitHub ist zu groß.", "form")
                    teile.append(t)
                return b"".join(teile)
        except (aiohttp.ClientError, TimeoutError, OSError) as e:
            raise AufgabeFehler("GitHub ist nicht erreichbar. Versuch es später noch einmal.", "netz") from e

    async def pruefe(self) -> None:
        """Gibt es das Repository, und darf der Schlüssel die Dateien lesen? Leer sein darf es noch."""
        await self._hole("", "raw+json")
        try:
            await self.stand()
        except AufgabeFehler as e:
            if e.code != "leer":
                raise

    async def stand(self) -> None:
        """Den letzten Commit des Hauptzweigs festhalten."""
        self._commit = (await self._hole("/commits/HEAD", "sha")).decode("ascii", "replace").strip()

    async def datei(self, pfad: str, mb: float = 15) -> bytes:
        """Inhalt einer Datei."""
        return await self._hole(f"/contents/{quote(pfad)}?ref={quote(self._commit or 'HEAD')}", "raw+json", mb)

    async def json(self, pfad: str) -> dict[str, Any]:
        """Eine der beiden Datendateien."""
        try:
            if not self._commit:
                await self.stand()
            roh = await self.datei(pfad)
        except AufgabeFehler as e:
            if e.code in ("fehlt", "leer"):
                raise AufgabeFehler(f"Im Repository {self.repo} liegt noch keine {pfad}, oder der Zugangsschlüssel gilt nicht für dieses Repository.", "fehlt") from e
            raise
        try:
            d = await self.hass.async_add_executor_job(json.loads, roh)
        except (ValueError, RecursionError) as e:
            raise AufgabeFehler(f"Die {pfad} bei GitHub ist nicht lesbar.", "form") from e
        if not isinstance(d, dict) or d.get("format") != FORMAT:
            raise AufgabeFehler(f"Die {pfad} bei GitHub hat ein Format, das diese Fassung nicht kennt.", "form")
        return d

    async def ordner(self, pfad: str) -> dict[str, str]:
        """Dateien eines Ordners mit ihrer Prüfsumme; leer, wenn es ihn nicht gibt."""
        try:
            l = json.loads(await self._hole(f"/contents/{quote(pfad)}?ref={quote(self._commit or 'HEAD')}", "json"))
        except AufgabeFehler as e:
            if e.code == "fehlt":
                return {}
            raise
        except ValueError:
            return {}
        return {str(x["path"]): str(x["sha"]) for x in l if isinstance(x, dict) and x.get("type") == "file" and x.get("path") and x.get("sha")} if isinstance(l, list) else {}
