"""Kleine Helfer für Datum und Text, passend zu frontend/core.js und kalender.js."""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta
import math
import re
import time
from typing import Any

from homeassistant.util import dt as dt_util

WOCHENTAG = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
MONAT = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
_TAG = re.compile(r"^\d{4}-\d\d-\d\d$")
_UHR = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def arr(x: Any) -> list:
    """Immer eine Liste."""
    return x if isinstance(x, list) else []


def text(x: Any, n: int = 200) -> str:
    """Gekürzter Text ohne Rand."""
    return ("" if x is None else str(x)).strip()[:n]


def zahl(x: Any, hoch: float = 1e9) -> float:
    """Zahl zwischen 0 und hoch, sonst 0."""
    try:
        n = float(x)
    except TypeError, ValueError:
        return 0
    return min(hoch, max(0, n)) if math.isfinite(n) else 0


def rund(x: Any, hoch: float = 1e9) -> int:
    """Gerundete Zahl zwischen 0 und hoch."""
    return int(zahl(x, hoch) + 0.5)


def ist_tag(k: Any) -> bool:
    """JJJJ-MM-TT und wirklich ein Tag."""
    if not isinstance(k, str) or not _TAG.match(k):
        return False
    try:
        date.fromisoformat(k)
    except ValueError:
        return False
    return True


def ist_uhr(t: Any) -> bool:
    """HH:MM."""
    return isinstance(t, str) and bool(_UHR.match(t))


def jetzt() -> datetime:
    """Jetzt in der Zeitzone von Home Assistant."""
    return dt_util.now()


def ms() -> int:
    """Zeitstempel wie Date.now()."""
    return int(time.time() * 1000)


def heute() -> str:
    """Heute als JJJJ-MM-TT."""
    return jetzt().date().isoformat()


def plus(k: str, n: int) -> str:
    """Tage dazuzählen."""
    return (date.fromisoformat(k) + timedelta(days=n)).isoformat()


def abstand(a: str, b: str) -> int:
    """Tage von a bis b."""
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def montag(k: str | None = None) -> str:
    """Montag der Woche."""
    d = date.fromisoformat(k or heute())
    return (d - timedelta(days=d.weekday())).isoformat()


def wtag(k: str) -> str:
    """Wochentag als Wort."""
    return WOCHENTAG[date.fromisoformat(k).weekday()]


def lang(k: str) -> str:
    """Montag, 4. Januar."""
    d = date.fromisoformat(k)
    return f"{WOCHENTAG[d.weekday()]}, {d.day}. {MONAT[d.month - 1]}"


def norm(x: Any) -> str:
    """Zum Vergleichen: klein, nur Buchstaben und Ziffern."""
    return " ".join(re.sub(r"[\W_]+", " ", str(x or "").lower()).split())


def kurz(s: str) -> str:
    """Prüfsumme wie hash() in der App."""
    h = 5381
    for c in s:
        h = (h * 33 ^ ord(c)) & 0xFFFFFFFF
    z, r = "0123456789abcdefghijklmnopqrstuvwxyz", ""
    while h:
        h, m = divmod(h, 36)
        r = z[m] + r
    return r or "0"


def monatstag(jahr: int, monat: int, tag: int) -> str:
    """Tag im Monat, höchstens der letzte; monat darf über 12 hinausgehen (ab 0)."""
    jahr, monat = jahr + monat // 12, monat % 12 + 1
    return date(jahr, monat, min(tag, calendar.monthrange(jahr, monat)[1])).isoformat()


class AufgabeFehler(Exception):
    """Eine Aufgabe hat nicht geklappt; der Text ist ein Satz für die Familie. zugang: Anmeldung abgelehnt."""

    def __init__(self, text: str, code: str = "aufgabe", zugang: bool = False) -> None:
        """Satz und Code merken."""
        super().__init__(text)
        self.code = code
        self.zugang = zugang
