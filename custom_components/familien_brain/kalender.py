"""Termine zusammenstellen und Kalenderdateien lesen; rechnet wie frontend/kalender.js."""

from __future__ import annotations

import calendar as cal
from datetime import UTC, date, datetime, timedelta
import re
from typing import Any
from zoneinfo import ZoneInfo

from .hilfen import abstand, arr, heute, ist_tag, jetzt, monatstag, norm, plus
from .store import Speicher

WIEDERHOLT = ("tag", "woche", "monat", "jahr")


def schritt(k: str, art: str, n: int) -> str:
    """Der n-te Schritt einer Serie."""
    if art in ("tag", "woche"):
        return plus(k, n * (1 if art == "tag" else 7))
    d = date.fromisoformat(k)
    return monatstag(d.year, d.month - 1 + n * (12 if art == "jahr" else 1), d.day)


def _weiter(k: str, art: str, n: int, tag: int) -> str:
    """Nächster Termin; monatlich und jährlich bleibt der ursprüngliche Tag im Monat maßgeblich."""
    if art in ("tag", "woche") or not tag:
        return schritt(k, art, n)
    d = date.fromisoformat(k)
    return monatstag(d.year, d.month - 1 + n * (12 if art == "jahr" else 1), tag)


def regel(t: dict[str, Any], stop: str) -> str:
    """Wiederholung als RRULE ohne Namen."""
    rep, tag = t["repeat"], int(t["date"][8:])
    r = "FREQ=" + {"tag": "DAILY", "woche": "WEEKLY", "monat": "MONTHLY", "jahr": "YEARLY"}[rep]
    if (t.get("every") or 1) > 1:
        r += f";INTERVAL={t['every']}"
    # Die App nimmt am Monatsende den letzten vorhandenen Tag, Apple würde den Monat überspringen
    if tag > 28 and (rep == "monat" or t["date"][5:] == "02-29"):
        r += (";BYMONTH=2" if rep == "jahr" else "") + ";BYMONTHDAY=" + ",".join(str(x) for x in range(28, tag + 1)) + ";BYSETPOS=-1"
    if stop:
        r += ";UNTIL=" + (datetime.fromisoformat(stop + "T23:59:59").replace(tzinfo=jetzt().tzinfo).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ") if t.get("time") else stop.replace("-", ""))
    return r


def naechster(x: dict[str, Any]) -> str:
    """Nächster Termin eines erledigten, wiederkehrenden To-dos."""
    h = heute()
    b, n = x.get("due") or h, int(x.get("every") or 1)
    return next((k for i in range(1, 4000) if (k := _weiter(b, x["repeat"], i * n, int(x.get("day") or 0))) > h), h)


def tage(s: Speicher, a: str, b: str) -> dict[str, list[dict[str, Any]]]:
    """Alle Termine von a bis b, nach Tag. Mehrtägige stehen an jedem Tag."""
    out: dict[str, list[dict[str, Any]]] = {plus(a, i): [] for i in range(abstand(a, b) + 1)}
    gesehen: set[tuple[str, str, str]] = set()

    def rein(e: dict[str, Any], k: str) -> None:
        n = abstand(k, e["until"]) if ist_tag(e["until"]) and e["until"] > k else 0
        for i in range(n + 1):
            x = plus(k, i)
            if x not in out:
                continue
            v = {**e, "day": x, "first": k, "last": plus(k, n), "time": "" if i else e["time"], "end": e["end"] if i == n else ""}
            gleich = (x, v["time"], norm(e["title"]))
            if gleich in gesehen and e["src"] != "termine":
                continue
            gesehen.add(gleich)
            out[x].append(v)

    for t in s.alle("termine"):
        if not ist_tag(t.get("date")):
            continue
        rep = t.get("repeat") if t.get("repeat") in WIEDERHOLT else ""
        n = abstand(t["date"], t["until"]) if ist_tag(t.get("until")) and t["until"] > t["date"] else 0
        e = {"src": "termine", "id": t["id"], "title": str(t.get("title") or ""), "time": t.get("time") or "", "end": t.get("end") or "", "who": arr(t.get("who")), "place": t.get("place") or "", "repeat": rep}
        aus = arr(t.get("skip"))
        ev = max(1, int(t.get("every") or 1))
        weite = {"": 1, "tag": ev, "woche": 7 * ev, "monat": 31 * ev, "jahr": 366 * ev}[rep]
        i = max(0, (abstand(t["date"], a) - n) // weite) if rep else 0
        for j in range(i, 5000):
            k = schritt(t["date"], rep, j * ev) if rep else t["date"]
            if k > b or (rep and t.get("stop") and k > t["stop"]):
                break
            if k not in aus:
                rein({**e, "until": plus(k, n) if n else ""}, k)
            if not rep:
                break
    for c in s.alle("kalender"):
        if c.get("hidden"):
            continue
        for x in arr(c.get("items")):
            if ist_tag(x.get("d")):
                rein({"src": c["id"], "id": c["id"], "title": str(x.get("t") or "Ohne Titel"), "time": x.get("s") or "", "end": x.get("e") or "", "who": arr(x.get("w")) or arr(c.get("who")), "place": x.get("p") or "", "repeat": "", "until": x.get("x") or ""}, x["d"])
    for x in s.alle("outings"):
        if ist_tag(x.get("plan")):
            rein({"src": "ausflug", "id": x["id"], "title": str(x.get("title") or ""), "time": "", "end": "", "who": [], "place": x.get("where") or "", "repeat": "", "until": ""}, x["plan"])
    for liste in out.values():
        liste.sort(key=lambda e: (e["time"], e["title"].lower()))
    return out


def _wert(v: str) -> str:
    return re.sub(r"\\([,;\\])", r"\1", re.sub(r"\\n", " ", v or "", flags=re.I)).strip()


def _wann(v: str, zone: str | None) -> tuple[str, str] | None:
    """Zeitpunkt als (Tag, Uhrzeit) in der Zeitzone von Home Assistant."""
    m = re.match(r"^(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)?(Z)?)?", v)
    if not m:
        return None
    try:
        if not m[4]:
            return date(int(m[1]), int(m[2]), int(m[3])).isoformat(), ""
        d = datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4]), int(m[5]))
    except ValueError:
        return None
    hier = jetzt().tzinfo
    if m[7] or zone:
        try:
            d = d.replace(tzinfo=ZoneInfo("UTC" if m[7] else zone or "UTC")).astimezone(hier)
        except KeyError, ValueError, OSError:
            pass
    return d.date().isoformat(), d.strftime("%H:%M")


def reihe(regel: dict[str, str], a: str, hoch: str, bis: str | None) -> list[str] | None:
    """Tage einer Serie; None, wenn die Regel zu ausgefallen ist."""
    f = regel.get("FREQ", "")
    if any(regel.get(x) for x in ("BYSETPOS", "BYWEEKNO", "BYYEARDAY", "BYHOUR")) or f not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
        return None
    try:
        iv = max(1, int(regel.get("INTERVAL") or 1))
        zahl = int(regel["COUNT"]) if regel.get("COUNT") else None
        md = [int(x) for x in regel["BYMONTHDAY"].split(",")] if regel.get("BYMONTHDAY") else None
        mo = [int(x) for x in regel["BYMONTH"].split(",")] if regel.get("BYMONTH") else None
        by = None
        if regel.get("BYDAY"):
            by = []
            for x in regel["BYDAY"].split(","):
                q = re.match(r"^([+-]?\d+)?(MO|TU|WE|TH|FR|SA|SU)$", x)
                if not q:
                    return None
                by.append((int(q[1] or 0), ("MO", "TU", "WE", "TH", "FR", "SA", "SU").index(q[2])))
    except ValueError:
        return None
    if by and f == "YEARLY" and not mo:
        return None
    s = date.fromisoformat(a)
    ende = date.fromisoformat(min(bis, hoch) if bis else hoch)

    def monat(j: int, m: int) -> list[date]:
        n, r = cal.monthrange(j, m)[1], []
        for i in range(1, n + 1):
            d = date(j, m, i)
            if md and i not in md and i - n - 1 not in md:
                continue
            if by and not any(w == d.weekday() and (not o or (-(-i // 7) == o if o > 0 else -(-(n - i + 1) // 7) == -o)) for o, w in by):
                continue
            if not md and not by and i != s.day:
                continue
            r.append(d)
        return r

    out: list[str] = []
    c = 0
    for i in range(20000):
        if f == "DAILY":
            d = s + timedelta(days=i * iv)
            if d > ende:
                break
            l = [d] if not by or any(w == d.weekday() for _, w in by) else []
        elif f == "WEEKLY":
            w0 = s + timedelta(days=i * iv * 7 - s.weekday())
            if w0 > ende:
                break
            l = sorted(w0 + timedelta(days=w) for w in ([w for _, w in by] if by else [s.weekday()]))
        elif f == "MONTHLY":
            j, m = divmod(s.year * 12 + s.month - 1 + i * iv, 12)
            if date(j, m + 1, 1) > ende:
                break
            l = monat(j, m + 1)
        else:
            j = s.year + i * iv
            if j > ende.year:
                break
            l = [d for m in sorted(mo or [s.month]) for d in monat(j, m)]
        for d in l:
            if d < s or (mo and d.month not in mo):
                continue
            c += 1
            if d > ende or (zahl is not None and c > zahl):
                return out
            out.append(d.isoformat())
    return out


def ics(inhalt: str, von: str, bis: str) -> dict[str, Any]:
    """Kalenderdatei lesen; Serien werden in einzelne Tage aufgelöst."""
    zeilen = re.sub(r"\n[ \t]", "", re.sub(r"\r\n?", "\n", inhalt)).split("\n")
    ev: list[dict[str, Any]] = []
    akt: dict[str, Any] | None = None
    tief, name, teil = 0, "", 0
    for z in zeilen:
        m = re.match(r'^((?:[^:"]|"[^"]*")*):(.*)$', z, re.S)
        if not m:
            continue
        kopf, v = m[1].split(";"), m[2]
        k = kopf[0].upper()
        par = {p.split("=", 1)[0].upper(): p.split("=", 1)[1].replace('"', "") for p in kopf[1:] if "=" in p}
        if k == "BEGIN":
            if v == "VEVENT":
                akt, tief = {"ex": []}, 0
            elif akt is not None:
                tief += 1
        elif k == "END":
            if v == "VEVENT":
                if akt and akt.get("DTSTART"):
                    ev.append(akt)
                akt = None
            elif akt is not None:
                tief -= 1
        elif akt is None:
            if k == "X-WR-CALNAME":
                name = _wert(v)
        elif tief:
            continue
        elif k == "EXDATE":
            akt["ex"].extend(_wann(x, par.get("TZID")) for x in v.split(","))
        elif k in ("DTSTART", "DTEND", "RECURRENCE-ID"):
            akt[k] = _wann(v, par.get("TZID"))
        else:
            akt[k] = v
    verlegt = {(e.get("UID"), e["RECURRENCE-ID"][0]) for e in ev if e.get("RECURRENCE-ID")}
    items: list[dict[str, str]] = []
    for e in ev:
        if str(e.get("STATUS", "")).upper().startswith("CANCELLED"):
            continue
        a, b, n, ende = e["DTSTART"], e.get("DTEND"), 0, ""
        if not b and (m := re.match(r"^P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?", e.get("DURATION", ""))):
            minuten = sum(int(m[i] or 0) * f for i, f in ((1, 10080), (2, 1440), (3, 60), (4, 1)))
            if not a[1]:
                b = (plus(a[0], max(1, minuten // 1440)), "")
            else:
                x = datetime.fromisoformat(f"{a[0]}T{a[1]}") + timedelta(minutes=minuten)
                b = (x.date().isoformat(), x.strftime("%H:%M"))
        if b:
            n = max(0, abstand(a[0], b[0]))
            if not a[1]:
                n = max(0, n - 1)
            elif b[1] == "00:00" and n:
                n, ende = n - 1, "24:00"
            elif b[1] != a[1] or n:
                ende = b[1]

        def rein(k: str) -> None:
            if plus(k, n) >= von and k <= bis and len(items) < 1500:
                items.append({"t": _wert(e.get("SUMMARY", ""))[:160] or "Ohne Titel", "d": k, "s": a[1], "e": ende, "x": plus(k, n) if n else "", "p": _wert(e.get("LOCATION", ""))[:100]})

        if not e.get("RRULE") or e.get("RECURRENCE-ID"):
            rein(a[0])
            continue
        regel = dict(x.split("=", 1) for x in e["RRULE"].split(";") if "=" in x)
        u = _wann(regel["UNTIL"], None) if regel.get("UNTIL") else None
        l = reihe(regel, a[0], bis, u[0] if u else None)
        if l is None:
            teil += 1
            rein(a[0])
            continue
        aus = {x[0] for x in e["ex"] if x}
        for k in l:
            if k not in aus and (e.get("UID"), k) not in verlegt:
                rein(k)
    items.sort(key=lambda x: (x["d"], x["s"], x["t"]))
    return {"name": name, "items": items, "teil": teil, "from": von, "to": bis, "n": len(ev)}
