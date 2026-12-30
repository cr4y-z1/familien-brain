# Familien Brain für Home Assistant

Der Familienassistent als eigene Seite in der Seitenleiste von Home Assistant. Zehn Mitarbeiter teilen sich die Arbeit:

| Mitarbeiter | Bereich |
| --- | --- |
| Karl Kapitän | nimmt alles entgegen, beantwortet Fragen und verteilt Aufträge |
| Gustav Gabel | Essensplan, Rezepte (auch per Link oder Foto), Einkaufszettel, Brotdosen |
| Stella Sternchen | Kinderaufgaben, Sterne und Belohnungen |
| Toni Tutdas | To-dos der Erwachsenen aus den Listen von Home Assistant |
| Pia Pflaster | Hausapotheke mit Barcode-Scan und Ablaufdaten |
| Rudi Rabatt | Wochenangebote passend zum Einkaufszettel |
| Willi Wanderlust | Ausflugsideen in der Nähe |
| Tilda Termin | Familienkalender aus den Kalendern von Home Assistant |
| Emil Mail | liest das Familienpostfach (IMAP) und fasst zusammen |
| Frieda Flitz | Morgenbericht als Mitteilung aufs Handy |

Alle Benutzer von Home Assistant können die Seite öffnen und sehen denselben Stand. Die Oberfläche ist auf Deutsch.

## Installieren

Voraussetzung: Home Assistant 2026.10 oder neuer und [HACS](https://www.hacs.xyz/).

1. HACS öffnen, oben rechts im Menü **Benutzerdefinierte Repositories** wählen.
2. Als Repository `https://github.com/cr4y-z1/familien-brain` eintragen, Typ **Integration**, hinzufügen.
3. „Familien Brain“ in HACS suchen, **Herunterladen**, danach Home Assistant neu starten.
4. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Familien Brain**.

Danach steht „Familien Brain“ in der Seitenleiste.

## Einrichten

Bei der Einrichtung wählst du die KI. Alles andere steht danach unter **Konfigurieren** bei der Integration:

- **KI-Zugang:** drei Wege, siehe unten. Ohne KI funktionieren alle Listen von Hand.
- **Kalender aus Home Assistant:** Einen eigenen Kalender hat das Familien Brain nicht. Es nutzt die Kalender, die es in Home Assistant schon gibt, zum Beispiel aus der CalDAV-Integration, ohne Auswahl alle. Neue Termine legt es etwa zehn Sekunden nach dem Eintragen dort an; so lange lassen sie sich zurücknehmen. Gibt es mehrere Kalender, wähle, in welchen Neues kommt. Bestehende Termine änderst und löschst du in der Kalender-App, denn für CalDAV-Kalender bietet Home Assistant nur das Anlegen an.
- **To-do-Listen aus Home Assistant:** Auch eine eigene To-do-Liste gibt es nicht. Ohne Auswahl nutzt das Familien Brain alle Listen aus „Lokale To-do-Liste“. Änderungen gelten auf beiden Seiten. Haben sich beide zugleich geändert, gewinnt Home Assistant. Gibt es mehrere Listen, wähle, auf welche Neues kommt. Wer etwas macht und Wiederholungen stehen nur im Familien Brain.
- **Apple-Kalender direkt verbinden:** nur ohne Kalender in Home Assistant. Sobald es dort welche gibt, gelten diese. Du brauchst die Apple-ID und ein [app-spezifisches Passwort](https://support.apple.com/de-de/102654). Du wählst, welche Kalender gelesen werden und in welchen die App schreibt. Fremde Einträge ändert sie nie. Andere CalDAV-Dienste gehen über die Adresse.
- **Postfach:** IMAP über SSL. Es wird nur gelesen, nichts gelöscht, verschoben oder gesendet.
- **Morgenbericht und Wetter:** Geräte mit der Home-Assistant-App und eine Wetter-Entität. Antippen öffnet nur die App, auf Wunsch gleich das Familien Brain.
- **Läden für die Angebote:** Bei Kaufland gehört die Filialnummer dazu.
- **Feste Zeiten:** Wann die Mitarbeiter von selbst arbeiten. Leer heißt: nur auf Zuruf.
- **Daten übernehmen oder sichern:** ZIP-Datei mit allen Einträgen und Fotos.

Willst du Daten übernehmen, mach das zuerst und verbinde Kalender und Postfach danach. Lade die Seite in der Seitenleiste neu, nachdem du etwas geändert hast.

## KI-Zugang

**ChatGPT mit deinem Konto.** Du meldest dich einmal bei OpenAI an, und die Anfragen zählen zu deinem ChatGPT-Tarif. Ein API-Schlüssel ist nicht nötig. Ob OpenAI auch kostenlose Konten zulässt, sagt die Dokumentation nicht eindeutig; beim Anmelden siehst du es sofort oder bei der ersten Frage an Karl. Das Kontingent ist dort klein. Das läuft über [Sign in with ChatGPT](https://developers.openai.com/siwc/token-sharing-open-source), das OpenAI für quelloffene, selbst betriebene Programme anbietet (derzeit als Vorschau).

1. Wähle „ChatGPT: mit eigenem Konto anmelden“ und öffne den Link im Dialog.
2. Melde dich an und erlaube die Nutzung deines Tarifs.
3. Der Browser landet auf einer Adresse mit `127.0.0.1` und zeigt einen Fehler. Das ist richtig: OpenAI schickt die Bestätigung immer an das Gerät mit dem Browser, nicht an Home Assistant. Kopiere die ganze Adresse und füge sie in den Dialog ein.

OpenAI erlaubt nicht, das eigene Konto anderen zu überlassen. Darum legst du fest, unter welchen Benutzern du selbst Home Assistant nutzt. Andere in der Familie melden ihr eigenes Konto an, auf demselben Weg unter **Konfigurieren → KI-Zugang**. Kalender, Listen und alles andere sehen sie auch ohne. Das erste Konto übernimmt die Aufgaben im Hintergrund. Verbrauch und ein eigenes Limit für das Familien Brain findest du in den [Nutzungseinstellungen von ChatGPT](https://chatgpt.com/settings/usage).

**Claude mit API-Schlüssel** aus der [Claude Console](https://platform.claude.com/). Anthropic [erlaubt fremden Programmen nicht](https://code.claude.com/docs/en/legal-and-compliance), eine Anmeldung mit dem Claude-Abo anzubieten. In Claude Max und Ultra ist aber [monatliches API-Guthaben enthalten](https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers) (100 beziehungsweise 200 US-Dollar, Stand Dezember 2026). Du verknüpfst es auf claude.ai unter Einstellungen, Abrechnung mit der Console und trägst hier einen Schlüssel aus dieser Console ein. Bei Claude Pro ist kein Guthaben dabei.

**ChatGPT mit API-Schlüssel** von [platform.openai.com](https://platform.openai.com/), abgerechnet nach Verbrauch.

Mit einem API-Schlüssel gilt der Zugang für alle Benutzer. Setz dafür am besten ein Monatslimit beim Anbieter.

## Gut zu wissen

- **Kamera und Mikrofon** geben Browser nur über HTTPS frei. Öffnest du Home Assistant über `http://`, gehen Live-Scan und Diktieren nicht; Fotos über den Dateiknopf gehen trotzdem.
- **Angebote:** Penny, Aldi Nord und Kaufland werden von der Angebotsseite gelesen, bei anderen Ketten sucht die KI im Netz und findet meist nicht alles. EDEKA und Rossmann lassen automatische Abrufe nicht zu. Dort lädst du den Prospekt als PDF hoch oder fotografierst ihn. Ändert ein Laden seine Seite, kann das Lesen ausfallen, bis es angepasst ist.
- **Kosten:** Automatisch fragen Postfach (nur bei neuen Mails), Ausflüge, Angebote und Tagesrunde die KI. Mit ChatGPT-Konto zählt das zum Tarif, mit API-Schlüssel zum Guthaben. Wer sparen will, leert die Zeit dafür oder wählt ein kleineres Modell.

## Für Automationen

Die Aktion `familien_brain.aufgabe_starten` startet eine Aufgabe und liefert auf Wunsch das Ergebnis:

```yaml
action: familien_brain.aufgabe_starten
data:
  aufgabe: post # kalender, post, rezepte, auftraege, angebote, ausfluege, runde, bericht
response_variable: ergebnis
```

Dazu gibt es Knöpfe für die Aufgaben, eine To-do-Liste für den Einkauf und Sensoren für das Essen, wichtige Post und den Tag im Überblick.

## Datenschutz

Einträge und Fotos liegen auf deinem Home Assistant (`.storage/familien_brain…` und Ordner `familien_brain`) und sind in dessen Backups enthalten. Zugangsdaten speichert Home Assistant wie bei anderen Integrationen in seiner Konfiguration, die Anmeldung bei ChatGPT in `.storage/familien_brain.chatgpt`. Beim Entfernen des Kontos wird sie bei OpenAI widerrufen und hier gelöscht.

Nach außen geht nur, was für die jeweilige Aufgabe nötig ist: Fragen an Karl samt passendem Familienkontext, Fotos, Mailtexte und Rezeptseiten an die gewählte KI, Termine an deinen Kalenderdienst, Abrufe bei Läden und Rezeptseiten. Bei der Suche nach Ausflügen werden Ort und Alter der Kinder genannt, keine Namen. Lehnt bei Claude ein Sicherheitsfilter eine Anfrage ab, beantwortet sie ein anderes Claude-Modell von Anthropic. Alle, die sich an deinem Home Assistant anmelden können, sehen alle Einträge.

## Fremde Bestandteile

pdf.js (Apache-2.0), OpenJPEG und JBig2, zxing-wasm (MIT) mit zxing-cpp (Apache-2.0), Schriften Familjen Grotesk und Instrument Sans (SIL OFL 1.1). Die Lizenztexte liegen in `custom_components/familien_brain/lizenzen`.

Das Projekt gehört zu keinem der genannten Anbieter und Läden.

## Entwickeln

`pip install pytest-homeassistant-custom-component` und `pytest`. Die Tests nutzen nachgestellte Dienste und erfundene Daten.
