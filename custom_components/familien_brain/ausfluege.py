"""Willis Ideen: übernimmt ausfluege.json aus dem GitHub-Repository, ohne KI (Aufbau: AUSTAUSCH.md); dazu die Wettervorhersage aus Home Assistant."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import LOGGER
from .eintraege import idee
from .hilfen import AufgabeFehler, arr, heute, ist_tag, ms, norm

if TYPE_CHECKING:
    from . import Brain
    from .github import GitHub

DATEI = "ausfluege.json"
ID = re.compile(r"^[a-z0-9_-]{1,80}$")
# Diese Felder gehören der Familie
EIGEN = ("stand", "plan", "log", "at", "by", "monate", "geprueft")


async def wetter(b: Brain) -> None:
    """Vorhersage für Willi und Frieda ablegen: settings/ausfluege_wetter."""
    e = (b.entry.options.get("bericht") or {}).get("wetter")
    if not e or not b.hass.services.has_service("weather", "get_forecasts"):
        return
    try:
        r = await b.hass.services.async_call("weather", "get_forecasts", {"type": "daily"}, target={"entity_id": e}, blocking=True, return_response=True)
    except HomeAssistantError as x:
        LOGGER.info("Wetter: %s", x)
        return
    tage = {}
    for f in ((r or {}).get(e) or {}).get("forecast") or []:
        d = dt_util.parse_datetime(str(f.get("datetime") or ""))
        if d and f.get("temperature") is not None:
            tage[dt_util.as_local(d).date().isoformat()] = {"t": f["temperature"], "r": f.get("precipitation_probability")}
    if tage:
        b.speicher.setze("settings", "ausfluege_wetter", {"stand": heute(), "tage": tage})


def _unberuehrt(x: dict[str, Any]) -> bool:
    return not x.get("plan") and not arr(x.get("log")) and not x.get("stand")


async def holen(b: Brain, g: GitHub) -> dict[str, Any]:
    """ausfluege.json übernehmen. Was die Familie zu einer Idee eingetragen hat, bleibt immer stehen."""
    s = b.speicher
    await wetter(b)
    try:
        d = await g.json(DATEI)
        stand = str(d.get("stand") or "")[:10]
        stand = stand if ist_tag(stand) else heute()
        ideen: dict[str, dict[str, Any]] = {}
        for x in arr(d.get("ideen"))[:300]:
            if isinstance(x, dict) and ID.match(str(x.get("id") or "")) and (i := idee(x, "willi"))["title"] and i["url"]:
                ideen.setdefault("w_" + x["id"].removeprefix("w_"), i)
        if not ideen:
            raise AufgabeFehler(f"In der {DATEI} bei GitHub steht keine lesbare Idee. Willi bleibt beim alten Stand.", "form")
    except AufgabeFehler as e:
        s.setze("settings", "ausfluege_suche", {**s.einstellung("ausfluege_suche"), "fehler": str(e)})
        raise
    titel = {norm(x.get("title")): x for x in s.alle("outings")}
    neu, behalten = [], set()
    for k, i in ideen.items():
        # Denselben Titel gibt es schon unter anderer Kennung: eigene Ideen der Familie gehen vor, Willis alte Funde bekommen die frischen Angaben
        alt = s.hole("outings", k) or titel.get(norm(i["title"]))
        if alt:
            if alt.get("by") != "willi" or alt["id"] in behalten:
                continue
            behalten.add(alt["id"])
            frisch = {n: v for n, v in i.items() if n not in EIGEN}
            if any(alt.get(n) != v for n, v in frisch.items()):
                s.aendere("outings", alt["id"], frisch)
        elif not i["ende"] or i["ende"] >= heute():
            s.setze("outings", k, {**i, "geprueft": stand})
            behalten.add(k)
            neu.append(i["title"])
    for x in s.alle("outings"):
        if x.get("by") == "willi" and _unberuehrt(x) and ((x["id"].startswith("w_") and x["id"] not in behalten) or (x.get("ende") and x["ende"] < heute())):
            s.loesche("outings", x["id"])
    s.setze("settings", "ausfluege_suche", {"at": ms(), "neu": len(neu), "stand": stand, "fehler": ""})
    return {"text": f"Willi hat {len(neu)} neue Ideen mitgebracht." if len(neu) > 1 else "Willi hat eine neue Idee mitgebracht." if neu else "Bei Willi ist nichts Neues dabei.", "neu": neu}
