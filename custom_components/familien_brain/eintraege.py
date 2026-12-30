"""Einträge bei den einzelnen Mitarbeitern anlegen, gebaut wie in der App."""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlsplit

from .hilfen import arr, heute, ist_tag, ist_uhr, montag, ms, norm, plus, rund, text, zahl
from .kalender import tage
from .store import Speicher

SECT = ("Obst & Gemüse", "Brot & Backwaren", "Fleisch & Wurst", "Kühlregal", "Tiefkühl", "Nudeln, Reis & Konserven", "Gewürze, Öl & Backen", "Süßes & Snacks", "Getränke", "Drogerie & Haushalt", "Sonstiges")
_G = [(re.compile(m, re.I), n) for m, n in (
    (r"pizza.?(teig|set|kit)|selbst.?mach.*pizza", 3),
    (r"sp[uü]lm|waschm|seife|shampoo|klopapier|toilettenp|k[uü]chenrolle|zahn|windel|m[uü]llb|putz|taschent|pflaster", 9),
    (r"saft|wasser|sprudel|cola|bier|wein|limo", 8),
    (r"tk-|tiefk|pizza|eis$", 4),
    (r"brot|br[oö]tchen|toast|croissant|brezel|wrap|tortilla(?!-?chips)", 1),
    (r"milch|joghurt|k[aä]se|butter|sahne|quark|eier", 3),
    (r"wurst|schinken|hack|h[aä]hnchen|fleisch|salami", 2),
    (r"apfel|[aä]pfel|banan|tomate|gurke|salat|paprika|zwiebel|kartoffel|m[oö]hre|beere|traube|mandarin|birne|kiwi|melone|kohlrabi|pfirsich", 0),
    (r"schoko|chips|keks|gummi|waffel|riegel|cracker|rosine", 7),
    (r"nudel|reis|dose|mais|bohnen", 5),
    (r"mehl|zucker|salz|[oö]l$|gew[uü]rz", 6),
)]
SZENEN = ("wald", "tiere", "spielplatz", "wasser", "museum", "theater", "sport", "hof", "fest", "basteln", "schnee", "zuhause", "backen", "buch", "licht", "rad")
STUFEN = ("Leicht", "Mittel", "Schwer")
REZEPT_FORM = '{"title":string,"portions":number,"minutes":number,"prep":number,"cook":number,"level":string,"tags":[string],"ingredients":[{"name":string,"amount":number,"unit":string,"section":string,"pantry":boolean,"group":string}],"steps":[string],"heads":[string],"tips":[string]}. Alles auf Deutsch. name so, wie man es einkauft, ohne Menge und Zubereitung. amount 0, wenn keine Menge genannt ist. unit: g, kg, ml, l, EL, TL, Dose, Packung, Bund, Prise oder leer für Stück. pantry true bei Salz, Pfeffer, Öl, Gewürzen, Zucker und ähnlichem Vorrat. group nur, wenn das Rezept die Zutaten gliedert, sonst leer. steps kurz in eigenen Worten, ein Arbeitsgang je Schritt, mit Zeit und Temperatur. heads gibt jedem Schritt eine Überschrift aus ein bis drei Wörtern. tips nur, wenn welche dastehen. Erfinde nichts; fehlt die Portionszahl, nimm 4. minutes ist die Gesamtzeit, prep die Vorbereitungszeit und cook die Koch- oder Backzeit, jeweils in Minuten und 0, wenn sie nicht dasteht. level ist Leicht, Mittel oder Schwer, leer, wenn nichts dazu dasteht. section genau einer von: ' + " | ".join(SECT)


def bereich(name: str) -> str:
    """Bereich im Supermarkt schätzen."""
    return next((SECT[n] for m, n in _G if m.search(name)), "Sonstiges")


def zettel(s: Speicher, name: str, menge: str = "", von: str = "", ort: str = "", woche: str | None = None) -> str:
    """Artikel auf den Einkaufszettel."""
    name = text(name, 100)
    return "extras/" + s.neu("extras", {"name": name, "qty": text(menge, 30), "section": ort if ort in SECT else bereich(name), "from": von, "done": False, "woche": woche or montag(), "at": ms()})


def todo(s: Speicher, titel: str, faellig: str = "", wer: str = "", **mehr: Any) -> str:
    """To-do anlegen."""
    faellig = faellig if ist_tag(faellig) else ""
    return "todos/" + s.neu("todos", {"title": text(titel), "who": text(wer, 40), "due": faellig, "time": "", "day": int(faellig[8:]) if faellig else 0, "repeat": "", "every": 1, "done": False, "liste": s.einstellung("todo_listen").get("neu") or "", **mehr, "at": ms()})


def termin(s: Speicher, titel: str, tag: str, zeit: str = "", ende: str = "", ort: str = "", **mehr: Any) -> str:
    """Termin anlegen."""
    zeit = zeit if ist_uhr(zeit) else ""
    return "termine/" + s.neu("termine", {"title": text(titel), "date": tag, "time": zeit, "end": ende if zeit and ist_uhr(ende) else "", "until": "", "who": [], "place": text(ort, 120), "repeat": "", "every": 1, "stop": "", "skip": [], "by": "chief", **mehr, "at": ms()})


def kinderaufgabe(s: Speicher, titel: str, tag: str = "", sterne: int = 1) -> str:
    """Einmalige Kinderaufgabe anlegen."""
    return "chores/" + s.neu("chores", {"title": text(titel, 100), "kid": "", "stars": max(1, rund(sterne, 20)), "days": [0, 1, 2, 3, 4, 5, 6], "when": "", "once": True, "date": tag if ist_tag(tag) else heute(), "pic": "", "at": ms()})


def idee(x: dict[str, Any], von: str) -> dict[str, Any]:
    """Ausflugsidee säubern, wie sauber() in ausfluege.js."""
    url = ""
    try:
        u = urlsplit(str(x.get("url") or ""))
        if u.scheme in ("http", "https") and u.hostname:
            url = u._replace(scheme="https").geturl()
    except ValueError:
        pass
    ab, bis = rund(x.get("ab"), 18), rund(x.get("bis"), 99)
    return {
        "title": text(x.get("title"), 90), "why": text(x.get("why"), 400), "pic": x.get("pic") if x.get("pic") in SZENEN else "wald", "where": text(x.get("where"), 90),
        "fahrt": rund(x.get("fahrt"), 300), "drin": x.get("drin") if x.get("drin") in ("ja", "nein", "beides") else "beides", "ab": ab, "bis": bis if bis and bis >= ab else 99,
        "dauer": zahl(x.get("dauer"), 12), "kosten": text(x.get("kosten"), 120), "frei": bool(x.get("frei")), "wann": text(x.get("wann"), 160),
        "von": x["von"] if ist_tag(x.get("von")) else "", "ende": x["ende"] if ist_tag(x.get("ende")) else "", "mit": [m for m in (text(m, 40) for m in arr(x.get("mit"))) if m][:6],
        "url": url, "offen": bool(x.get("offen")), "geprueft": heute() if von == "willi" else "", "monate": [], "by": von, "stand": "", "plan": "", "log": [], "at": ms(),
    }


def ausflug(s: Speicher, titel: str, ort: str = "", tag: str = "") -> str:
    """Ausflugsidee merken."""
    return "outings/" + s.neu("outings", {**idee({"title": titel, "where": ort}, "familie"), "stand": "gemerkt", "plan": tag if ist_tag(tag) and tag >= heute() else ""})


def rezept(r: Any, quelle: str) -> dict[str, Any] | None:
    """Rezept säubern, wie clean() in kueche.js. None, wenn keines zu erkennen ist."""
    if not isinstance(r, dict):
        return None
    zutaten = []
    for i in arr(r.get("ingredients")):
        if isinstance(i, dict) and (n := text(i.get("name"), 80)):
            z = {"name": n, "amount": zahl(i.get("amount")), "unit": text(i.get("unit"), 20), "section": i.get("section") if i.get("section") in SECT else "Sonstiges", "pantry": bool(i.get("pantry"))}
            if g := text(i.get("group"), 60):
                z["group"] = g
            zutaten.append(z)
    if not text(r.get("title")) or not zutaten:
        return None
    vor, koch = rund(r.get("prep"), 2880), rund(r.get("cook"), 2880)
    url = str(r.get("url") or "")
    return {
        "title": text(r["title"], 120), "portions": zahl(r.get("portions"), 50) or 4, "minutes": rund(r.get("minutes"), 2880) or vor + koch, "prep": vor, "cook": koch,
        "level": next((l for l in STUFEN if l.lower() == str(r.get("level") or "").lower()), ""), "tags": [str(t) for t in arr(r.get("tags"))][:6], "ingredients": zutaten,
        "steps": [str(t) for t in arr(r.get("steps"))][:30], "heads": [text(t, 60) for t in arr(r.get("heads"))][:30], "tips": [str(t) for t in arr(r.get("tips"))][:5],
        "url": url if url.startswith("https://") else "", "source": quelle, "at": ms(),
    }


def sicher(x: Any) -> str:
    """JSON für eine Anfrage, ohne dass Inhalte Markierungen schließen können."""
    return json.dumps(x, ensure_ascii=False).replace("<", "\\u003c")


def listen(s: Speicher) -> str:
    """Was schon eingetragen ist, für Karls Entscheidungen."""
    t = heute()
    k = [[d, e["time"], e["title"]] for d, l in tage(s, t, plus(t, 60)).items() for e in l][:200]
    return "\n".join((
        "TO-DOS (Titel, Frist, Uhrzeit): " + sicher([[x.get("title"), x.get("due"), x.get("time") or ""] for x in s.alle("todos") if not x.get("done")][:100]),
        "KALENDER (Tag, Uhrzeit, Titel): " + sicher(k),
        "KINDERAUFGABEN: " + sicher([x.get("title") for x in s.alle("chores")][:80]),
        "EINKAUFSZETTEL, von Hand ergänzt: " + sicher([x.get("name") for x in s.alle("extras") if not x.get("done")][:80]),
    ))


def schon_da(s: Speicher, x: dict[str, Any]) -> bool:
    """Steht der Eintrag schon irgendwo?"""
    n = norm(x["title"])
    if x["art"] == "termin":
        return any(norm(e["title"]) == n for e in tage(s, x["date"], x["date"])[x["date"]])
    if x["art"] == "todo":
        return any(not t.get("done") and norm(t.get("title")) == n and (t.get("due") or "") == x["date"] for t in s.alle("todos"))
    return x["art"] == "einkauf" and any(not e.get("done") and norm(e.get("name")) == n for e in s.alle("extras"))
