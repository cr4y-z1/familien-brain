"""Anmeldung mit dem eigenen ChatGPT-Konto („Sign in with ChatGPT“ für quelloffene, selbst betriebene Programme).

Ablauf und Regeln: https://developers.openai.com/siwc/token-sharing-open-source. Die Anmeldung läuft vollständig bei OpenAI. Zurück geht es immer an 127.0.0.1,
also an das Gerät mit dem Browser und nicht an Home Assistant; deshalb fügt der Mensch die Adresse der letzten Seite in den Dialog ein.
Der Code darin ist ohne den hier gebliebenen Prüfschlüssel (PKCE) wertlos.
"""

from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass, field
import hashlib
import hmac
import json
import re
import secrets
import time
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit
import uuid

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from .const import DOMAIN, LOGGER, TITEL

AUSSTELLER = "https://auth.openai.com"
RESSOURCE = "https://api.openai.com/v1"
RECHT = "chatgpt.tokens.use.direct"
RECHTE = f"openid profile email offline_access resource.invoke {RECHT}"
ZURUECK = "http://127.0.0.1:51736/auth/callback"
NEU = "dynamic_agent_client"
CLIENT_ID = re.compile(r"^[A-Za-z0-9_-]{1,200}$")
# Danach hilft nur eine neue Anmeldung
ABGELAUFEN = {"invalid_grant", "invalid_refresh_token", "token_expired", "refresh_token_expired", "refresh_token_invalidated", "refresh_token_reused"}
VORLAUF = 120
AUFFRISCHEN = 7 * 86400


class KontoFehler(Exception):
    """Fehler mit einem Schlüssel für den Dialog; endgueltig heißt: neu anmelden."""

    def __init__(self, code: str, text: str = "", endgueltig: bool = False) -> None:
        """Code merken."""
        super().__init__(text or code)
        self.code = code
        self.endgueltig = endgueltig


def _zufall() -> str:
    return secrets.token_urlsafe(32)


async def _json(hass: HomeAssistant, art: str, url: str, **kw: Any) -> tuple[int, Any]:
    try:
        async with async_get_clientsession(hass).request(art, url, timeout=aiohttp.ClientTimeout(total=30), allow_redirects=False, **kw) as r:
            text = await r.text()
            try:
                return r.status, json.loads(text) if text else {}
            except ValueError:
                return r.status, {}
    except (aiohttp.ClientError, TimeoutError) as e:
        raise KontoFehler("cannot_connect", f"OpenAI ist nicht erreichbar ({type(e).__name__})") from e


async def _dienst(hass: HomeAssistant) -> dict[str, str]:
    """Adressen der Anmeldung; alle müssen zu OpenAI gehören."""
    status, d = await _json(hass, "GET", AUSSTELLER + "/.well-known/openid-configuration")
    namen = ("authorization_endpoint", "token_endpoint", "jwks_uri", "revocation_endpoint")
    if status != 200 or not isinstance(d, dict) or d.get("issuer") != AUSSTELLER or not all(str(d.get(n)).startswith(AUSSTELLER + "/") for n in namen):
        raise KontoFehler("cannot_connect", f"Unerwartete Angaben zur Anmeldung (HTTP {status})")
    return d


async def _tausche(hass: HomeAssistant, dienst: dict[str, str], felder: dict[str, str]) -> dict[str, Any]:
    """Anfrage an den Token-Dienst. Fehlertexte enthalten nie Zugangsdaten."""
    status, d = await _json(hass, "POST", dienst["token_endpoint"], data={**felder, "resource": RESSOURCE})
    if not isinstance(d, dict):
        d = {}
    if status != 200:
        f = d.get("error")
        code = f if isinstance(f, str) else (f or {}).get("code") if isinstance(f, dict) else d.get("code")
        code = str(code or f"http_{status}")[:80]
        raise KontoFehler("cannot_connect" if status >= 500 or status == 429 else "anmeldung_abgelehnt", f"OpenAI meldet {code}", code in ABGELAUFEN)
    return d


def _felder(d: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(d.get("access_token"), str) or not isinstance(d.get("refresh_token"), str) or not isinstance(d.get("expires_in"), (int, float)):
        raise KontoFehler("anmeldung_abgelehnt", "Die Antwort von OpenAI ist unvollständig")
    return {"access_token": d["access_token"], "refresh_token": d["refresh_token"], "ablauf": time.time() + d["expires_in"], "stand": time.time()}


async def _pruefe_ausweis(hass: HomeAssistant, dienst: dict[str, str], ausweis: Any, client_id: str, nonce: str | None) -> dict[str, Any]:
    """Das ID-Token prüfen: Unterschrift, Aussteller, Empfänger, Ablauf, Nonce."""
    import jwt  # noqa: PLC0415

    status, d = await _json(hass, "GET", dienst["jwks_uri"])
    if status != 200 or not isinstance(d, dict) or not d.get("keys"):
        raise KontoFehler("cannot_connect", "Die Schlüssel von OpenAI sind nicht abrufbar")
    try:
        kid = jwt.get_unverified_header(ausweis).get("kid")
        s = next(k for k in d["keys"] if k.get("kid") == kid)
        a = jwt.decode(ausweis, jwt.PyJWK(s, algorithm="RS256").key, algorithms=["RS256"], audience=client_id, issuer=AUSSTELLER, leeway=30, options={"require": ["iss", "aud", "exp", "iat", "sub"]})
    except (jwt.PyJWTError, StopIteration, TypeError, AttributeError) as e:
        raise KontoFehler("anmeldung_abgelehnt", f"Das Konto ließ sich nicht prüfen ({type(e).__name__})") from e
    if (nonce is not None and a.get("nonce") != nonce) or a.get("azp", client_id) != client_id or not a["sub"]:
        raise KontoFehler("anmeldung_abgelehnt", "Das Konto passt nicht zu dieser Anmeldung")
    return a


@dataclass
class Anmeldung:
    """Ein Anmeldeversuch. alt ist ein schon bekanntes Konto, das neu angemeldet wird."""

    hass: HomeAssistant
    geraet: str
    alt: dict[str, Any] = field(default_factory=dict)
    client_id: str = ""
    link: str = ""

    async def beginne(self) -> None:
        """Neuer Link mit frischen Einmalwerten."""
        self._dienst = await _dienst(self.hass)
        self._state, self._nonce, self._pruef = _zufall(), _zufall(), _zufall()
        self.client_id = self.client_id or self.alt.get("client_id", "")
        p = {
            "client_id": self.client_id or NEU, "ext_agent_host_id": self.geraet, "response_type": "code", "redirect_uri": ZURUECK, "scope": RECHTE, "resource": RESSOURCE,
            "state": self._state, "nonce": self._nonce, "code_challenge_method": "S256",
            "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(self._pruef.encode()).digest()).rstrip(b"=").decode(),
        }
        if not self.client_id:
            p["agent_name_hint"] = TITEL
        if self.alt.get("email"):
            p["login_hint"] = self.alt["email"]
        if self.alt.get("ohne_recht"):
            p["prompt"] = "consent"
        self.link = self._dienst["authorization_endpoint"] + "?" + urlencode(p)

    def _lies(self, text: str) -> str:
        """Den Code aus der eingefügten Adresse holen."""
        q = parse_qs(urlsplit(text.strip()).query)
        eins = {k: v[0] for k, v in q.items() if len(v) == 1}
        if "state" not in eins or not ("code" in eins or "error" in eins):
            raise KontoFehler("adresse_unvollstaendig")
        if not hmac.compare_digest(eins["state"].encode(), self._state.encode()):
            raise KontoFehler("adresse_alt")
        if "error" in eins:
            raise KontoFehler("zustimmung_fehlt", eins["error"][:80])
        cid = eins.get("client_id") or self.client_id
        if not CLIENT_ID.match(cid) or cid == NEU or (self.client_id and cid != self.client_id):
            raise KontoFehler("anmeldung_abgelehnt", "Die Registrierung ist unvollständig")
        self.client_id = cid
        return eins["code"]

    async def fertig(self, text: str) -> dict[str, Any]:
        """Adresse auswerten, Code eintauschen, Konto prüfen."""
        code = self._lies(text)
        d = await _tausche(self.hass, self._dienst, {"grant_type": "authorization_code", "client_id": self.client_id, "code": code, "code_verifier": self._pruef, "redirect_uri": ZURUECK})
        a = await _pruefe_ausweis(self.hass, self._dienst, d.get("id_token"), self.client_id, self._nonce)
        if self.alt.get("sub") and a["sub"] != self.alt["sub"]:
            raise KontoFehler("anderes_konto")
        if RECHT not in str(d.get("scope") or "").split():
            self.alt = {**self.alt, "ohne_recht": True}
            raise KontoFehler("zustimmung_fehlt")
        return {"client_id": self.client_id, "sub": a["sub"], "email": str(a.get("email") or ""), "name": str(a.get("name") or ""), **_felder(d)}


class Konten:
    """Die angemeldeten Konten, getrennt von den Einstellungen gespeichert (nur für den Besitzer lesbar)."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Speicher anlegen."""
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.chatgpt", private=True, atomic_writes=True)
        self._daten: dict[str, Any] | None = None
        self._sperre = asyncio.Lock()

    async def _lade(self) -> dict[str, Any]:
        if self._daten is None:
            self._daten = await self._store.async_load() or {"geraet": f"urn:uuid:{uuid.uuid4()}", "konten": {}}
        return self._daten

    async def geraet(self) -> str:
        """Feste, zufällige Kennung dieser Installation; gespeichert, bevor sie das erste Mal hinausgeht."""
        async with self._sperre:
            d = await self._lade()
            await self._store.async_save(d)
            return d["geraet"]

    async def hole(self, kennung: str) -> dict[str, Any]:
        """Ein Konto oder leer."""
        async with self._sperre:
            return dict((await self._lade())["konten"].get(kennung) or {})

    async def setze(self, kennung: str, konto: dict[str, Any]) -> None:
        """Konto speichern."""
        async with self._sperre:
            (await self._lade())["konten"][kennung] = konto
            await self._store.async_save(self._daten)

    async def token(self, kennung: str) -> str:
        """Gültiges Zugangstoken, bei Bedarf erneuert. Erneuern läuft nie doppelt, weil jedes Token nur einmal gilt."""
        async with self._sperre:
            k = (await self._lade())["konten"].get(kennung)
            if not k or not k.get("refresh_token"):
                raise KontoFehler("anmeldung_abgelehnt", "Das ChatGPT-Konto ist nicht mehr angemeldet", True)
            if k["ablauf"] > time.time() + VORLAUF:
                return k["access_token"]
            # Auch wenn die Anfrage abgebrochen wird, muss das neue Token gespeichert werden
            return await asyncio.shield(self.hass.async_create_task(self._erneuere(kennung, k)))

    async def _erneuere(self, kennung: str, k: dict[str, Any]) -> str:
        try:
            d = await _tausche(self.hass, await _dienst(self.hass), {"grant_type": "refresh_token", "client_id": k["client_id"], "refresh_token": k["refresh_token"]})
            neu = {**k, **_felder(d)}
        except KontoFehler as e:
            if e.endgueltig:
                self._daten["konten"][kennung] = {x: y for x, y in k.items() if x not in ("access_token", "refresh_token")}
                await self._store.async_save(self._daten)
            raise
        self._daten["konten"][kennung] = neu
        await self._store.async_save(self._daten)
        return neu["access_token"]

    async def auffrischen(self) -> None:
        """Wenig genutzte Konten erneuern; ohne Erneuerung endet die Anmeldung nach 30 Tagen."""
        for kennung, k in list((await self._lade())["konten"].items()):
            if k.get("refresh_token") and k.get("stand", 0) < time.time() - AUFFRISCHEN:
                try:
                    await self.token(kennung)
                except KontoFehler as e:
                    LOGGER.warning("ChatGPT-Anmeldung: %s", e)

    async def abgleichen(self, behalten: set[str]) -> None:
        """Konten abmelden und löschen, die in den Einstellungen nicht mehr vorkommen."""
        async with self._sperre:
            d = await self._lade()
            weg = [d["konten"].pop(k) for k in list(d["konten"]) if k not in behalten]
            if weg:
                await self._store.async_save(d)
        for k in weg:
            if not k.get("refresh_token"):
                continue
            try:
                s, _ = await _json(self.hass, "POST", (await _dienst(self.hass))["revocation_endpoint"], data={"token": k["refresh_token"], "token_type_hint": "refresh_token", "client_id": k["client_id"]})
            except KontoFehler:
                s = 0
            if s != 200:
                LOGGER.warning("Die Abmeldung bei OpenAI ließ sich nicht bestätigen. Trenne die Verbindung zum Familien Brain bitte auch in den Einstellungen von ChatGPT.")

    async def entfernen(self) -> None:
        """Alles abmelden und die Datei löschen."""
        await self.abgleichen(set())
        await self._store.async_remove()
        self._daten = None


def konten(hass: HomeAssistant) -> Konten:
    """Die Konten dieser Installation."""
    return hass.data.setdefault(f"{DOMAIN}_konten", Konten(hass))
