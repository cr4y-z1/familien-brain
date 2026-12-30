"""Termine in CalDAV-Objekten ändern."""

from datetime import date, datetime
import re
from zoneinfo import ZoneInfo

import pytest

from homeassistant.util import dt as dt_util

from custom_components.familien_brain.ha_termin import bearbeite, wer
from custom_components.familien_brain.hilfen import AufgabeFehler

icalendar = pytest.importorskip("icalendar")
rie = pytest.importorskip("recurring_ical_events")
Z = ZoneInfo("Europe/Berlin")


@pytest.fixture(autouse=True)
def zone():
    """Berliner Zeit."""
    alt = dt_util.get_default_time_zone()
    dt_util.set_default_time_zone(Z)
    yield
    dt_util.set_default_time_zone(alt)


def kal(*zeilen):
    """Ein Termin mit Dingen, die die App nicht kennt."""
    return icalendar.Calendar.from_ical("\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:x", "BEGIN:VEVENT", "UID:a", "DTSTAMP:20260101T000000Z", "SUMMARY:Turnen", "DESCRIPTION:Schuhe mitnehmen", *zeilen, "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:x", "TRIGGER:-PT15M", "END:VALARM", "END:VEVENT", "END:VCALENDAR", ""]))


def t(tag, zeit="", ende="", **mehr):
    """Felder aus der App."""
    return {"title": "Turnen", "date": tag, "time": zeit, "end": ende, "until": "", "who": [], "place": "", "rrule": "", **mehr}


def liste(*cs):
    """Aufgelöst: Titel und Beginn."""
    return sorted((str(e["DTSTART"].dt)[:16], str(e["SUMMARY"])) for c in cs if c for e in rie.of(icalendar.Calendar.from_ical(c.to_ical())).between(date(2026, 1, 1), date(2027, 12, 1)))


WOCHE = ("DTSTART;TZID=Europe/Berlin:20261002T170000", "DTEND;TZID=Europe/Berlin:20261002T180000")


def rid(tag):
    """Kennung wie aus Home Assistant."""
    return str(datetime.fromisoformat(tag + "T17:00").replace(tzinfo=Z))


def test_einzeln():
    """Unbekanntes bleibt erhalten, Personen stehen vor der Notiz."""
    c, neu = bearbeite(kal(*WOCHE), "", "nur", t("2026-10-03", "09:00", "10:30", who=["Mia"], place="Halle"))
    (v,) = c.walk("VEVENT")
    assert neu is None and len(v.walk("VALARM")) == 1 and wer(v["DESCRIPTION"]) == (["Mia"], "Schuhe mitnehmen")
    assert v["DTSTART"].dt == datetime(2026, 10, 3, 9, tzinfo=Z) and v["DTEND"].dt == datetime(2026, 10, 3, 10, 30, tzinfo=Z) and v["LOCATION"] == "Halle"
    c, _ = bearbeite(c, "", "nur", t("2026-10-03", until="2026-10-05"))
    (v,) = c.walk("VEVENT")
    assert (v["DTSTART"].dt, v["DTEND"].dt) == (date(2026, 10, 3), date(2026, 10, 6)) and v["DESCRIPTION"] == "Schuhe mitnehmen"
    assert bearbeite(c, "", "nur", None) == (None, None)


def test_serie_ein_termin():
    """Ein Termin wird verschoben, einer fällt aus, auch über die Zeitumstellung."""
    c = kal(*WOCHE, "RRULE:FREQ=WEEKLY;BYDAY=FR;COUNT=6")
    assert [x[0][:10] for x in liste(c)] == ["2026-10-02", "2026-10-09", "2026-10-16", "2026-10-23", "2026-10-30", "2026-11-06"]
    c, _ = bearbeite(c, rid("2026-10-30"), "nur", t("2026-10-31", "10:00", "11:00", title="Fest"))
    c, _ = bearbeite(c, rid("2026-10-09"), "nur", None)
    c, _ = bearbeite(c, rid("2026-10-30"), "nur", t("2026-10-31", "11:00", "12:00", title="Fest"))
    assert liste(c) == [("2026-10-02 17:00", "Turnen"), ("2026-10-16 17:00", "Turnen"), ("2026-10-23 17:00", "Turnen"), ("2026-10-31 11:00", "Fest"), ("2026-11-06 17:00", "Turnen")]


@pytest.mark.parametrize("ende", ["COUNT=6", "UNTIL=20261106T160000Z"])
def test_serie_ab(ende):
    """Ab einem Termin alles auf einen anderen Tag, Ausnahmen wandern mit."""
    c = kal(*WOCHE, "RRULE:FREQ=WEEKLY;BYDAY=FR;" + ende)
    c, _ = bearbeite(c, rid("2026-10-30"), "nur", None)
    c, _ = bearbeite(c, rid("2026-11-06"), "nur", t("2026-11-06", "17:00", "18:00", title="Fest"))
    alt, neu = bearbeite(c, rid("2026-10-16"), "ab", t("2026-10-15", "16:00", "17:00"))
    assert liste(alt) == [("2026-10-02 17:00", "Turnen"), ("2026-10-09 17:00", "Turnen")]
    assert liste(neu) == [("2026-10-15 16:00", "Turnen"), ("2026-10-22 16:00", "Turnen"), ("2026-11-06 17:00", "Fest")]
    assert {str(v["UID"]) for v in alt.walk("VEVENT")} == {"a"} and len({str(v["UID"]) for v in neu.walk("VEVENT")} - {"a"}) == 1
    # Vom ersten Termin an bleibt es dasselbe Objekt
    c, neu = bearbeite(alt, rid("2026-10-02"), "ab", t("2026-10-02", "18:00", "19:00"))
    assert neu is None and liste(c) == [("2026-10-02 18:00", "Turnen"), ("2026-10-09 18:00", "Turnen")]
    c, _ = bearbeite(c, str(datetime(2026, 10, 9, 18, tzinfo=Z)), "ab", None)
    assert liste(c) == [("2026-10-02 18:00", "Turnen")]
    assert bearbeite(c, str(datetime(2026, 10, 2, 18, tzinfo=Z)), "ab", None) == (None, None)


def test_ganztags_und_grenzen():
    """Ganztägige Serie; Tage lassen sich nicht bei jeder Regel verschieben."""
    c = kal("DTSTART;VALUE=DATE:20260105", "DTEND;VALUE=DATE:20260106", "RRULE:FREQ=MONTHLY;BYDAY=1MO;COUNT=4")
    c, _ = bearbeite(c, "2026-02-02", "nur", None)
    with pytest.raises(AufgabeFehler):
        bearbeite(c, "2026-03-02", "ab", t("2026-03-03"))
    alt, neu = bearbeite(c, "2026-03-02", "ab", t("2026-03-02", title="Müll"))
    assert liste(alt, neu) == [("2026-01-05", "Turnen"), ("2026-03-02", "Müll"), ("2026-04-06", "Müll")]
    assert re.search(rb"EXDATE;VALUE=DATE:20260202", alt.to_ical())
