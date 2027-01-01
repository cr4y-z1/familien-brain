"""Die Aufgaben der Mitarbeiter: auf Zuruf, nach Uhrzeit und nach Änderungen im Kalender."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import random
import re
from typing import TYPE_CHECKING, Any

from homeassistant.core import callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_change, async_track_time_interval

from . import angebote, ausfluege, bericht, caldav, ha_kalender, post, rezepte, runde
from .const import DOMAIN, LOGGER, TITEL, ZEITEN
from .github import GitHub
from .hilfen import AufgabeFehler
from .ki import KIFehler
from .netz import NetzFehler

if TYPE_CHECKING:
    from . import Brain

BRAUCHT_KI = {"post", "rezepte", "auftraege", "runde"}
VON_GITHUB = {"abruf", "angebote", "ausfluege"}
UHR = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def lies_zeiten(s: str) -> list[tuple[int, int]] | None:
    """„05:02, 17:02“ lesen; None, wenn etwas nicht stimmt."""
    out = []
    for t in (t.strip() for t in str(s or "").split(",")):
        if t:
            if not (m := UHR.match(t)):
                return None
            out.append((int(m[1]), int(m[2])))
    return out


class Aufgaben:
    """Startet jede Aufgabe höchstens einmal zur gleichen Zeit."""

    def __init__(self, b: Brain) -> None:
        """Aufgaben anlegen."""
        self.b = b
        self._laeuft: dict[str, asyncio.Task] = {}
        self._nochmal: set[str] = set()
        self._team = asyncio.Lock()
        self._ab: list[Any] = []
        self._kalender_ab: Any = None
        self._ha_ab: Any = None
        self._f = {
            "kalender": self._kalender, "ha_kalender": lambda: ha_kalender.abgleichen(b), "post": lambda: post.abrufen(b), "rezepte": lambda: rezepte.abarbeiten(b), "auftraege": self._auftraege, "abruf": self._abruf, "angebote": lambda: angebote.holen(b, self._github()),
            "ausfluege": lambda: ausfluege.holen(b, self._github()), "runde": self._runde, "bericht": self._bericht, "aufraeumen": self._aufraeumen,
        }

    @property
    def namen(self) -> list[str]:
        """Alle Aufgaben."""
        return list(self._f)

    def bereit(self, name: str) -> str:
        """Was für eine Aufgabe noch fehlt; leer heißt: kann loslegen."""
        o = self.b.entry.options
        if (name == "kalender" and not o.get("kalender") and not self.b.kalender) or (name == "ha_kalender" and not self.b.kalender):
            return "In Home Assistant ist noch kein Kalender ausgewählt. Das geht in den Einstellungen der Integration."
        if name == "post" and not o.get("post"):
            return "Es ist noch kein Postfach verbunden. Das geht in den Einstellungen der Integration."
        if name in VON_GITHUB and not o.get("github"):
            return "Rudi und Willi holen ihre Daten aus einem GitHub-Repository. Trag es in den Einstellungen der Integration ein."
        if name in BRAUCHT_KI and self.b.ki is None:
            return "Dafür braucht das Familien Brain eine KI. Trag sie in den Einstellungen der Integration ein."
        return ""

    @callback
    def starte(self, name: str) -> asyncio.Task:
        """Aufgabe anstoßen. Läuft sie schon, kommt die laufende zurück."""
        if name not in self._f:
            raise AufgabeFehler("Diese Aufgabe gibt es nicht.", "bad_request")
        if fehlt := self.bereit(name):
            raise AufgabeFehler(fehlt, "claude_unavailable")
        if (t := self._laeuft.get(name)) and not t.done():
            # Was seit dem Start dazukam, nimmt ein zweiter Durchgang mit
            if name in ("kalender", "ha_kalender", "rezepte", "auftraege"):
                self._nochmal.add(name)
            return t
        t = self.b.entry.async_create_background_task(self.b.hass, self._lauf(name), f"{DOMAIN}_{name}")
        t.add_done_callback(lambda t: None if t.cancelled() else t.exception())
        self._laeuft[name] = t
        return t

    async def _lauf(self, name: str) -> Any:
        try:
            while True:
                self._nochmal.discard(name)
                r = await self._f[name]()
                if name not in self._nochmal:
                    break
            ir.async_delete_issue(self.b.hass, DOMAIN, "zugang_github" if name in VON_GITHUB else f"zugang_{name}")
            ir.async_delete_issue(self.b.hass, DOMAIN, "zugang_ki")
            return r
        except (AufgabeFehler, KIFehler, NetzFehler, caldav.KalenderFehler) as e:
            LOGGER.warning("%s: %s", name, e)
            if getattr(e, "zugang", False):
                self._hinweis("zugang_github" if name in VON_GITHUB else f"zugang_{name}", "zugang", {"was": {"kalender": "Kalender", "post": "Postfach"}.get(name, "GitHub" if name in VON_GITHUB else name)})
            grund = e if isinstance(e, KIFehler) else e.__cause__
            if isinstance(grund, KIFehler) and grund.code == "not_granted":
                self._hinweis("zugang_ki", "zugang", {"was": "KI"})
            if isinstance(e, AufgabeFehler):
                raise
            raise AufgabeFehler(self.b.satz(e) if isinstance(e, KIFehler) else str(e), getattr(e, "code", "aufgabe")) from e
        except Exception as e:
            LOGGER.exception("Aufgabe %s", name)
            raise AufgabeFehler("Das hat nicht geklappt. Einzelheiten stehen im Protokoll von Home Assistant.") from e

    def _hinweis(self, kennung: str, text: str, platz: dict[str, str]) -> None:
        ir.async_create_issue(self.b.hass, DOMAIN, kennung, is_fixable=False, severity=ir.IssueSeverity.ERROR, translation_key=text, translation_placeholders=platz)

    async def _kalender(self) -> dict[str, Any]:
        o, erg = self.b.entry.options, {"neu": 0, "geaendert": 0, "geloescht": 0, "hinweise": [], "nicht_gefunden": []}
        # Die direkte Verbindung zu Apple gilt nur ohne Kalender aus Home Assistant, sonst stünde alles doppelt da
        if not self.b.kalender:
            return await caldav.abgleichen(self.b.hass, self.b.speicher, o["kalender"])
        return {**erg, **await ha_kalender.abgleichen(self.b)}

    def _github(self) -> GitHub:
        return GitHub(self.b.hass, self.b.entry.options["github"])

    async def _abruf(self) -> dict[str, Any]:
        """Beide Dateien holen. Fehlt eine, kommt die andere trotzdem an."""
        g, saetze, fehler = self._github(), [], []
        for teil in (angebote, ausfluege):
            try:
                saetze.append((await teil.holen(self.b, g))["text"])
            except AufgabeFehler as e:
                # Ohne Zugang braucht es keinen zweiten Versuch
                if e.zugang:
                    raise
                fehler.append(e)
        if not saetze:
            raise fehler[0]
        for e in fehler:
            LOGGER.warning("abruf: %s", e)
        return {"text": " ".join([*saetze, *map(str, fehler)])}

    async def _aufraeumen(self) -> int:
        return await self.b.speicher.aufraeumen()

    async def _auftraege(self) -> dict[str, Any]:
        async with self._team:
            return await runde.auftraege(self.b)

    async def _runde(self) -> dict[str, Any]:
        async with self._team:
            return await runde.runde(self.b)

    async def _bericht(self) -> dict[str, Any]:
        await ausfluege.wetter(self.b)
        t = bericht.bericht(self.b.speicher)
        voll = re.sub(r"\*([^*\n]+)\*", r"\1", t)
        n = await self.b.mitteilen(TITEL, bericht.kurzfassung(self.b.speicher) + "\n\n" + voll)
        return {"text": f"Der Morgenbericht ging an {n} Geräte." if n != 1 else "Der Morgenbericht ging an ein Gerät.", "bericht": t}

    @callback
    def plane(self) -> None:
        """Feste Zeiten und den Abgleich nach Änderungen einrichten."""
        o = self.b.entry.options.get("zeiten") or {}
        for name in ZEITEN:
            if name == "kalender" and (self.b.kalender or not self.b.entry.options.get("kalender")):
                continue
            for h, m in lies_zeiten(o.get(name, ZEITEN[name])) or []:
                self._ab.append(async_track_time_change(self.b.hass, self._zur_zeit(name), hour=h, minute=m, second=random.randint(0, 50)))
        self._ab.append(async_track_time_change(self.b.hass, self._zur_zeit("aufraeumen"), hour=3, minute=41, second=0))
        self._ab.append(self.b.speicher.beobachte("termine", self._termine_neu))
        if wahl := self.b.kalender:
            self._ab.append(async_track_state_change_event(self.b.hass, wahl, callback(lambda _: self.kalender_bald())))
            self._ab.append(async_track_time_interval(self.b.hass, self._zur_zeit("ha_kalender"), timedelta(minutes=30)))
            self.kalender_bald(3)

    def _zur_zeit(self, name: str):
        @callback
        def los(_: datetime) -> None:
            if name == "bericht" and not (self.b.entry.options.get("bericht") or {}).get("ziele"):
                return
            if not self.bereit(name):
                self.starte(name)

        return los

    @callback
    def _termine_neu(self, was: dict[str, Any]) -> None:
        """Kurz sammeln, dann abgleichen. Die App stößt es nach Änderungen auch selbst an."""
        if self.b.kalender:
            if "weg" not in was:
                self.kalender_bald()
            return
        if not (self.b.entry.options.get("kalender") or {}).get("schreiben"):
            return
        if self._kalender_ab:
            self._kalender_ab()

        @callback
        def los(_: datetime) -> None:
            self._kalender_ab = None
            self.starte("kalender")

        self._kalender_ab = async_call_later(self.b.hass, 20, los)

    @callback
    def kalender_bald(self, nach: float = 10) -> None:
        """Neuer Termin oder ein Kalender hat sich gemeldet: kurz sammeln, dann abgleichen."""
        if self._ha_ab:
            self._ha_ab()

        @callback
        def los(_: datetime) -> None:
            self._ha_ab = None
            self.starte("ha_kalender")

        self._ha_ab = async_call_later(self.b.hass, nach, los)

    @callback
    def halt(self) -> None:
        """Alles abmelden."""
        if self._ha_ab:
            self._ha_ab()
            self._ha_ab = None
        for f in self._ab:
            f()
        self._ab.clear()
        if self._kalender_ab:
            self._kalender_ab()
            self._kalender_ab = None
