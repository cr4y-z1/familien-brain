# Dateien für Rudi und Willi

Das Familien Brain sucht Angebote und Ausflugsziele nicht selbst. Es holt einmal am Tag zwei Dateien aus einem GitHub-Repository, ohne KI. Wer die Dateien schreibt, ist egal, solange sie so aussehen wie hier beschrieben. Das Repository darf und sollte privat sein.

Beide Dateien liegen auf dem Hauptzweig im obersten Ordner, in UTF-8, jeweils höchstens 15 MB. Was fehlt oder ungültig ist, wird einzeln übersprungen. Ist eine Datei gar nicht lesbar, behält das Familien Brain den alten Stand und meldet es. Nie hinein gehören Namen, Adressen oder Zugangsdaten.

## angebote.json

```json
{
  "format": 1,
  "stand": "2027-01-04T04:10:00+01:00",
  "laeden": [
    {"id": "penny", "name": "Penny", "kette": "penny"},
    {"id": "edeka_m", "name": "EDEKA Musterstadt", "kette": "edeka", "url": "https://www.edeka.de/"}
  ],
  "angebote": {
    "penny": {
      "von": "2027-01-04", "bis": "2027-01-09", "stand": "2027-01-04",
      "umfang": "ganz", "quelle": "https://www.penny.de/angebote", "hinweis": "",
      "items": [
        {"n": "Kerrygold Butter", "m": "250 g", "p": 1.99, "a": 1.79, "k": "butter", "u": "https://www.penny.de/angebote/butter", "f": 0}
      ],
      "coupons": [
        {"n": "Windeln", "v": "20 %", "marke": "", "k": ["windeln"], "w": [], "alles": false, "bed": "ab 2 Packungen", "bis": "2027-01-31"}
      ],
      "bogen": {"datei": "bilder/penny.jpg", "sp": 15, "ze": 5}
    }
  }
}
```

**Die Datei ist immer der vollständige Stand.** Läden und Angebote, die nicht mehr darin stehen, verschwinden auch im Familien Brain. Konnte ein Laden heute nicht gelesen werden, bleibt sein letzter noch gültiger Stand in der Datei.

- `laeden`: Reihenfolge wie in der Anzeige, der erste ist ohne eigene Wahl der Hauptladen. `id` bleibt für immer gleich (Kleinbuchstaben, Ziffern, `_`), daran hängen Hauptladen und App-Schalter. `kette` ist eine aus `penny`, `aldi_nord`, `aldi_sued`, `kaufland`, `edeka`, `rewe`, `lidl`, `netto`, `rossmann`, `dm`, `andere`. Freiwillig: `kurz`, `app` (Name der App oder Karte), `url`.
- Schlüssel unter `angebote`: die `id` des Ladens. Ein zusätzlich gelesener Prospekt heißt `prospekt_{id}_{von}`, etwa `prospekt_edeka_m_2027-01-04`, Bildschirmfotos aus einer App `foto_{id}`. Steht dasselbe Angebot mehrfach da, zählt es einmal.
- `von`, `bis`, `stand`: JJJJ-MM-TT. `umfang`: `ganz`, `teil` oder `kein`. `hinweis`: ein Satz für die Familie, wenn etwas fehlt, sonst leer.
- `items`, höchstens 1500: `n` Marke und Artikel (Pflicht), `m` Menge wie `500 g`, `1,5 kg`, `2 x 150 g`, `6 Stück`, sonst leer, `p` Preis ohne App in Euro oder `null`, `a` Preis nur mit App oder Karte oder `null`; mindestens einer von beiden ist da. Freiwillig: `g` Grundpreis, wenn `m` keine Menge nennt, mit `ge` gleich `l` bei Litern, sonst Kilogramm; `ab` und `bis`, wenn sie vom Laden abweichen; `u` Produktseite; `t` gleich `true` bei Ware von der Frischetheke; `k` Sorte, einer der Schlüssel unten; `""`, wenn keiner wirklich passt. Fehlt `k`, rät das Familien Brain aus dem Namen und findet dann weniger; `f` Kachel auf dem Bogen ab 0; `fq` woher das Foto stammt. Keinen Alkohol.
- `coupons`, höchstens 100: `n` worauf (Pflicht), `v` Vorteil, `marke`, `k` Liste der Sorten, `w` Wortteile, falls keine Sorte passt, `alles` für den ganzen Einkauf, `bed` Bedingung, `ab`, `bis`.
- `bogen`, freiwillig: ein JPEG, PNG oder WebP im selben Repository mit allen Produktfotos als gleich große quadratische Kacheln, zeilenweise, `sp` Spalten und `ze` Zeilen. Üblich sind 150 Pixel je Kachel und 15 Spalten, höchstens 15 MB. Geholt wird er nur, wenn er sich geändert hat.

Sorten für `k`. Sie entscheiden, welches Angebot zu welchem Artikel auf dem Einkaufszettel passt: `tk_gemuese`, `tk_erbsen`, `tk_beeren`, `tk_spinat`, `fischstaebchen`, `pommes`, `pizza`, `pizzateig`, `blaetterteig`, `dosentomaten`, `tomatenmark`, `ketchup`, `mais`, `kidneybohnen`, `tortillachips`, `wraps`, `rinderhack`, `hackfleisch`, `haehnchen`, `wiener`, `bratwurst`, `speck`, `kochschinken`, `aufschnitt`, `schnitzel`, `lachs`, `kokosmilch`, `pflanzendrink`, `kakao`, `milchreis`, `milch`, `saure_sahne`, `sahne`, `butter`, `frischkaese`, `reibekaese`, `parmesan`, `mozzarella`, `feta`, `raclettekaese`, `kaesescheiben`, `kaese`, `quark`, `joghurt`, `eier`, `suesskartoffeln`, `kartoffeln`, `fruehlingszwiebeln`, `zwiebeln`, `knoblauch`, `suppengruen`, `paprika`, `tomaten`, `gurke`, `moehren`, `zucchini`, `brokkoli`, `pilze`, `salat`, `avocado`, `aepfel`, `apfelmus`, `bananen`, `birnen`, `erdbeeren`, `heidelbeeren`, `himbeeren`, `trauben`, `mandarinen`, `orangen`, `zitronen`, `kiwi`, `mango`, `ananas`, `melone`, `brezel`, `broetchen`, `toast`, `brot`, `nudeln`, `expressreis`, `reis`, `haferflocken`, `muesli`, `reiswaffeln`, `cracker`, `kekse`, `chips`, `schokolade`, `marmelade`, `nussnougat`, `oliven`, `oel`, `mehl`, `zucker`, `pesto`, `wasser`, `saft`, `limo`, `kaffee`, `tee`, `spuelsalz`, `klarspueler`, `windeln`, `feuchttuecher`, `babynahrung`, `zahnpasta`, `zahnbuerste`, `duschgel`, `handseife`, `waschmittel`, `weichspueler`, `spuelmittel`, `spuelmaschine`, `toilettenpapier`, `kuechenrolle`.

## ausfluege.json

```json
{
  "format": 1,
  "stand": "2027-01-04T04:20:00+01:00",
  "ideen": [
    {
      "id": "tierpark-musterstadt", "title": "Tierpark Musterstadt", "why": "Ziegen füttern und klettern. Bei Regen gibt es eine Halle.",
      "pic": "tiere", "where": "Musterstadt", "fahrt": 20, "drin": "beides", "ab": 2, "bis": 10, "dauer": 3,
      "kosten": "Erwachsene 6 Euro", "frei": false, "wann": "täglich 10 bis 18 Uhr", "von": "", "ende": "",
      "mit": ["Snacks"], "url": "https://tierpark.example/", "offen": false
    }
  ]
}
```

**Auch hier gilt der vollständige Stand**, höchstens 300 Ideen. Verschwindet eine Idee, entfernt das Familien Brain sie, außer die Familie hat sie gemerkt, geplant, bewertet oder abgelehnt. Was die Familie dazu eingetragen hat, bleibt bei jedem Abruf erhalten.

- `id`: bleibt je Ziel oder Veranstaltung immer gleich (Kleinbuchstaben, Ziffern, `_`, `-`, höchstens 80 Zeichen). Pflicht sind `id`, `title` und `url`.
- `pic`: eine aus `wald`, `tiere`, `spielplatz`, `wasser`, `museum`, `theater`, `sport`, `hof`, `fest`, `basteln`, `schnee`, `zuhause`, `backen`, `buch`, `licht`, `rad`.
- `fahrt`: Minuten mit dem Auto. `drin`: `ja`, `nein` oder `beides`. `ab`, `bis`: Alter in Jahren. `dauer`: Stunden vor Ort. `von`, `ende`: JJJJ-MM-TT, nur bei Terminen. `offen`: `true`, wenn die Angaben nicht von der Seite selbst belegt sind.

## Zeitpunkt

Das Familien Brain holt die Dateien ab Werk um 4:50 Uhr. Sie sollten also bis etwa 4:30 Uhr fertig sein. Beide Dateien und der Bogen gehören in einen gemeinsamen Commit, damit nichts halb fertig abgeholt wird.
