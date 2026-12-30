"""Familien Brain: der Familienassistent als Seite in Home Assistant."""

from __future__ import annotations

import asyncio
from pathlib import Path
import secrets
import time
from typing import Any

import voluptuous as vol

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from . import ha_kalender, http, websocket
from .aufgaben import Aufgaben
from .const import CHATGPT_KONTO, DOMAIN, KETTEN, LAEDEN, LOGGER, PANEL, TITEL
from .ha_listen import Listen
from .ha_wahl import auswahl, beschreibe, ziel
from .hilfen import AufgabeFehler
from .ki import KI, KIFehler, ki_fuer
from .konto import konten
from .store import Speicher, neue_id

PLATFORMS = [Platform.BUTTON, Platform.SENSOR, Platform.TODO]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
KI_SAETZE = {
    "not_granted": "Der KI-Zugang wurde abgelehnt. Prüfe den Zugang in den Einstellungen der Integration.",
    "rate_limited": "Die KI hat gerade ein Limit erreicht oder das Guthaben ist aufgebraucht. Versuch es später noch einmal.",
    "refusal": "Die KI wollte darauf nicht antworten.",
    "invalid_json": "Die Antwort der KI war nicht lesbar. Versuch es noch einmal.",
    "image_rejected": "Die KI konnte das Bild nicht lesen.",
}


class Brain:
    """Alles, was zu einer eingerichteten Familie gehört."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, version: str) -> None:
        """Teile zusammensetzen."""
        self.hass = hass
        self.entry = entry
        self.version = version
        # Beides überlebt das Neuladen nach geänderten Einstellungen, damit offene Seiten verbunden bleiben
        self.speicher, self.schluessel = hass.data.setdefault(f"{DOMAIN}_dauerhaft", (Speicher(hass), secrets.token_urlsafe(24)))
        o = entry.options.get("ki") or {}
        # Bei der Anmeldung mit dem ChatGPT-Konto gilt jedes Konto nur für die Benutzer der Person, der es gehört. Das erste übernimmt die Aufgaben im Hintergrund
        self.persoenlich = {n: k for x in reversed(o.get("konten") or []) for k in [ki_fuer(hass, {**x, "anbieter": CHATGPT_KONTO, "adresse": o.get("adresse")})] for n in x["nutzer"]} if o.get("anbieter") == CHATGPT_KONTO else None
        self.ki = ki_fuer(hass, {**o, **(o["konten"][0] if o.get("konten") else {})})
        self.laeufe: dict[str, dict[str, Any]] = {}
        self._ki_bilder: dict[str, tuple[float, str, bytes]] = {}
        self.aufgaben = Aufgaben(self)
        self.kalender = auswahl(hass, entry, "calendar")
        self.kalender_schloss = asyncio.Lock()
        self.listen = Listen(self)

    def laeden(self) -> list[dict[str, Any]]:
        """Eingerichtete Läden, sonst die üblichen."""
        liste = self.entry.options.get("laeden") or [{"id": k, "name": KETTEN[k]["kurz"], "kette": k} for k in LAEDEN]
        out = []
        for l in liste:
            k = KETTEN.get(l.get("kette"), KETTEN["andere"])
            out.append({"kurz": l["name"] if l.get("kette") == "andere" else k["kurz"], "app": k.get("app", ""), "suche": k.get("suche", ""), "pdf": "", **{a: b for a, b in l.items() if b}, "url": l.get("url") or k["url"]})
        # Zwei Märkte derselben Kette brauchen unterscheidbare Kurznamen
        for l in out:
            if sum(x["kurz"] == l["kurz"] for x in out) > 1:
                l["kurz"] = l["name"]
        return out

    @callback
    def ziel(self, art: str) -> str:
        """Kalender oder Liste für Neues, leer wenn erst jemand wählen muss."""
        return ziel(self.hass, self.entry, art, self.kalender if art == "calendar" else self.listen.listen)

    @callback
    def vorgaben(self) -> None:
        """Was die Seite aus den Einstellungen wissen muss, in den Speicher legen."""
        o = self.entry.options
        k = o.get("kalender") or {}
        alt = self.speicher.einstellung("kalender")
        direkt = bool(k) and not self.kalender
        neu = {"schreib": k.get("schreiben") or "" if direkt else "", "apple": direkt, "ha": beschreibe(self.hass, self.kalender, alt.get("ha")), "neu": self.ziel("calendar")}
        if alt != neu:
            self.speicher.setze("settings", "kalender", neu)
        ha_kalender.putze(self)
        self.listen.vorgabe()

    def ki_von(self, nutzer: str | None) -> KI | None:
        """Die KI für Anfragen eines Benutzers."""
        return self.ki if self.persoenlich is None else self.persoenlich.get(nutzer or "")

    def info(self, nutzer: str | None = None) -> dict[str, Any]:
        """Was die Seite über die Einrichtung wissen muss."""
        o, ki = self.entry.options, self.ki_von(nutzer)
        return {
            "version": self.version, "ki": {"anbieter": ki.name, "modell": ki.modell, "tarif": self.persoenlich is not None} if ki else None, "ki_konto_fehlt": self.ki is not None and ki is None, "laeden": self.laeden(), "post": bool(o.get("post")), "kalender": bool(o.get("kalender") or self.kalender),
            "bericht": bool((o.get("bericht") or {}).get("ziele")), "schluessel": self.schluessel,
        }

    def satz(self, e: KIFehler) -> str:
        """KI-Fehler als Satz für die Familie."""
        return KI_SAETZE.get(e.code, "Die KI antwortet gerade nicht. Versuch es später noch einmal.")

    @callback
    def ki_bild(self, art: str, daten: bytes) -> str:
        """Ein Bild für die nächste Anfrage merken, höchstens zehn Minuten."""
        t = time.monotonic()
        self._ki_bilder = {k: v for k, v in self._ki_bilder.items() if v[0] > t - 600}
        while len(self._ki_bilder) >= 60:
            self._ki_bilder.pop(next(iter(self._ki_bilder)))
        i = neue_id()
        self._ki_bilder[i] = (t, art, daten)
        return i

    @callback
    def nimm_ki_bild(self, i: str) -> tuple[str, bytes]:
        """Gemerktes Bild abholen."""
        if (b := self._ki_bilder.pop(i, None)) is None:
            raise KIFehler("image_rejected", "Das Bild ist nicht mehr da")
        return b[1], b[2]

    async def mitteilen(self, titel: str, text: str) -> int:
        """An die ausgewählten Geräte senden; liefert, bei wie vielen es klappte."""
        n, o = 0, self.entry.options.get("bericht") or {}
        # Ohne Ziel öffnet Antippen nur die Home-Assistant-App. Die Seite direkt zu öffnen, ist auf manchen Geräten gescheitert und deshalb freiwillig
        mehr = {"data": {"url": f"/{PANEL}", "clickAction": f"/{PANEL}"}} if o.get("oeffnen") else {}
        for z in o.get("ziele") or []:
            try:
                if z.startswith("notify."):
                    await self.hass.services.async_call("notify", "send_message", {"title": titel, "message": text}, target={"entity_id": z}, blocking=True)
                else:
                    await self.hass.services.async_call("notify", z, {"title": titel, "message": text, **mehr}, blocking=True)
                n += 1
            except (HomeAssistantError, vol.Invalid) as e:
                LOGGER.warning("Mitteilung an %s: %s", z, e)
        return n


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Was es unabhängig von der Einrichtung gibt."""
    websocket.einrichten(hass)
    for v in (http.BildHochladen, http.BildZeigen, http.KIBild, http.Sicherung):
        hass.http.register_view(v)
    version = str((await async_get_integration(hass, DOMAIN)).version)
    ordner = Path(__file__).parent
    await hass.http.async_register_static_paths(
        [StaticPathConfig(f"/{DOMAIN}_app/{version}", str(ordner / "frontend"), True), StaticPathConfig(f"/{DOMAIN}_panel/{version}", str(ordner / "panel"), True)]
    )

    async def aufgabe(call: ServiceCall) -> dict[str, Any] | None:
        b: Brain | None = hass.data.get(DOMAIN)
        if b is None:
            raise ServiceValidationError("Das Familien Brain ist nicht eingerichtet.")
        try:
            r = await b.aufgaben.starte(call.data["aufgabe"])
        except AufgabeFehler as e:
            raise HomeAssistantError(str(e)) from e
        return r if call.return_response and isinstance(r, dict) else {} if call.return_response else None

    hass.services.async_register(
        DOMAIN, "aufgabe_starten", aufgabe, vol.Schema({vol.Required("aufgabe"): vol.In(["kalender", "post", "rezepte", "auftraege", "angebote", "ausfluege", "runde", "bericht"])}), supports_response=SupportsResponse.OPTIONAL
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Familien Brain starten."""
    version = str((await async_get_integration(hass, DOMAIN)).version)
    # Eigener Kalender und eigene To-do-Liste gab es bis 1.2.0
    r = er.async_get(hass)
    for art, alt in (("calendar", "familie"), ("todo", "todos")):
        if e := r.async_get_entity_id(art, DOMAIN, f"{DOMAIN}_{alt}"):
            r.async_remove(e)
    b = Brain(hass, entry, version)
    if not b.speicher.geladen:
        await b.speicher.laden()
    b.vorgaben()
    hass.data[DOMAIN] = b
    entry.async_create_background_task(hass, konten(hass).abgleichen({x["konto"] for x in (entry.options.get("ki") or {}).get("konten") or []}), f"{DOMAIN}_konten")
    if PANEL not in hass.data.get(frontend.DATA_PANELS, {}):
        await panel_custom.async_register_panel(
            hass, frontend_url_path=PANEL, webcomponent_name="familien-brain-panel", sidebar_title=TITEL, sidebar_icon="mdi:home-heart", module_url=f"/{DOMAIN}_panel/{version}/panel.js",
            embed_iframe=False, require_admin=False, config={"app": f"/{DOMAIN}_app/{version}/index.html"},
        )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    b.aufgaben.plane()
    entry.async_on_unload(b.aufgaben.halt)
    b.listen.starte()
    entry.async_on_unload(b.listen.halt)

    @callback
    def neu_waehlen(*_: Any) -> None:
        """Ohne eigene Auswahl kommen neue Kalender und Listen von selbst dazu."""
        if auswahl(hass, entry, "calendar") != b.kalender or auswahl(hass, entry, "todo") != b.listen.listen:
            hass.config_entries.async_schedule_reload(entry.entry_id)

    entry.async_on_unload(hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, neu_waehlen))
    entry.async_on_unload(async_at_started(hass, neu_waehlen))
    entry.async_on_unload(entry.add_update_listener(_neu_laden))
    return True


async def _neu_laden(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Familien Brain anhalten."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    b: Brain = hass.data.pop(DOMAIN)
    await b.speicher.sichern()
    # Beim Neuladen nach geänderten Einstellungen bleibt die Seite stehen, sonst liefe ein Aufruf in diesem Moment ins Leere
    if entry.disabled_by:
        frontend.async_remove_panel(hass, PANEL)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Beim Entfernen auch die Daten löschen; Fotos bleiben im Ordner familien_brain liegen."""
    frontend.async_remove_panel(hass, PANEL, warn_if_unknown=False)
    alt = hass.data.pop(f"{DOMAIN}_dauerhaft", None)
    await (alt[0] if alt else Speicher(hass)).entfernen()
    await konten(hass).entfernen()
