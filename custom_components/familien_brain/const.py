"""Festwerte des Familien Brain."""

import logging

DOMAIN = "familien_brain"
LOGGER = logging.getLogger(__package__)
TITEL = "Familien Brain"
PANEL = "familien-brain"

# Alles, was die App speichert. Der Aufbau steht jeweils im Kopf der Dateien in frontend/.
SAMMLUNGEN = (
    "angebote", "briefs", "checks", "chores", "extras", "kaeufe", "kalender", "kids",
    "lunch", "lunchitems", "lunchwahl", "mails", "meds", "outings", "plan", "recipes",
    "redemptions", "requests", "rewards", "settings", "stars", "termine", "todos",
)

CLAUDE = "claude"
CHATGPT = "chatgpt"
CHATGPT_KONTO = "chatgpt_konto"
OHNE = "ohne"
MODELL_CLAUDE = "claude-opus-5-6"

# Abschnitte der Einstellungen (ConfigEntry.options)
O_KI = "ki"
O_KALENDER = "kalender"
O_POST = "post"
O_BERICHT = "bericht"
O_ZEITEN = "zeiten"
O_LAEDEN = "laeden"

# Feste Zeiten der Aufgaben; leer heißt: nur auf Zuruf. Tage: 0 = Montag
ZEITEN = {
    "post": "05:02, 17:02",
    "kalender": "05:06, 12:06, 18:06",
    "bericht": "05:15",
    "ausfluege": "05:48",
    "runde": "06:34",
    "angebote": "19:34",
}
TAGE = {"ausfluege": ["0", "3"], "angebote": ["2", "6"]}

# Bekannte Ketten. lesbar: Die Angebotsseite lässt sich ohne KI auswerten. sperre: Der Laden untersagt oder verhindert automatische Abrufe.
KETTEN = {
    "penny": {"kurz": "Penny", "app": "Penny-App", "url": "https://www.penny.de/angebote", "lesbar": True},
    "aldi_nord": {"kurz": "Aldi Nord", "url": "https://www.aldi-nord.de/angebote.html", "lesbar": True},
    "kaufland": {"kurz": "Kaufland", "app": "Kaufland Card", "url": "https://filiale.kaufland.de/angebote/uebersicht.html", "lesbar": True},
    "edeka": {"kurz": "EDEKA", "app": "EDEKA-App", "url": "https://www.edeka.de/", "sperre": True},
    "rewe": {"kurz": "REWE", "app": "REWE-App", "url": "https://www.rewe.de/angebote/"},
    "lidl": {"kurz": "Lidl", "app": "Lidl Plus", "url": "https://www.lidl.de/c/online-prospekte"},
    "aldi_sued": {"kurz": "Aldi Süd", "url": "https://www.aldi-sued.de/angebote"},
    "netto": {"kurz": "Netto", "app": "Netto-App", "url": "https://www.netto-online.de/filialangebote"},
    "rossmann": {"kurz": "Rossmann", "app": "Rossmann-App", "url": "https://www.rossmann.de/de/angebote/m/angebote", "suche": "https://www.rossmann.de/de/search?text=", "sperre": True},
    "dm": {"kurz": "dm", "app": "dm-App", "url": "https://www.dm.de/neu/aktionen", "suche": "https://www.dm.de/search?query="},
    "andere": {"kurz": "Anderer Laden", "url": ""},
}
LAEDEN = ("penny", "aldi_nord", "kaufland", "edeka", "lidl", "rossmann", "dm")
