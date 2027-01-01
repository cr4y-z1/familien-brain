"""Verbindung der App mit Home Assistant. Alle angemeldeten Benutzer dürfen sie nutzen."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from functools import wraps
from typing import TYPE_CHECKING, Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN, LOGGER, SAMMLUNGEN
from .ki import KIFehler, Werkzeug
from .store import SpeicherFehler

if TYPE_CHECKING:
    from . import Brain

SAMMLUNG = vol.In(SAMMLUNGEN)
P = f"{DOMAIN}/"


def _mit_brain(f: Callable) -> Callable:
    """Brain heraussuchen und Fehler in Meldungen übersetzen."""

    @wraps(f)
    async def innen(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
        b = hass.data.get(DOMAIN)
        if b is None:
            connection.send_error(msg["id"], "nicht_bereit", "Das Familien Brain startet noch")
            return
        try:
            r = f(b, connection, msg)
            if asyncio.iscoroutine(r):
                r = await r
        except SpeicherFehler as e:
            connection.send_error(msg["id"], e.code, str(e))
        except KIFehler as e:
            connection.send_error(msg["id"], e.code, str(e))
        else:
            connection.send_result(msg["id"], r)

    return innen


@websocket_api.websocket_command({vol.Required("type"): P + "info"})
@websocket_api.async_response
@_mit_brain
def ws_info(b: Brain, connection, msg) -> dict[str, Any]:
    """Was eingerichtet ist."""
    return b.info()


@websocket_api.websocket_command({vol.Required("type"): P + "subscribe", vol.Required("sammlung"): SAMMLUNG})
@websocket_api.async_response
@_mit_brain
def ws_subscribe(b: Brain, connection, msg) -> None:
    """Sammlung beobachten: erst alles, dann Änderungen."""

    @callback
    def melde(was: dict[str, Any]) -> None:
        connection.send_message(websocket_api.event_message(msg["id"], was))

    connection.subscriptions[msg["id"]] = b.speicher.beobachte(msg["sammlung"], melde)
    melde({"alle": b.speicher.daten[msg["sammlung"]]})


@websocket_api.websocket_command({vol.Required("type"): P + "set", vol.Required("sammlung"): SAMMLUNG, vol.Required("kennung"): str, vol.Required("daten"): dict})
@websocket_api.async_response
@_mit_brain
def ws_set(b: Brain, connection, msg) -> None:
    """Dokument schreiben."""
    b.speicher.setze(msg["sammlung"], msg["kennung"], msg["daten"])


@websocket_api.websocket_command({vol.Required("type"): P + "update", vol.Required("sammlung"): SAMMLUNG, vol.Required("kennung"): str, vol.Required("daten"): dict})
@websocket_api.async_response
@_mit_brain
def ws_update(b: Brain, connection, msg) -> None:
    """Felder ändern."""
    b.speicher.aendere(msg["sammlung"], msg["kennung"], msg["daten"])


@websocket_api.websocket_command({vol.Required("type"): P + "delete", vol.Required("sammlung"): SAMMLUNG, vol.Required("kennung"): str})
@websocket_api.async_response
@_mit_brain
def ws_delete(b: Brain, connection, msg) -> None:
    """Dokument löschen."""
    b.speicher.loesche(msg["sammlung"], msg["kennung"])


@websocket_api.websocket_command({vol.Required("type"): P + "add", vol.Required("sammlung"): SAMMLUNG, vol.Required("daten"): dict})
@websocket_api.async_response
@_mit_brain
def ws_add(b: Brain, connection, msg) -> dict[str, str]:
    """Dokument anlegen."""
    return {"id": b.speicher.neu(msg["sammlung"], msg["daten"])}


@websocket_api.websocket_command({vol.Required("type"): P + "aufgabe", vol.Required("name"): str, vol.Optional("warten", default=True): bool})
@websocket_api.async_response
@_mit_brain
async def ws_aufgabe(b: Brain, connection, msg) -> Any:
    """Eine Aufgabe anstoßen und auf Wunsch ihr Ergebnis abwarten."""
    from .aufgaben import AufgabeFehler  # noqa: PLC0415

    try:
        lauf = b.aufgaben.starte(msg["name"])
        return await asyncio.shield(lauf) if msg["warten"] else None
    except AufgabeFehler as e:
        raise KIFehler(e.code, str(e)) from e


@websocket_api.websocket_command({
    vol.Required("type"): P + "termin", vol.Required("kalender"): str, vol.Required("uid"): str, vol.Optional("rid", default=""): str, vol.Optional("umfang", default="nur"): vol.In(["nur", "ab"]),
    vol.Required("tag"): str, vol.Optional("felder"): dict,
})
@websocket_api.async_response
@_mit_brain
async def ws_termin(b: Brain, connection, msg) -> None:
    """Bestehenden Termin ändern, ohne felder löschen."""
    from .ha_termin import bearbeiten  # noqa: PLC0415
    from .hilfen import AufgabeFehler  # noqa: PLC0415

    try:
        await bearbeiten(b, msg["kalender"], msg["uid"], msg["rid"], msg["umfang"], msg["tag"], msg.get("felder"))
    except AufgabeFehler as e:
        raise KIFehler("termin", str(e)) from e


@websocket_api.websocket_command({vol.Required("type"): P + "diktat", vol.Required("kennung"): vol.All(str, vol.Length(min=8, max=80))})
@websocket_api.async_response
@_mit_brain
def ws_diktat(b: Brain, connection, msg) -> None:
    """Auf Text aus der Spracheingabe der Home-Assistant-App warten."""
    if b.diktat is None:
        raise KIFehler("nicht_da", "Home Assistant hat keinen Sprachassistenten")
    connection.subscriptions[msg["id"]] = b.diktat.warte(connection.user.id, msg["kennung"], lambda x: connection.send_message(websocket_api.event_message(msg["id"], x)))


@websocket_api.websocket_command(
    {
        vol.Required("type"): P + "ki",
        vol.Required("lauf"): vol.All(str, vol.Length(min=8, max=80)),
        vol.Required("nachrichten"): [{vol.Required("role"): vol.In(["user", "assistant"]), vol.Required("content"): str}],
        vol.Optional("werkzeuge", default=[]): [{vol.Required("name"): str, vol.Required("description"): str, vol.Required("schema"): dict}],
        vol.Optional("bilder", default=[]): [str],
        vol.Optional("netz", default=False): bool,
    }
)
@callback
def ws_ki(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Anfrage an die KI. Text kommt laufend, Werkzeuge führt die Seite aus."""
    b: Brain | None = hass.data.get(DOMAIN)
    ki = b and b.ki
    if b is None or ki is None:
        connection.send_error(msg["id"], "not_granted", "Es ist keine KI eingerichtet")
        return
    wartet: dict[str, asyncio.Future] = {}
    nr = 0

    def melde(x: dict[str, Any]) -> None:
        connection.send_message(websocket_api.event_message(msg["id"], x))

    async def ausfuehren(name: str, eingabe: dict[str, Any]) -> tuple[str, bool]:
        nonlocal nr
        nr += 1
        ruf = f"{nr}"
        wartet[ruf] = hass.loop.create_future()
        melde({"art": "werkzeug", "ruf": ruf, "name": name, "eingabe": eingabe})
        try:
            async with asyncio.timeout(600):
                return await wartet[ruf]
        finally:
            wartet.pop(ruf, None)

    async def arbeite() -> None:
        try:
            a = await ki.frage(
                msg["nachrichten"],
                bilder=[b.nimm_ki_bild(i) for i in msg["bilder"]],
                werkzeuge=[Werkzeug(w["name"], w["description"], w["schema"]) for w in msg["werkzeuge"]],
                ausfuehren=ausfuehren,
                netz=msg["netz"],
                mitlesen=lambda t, neu: melde({"art": "text", "delta": t, "neu": neu}),
            )
            melde({"art": "fertig", "text": a.text, "gekuerzt": a.gekuerzt, "quellen": a.quellen[:30]})
        except KIFehler as e:
            melde({"art": "fehler", "code": e.code, "text": str(e)})
        except Exception:  # noqa: BLE001
            LOGGER.exception("Anfrage an die KI")
            melde({"art": "fehler", "code": "upstream_error", "text": ""})
        finally:
            b.laeufe.pop(msg["lauf"], None)

    b.laeufe[msg["lauf"]] = wartet
    aufgabe = b.entry.async_create_background_task(hass, arbeite(), "familien_brain_ki")
    connection.subscriptions[msg["id"]] = aufgabe.cancel
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {vol.Required("type"): P + "ki_werkzeug", vol.Required("lauf"): str, vol.Required("ruf"): str, vol.Required("ergebnis"): str, vol.Optional("fehler", default=False): bool}
)
@websocket_api.async_response
@_mit_brain
def ws_ki_werkzeug(b: Brain, connection, msg) -> None:
    """Ergebnis eines Werkzeugs aus der Seite."""
    f = (b.laeufe.get(msg["lauf"]) or {}).get(msg["ruf"])
    if f and not f.done():
        f.set_result((msg["ergebnis"][:200_000], msg["fehler"]))


@callback
def einrichten(hass: HomeAssistant) -> None:
    """Befehle anmelden."""
    for f in (ws_info, ws_subscribe, ws_set, ws_update, ws_delete, ws_add, ws_aufgabe, ws_termin, ws_diktat, ws_ki, ws_ki_werkzeug):
        websocket_api.async_register_command(hass, f)
