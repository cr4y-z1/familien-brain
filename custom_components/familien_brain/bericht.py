"""Morgenbericht von Frieda Flitz; Aufbau und Texte wie in frontend/reporterin.js."""

from __future__ import annotations

from datetime import date
import re
from typing import Any

from .hilfen import arr, heute, lang, plus
from .kalender import tage
from .store import Speicher

TEILE = ("wetter", "termine", "essen", "dosen", "todos", "kinder", "post", "apotheke", "ausblick")
START = ("Frieda Flitz hier, eure rasende Reporterin! Das gibt es heute zu melden:", "Eilmeldung aus der Küche, Frieda Flitz ist schon unterwegs. Der Tag im Überblick:", "Block gezückt, Schuhe zugebunden! Frieda Flitz mit den Nachrichten des Tages:", "Hier berichtet Frieda Flitz, noch etwas außer Atem. Das steht an:", "Frisch recherchiert von Frieda Flitz:")
SCHLUSS = ("Ich flitze weiter. Eure Frieda", "Mehr morgen früh an dieser Stelle. Eure Frieda", "Und jetzt: Schuhe an und los! Eure Frieda")


def _s(v: Any) -> str:
    return " ".join(re.sub(r"[*_~`]", "", str(v or "")).split())


def _und(l: list[str]) -> str:
    return "".join(l) if len(l) < 2 else ", ".join(l[:-1]) + " und " + l[-1]


def _liste(l: list[str], hoch: int = 8) -> str:
    return "\n".join("• " + x for x in [*l[:hoch], *([f"und {len(l) - hoch} weitere"] if len(l) > hoch else [])])


def _termin(e: dict[str, Any]) -> str:
    zeit = f"{e['time']}{' bis ' + e['end'] if e['end'] else ''} Uhr: " if e["time"] else f"bis {e['end']} Uhr: " if e["end"] else ""
    return zeit + _s(e["title"]) + (f" ({_und([_s(w) for w in e['who']])})" if e["who"] else "") + (f", {_s(e['place'])}" if e["place"] else "")


class _Bau:
    """Die Abschnitte des Berichts."""

    def __init__(self, s: Speicher, k: str) -> None:
        self.s, self.k = s, k

    def _kind(self, i: Any) -> str:
        return _s((self.s.hole("kids", str(i)) or {}).get("name") or "Kind")

    def gericht(self) -> tuple[str, int] | None:
        p = self.s.hole("plan", self.k)
        if not p:
            return None
        r = self.s.hole("recipes", str(p.get("recipeId") or "")) or {}
        return _s(r.get("title") or p.get("text")), int(r.get("minutes") or 0)

    def wetter(self) -> str:
        w = (self.s.einstellung("ausfluege_wetter").get("tage") or {}).get(self.k)
        if not w or w.get("t") is None:
            return ""
        return f"🌤️ *Wetter:* bis {round(w['t'])} Grad" + (f", Regenrisiko {round(w['r'])} %" if w.get("r") is not None else "")

    def termine(self) -> str:
        l = tage(self.s, self.k, self.k)[self.k]
        return "📅 *Termine*\n" + _liste([_termin(e) for e in l]) if l else "📅 *Termine:* keine, freie Bahn!"

    def essen(self) -> str:
        e = self.gericht()
        if not e or not e[0]:
            return "🍽️ *Auf dem Tisch:* noch nichts geplant"
        return f"🍽️ *Auf dem Tisch:* {e[0]}" + (f" (dauert etwa {e[1]} Minuten)" if e[1] else "")

    def dosen(self) -> str:
        l = []
        for x in self.s.alle("lunch"):
            if x.get("date") != self.k or x.get("packed"):
                continue
            namen = [_s((self.s.hole("lunchitems", str(i)) or {}).get("name")) for f in ("satt", "frisch", "extra") for i in arr(x.get(f))]
            if namen:
                l.append(f"{self._kind(x.get('kid'))}: {', '.join(n for n in namen if n)}")
        return "🥪 *Brotdosen packen*\n" + _liste(l) if l else ""

    def todos(self) -> str:
        t = heute()
        l = [x for x in self.s.alle("todos") if not x.get("done") and x.get("due") and (x["due"] == self.k or (self.k == t and x["due"] < self.k))]
        l.sort(key=lambda x: x["due"] + (x.get("time") or ""))
        return "✅ *To-dos*\n" + _liste([_s(x.get("title")) + (f", {x['time']} Uhr" if x.get("time") else "") + (f" ({_s(x['who'])})" if x.get("who") else "") + (", überfällig" if x["due"] < self.k else "") for x in l]) if l else ""

    def kinder(self) -> str:
        w = (date.fromisoformat(self.k).weekday() + 1) % 7
        c = sorted((c for c in self.s.alle("chores") if (c.get("date") == self.k if c.get("once") else w in arr(c.get("days")))), key=lambda c: c.get("at") or 0)
        l = [_s(x.get("title")) + (f" ({self._kind(x['kid'])})" if x.get("kid") else "") for x in c]
        r = [f"{_s(x.get('title'))} für {self._kind(x.get('kid'))}" for x in self.s.alle("redemptions") if x.get("status") != "eingeloest"]
        return "\n".join(x for x in ("⭐ *Sterne gibt es für:* " + ", ".join(l) if l else "", "🎁 *Noch einzulösen:* " + ", ".join(r) if r else "") if x)

    def post(self) -> str:
        n = sum(1 for x in self.s.alle("mails") if not x.get("ok") and x.get("prio") == "wichtig")
        return f"📬 *Post:* {'eine wichtige Nachricht wartet' if n == 1 else f'{n} wichtige Nachrichten warten'} im Familien Brain" if n else ""

    def apotheke(self) -> str:
        bis = plus(self.k, 7)
        l = [_s(m.get("name")) for m in self.s.alle("meds") if any((p.get("n") or 0) > 0 and p.get("exp") and self.k <= p["exp"] <= bis for p in arr(m.get("packs")))]
        return "💊 *Läuft bald ab:* " + ", ".join(l) if l else ""

    def ausblick(self) -> str:
        m = plus(self.k, 1)
        l = tage(self.s, m, m)[m]
        return "🔭 *Tags darauf:* " + _termin(l[0]) if l else ""


def bericht(s: Speicher, k: str | None = None) -> str:
    """Der ganze Bericht."""
    k = k or heute()
    aus = arr(s.einstellung("morgenbericht").get("aus"))
    n = date.fromisoformat(k).toordinal() - date(1970, 1, 1).toordinal()
    b = _Bau(s, k)
    return "\n\n".join(x for x in [f"📰 *Guten Morgen! {lang(k)}*", START[n % len(START)], *(getattr(b, t)() for t in TEILE if t not in aus), SCHLUSS[n % len(SCHLUSS)]] if x)


def kurzfassung(s: Speicher, k: str | None = None) -> str:
    """Eine Zeile für den Sperrbildschirm."""
    k = k or heute()
    aus = arr(s.einstellung("morgenbericht").get("aus"))
    b, l = _Bau(s, k), []
    if "wetter" not in aus and (w := b.wetter()):
        l.append(w.split(":* ", 1)[1].split(",")[0])
    if "termine" not in aus:
        t = tage(s, k, k)[k]
        l.append(", ".join((e["time"] + " " if e["time"] else "") + _s(e["title"]) for e in t[:3]) + (f" und {len(t) - 3} weitere" if len(t) > 3 else "") if t else "keine Termine")
    if "essen" not in aus and (g := b.gericht()) and g[0]:
        l.append("Essen: " + g[0])
    return ("Heute: " + "; ".join(l))[:190] if l else "Dein Morgenbericht ist da."
