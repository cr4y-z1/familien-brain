"""Einrichtung und Einstellungen."""

from __future__ import annotations

from datetime import timedelta
import re
from typing import Any

import voluptuous as vol

from homeassistant.components.file_upload import process_uploaded_file
from homeassistant.components.http.auth import async_sign_path
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er, selector as s

from .aufgaben import lies_zeiten
from .caldav import START, CalDAV, KalenderFehler
from .const import CHATGPT, CLAUDE, DOMAIN, KETTEN, LOGGER, MODELL_CLAUDE, OHNE, TAGE, TITEL, ZEITEN
from .daten import DatenFehler, lies
from .ha_wahl import SCHLUESSEL, auswahl, nimmt_neues, ziel
from .ki import KIFehler, ki_fuer
from .post import PostFehler, pruefe

GEHEIM = s.TextSelector(s.TextSelectorConfig(type=s.TextSelectorType.PASSWORD, autocomplete="off"))
TEXT = s.TextSelector()


def _wahl(optionen: list, key: str | None = None, **kw: Any) -> s.SelectSelector:
    return s.SelectSelector(s.SelectSelectorConfig(options=optionen, mode=s.SelectSelectorMode.DROPDOWN, **({"translation_key": key} if key else {}), **kw))


ANBIETER = s.SelectSelector(s.SelectSelectorConfig(options=[CLAUDE, CHATGPT, OHNE], translation_key="anbieter", mode=s.SelectSelectorMode.LIST))


async def _modelle(hass: HomeAssistant, ki: dict[str, Any]) -> tuple[list[tuple[str, str]], str]:
    """Modelle holen und dabei den Schlüssel prüfen; dazu ein Fehlerschlüssel."""
    if not ki.get("schluessel"):
        return [], "schluessel_fehlt"
    try:
        k = ki_fuer(hass, ki)
        l = await k.modelle() if k else []
    except KIFehler as e:
        return [], "invalid_auth" if e.code == "not_granted" else "cannot_connect"
    except Exception:  # noqa: BLE001
        LOGGER.exception("KI-Zugang prüfen")
        return [], "unknown"
    return l, "" if l else "keine_modelle"


def _vorgabe(anbieter: str, modelle: list[tuple[str, str]]) -> str:
    ids = [m[0] for m in modelle]
    return MODELL_CLAUDE if anbieter == CLAUDE and MODELL_CLAUDE in ids else ids[0]


class _KISchritte:
    """Die beiden KI-Seiten, gemeinsam für Einrichtung und Einstellungen."""

    hass: HomeAssistant
    _ki: dict[str, Any]
    _liste: list[tuple[str, str]]

    def _alt(self) -> dict[str, Any]:
        return {}

    async def _ki_fertig(self, ki: dict[str, Any] | None) -> ConfigFlowResult:
        raise NotImplementedError

    async def _ki_seite(self, schritt: str, x: dict[str, Any] | None) -> ConfigFlowResult:
        fehler, alt = {}, self._alt()
        if x is not None:
            if x["anbieter"] == OHNE:
                return await self._ki_fertig(None)
            gleich = alt.get("anbieter") == x["anbieter"]
            self._ki = {"anbieter": x["anbieter"], "schluessel": (x.get("schluessel") or "").strip() or (alt.get("schluessel", "") if gleich else ""), **({k: alt[k] for k in ("modell", "aufwand", "adresse") if k in alt} if gleich else {})}
            if x.get("adresse"):
                self._ki["adresse"] = x["adresse"]
            self._liste, f = await _modelle(self.hass, self._ki)
            if not f:
                return await self.async_step_modell()
            fehler["base"] = f
        return self._ki_formular(schritt, x, fehler)

    def _ki_formular(self, schritt: str, x: dict[str, Any] | None, fehler: dict[str, str]) -> ConfigFlowResult:
        alt = self._alt()
        return self.async_show_form(  # type: ignore[attr-defined]
            step_id=schritt, errors=fehler,
            data_schema=vol.Schema({vol.Required("anbieter", default=(x or alt).get("anbieter", CLAUDE if not alt else OHNE)): ANBIETER, vol.Optional("schluessel"): GEHEIM}),
        )

    async def async_step_modell(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Modell und Gründlichkeit."""
        if x is not None:
            return await self._ki_fertig({**self._ki, "modell": x["modell"].strip(), "aufwand": x["aufwand"]})
        return self.async_show_form(  # type: ignore[attr-defined]
            step_id="modell",
            data_schema=vol.Schema({
                vol.Required("modell", default=self._ki.get("modell") or _vorgabe(self._ki["anbieter"], self._liste)): _wahl([s.SelectOptionDict(value=i, label=n) for i, n in self._liste], custom_value=True),
                vol.Required("aufwand", default=self._ki.get("aufwand") or "medium"): _wahl(["low", "medium", "high"], "aufwand"),
            }),
        )


class FamilienBrainFlow(_KISchritte, ConfigFlow, domain=DOMAIN):
    """Erste Einrichtung: nur die KI, alles andere steht danach in den Einstellungen."""

    VERSION = 1

    async def async_step_user(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Start."""
        return await self._ki_seite("user", x)

    async def _ki_fertig(self, ki: dict[str, Any] | None) -> ConfigFlowResult:
        return self.async_create_entry(title=TITEL, data={}, options={"ki": ki} if ki else {})

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        """Einstellungen."""
        return Einstellungen()


class Einstellungen(_KISchritte, OptionsFlow):
    """Menü mit einer Seite je Thema."""

    def _alt(self) -> dict[str, Any]:
        return self.config_entry.options.get("ki") or {}

    def _speichern(self, name: str, wert: Any) -> ConfigFlowResult:
        o = {**self.config_entry.options, name: wert}
        if not wert:
            o.pop(name, None)
        return self.async_create_entry(data=o)

    async def async_step_init(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Übersicht."""
        return self.async_show_menu(step_id="init", menu_options=["ki", "ha_kalender", "todo_listen", *(["kalender"] if self.config_entry.options.get("kalender") or not auswahl(self.hass, self.config_entry, "calendar") else []), "post", "bericht", "laeden", "zeiten", "daten"])

    async def async_step_ki(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """KI."""
        return await self._ki_seite("ki", x)

    async def _ki_fertig(self, ki: dict[str, Any] | None) -> ConfigFlowResult:
        return self._speichern("ki", ki)

    # Kalender und Listen aus Home Assistant
    def _aus_ha(self, art: str, *, nur_neu: bool = False) -> s.EntitySelector:
        """Auswahl ohne die eigenen Entitäten."""
        r = er.async_get(self.hass)
        eigene = [e.entity_id for e in er.async_entries_for_config_entry(r, self.config_entry.entry_id) if e.domain == art]
        return s.EntitySelector(s.EntitySelectorConfig(domain=art, exclude_entities=eigene, multiple=not nur_neu))

    async def _ha_seite(self, art: str, x: dict[str, Any] | None) -> ConfigFlowResult:
        """Was gelesen wird und wohin Neues kommt."""
        fehler, (name, feld) = {}, SCHLUESSEL[art]
        if x is not None:
            wahl, neu = x.get(feld) or [], x.get("neu") or ""
            if neu and neu not in wahl:
                fehler["neu"] = "nicht_gewaehlt"
            elif neu and not nimmt_neues(self.hass, neu):
                fehler["neu"] = "nur_lesbar"
            elif not neu and sum(nimmt_neues(self.hass, e) for e in wahl) > 1:
                fehler["neu"] = "ziel_fehlt"
            else:
                return self._speichern(name, {feld: wahl, "neu": neu})
            v = x
        else:
            wahl = auswahl(self.hass, self.config_entry, art)
            v = {feld: wahl, "neu": ziel(self.hass, self.config_entry, art, wahl)}
        return self.async_show_form(step_id=name, errors=fehler, data_schema=vol.Schema({
            vol.Optional(feld, default=v.get(feld) or []): self._aus_ha(art), vol.Optional("neu", description={"suggested_value": v.get("neu") or None}): self._aus_ha(art, nur_neu=True),
        }))

    async def async_step_ha_kalender(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Kalender, die Home Assistant schon kennt."""
        return await self._ha_seite("calendar", x)

    async def async_step_todo_listen(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """To-do-Listen, die Home Assistant schon kennt."""
        return await self._ha_seite("todo", x)

    # Kalender direkt bei Apple
    async def async_step_kalender(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Zugang zum Apple-Kalender."""
        fehler, alt = {}, self.config_entry.options.get("kalender") or {}
        if x is not None:
            if x.get("trennen"):
                return self._speichern("kalender", None)
            self._kal = {**alt, "benutzer": (x.get("benutzer") or "").strip(), "passwort": (x.get("passwort") or "").strip() or alt.get("passwort", ""), "start": (x.get("start") or START).strip()}
            if not self._kal["benutzer"] or not self._kal["passwort"]:
                fehler["base"] = "schluessel_fehlt"
            elif not self._kal["start"].startswith("https://") and not self._kal["start"].startswith("http://127.0.0.1"):
                fehler["start"] = "nur_https"
            else:
                try:
                    self._namen = list(dict.fromkeys(k.name for k in await CalDAV(self.hass, self._kal["benutzer"], self._kal["passwort"], self._kal["start"]).kalender()))
                    if self._namen:
                        return await self.async_step_kalender_wahl()
                    fehler["base"] = "keine_kalender"
                except KalenderFehler as e:
                    fehler["base"] = "invalid_auth" if e.zugang else "cannot_connect"
        v = x or alt
        return self.async_show_form(step_id="kalender", errors=fehler, data_schema=vol.Schema({
            vol.Optional("benutzer", description={"suggested_value": v.get("benutzer")}): TEXT, vol.Optional("passwort"): GEHEIM, vol.Optional("start", default=v.get("start") or START): TEXT,
            **({vol.Optional("trennen", default=False): s.BooleanSelector()} if alt else {}),
        }))

    async def async_step_kalender_wahl(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Welche Kalender gelesen werden und wohin die App schreibt."""
        if x is not None:
            schreib = x.get("schreiben") or ""
            return self._speichern("kalender", {**self._kal, "lesen": x["lesen"], "schreiben": "" if schreib == OHNE else schreib})
        return self.async_show_form(step_id="kalender_wahl", data_schema=vol.Schema({
            vol.Required("lesen", default=[n for n in self._kal.get("lesen", []) if n in self._namen]): _wahl(self._namen, multiple=True),
            vol.Required("schreiben", default=self._kal["schreiben"] if self._kal.get("schreiben") in self._namen else OHNE): _wahl([OHNE, *self._namen], "schreiben"),
        }))

    # Postfach
    async def async_step_post(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Postfach über IMAP."""
        fehler, alt = {}, self.config_entry.options.get("post") or {}
        if x is not None:
            if x.get("trennen"):
                return self._speichern("post", None)
            c = {**alt, "server": (x.get("server") or "").strip(), "port": int(x["port"]), "benutzer": (x.get("benutzer") or "").strip(), "passwort": x.get("passwort") or alt.get("passwort", ""), "ordner": (x.get("ordner") or "INBOX").strip()}
            if not c["server"] or not c["benutzer"] or not c["passwort"]:
                fehler["base"] = "schluessel_fehlt"
            else:
                try:
                    await self.hass.async_add_executor_job(pruefe, c)
                    return self._speichern("post", c)
                except PostFehler as e:
                    fehler["base"] = "invalid_auth" if e.zugang else "ordner_fehlt" if "Mailordner" in str(e) else "cannot_connect"
        v = x or alt
        return self.async_show_form(step_id="post", errors=fehler, data_schema=vol.Schema({
            vol.Optional("server", description={"suggested_value": v.get("server")}): TEXT, vol.Required("port", default=v.get("port", 993)): s.NumberSelector(s.NumberSelectorConfig(min=1, max=65535, mode=s.NumberSelectorMode.BOX)),
            vol.Optional("benutzer", description={"suggested_value": v.get("benutzer")}): TEXT, vol.Optional("passwort"): GEHEIM, vol.Optional("ordner", default=v.get("ordner", "INBOX")): TEXT,
            **({vol.Optional("trennen", default=False): s.BooleanSelector()} if alt else {}),
        }))

    # Morgenbericht
    async def async_step_bericht(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Wohin der Morgenbericht geht."""
        if x is not None:
            return self._speichern("bericht", {k: v for k, v in x.items() if v})
        alt = self.config_entry.options.get("bericht") or {}
        dienste = [n for n in self.hass.services.async_services_for_domain("notify") if n not in ("notify", "send_message", "persistent_notification")]
        namen = [s.SelectOptionDict(value=n, label=n.removeprefix("mobile_app_").replace("_", " ")) for n in sorted(dienste)] + [s.SelectOptionDict(value=e.entity_id, label=e.name) for e in self.hass.states.async_all("notify")]
        namen += [s.SelectOptionDict(value=z, label=z) for z in alt.get("ziele", []) if not any(o["value"] == z for o in namen)]
        return self.async_show_form(step_id="bericht", data_schema=vol.Schema({
            vol.Optional("ziele", default=alt.get("ziele", [])): _wahl(namen, multiple=True),
            vol.Required("oeffnen", default=bool(alt.get("oeffnen"))): s.BooleanSelector(),
            vol.Optional("wetter", description={"suggested_value": alt.get("wetter")}): s.EntitySelector(s.EntitySelectorConfig(domain="weather")),
        }))

    # Läden
    async def async_step_laeden(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Läden: Übersicht."""
        return self.async_show_menu(step_id="laeden", menu_options=["laden_neu", "laden_weg"])

    def _laeden(self) -> list[dict[str, Any]]:
        from .const import LAEDEN  # noqa: PLC0415

        return list(self.config_entry.options.get("laeden") or [{"id": k, "name": KETTEN[k]["kurz"], "kette": k} for k in LAEDEN])

    async def async_step_laden_neu(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Laden hinzufügen."""
        fehler, l = {}, self._laeden()
        if x is not None:
            kette, filiale, url = x["kette"], (x.get("filiale") or "").strip(), (x.get("url") or "").strip()
            name = (x.get("name") or "").strip() or KETTEN[kette]["kurz"]
            if url and not url.startswith("https://"):
                fehler["url"] = "nur_https"
            elif filiale and kette == "kaufland" and not re.fullmatch(r"DE\d+", filiale):
                fehler["filiale"] = "filiale"
            elif kette == "andere" and not x.get("name"):
                fehler["name"] = "name_fehlt"
            else:
                # Derselbe Laden ohne Filiale wird ergänzt statt doppelt geführt
                alt = next((y for y in l if y["kette"] == kette and kette != "andere" and (y["name"] == name or not (y.get("filiale") or y.get("url")))), None)
                kennung = alt["id"] if alt else kette
                n = 2
                while not alt and any(y["id"] == kennung for y in l):
                    kennung, n = f"{kette}_{n}", n + 1
                neu = {"id": kennung, "name": name[:60], "kette": kette, **({"filiale": filiale[:40]} if filiale else {}), **({"url": url} if url else {})}
                return self._speichern("laeden", [neu if y is alt else y for y in l] if alt else [*l, neu])
        return self.async_show_form(step_id="laden_neu", errors=fehler, data_schema=vol.Schema({
            vol.Required("kette", default=(x or {}).get("kette", "edeka")): _wahl([s.SelectOptionDict(value=k, label=v["kurz"]) for k, v in KETTEN.items()]),
            vol.Optional("name", description={"suggested_value": (x or {}).get("name")}): TEXT, vol.Optional("filiale", description={"suggested_value": (x or {}).get("filiale")}): TEXT, vol.Optional("url", description={"suggested_value": (x or {}).get("url")}): TEXT,
        }))

    async def async_step_laden_weg(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Läden entfernen."""
        fehler, l = {}, self._laeden()
        if x is not None:
            rest = [y for y in l if y["id"] not in x["weg"]]
            if rest:
                return self._speichern("laeden", rest)
            fehler["base"] = "ein_laden"
        return self.async_show_form(step_id="laden_weg", errors=fehler, data_schema=vol.Schema({vol.Required("weg", default=[]): _wahl([s.SelectOptionDict(value=y["id"], label=y["name"]) for y in l], multiple=True)}))

    # Zeiten
    async def async_step_zeiten(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Wann die Mitarbeiter von selbst arbeiten."""
        fehler, alt = {}, self.config_entry.options.get("zeiten") or {}
        # Kalender aus Home Assistant liest das Familien Brain laufend; feste Zeiten braucht nur die direkte Verbindung zu Apple
        namen = [n for n in ZEITEN if n != "kalender" or (self.config_entry.options.get("kalender") and not auswahl(self.hass, self.config_entry, "calendar"))]
        if x is not None:
            fehler = {n: "zeit" for n in namen if lies_zeiten(x.get(n, "")) is None}
            if not fehler:
                return self._speichern("zeiten", {**{n: alt[n] for n in ZEITEN if n in alt}, **{n: x.get(n, "") for n in namen}, **{f"{n}_tage": x.get(f"{n}_tage", []) for n in TAGE}})
        v = x if x is not None else {**ZEITEN, **{f"{n}_tage": t for n, t in TAGE.items()}, **alt}
        felder: dict[Any, Any] = {}
        for n in namen:
            felder[vol.Optional(n, description={"suggested_value": v.get(n, "")})] = TEXT
            if n in TAGE:
                felder[vol.Optional(f"{n}_tage", default=v.get(f"{n}_tage", []))] = _wahl([str(i) for i in range(7)], "tage", multiple=True)
        return self.async_show_form(step_id="zeiten", errors=fehler, data_schema=vol.Schema(felder))

    # Daten
    async def async_step_daten(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Sichern oder übernehmen."""
        return self.async_show_menu(step_id="daten", menu_options=["einlesen", "sichern"])

    async def async_step_sichern(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Adresse zum Herunterladen, zehn Minuten gültig."""
        if x is not None:
            return self.async_create_entry(data=dict(self.config_entry.options))
        return self.async_show_form(step_id="sichern", data_schema=vol.Schema({}), description_placeholders={"adresse": async_sign_path(self.hass, "/api/familien_brain/sicherung", timedelta(minutes=10))})

    async def async_step_einlesen(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Sicherung übernehmen."""
        fehler = {}
        if x is not None:
            hass, b = self.hass, self.hass.data.get(DOMAIN)

            def lesen():
                with process_uploaded_file(hass, x["datei"]) as p:
                    return lies(p)

            try:
                sammlungen, laeden, bilder = await hass.async_add_executor_job(lesen)
            except DatenFehler, ValueError:
                fehler["base"] = "datei"
            else:
                if b is None:
                    return self.async_abort(reason="nicht_bereit")
                for i, bild in bilder.items():
                    await b.speicher.bild_speichern(bild, i)
                for n in b.speicher.daten:
                    if n in sammlungen or x["leeren"]:
                        b.speicher.ersetze(n, sammlungen.get(n, {}), x["leeren"])
                # Der alte Abgleichstand passt nicht zu den übernommenen To-dos; Listen.abgleichen verknüpft sie neu über den Titel
                b.speicher.loesche("settings", "todo_sync")
                b.vorgaben()
                if b.listen.listen:
                    b.listen.bald()
                await b.speicher.sichern()
                self._neu_laeden = laeden
                self._zahlen = {"eintraege": str(sum(len(d) for d in sammlungen.values())), "fotos": str(len(bilder))}
                return await self.async_step_eingelesen()
        return self.async_show_form(step_id="einlesen", errors=fehler, data_schema=vol.Schema({vol.Required("datei"): s.FileSelector(s.FileSelectorConfig(accept=".zip,application/zip")), vol.Required("leeren", default=False): s.BooleanSelector()}))

    async def async_step_eingelesen(self, x: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ergebnis zeigen."""
        if x is not None:
            o = dict(self.config_entry.options)
            return self._speichern("laeden", self._neu_laeden or o.get("laeden"))
        return self.async_show_form(step_id="eingelesen", data_schema=vol.Schema({}), description_placeholders=self._zahlen)
