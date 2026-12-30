"""Anfragen an die eingerichtete KI: Claude (Anthropic) oder ChatGPT (OpenAI)."""

from __future__ import annotations

import base64
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
import json
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.httpx_client import get_async_client

from .const import CHATGPT, CHATGPT_KONTO, CLAUDE, LOGGER
from .konto import RESSOURCE, KontoFehler, konten

RUNDEN = 14
MAX_TOKENS = 32000
ZEITLIMIT = 600.0
LIMIT = re.compile(r"rate|quota|limit_exceeded")

Ausfuehren = Callable[[str, dict[str, Any]], Awaitable[tuple[str, bool]]]
Mitlesen = Callable[[str, bool], None]


class KIFehler(Exception):
    """Fehler mit einem Code, den die App in einen Satz übersetzt."""

    def __init__(self, code: str, text: str = "") -> None:
        """Code merken."""
        super().__init__(text or code)
        self.code = code


@dataclass
class Antwort:
    """Ergebnis einer Anfrage."""

    text: str = ""
    gekuerzt: bool = False
    quellen: list[dict[str, str]] = field(default_factory=list)


@dataclass
class Werkzeug:
    """Ein Werkzeug, das die KI aufrufen darf."""

    name: str
    beschreibung: str
    schema: dict[str, Any]


def lies_json(text: str) -> Any:
    """JSON aus einer Antwort holen, auch wenn Text oder ein Codeblock drum herum steht."""
    s = re.sub(r"^\s*```(?:json)?|```\s*$", "", text).strip()
    for a, z in (("{", "}"), ("[", "]")):
        i, j = s.find(a), s.rfind(z)
        if 0 <= i < j:
            try:
                return json.loads(s[i : j + 1])
            except ValueError:
                continue
    raise KIFehler("invalid_json", "Die Antwort war kein lesbares JSON")


def pruefe(schema: dict[str, Any], wert: Any, pfad: str = "") -> str:
    """Eingaben eines Werkzeugs grob gegen sein Schema prüfen. Leer heißt: in Ordnung."""
    arten = {"object": dict, "array": list, "string": str, "number": (int, float), "integer": int, "boolean": bool}
    art = schema.get("type")
    if isinstance(art, str) and art in arten:
        if not isinstance(wert, arten[art]) or (art in ("number", "integer") and isinstance(wert, bool)):
            return f"{pfad or 'Eingabe'} muss {art} sein"
    if "enum" in schema and wert not in schema["enum"]:
        return f"{pfad or 'Eingabe'} hat keinen erlaubten Wert"
    if isinstance(wert, dict):
        for name in schema.get("required", []):
            if name not in wert:
                return f"{pfad + '.' if pfad else ''}{name} fehlt"
        for name, teil in (schema.get("properties") or {}).items():
            if name in wert and (f := pruefe(teil, wert[name], f"{pfad + '.' if pfad else ''}{name}")):
                return f
    if isinstance(wert, list) and isinstance(schema.get("items"), dict):
        for n, x in enumerate(wert):
            if f := pruefe(schema["items"], x, f"{pfad}[{n}]"):
                return f
    return ""


class KI:
    """Gemeinsame Oberfläche beider Anbieter."""

    name = ""

    def __init__(self, hass: HomeAssistant, daten: dict[str, Any]) -> None:
        """Einstellungen übernehmen."""
        self.hass = hass
        self.schluessel = str(daten.get("schluessel") or "")
        self.modell = str(daten.get("modell") or "")
        self.aufwand = daten.get("aufwand") or "medium"
        self.adresse = daten.get("adresse") or None  # nur für Tests
        self._client: Any = None
        self._ohne: set[str] = set()

    async def client(self) -> Any:
        """Client anlegen; das Laden der Bibliothek darf Home Assistant nicht aufhalten."""
        if self._client is None:
            http = get_async_client(self.hass)
            self._client = await self.hass.async_add_executor_job(self._baue, http)
        return self._client

    def _baue(self, http: Any) -> Any:
        raise NotImplementedError

    async def modelle(self) -> list[tuple[str, str]]:
        """Verfügbare Modelle als (Kennung, Name)."""
        raise NotImplementedError

    async def frage(
        self,
        nachrichten: str | list[dict[str, str]],
        *,
        bilder: list[tuple[str, bytes]] | None = None,
        werkzeuge: list[Werkzeug] | None = None,
        ausfuehren: Ausfuehren | None = None,
        netz: bool = False,
        mitlesen: Mitlesen | None = None,
    ) -> Antwort:
        """Eine Frage stellen, Werkzeuge ausführen, bis die Antwort steht."""
        if isinstance(nachrichten, str):
            nachrichten = [{"role": "user", "content": nachrichten}]
        liste = [m for m in nachrichten if str(m.get("content") or "").strip()]
        if not liste:
            raise KIFehler("bad_request", "Leere Anfrage")
        return await self._frage(liste, bilder or [], werkzeuge or [], ausfuehren, netz, mitlesen)

    async def _frage(self, liste, bilder, werkzeuge, ausfuehren, netz, mitlesen) -> Antwort:
        raise NotImplementedError

    async def json(self, frage: str, **kw: Any) -> Any:
        """Eine Frage, deren Antwort JSON ist. Ist sie nicht lesbar, wird einmal neu gefragt."""
        for versuch in (1, 2):
            a = await self.frage(frage, **kw)
            try:
                return lies_json(a.text)
            except KIFehler:
                if versuch == 2:
                    raise
        return None

    def _ort(self) -> dict[str, str]:
        """Ungefährer Ort für die Websuche: nur Land und Zeitzone."""
        ort = {"type": "approximate", "timezone": self.hass.config.time_zone}
        if self.hass.config.country:
            ort["country"] = self.hass.config.country
        return ort

    async def _werkzeug(self, w: list[Werkzeug], ausfuehren: Ausfuehren | None, name: str, eingabe: Any) -> tuple[str, bool]:
        """Ein Werkzeug prüfen und ausführen."""
        werk = next((x for x in w if x.name == name), None)
        if werk is None or ausfuehren is None:
            return "Dieses Werkzeug gibt es nicht.", True
        if f := pruefe(werk.schema, eingabe):
            return json.dumps({"INVALID_JSON": f}, ensure_ascii=False), True
        return await ausfuehren(name, eingabe)


def _quelle(liste: list[dict[str, str]], url: Any, titel: Any) -> None:
    if isinstance(url, str) and url.startswith("http") and not any(q["url"] == url for q in liste):
        liste.append({"url": url, "title": str(titel or "")[:200]})


class Claude(KI):
    """Claude über die Anthropic-API."""

    name = "Claude"

    def _baue(self, http: Any) -> Any:
        import anthropic  # noqa: PLC0415

        return anthropic.AsyncAnthropic(api_key=self.schluessel, http_client=http, base_url=self.adresse, max_retries=2)

    async def modelle(self) -> list[tuple[str, str]]:
        c = await self.client()  # lädt die Bibliothek außerhalb der Ereignisschleife
        import anthropic  # noqa: PLC0415

        try:
            return [(m.id, m.display_name) async for m in c.models.list(limit=100, timeout=20.0)]
        except anthropic.APIError as e:
            raise self._fehler(e) from e

    def _fehler(self, e: Exception) -> KIFehler:
        import anthropic  # noqa: PLC0415

        LOGGER.warning("Claude: %s", e)
        if isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
            return KIFehler("not_granted", str(e))
        if isinstance(e, anthropic.RateLimitError) or "credit balance" in str(e):
            return KIFehler("rate_limited", str(e))
        if isinstance(e, anthropic.BadRequestError):
            return KIFehler("image_rejected" if "image" in str(e).lower() else "bad_request", str(e))
        return KIFehler("upstream_error", str(e))

    def _anfrage(self, verlauf: list, werkzeuge: list[Werkzeug], netz: bool) -> dict[str, Any]:
        """Anfrage bauen. Was das gewählte Modell nicht kennt, steht in _ohne."""
        w: list[dict[str, Any]] = []
        for x in werkzeuge:
            t = {"name": x.name, "description": x.beschreibung, "input_schema": x.schema}
            if "eager_input_streaming" not in self._ohne:
                t["eager_input_streaming"] = True
            w.append(t)
        if netz:
            neu = "web_search" not in self._ohne
            w.append({"type": "web_search_20260318" if neu else "web_search_20250305", "name": "web_search", "max_uses": 10, "user_location": self._ort()})
            if neu:
                w.append({"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": 10})
        r: dict[str, Any] = {"model": self.modell, "max_tokens": MAX_TOKENS, "messages": verlauf, "cache_control": {"type": "ephemeral"}}
        if w:
            r["tools"] = w
        if "thinking" not in self._ohne:
            r["thinking"] = {"type": "adaptive"}
        if "effort" not in self._ohne:
            r["output_config"] = {"effort": self.aufwand}
        # Lehnt ein Sicherheitsfilter ab, antwortet ein anderes Claude-Modell in derselben Anfrage
        if "fallback" not in self._ohne:
            r["betas"] = ["server-side-fallback-2026-07-01"]
            r["fallbacks"] = "default"
        return r

    def _verzichte(self, text: str) -> bool:
        """Nach einer abgelehnten Anfrage weglassen, was ältere Modelle nicht kennen."""
        t = text.lower()
        for teil in ("fallback", "effort", "eager_input_streaming", "web_search", "web_fetch", "thinking"):
            merk = "web_search" if teil == "web_fetch" else teil
            if teil in t and merk not in self._ohne:
                self._ohne.add(merk)
                return True
        return False

    async def _runde(self, verlauf, werkzeuge, netz, mitlesen):
        c = await self.client()  # lädt die Bibliothek außerhalb der Ereignisschleife
        import anthropic  # noqa: PLC0415

        kaputt = 0
        while True:
            erste = True
            try:
                async with c.beta.messages.stream(**self._anfrage(verlauf, werkzeuge, netz), timeout=ZEITLIMIT) as strom:
                    async for e in strom:
                        if e.type == "text" and mitlesen:
                            mitlesen(e.text, erste)
                            erste = False
                    return await strom.get_final_message()
            except anthropic.BadRequestError as e:
                if not self._verzichte(str(e)):
                    raise self._fehler(e) from e
            except anthropic.APIError as e:
                raise self._fehler(e) from e
            except ValueError as e:
                # Die Eingabe für ein Werkzeug kam unlesbar an
                kaputt += 1
                if kaputt > 2:
                    raise KIFehler("upstream_error", str(e)) from e

    async def _frage(self, liste, bilder, werkzeuge, ausfuehren, netz, mitlesen) -> Antwort:
        verlauf: list[dict[str, Any]] = [{"role": m["role"], "content": m["content"]} for m in liste]
        if bilder:
            verlauf[-1]["content"] = [
                *({"type": "image", "source": {"type": "base64", "media_type": art, "data": base64.b64encode(b).decode()}} for art, b in bilder),
                {"type": "text", "text": verlauf[-1]["content"]},
            ]
        a, weiter, schema = Antwort(), "", 0
        for _ in range(RUNDEN):
            m = await self._runde(verlauf, werkzeuge, netz, mitlesen)
            text = ""
            for b in m.content:
                if b.type == "text":
                    text += b.text
                    for q in b.citations or []:
                        _quelle(a.quellen, getattr(q, "url", None), getattr(q, "title", None))
            for b in m.content:
                if b.type == "web_search_tool_result" and isinstance(b.content, list):
                    for q in b.content:
                        _quelle(a.quellen, getattr(q, "url", None), getattr(q, "title", None))
            if m.stop_reason == "refusal":
                raise KIFehler("refusal")
            if m.stop_reason == "schema_enforcement_failed":
                schema += 1
                if schema > 2:
                    raise KIFehler("upstream_error", "schema_enforcement_failed")
                continue
            if weiter + text:
                a.text = weiter + text
            if m.stop_reason == "pause_turn":
                weiter += text
                verlauf.append({"role": "assistant", "content": m.content})
                continue
            weiter = ""
            if m.stop_reason != "tool_use":
                a.gekuerzt = m.stop_reason in ("max_tokens", "model_context_window_exceeded")
                return a
            verlauf.append({"role": "assistant", "content": m.content})
            ergebnisse = []
            for b in m.content:
                if b.type == "tool_use":
                    t, f = await self._werkzeug(werkzeuge, ausfuehren, b.name, b.input)
                    ergebnisse.append({"type": "tool_result", "tool_use_id": b.id, "content": t or "ok", "is_error": f})
            verlauf.append({"role": "user", "content": ergebnisse})
        a.gekuerzt = True
        return a


class ChatGPT(KI):
    """ChatGPT über die Responses-API von OpenAI."""

    name = "ChatGPT"

    def _baue(self, http: Any) -> Any:
        import openai  # noqa: PLC0415

        c = openai.AsyncOpenAI(api_key=self.schluessel, http_client=http, base_url=self.adresse, max_retries=2)
        c.platform_headers()
        return c

    async def modelle(self) -> list[tuple[str, str]]:
        c = await self.client()  # lädt die Bibliothek außerhalb der Ereignisschleife
        import openai  # noqa: PLC0415

        try:
            liste = [m async for m in c.models.list(timeout=20.0)]
        except openai.APIError as e:
            raise self._fehler(e) from e
        weg = re.compile(r"audio|realtime|image|tts|transcribe|search|embedding|moderation|instruct|codex|live|\d{4}-\d\d-\d\d$")
        gut = [m for m in liste if m.id.startswith("gpt-") and not weg.search(m.id)]
        gut.sort(key=lambda m: m.created or 0, reverse=True)
        return [(m.id, m.id) for m in gut]

    def _fehler(self, e: Exception) -> KIFehler:
        import openai  # noqa: PLC0415

        LOGGER.warning("ChatGPT: %s", e)
        if isinstance(e, (openai.AuthenticationError, openai.PermissionDeniedError)):
            return KIFehler("not_granted", str(e))
        if isinstance(e, openai.RateLimitError):
            return KIFehler("rate_limited", str(e))
        if isinstance(e, openai.BadRequestError):
            return KIFehler("image_rejected" if "image" in str(e).lower() else "bad_request", str(e))
        return KIFehler("upstream_error", str(e))

    def _anfrage(self, verlauf: list, werkzeuge: list[Werkzeug], netz: bool) -> dict[str, Any]:
        w: list[dict[str, Any]] = [
            {"type": "function", "name": x.name, "description": x.beschreibung, "parameters": x.schema, "strict": False} for x in werkzeuge
        ]
        r: dict[str, Any] = {"model": self.modell, "input": verlauf, "max_output_tokens": MAX_TOKENS, "store": False}
        ein = []
        if netz:
            w.append({"type": "web_search", "user_location": self._ort()})
            if "sources" not in self._ohne:
                ein.append("web_search_call.action.sources")
        if w:
            r["tools"] = w
        if "reasoning" not in self._ohne:
            r["reasoning"] = {"effort": self.aufwand}
            ein.append("reasoning.encrypted_content")
        if ein:
            r["include"] = ein
        return r

    async def _runde(self, verlauf, werkzeuge, netz, mitlesen):
        c = await self.client()  # lädt die Bibliothek außerhalb der Ereignisschleife
        import openai  # noqa: PLC0415

        while True:
            erste, fertig = True, None
            try:
                strom = await c.responses.create(**self._anfrage(verlauf, werkzeuge, netz), stream=True, timeout=ZEITLIMIT)
                async for e in strom:
                    if e.type == "response.output_text.delta" and mitlesen:
                        mitlesen(e.delta, erste)
                        erste = False
                    elif e.type in ("response.completed", "response.incomplete", "response.failed"):
                        fertig = e.response
                    elif e.type == "error":
                        raise KIFehler("rate_limited" if LIMIT.search(str(e.code)) else "upstream_error", str(e.message))
            except openai.BadRequestError as e:
                t = str(e).lower()
                if ("reasoning" in t or "effort" in t) and "reasoning" not in self._ohne:
                    self._ohne.add("reasoning")
                    continue
                if ("sources" in t or "include" in t) and "sources" not in self._ohne:
                    self._ohne.add("sources")
                    continue
                raise self._fehler(e) from e
            except openai.APIError as e:
                raise self._fehler(e) from e
            if fertig is None:
                raise KIFehler("upstream_error", "Antwort abgebrochen")
            if fertig.status == "failed":
                code = str(getattr(fertig.error, "code", ""))
                raise KIFehler("rate_limited" if LIMIT.search(code) else "upstream_error", str(getattr(fertig.error, "message", code)))
            return fertig

    async def _frage(self, liste, bilder, werkzeuge, ausfuehren, netz, mitlesen) -> Antwort:
        verlauf: list[Any] = [{"type": "message", "role": m["role"], "content": m["content"]} for m in liste]
        if bilder:
            verlauf[-1]["content"] = [
                {"type": "input_text", "text": verlauf[-1]["content"]},
                *({"type": "input_image", "image_url": f"data:{art};base64,{base64.b64encode(b).decode()}", "detail": "high"} for art, b in bilder),
            ]
        a = Antwort()
        for _ in range(RUNDEN):
            r = await self._runde(verlauf, werkzeuge, netz, mitlesen)
            text, rufe, such = "", [], []
            for x in r.output:
                if x.type == "message":
                    for t in x.content:
                        if t.type == "refusal":
                            raise KIFehler("refusal", t.refusal)
                        text += t.text
                        for q in t.annotations or []:
                            if q.type == "url_citation":
                                _quelle(a.quellen, q.url, q.title)
                elif x.type == "function_call":
                    rufe.append(x)
                elif x.type == "web_search_call":
                    such.extend(getattr(x.action, "sources", None) or [])
            for q in such:
                _quelle(a.quellen, getattr(q, "url", None), "")
            if text:
                a.text = text
            if r.status == "incomplete":
                if getattr(r.incomplete_details, "reason", "") == "content_filter":
                    raise KIFehler("refusal")
                a.gekuerzt = True
                return a
            if not rufe:
                return a
            verlauf.extend(x.model_dump(exclude_none=True, exclude={"status"} if x.type == "reasoning" else None) for x in r.output if x.type != "reasoning" or x.encrypted_content)
            for x in rufe:
                try:
                    ein = json.loads(x.arguments or "{}")
                except ValueError:
                    t = json.dumps({"INVALID_JSON": x.arguments}, ensure_ascii=False)
                else:
                    t, f = await self._werkzeug(werkzeuge, ausfuehren, x.name, ein)
                    if f:
                        t = "Fehler: " + t
                verlauf.append({"type": "function_call_output", "call_id": x.call_id, "output": t or "ok"})
        a.gekuerzt = True
        return a


class ChatGPTKonto(ChatGPT):
    """ChatGPT über den Tarif des angemeldeten Kontos. Dieser Weg nimmt nicht alle Felder der Responses-API an."""

    def __init__(self, hass: HomeAssistant, daten: dict[str, Any]) -> None:
        """Konto merken."""
        super().__init__(hass, daten)
        self.konto = str(daten["konto"])
        self._fest = daten.get("token")  # im Einrichtungsdialog, bevor das Konto gespeichert ist

    async def _token(self) -> str:
        if self._fest:
            return self._fest
        try:
            return await konten(self.hass).token(self.konto)
        except KontoFehler as e:
            raise KIFehler("not_granted" if e.endgueltig else "upstream_error", str(e)) from e

    def _baue(self, http: Any) -> Any:
        import openai  # noqa: PLC0415

        # Ohne Wiederholungen: Ein erreichtes Limit soll sofort gemeldet werden
        c = openai.AsyncOpenAI(api_key=self._token, http_client=http, base_url=self.adresse or RESSOURCE, max_retries=0)
        c.platform_headers()
        return c

    async def modelle(self) -> list[tuple[str, str]]:
        """Der Katalog des Kontos hat ein eigenes Format."""
        import httpx  # noqa: PLC0415

        try:
            r = await get_async_client(self.hass).get((self.adresse or RESSOURCE) + "/models", headers={"Authorization": f"Bearer {await self._token()}"}, timeout=20.0)
            liste = r.json().get("models") if r.status_code == 200 else None
        except (httpx.HTTPError, ValueError, AttributeError) as e:
            raise KIFehler("upstream_error", type(e).__name__) from e
        if r.status_code in (401, 403):
            LOGGER.warning("ChatGPT-Konto: HTTP %s %s", r.status_code, r.text[:300])
            raise KIFehler("tarif", "Dieses Konto darf den Tarif hier nicht nutzen")
        if not isinstance(liste, list):
            raise KIFehler("upstream_error", f"HTTP {r.status_code}")
        return [(m["slug"], str(m.get("display_name") or m["slug"])) for m in liste if isinstance(m, dict) and m.get("visibility") == "list" and m.get("slug")]

    def _anfrage(self, verlauf: list, werkzeuge: list[Werkzeug], netz: bool) -> dict[str, Any]:
        r = super()._anfrage(verlauf, werkzeuge, netz)
        r.pop("max_output_tokens")
        if eigene := [w for w in r.get("tools", []) if w["type"] == "function"]:
            r["tools"] = [{"type": "namespace", "name": "familie", "description": "Werkzeuge des Familien Brain", "tools": eigene}, *(w for w in r["tools"] if w["type"] != "function")]
        return r


def ki_fuer(hass: HomeAssistant, daten: dict[str, Any] | None) -> KI | None:
    """Die eingerichtete KI oder None."""
    if daten and daten.get("anbieter") == CHATGPT_KONTO:
        return ChatGPTKonto(hass, daten) if daten.get("konto") else None
    if not daten or not daten.get("schluessel"):
        return None
    return {CLAUDE: Claude, CHATGPT: ChatGPT}.get(daten.get("anbieter"), lambda *_: None)(hass, daten)
