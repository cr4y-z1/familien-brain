"""Rudis Angebote: übernimmt angebote.json aus dem GitHub-Repository nach angebote/{laden}, ohne KI. Aufbau: AUSTAUSCH.md.

Die Datei ist der vollständige Stand. Was nicht mehr darin steht, verschwindet hier; ist sie nicht lesbar, bleibt alles, wie es ist.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from homeassistant.helpers.json import json_bytes

from .const import KETTEN, LOGGER
from .hilfen import AufgabeFehler, arr, heute, ist_tag, lang, ms, text, zahl
from .store import MAX_DOKUMENT, SpeicherFehler

if TYPE_CHECKING:
    from . import Brain
    from .github import GitHub

DATEI = "angebote.json"
LADEN_ID = re.compile(r"^[a-z0-9_]{1,40}$")
BOGEN = re.compile(r"^bilder/[\w-]{1,80}(\.\w{1,5})?$")


def _url(u: Any) -> str:
    u = str(u or "").strip()
    return u if len(u) <= 400 and re.fullmatch(r"https://[^\s\"'<>]+", u) else ""


def _tag(k: Any) -> str:
    return k if ist_tag(k) else ""


def _woerter(l: Any, n: int, hoch: int) -> list[str]:
    return [w for w in (text(w, n).lower() for w in arr(l)) if w][:hoch]


def anreichern(liste: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Läden um das ergänzen, was die Seite zur Kette wissen muss."""
    out = []
    for l in liste:
        k = KETTEN.get(l.get("kette"), KETTEN["andere"])
        out.append({"id": l["id"], "name": l["name"], "kette": l.get("kette") or "andere", "kurz": l.get("kurz") or (l["name"] if k is KETTEN["andere"] else k["kurz"]), "app": l.get("app") or k.get("app", ""), "suche": k.get("suche", ""), "url": l.get("url") or k["url"]})
    # Zwei Märkte derselben Kette brauchen unterscheidbare Kurznamen
    doppelt = {l["kurz"] for l in out if sum(x["kurz"] == l["kurz"] for x in out) > 1}
    return [{**l, "kurz": l["name"]} if l["kurz"] in doppelt else l for l in out]


def _laeden(roh: Any) -> list[dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for l in arr(roh)[:40]:
        if isinstance(l, dict) and LADEN_ID.match(str(l.get("id") or "")) and text(l.get("name"), 60):
            out.setdefault(l["id"], {"id": l["id"], "name": text(l["name"], 60), "kette": l["kette"] if str(l.get("kette")) in KETTEN else "andere", "kurz": text(l.get("kurz"), 30), "app": text(l.get("app"), 30), "url": _url(l.get("url"))})
    return list(out.values())


def _artikel(x: Any) -> dict[str, Any] | None:
    if not isinstance(x, dict):
        return None
    p, a = zahl(x.get("p"), 9999) or None, zahl(x.get("a"), 9999) or None
    if not (n := text(x.get("n"), 140)) or (p is None and a is None):
        return None
    y: dict[str, Any] = {"n": n, "m": text(x.get("m"), 30), "p": p, "a": a}
    if g := zahl(x.get("g"), 9999):
        y.update({"g": g, **({"ge": "l"} if x.get("ge") == "l" else {})})
    y.update({f: x[f] for f in ("ab", "bis") if _tag(x.get(f))})
    # Ohne Sorte ordnet die Seite selbst zu; eine leere heißt: passt zu keiner
    if isinstance(x.get("k"), str) and len(x["k"]) <= 40:
        y["k"] = x["k"]
    if x.get("t") is True:
        y["t"] = True
    if u := _url(x.get("u")):
        y["u"] = u
    if isinstance(x.get("f"), int) and not isinstance(x["f"], bool) and 0 <= x["f"] < 5000:
        y.update({"f": x["f"], **({"fq": text(x["fq"], 60)} if x.get("fq") else {})})
    return y


def _coupon(c: Any, stand: str) -> dict[str, Any] | None:
    if not isinstance(c, dict) or not (n := text(c.get("n"), 100)):
        return None
    return {"n": n, "v": text(c.get("v"), 40), "marke": text(c.get("marke"), 40), "k": _woerter(c.get("k"), 40, 20), "w": _woerter(c.get("w"), 40, 8), "alles": c.get("alles") is True, "bed": text(c.get("bed"), 120), "ab": _tag(c.get("ab")), "bis": _tag(c.get("bis")), "u": _url(c.get("u")), "stand": _tag(c.get("stand")) or stand}


def _bogen(b: Any) -> dict[str, Any] | None:
    if not isinstance(b, dict) or not BOGEN.match(str(b.get("datei") or "")):
        return None
    sp, ze = int(zahl(b.get("sp"), 100)), int(zahl(b.get("ze"), 500))
    return {"datei": b["datei"], "sp": sp, "ze": ze} if sp and ze else None


def lies(d: dict[str, Any], tag: str) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Läden und Dokumente aus der Datei, gesäubert. tag gilt, wenn kein Stand genannt ist."""
    laeden, docs = _laeden(d.get("laeden")), {}
    ids = {l["id"] for l in laeden}
    for kennung, x in (d.get("angebote") or {}).items() if isinstance(d.get("angebote"), dict) else ():
        m = re.fullmatch(r"prospekt_(.+)_(\d{4}-\d\d-\d\d)|foto_(.+)", kennung)
        if not isinstance(x, dict) or not (kennung in ids or (m and (m[1] or m[3]) in ids)) or len(docs) >= 300:
            continue
        stand = _tag(x.get("stand")) or tag
        y = {
            "von": _tag(x.get("von")), "bis": _tag(x.get("bis")), "stand": stand, "umfang": x["umfang"] if x.get("umfang") in ("ganz", "teil", "kein") else "teil", "quelle": _url(x.get("quelle")), "hinweis": text(x.get("hinweis"), 300),
            "items": [i for i in map(_artikel, arr(x.get("items"))[:1500]) if i], "coupons": [c for c in (_coupon(c, stand) for c in arr(x.get("coupons"))[:100]) if c],
        }
        if b := _bogen(x.get("bogen")):
            y["bogen"] = b
        # Mehr als ein Dokument fassen darf, wird gekürzt statt ganz verworfen
        while y["items"] and len(json_bytes(y)) > MAX_DOKUMENT - 1000:
            y.update({"items": y["items"][: len(y["items"]) * 9 // 10], "umfang": "teil"})
        docs[kennung] = y
    return laeden, docs


async def _boegen(b: Brain, g: GitHub, docs: dict[str, dict[str, Any]]) -> None:
    """Fotobögen holen, die es hier noch nicht gibt. Die Kennung folgt aus der Prüfsumme, deshalb kommt jeder nur einmal."""
    if not any("bogen" in d for d in docs.values()):
        return
    da = await g.ordner("bilder")
    for kennung, d in docs.items():
        if not (x := d.pop("bogen", None)):
            continue
        if not re.fullmatch(r"[0-9a-f]{40,64}", sha := da.get(x["datei"], "")):
            LOGGER.info("Angebote %s: Fotobogen fehlt im Repository", kennung)
            continue
        i = f"gh_{sha}"
        try:
            if await b.speicher.bild_lesen(i) is None:
                await b.speicher.bild_speichern(await g.datei(x["datei"]), i)
        except (AufgabeFehler, SpeicherFehler) as e:
            # Ohne Fotos sind die Angebote immer noch brauchbar
            LOGGER.info("Angebote %s: Fotobogen: %s", kennung, e)
            continue
        d["bogen"] = {"id": i, "sp": x["sp"], "ze": x["ze"]}


async def holen(b: Brain, g: GitHub) -> dict[str, Any]:
    """angebote.json übernehmen."""
    s = b.speicher
    try:
        d = await g.json(DATEI)
        stand = _tag(str(d.get("stand") or "")[:10]) or heute()
        laeden, docs = await b.hass.async_add_executor_job(lies, d, stand)
        if not laeden or not docs:
            raise AufgabeFehler(f"In der {DATEI} bei GitHub steht kein lesbares Angebot. Rudi bleibt beim alten Stand.", "form")
        await _boegen(b, g, docs)
    except AufgabeFehler as e:
        s.setze("settings", "angebote_import", {**s.einstellung("angebote_import"), "fehler": str(e)})
        raise
    for k, x in docs.items():
        alt = s.daten["angebote"].get(k) or {}
        if {n: v for n, v in alt.items() if n != "at"} != x:
            s.setze("angebote", k, {**x, "at": ms()})
    for k in [k for k in s.daten["angebote"] if k not in docs]:
        s.loesche("angebote", k)
    s.setze("settings", "angebote_import", {"stand": stand, "laeden": anreichern(laeden), "at": ms(), "fehler": ""})
    n, m = sum(len(x["items"]) for x in docs.values()), len({l["id"] for l in laeden if any(k == l["id"] or k == f"foto_{l['id']}" or k[:-11] == f"prospekt_{l['id']}" for k in docs)})
    return {"text": f"Rudi hat {n} Angebote aus {m} {'Läden' if m != 1 else 'Laden'} übernommen, Stand {lang(stand)}.", "angebote": n, "laeden": [l["name"] for l in laeden]}
