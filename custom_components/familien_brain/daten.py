"""Sicherung und Übernahme: ZIP mit daten.json {format, sammlungen{name{id: Dokument}}, laeden} und bilder/<id>."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any
import zipfile

from .const import KETTEN, SAMMLUNGEN
from .store import BILD_ID, KENNUNG, MAX_DOKUMENT, bildart

FORMAT = 1
MAX_GESAMT = 1_500_000_000


class DatenFehler(Exception):
    """Die Datei passt nicht."""


def packe(daten: dict[str, dict[str, dict[str, Any]]], laeden: list[dict[str, Any]], ordner: Path) -> bytes:
    """Sicherung bauen (blockiert)."""
    aus = io.BytesIO()
    with zipfile.ZipFile(aus, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("daten.json", json.dumps({"format": FORMAT, "sammlungen": daten, "laeden": laeden}, ensure_ascii=False))
        if ordner.is_dir():
            for f in sorted(ordner.iterdir()):
                if f.is_file() and BILD_ID.match(f.name):
                    z.write(f, f"bilder/{f.name}", zipfile.ZIP_STORED)
    return aus.getvalue()


def lies(pfad: Path) -> tuple[dict[str, dict[str, dict[str, Any]]], list[dict[str, Any]], dict[str, bytes]]:
    """Sicherung prüfen und lesen (blockiert)."""
    try:
        with zipfile.ZipFile(pfad) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_GESAMT:
                raise DatenFehler("zu_gross")
            d = json.loads(z.read("daten.json"))
            bilder = {}
            for i in z.infolist():
                name = i.filename.removeprefix("bilder/")
                if i.filename.startswith("bilder/") and BILD_ID.match(name):
                    b = z.read(i)
                    if bildart(b):
                        bilder[name] = b
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as e:
        raise DatenFehler("unlesbar") from e
    if not isinstance(d, dict) or d.get("format") != FORMAT or not isinstance(d.get("sammlungen"), dict):
        raise DatenFehler("unlesbar")
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for n, docs in d["sammlungen"].items():
        if n in SAMMLUNGEN and isinstance(docs, dict):
            out[n] = {i: x for i, x in docs.items() if KENNUNG.match(i) and isinstance(x, dict) and len(json.dumps(x).encode()) <= MAX_DOKUMENT}
    laeden = [l for l in d.get("laeden") or [] if isinstance(l, dict) and l.get("kette") in KETTEN and l.get("id") and l.get("name")]
    return out, laeden, bilder
