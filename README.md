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

- **KI-Zugang:** Claude oder ChatGPT mit API-Schlüssel, siehe unten. Ohne KI funktionieren alle Listen von Hand.
- **Kalender aus Home Assistant:** Einen eigenen Kalender hat das Familien Brain nicht. Es nutzt die Kalender, die es in Home Assistant schon gibt, zum Beispiel aus der CalDAV-Integration, ohne Auswahl alle. Kalender der iCloud-Integration sind nur lesbar und zählen neben anderen erst, wenn du sie auswählst. Neue Termine legt es etwa zehn Sekunden nach dem Eintragen dort an; so lange lassen sie sich zurücknehmen. Gibt es mehrere Kalender, wähle, in welchen Neues kommt. Bestehende Termine kannst du ändern und löschen, bei Serien einzeln oder ab einem Tag. Bei CalDAV schreibt das Familien Brain dafür selbst über die Verbindung der Integration zurück, weil Home Assistant dort nur das Anlegen anbietet.
- **To-do-Listen aus Home Assistant:** Auch eine eigene To-do-Liste gibt es nicht. Ohne Auswahl nutzt das Familien Brain alle Listen aus „Lokale To-do-Liste“. Änderungen gelten auf beiden Seiten. Haben sich beide zugleich geändert, gewinnt Home Assistant. Gibt es mehrere Listen, wähle hier, auf welche Neues kommt; in der App selbst spielt die Liste keine Rolle. Ein To-do kann einen Tag und eine Uhrzeit haben, beides steht auch in Home Assistant. Wer etwas macht und Wiederholungen stehen nur im Familien Brain.
- **Einkaufszettel übertragen:** Bringt von Hand ergänzte Artikel mit Überschriften wie „_____ Obst & Gemüse“ in eine andere To-do-Liste, zum Beispiel in eine Erinnerungsliste der [iCloud-Integration](https://www.home-assistant.io/integrations/icloud). Haken und neue Artikel kommen von dort zurück, bei iCloud nach höchstens etwa fünf Minuten. Die Zielliste muss leer sein und nur dafür da. Ein dort gelöschter Artikel gilt als abgehakt. Solange eine Zielliste gewählt ist, entfällt „Einkauf, von Hand ergänzt“ in Home Assistant.
- **Apple-Kalender direkt verbinden:** nur ohne Kalender in Home Assistant. Sobald es dort welche gibt, gelten diese. Du brauchst die Apple-ID und ein [app-spezifisches Passwort](https://support.apple.com/de-de/102654). Du wählst, welche Kalender gelesen werden und in welchen die App schreibt. Fremde Einträge ändert sie nie. Andere CalDAV-Dienste gehen über die Adresse.
- **Postfach:** IMAP über SSL. Es wird nur gelesen, nichts gelöscht, verschoben oder gesendet.
- **Morgenbericht und Wetter:** Geräte mit der Home-Assistant-App und eine Wetter-Entität. Antippen öffnet nur die App, auf Wunsch gleich das Familien Brain.
- **Rudi und Willi (GitHub):** das Repository, aus dem Angebote, Läden und Ausflugsideen kommen, siehe unten.
- **Feste Zeiten:** Wann die Mitarbeiter von selbst arbeiten. Leer heißt: nur auf Zuruf. Kalender aus Home Assistant brauchen keine festen Zeiten, sie werden laufend gelesen.
- **Daten übernehmen oder sichern:** ZIP-Datei mit allen Einträgen und Fotos.

Willst du Daten übernehmen, mach das zuerst und verbinde Kalender und Postfach danach. Lade die Seite in der Seitenleiste neu, nachdem du etwas geändert hast.

## Angebote und Ausflugsideen aus GitHub

Einmal am Tag, ab Werk um 4:50 Uhr, holt das Familien Brain zwei Dateien aus einem GitHub-Repository: `angebote.json` für Rudi und `ausfluege.json` für Willi. Dafür braucht es keine KI. Wie die Dateien aussehen, steht in [AUSTAUSCH.md](AUSTAUSCH.md). Den Vergleich mit dem Einkaufszettel rechnet weiter Home Assistant.

Nimm dafür ein eigenes, privates Repository. Dieses hier mit dem Code muss öffentlich bleiben, denn [HACS kann keine privaten Repositories](https://hacs.xyz/faq/private_repositories/).

1. Auf GitHub ein neues Repository anlegen, **Private**.
2. Unter [Fine-grained personal access tokens](https://github.com/settings/personal-access-tokens/new) einen Schlüssel erzeugen: bei **Repository access** „Only select repositories“ und nur dieses Repository, bei **Permissions** nur **Contents: Read-only**. Ein Ablaufdatum wählen.
3. In Home Assistant unter **Konfigurieren → Rudi und Willi (GitHub)** Repository und Schlüssel eintragen. Der erste Abruf läuft sofort.

Läuft der Schlüssel ab, meldet Home Assistant das unter **Reparaturen**. Kommt eine Datei nicht an, bleibt der alte Stand.

## KI-Zugang

**Claude mit API-Schlüssel** aus der [Claude Console](https://platform.claude.com/). Anthropic [erlaubt fremden Programmen nicht](https://code.claude.com/docs/en/legal-and-compliance), eine Anmeldung mit dem Claude-Abo anzubieten. In Claude Max und Ultra ist aber [monatliches API-Guthaben enthalten](https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers) (100 beziehungsweise 200 US-Dollar, Stand Dezember 2026). Du verknüpfst es auf claude.ai unter Einstellungen, Abrechnung mit der Console und trägst hier einen Schlüssel aus dieser Console ein. Bei Claude Pro ist kein Guthaben dabei.

**ChatGPT mit API-Schlüssel** von [platform.openai.com](https://platform.openai.com/), abgerechnet nach Verbrauch.

Der Zugang gilt für alle Benutzer. Setz dafür am besten ein Monatslimit beim Anbieter.

## Gut zu wissen

- **Kamera ohne HTTPS:** Browser geben die laufende Kamera nur über HTTPS frei. Öffnest du Home Assistant zu Hause über `http://`, scannt die Hausapotheke deshalb anders: in der App von Home Assistant (iPhone, iPad, Android) mit deren Barcode-Scanner, in Fully Kiosk mit dem Scanner von Fully (PLUS, dort „Enable JavaScript Interface“ und „Enable QR Code Scanner“ einschalten). In jedem anderen Browser öffnet der Knopf die Kamera für einzelne Fotos.
- **Einkaufszettel in Apple Erinnerungen:** Die To-do-Liste „Einkauf, von Hand ergänzt“ enthält vor jeder Abteilung einen Eintrag wie „_____ Obst & Gemüse“, in der Reihenfolge eures Markts. Am einfachsten geht es mit der iCloud-Integration und „Einkaufszettel übertragen“ (siehe oben). Sonst kann die App von Home Assistant die Liste mit einer Erinnerungsliste vom Typ Standard abgleichen. Kommt ein Artikel dazwischen, werden er und alles danach neu angelegt, damit die Reihenfolge stimmt. Zutaten aus dem Essensplan stehen nicht in dieser Liste.
- **Mikrofon:** Ein Tipp auf das Mikrofon im Eingabefeld startet die Aufnahme. Was danach passiert, hängt vom Gerät ab:
  - **Über HTTPS** schreibt auf dem iPhone und in den meisten Browsern deren eigene Spracherkennung mit. Wo es keine gibt, nimmt das Familien Brain auf und lässt Home Assistant den Ton in Text umwandeln.
  - **Über `http://` in der App von Home Assistant** (iPhone, iPad, Android) öffnet sich deren Spracheingabe Assist. Der Text landet im Eingabefeld, das Fenster schließt du selbst. Dafür legt das Familien Brain unter Einstellungen, Sprachassistenten den Assistenten „Familien Brain Diktat“ an, sobald ein Administrator es in der App öffnet. Beim Entfernen der Integration kannst du ihn dort löschen.
  - **Über `http://` in Fully Kiosk** versucht es die Spracherkennung von Android. Dafür in Fully unter Web Content Settings „Enable Microphone Access“ (PLUS) einschalten. Ob Fully das ohne HTTPS zulässt, hängt von dessen Version ab.
  - In anderen Fällen bleibt die Mikrofontaste der Bildschirmtastatur.

  Die Wege über Home Assistant brauchen einen Assistenten mit deutscher Spracherkennung (Home Assistant Cloud oder Whisper, nicht Speech-to-Phrase).
- **Angebote und Ausflüge:** Das Familien Brain sucht beides nicht selbst. Ohne GitHub-Repository bleiben Rudis Seiten leer, und Willi kennt nur die Ideen für zu Hause und eure eigenen.
- **Kosten:** Automatisch fragen nur das Postfach (bei neuen Mails) und die Tagesrunde die KI. Der Abruf von Angeboten und Ausflugsideen kostet nichts. Das zählt zum Guthaben beim Anbieter. Wer sparen will, leert die Zeit dafür oder wählt ein kleineres Modell.

## Für Automationen

Die Aktion `familien_brain.aufgabe_starten` startet eine Aufgabe und liefert auf Wunsch das Ergebnis:

```yaml
action: familien_brain.aufgabe_starten
data:
  aufgabe: post # kalender, post, rezepte, auftraege, abruf, angebote, ausfluege, runde, bericht
response_variable: ergebnis
```

Dazu gibt es Knöpfe für die Aufgaben, eine To-do-Liste für den Einkauf und Sensoren für das Essen, wichtige Post und den Tag im Überblick.

## Datenschutz

Einträge und Fotos liegen auf deinem Home Assistant (`.storage/familien_brain…` und Ordner `familien_brain`) und sind in dessen Backups enthalten. Zugangsdaten speichert Home Assistant wie bei anderen Integrationen in seiner Konfiguration, die Anmeldung bei ChatGPT in `.storage/familien_brain.chatgpt`. Beim Entfernen des Kontos wird sie bei OpenAI widerrufen und hier gelöscht.

Nach außen geht nur, was für die jeweilige Aufgabe nötig ist: Fragen an Karl samt passendem Familienkontext, Fotos, Mailtexte und Rezeptseiten an die gewählte KI, Termine an deinen Kalenderdienst, Abrufe bei Rezeptseiten und bei GitHub. An GitHub gehen nur der Name des Repositorys und der Zugangsschlüssel, keine Einträge. Lehnt bei Claude ein Sicherheitsfilter eine Anfrage ab, beantwortet sie ein anderes Claude-Modell von Anthropic. Alle, die sich an deinem Home Assistant anmelden können, sehen alle Einträge.

## Fremde Bestandteile

zxing-wasm (MIT) mit zxing-cpp (Apache-2.0), Schriften Familjen Grotesk und Instrument Sans (SIL OFL 1.1). Die Lizenztexte liegen in `custom_components/familien_brain/lizenzen`.

Das Projekt gehört zu keinem der genannten Anbieter und Läden.

## Entwickeln

`pip install pytest-homeassistant-custom-component` und `pytest`. Die Tests nutzen nachgestellte Dienste und erfundene Daten.
