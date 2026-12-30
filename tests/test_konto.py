"""Anmeldung mit dem ChatGPT-Konto gegen einen nachgestellten Dienst."""

import asyncio
import base64
import hashlib
import json
import time
from urllib.parse import parse_qs, urlsplit

from aiohttp import web
from cryptography.hazmat.primitives.asymmetric import rsa
import jwt
import pytest

from custom_components.familien_brain import ki, konto
from custom_components.familien_brain.const import DOMAIN
from custom_components.familien_brain.ki import KIFehler, ki_fuer

from .test_ki import W, fehler, gpt, gpt_text, rechne, sse


@pytest.fixture
async def openai(hass, aiohttp_server, socket_enabled, monkeypatch):
    """Anmeldung, Token, Modelle und Antworten wie in der Anleitung von OpenAI."""

    class D:
        token, weg, fragen, antworten = [], [], [], []
        sub, recht, fehler, nonce, frist = "s1", konto.RECHTE, None, None, 3600

    d = D()
    d.token, d.weg, d.fragen, d.antworten = [], [], [], []
    schl = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = {**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(schl.public_key())), "kid": "k", "alg": "RS256"}

    def antwort(cid):
        n = len(d.token)
        a = {"iss": d.url, "aud": cid, "sub": d.sub, "iat": time.time(), "exp": time.time() + 600, "nonce": d.nonce, "email": f"{d.sub}@example.org"}
        return {"access_token": f"zugang{n}", "refresh_token": f"neu{n}", "expires_in": d.frist, "token_type": "Bearer", "scope": d.recht, "id_token": jwt.encode(a, schl, "RS256", headers={"kid": "k"})}

    async def alles(r):
        if r.path == "/.well-known/openid-configuration":
            return web.json_response({"issuer": d.url, "authorization_endpoint": d.url + "/authorize", "token_endpoint": d.url + "/token", "jwks_uri": d.url + "/jwks", "revocation_endpoint": d.url + "/revoke"})
        if r.path == "/jwks":
            return web.json_response({"keys": [jwk]})
        if r.path == "/token":
            f = dict(await r.post())
            d.token.append(f)
            return web.json_response({"error": d.fehler}, status=400) if d.fehler else web.json_response(antwort(f["client_id"]))
        if r.path == "/revoke":
            d.weg.append(dict(await r.post()))
            return web.Response()
        d.zugang = r.headers["Authorization"]
        if r.path == "/v1/models":
            return web.json_response({"models": [{"slug": "gpt-a", "display_name": "GPT A", "visibility": "list"}, {"slug": "x", "display_name": "X", "visibility": "hide"}]})
        d.fragen.append(await r.json())
        a = d.antworten.pop(0)
        return web.json_response(a[1], status=a[0]) if isinstance(a, tuple) else sse(a)

    app = web.Application()
    app.router.add_route("*", "/{x:.*}", alles)
    d.url = str((await aiohttp_server(app)).make_url("/")).rstrip("/")
    monkeypatch.setattr(konto, "AUSSTELLER", d.url)
    monkeypatch.setattr(ki, "RESSOURCE", d.url + "/v1")

    def zurueck(link, **k):
        """Was der Browser nach der Zustimmung zeigt."""
        d.link = q = {a: b[0] for a, b in parse_qs(urlsplit(link).query).items()}
        d.nonce = q["nonce"]
        x = {"code": "c", "state": q["state"], "client_id": "oaiapp_1", **k}
        return q["redirect_uri"] + "?" + "&".join(f"{a}={b}" for a, b in x.items() if b)

    d.zurueck = zurueck
    return d


@pytest.mark.parametrize("brain", [{}], indirect=True)
async def test_anmelden(hass, brain, openai, hass_storage, hass_ws_client, hass_admin_user, hass_read_only_user, caplog):
    """Anmelden, Fehlversuche, Nutzung nur für die eigenen Benutzer, neu anmelden, abmelden."""
    fl, e = hass.config_entries.options, brain.entry

    async def seite():
        r = await fl.async_init(e.entry_id)
        r = await fl.async_configure(r["flow_id"], {"next_step_id": "ki"})
        return await fl.async_configure(r["flow_id"], {"anbieter": "chatgpt_konto"})

    r = await seite()
    assert r["step_id"] == "konto", r
    ich = [hass_admin_user.id]

    async def ein(adresse, nutzer=ich):
        nonlocal r
        r = await fl.async_configure(r["flow_id"], {"adresse": adresse, "nutzer": nutzer})
        return r["errors"]

    link = r["description_placeholders"]["link"]
    q = openai.zurueck(link) and openai.link
    assert q["client_id"] == "dynamic_agent_client" and q["agent_name_hint"] == "Familien Brain" and q["ext_agent_host_id"].startswith("urn:uuid:") and q["redirect_uri"].startswith("http://127.0.0.1:")
    assert await ein("http://127.0.0.1:51736/auth/callback") == {"base": "adresse_unvollstaendig"}
    assert r["description_placeholders"]["link"] == link
    assert await ein(openai.zurueck(link), []) == {"nutzer": "nutzer_fehlt"}
    assert await ein(openai.zurueck(link, state="falsch")) == {"base": "adresse_alt"}
    neu = r["description_placeholders"]["link"]
    assert await ein(openai.zurueck(link)) == {"base": "adresse_alt"} and neu != link and not openai.token
    assert await ein(openai.zurueck(r["description_placeholders"]["link"], code="", error="access_denied")) == {"base": "zustimmung_fehlt"}
    a = openai.zurueck(r["description_placeholders"]["link"])
    openai.nonce = "fremd"
    assert await ein(a) == {"base": "anmeldung_abgelehnt"}
    # Die vergebene Registrierung wird wiederverwendet
    openai.zurueck(r["description_placeholders"]["link"])
    assert openai.link["client_id"] == "oaiapp_1" and "agent_name_hint" not in openai.link
    openai.recht = "openid"
    assert await ein(openai.zurueck(r["description_placeholders"]["link"], client_id="")) == {"base": "zustimmung_fehlt"}
    openai.recht = konto.RECHTE
    a = openai.zurueck(r["description_placeholders"]["link"])
    assert openai.link["prompt"] == "consent"
    r = await fl.async_configure(r["flow_id"], {"adresse": a, "nutzer": ich})
    assert r["step_id"] == "modell"
    t = openai.token[-1]
    assert base64.urlsafe_b64encode(hashlib.sha256(t["code_verifier"].encode()).digest()).rstrip(b"=").decode() == openai.link["code_challenge"]
    r = await fl.async_configure(r["flow_id"], {"modell": "gpt-a", "aufwand": "low"})
    await hass.async_block_till_done()
    k = r["data"]["ki"]["konten"][0]
    assert k["nutzer"] == ich and k["bezeichnung"] == "s1@example.org" and "zugang" not in json.dumps(r["data"]) and "neu" not in json.dumps(r["data"])
    assert hass_storage["familien_brain.chatgpt"]["data"]["konten"][k["konto"]]["refresh_token"].startswith("neu")

    b = hass.data[DOMAIN]
    assert b.info(ich[0])["ki"] == {"anbieter": "ChatGPT", "modell": "gpt-a", "tarif": True} and not b.info(ich[0])["ki_konto_fehlt"]
    assert b.info(hass_read_only_user.id)["ki"] is None and b.info(hass_read_only_user.id)["ki_konto_fehlt"] and b.ki
    ws = await hass_ws_client(hass)
    openai.antworten = [gpt([gpt_text("hallo")])]
    await ws.send_json_auto_id({"type": "familien_brain/ki", "lauf": "lauf12345", "nachrichten": [{"role": "user", "content": "x"}]})
    while (m := await ws.receive_json()).get("event", {}).get("art") != "fertig":
        assert m.get("success", True) and m.get("event", {}).get("art") != "fehler", m
    assert m["event"]["text"] == "hallo"

    # Neu anmelden: dasselbe Konto ist Pflicht
    r = await seite()
    assert r["step_id"] == "konten"
    r = await fl.async_configure(r["flow_id"], {"aktion": "an:" + k["konto"]})
    openai.sub = "s2"
    a = openai.zurueck(r["description_placeholders"]["link"])
    assert openai.link["login_hint"] == "s1@example.org" and openai.link["client_id"] == "oaiapp_1"
    assert await ein(a) == {"base": "anderes_konto"}
    fl.async_abort(r["flow_id"])
    # Zweites Konto für jemand anderen
    r = await seite()
    r = await fl.async_configure(r["flow_id"], {"aktion": "neu:"})
    r = await fl.async_configure(r["flow_id"], {"adresse": openai.zurueck(r["description_placeholders"]["link"], client_id="oaiapp_2"), "nutzer": [hass_read_only_user.id]})
    r = await fl.async_configure(r["flow_id"], {"modell": "gpt-a", "aufwand": "low"})
    await hass.async_block_till_done()
    b = hass.data[DOMAIN]
    assert b.ki_von(hass_read_only_user.id).konto != b.ki_von(ich[0]).konto == b.ki.konto and not openai.weg
    # Abmelden widerruft bei OpenAI und löscht die Zugangsdaten
    r = await seite()
    r = await fl.async_configure(r["flow_id"], {"aktion": "weg:" + k["konto"]})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert [x["client_id"] for x in openai.weg] == ["oaiapp_1"] and list(hass_storage["familien_brain.chatgpt"]["data"]["konten"]) == [hass.data[DOMAIN].ki.konto]
    await hass.config_entries.async_remove(e.entry_id)
    assert len(openai.weg) == 2 and "familien_brain.chatgpt" not in hass_storage
    eigene = "".join(x.getMessage() for x in caplog.records if x.name.startswith("custom_components"))
    assert "Anmeldung" in eigene and "neu5" not in eigene and "zugang" not in eigene


async def test_erneuern_und_fragen(hass, openai):
    """Token nur einmal erneuern, Eigenheiten der Anfrage, Fehler."""
    k = konto.konten(hass)
    await k.setze("a", {"client_id": "c", "sub": "s1", "access_token": "alt", "refresh_token": "r0", "ablauf": 0, "stand": 0})
    assert set(await asyncio.gather(*(k.token("a") for _ in range(5)))) == {"zugang1"}
    assert len(openai.token) == 1 and openai.token[0]["refresh_token"] == "r0" and openai.token[0]["grant_type"] == "refresh_token"
    m = ki_fuer(hass, {"anbieter": "chatgpt_konto", "konto": "a", "modell": "gpt-a"})
    assert await m.modelle() == [("gpt-a", "GPT A")]
    openai.antworten = [
        gpt([{"type": "function_call", "id": "f", "call_id": "c1", "name": "addiere", "namespace": "familie", "arguments": '{"a":2,"b":3}', "status": "completed"}]),
        gpt([gpt_text("fünf")]),
    ]
    a = await m.frage("Was ist 2+3?", bilder=[("image/png", b"abc")], werkzeuge=W, ausfuehren=rechne, netz=True)
    f = openai.fragen
    assert a.text == "fünf" and openai.zugang == "Bearer zugang1"
    assert "max_output_tokens" not in f[0] and f[0]["store"] is False and f[0]["stream"] is True and isinstance(f[0]["input"], list)
    assert [w["type"] for w in f[0]["tools"]] == ["namespace", "web_search"] and f[0]["tools"][0]["tools"][0]["name"] == "addiere"
    assert f[1]["input"][-2]["namespace"] == "familie" and f[1]["input"][-1]["output"] == "5"
    for antwort, code in (((429, {"error": {"code": "subscription_sharing_usage_limit_exceeded", "message": "x"}}), "rate_limited"), (gpt([], "failed", error={"code": "subscription_sharing_usage_limit_exceeded", "message": "x"}), "rate_limited"), ((401, {"detail": "nein"}), "not_granted"), ((503, {"detail": "x"}), "upstream_error"), (fehler("x"), "bad_request")):
        openai.antworten = [antwort]
        with pytest.raises(KIFehler) as x:
            await m.frage("x")
        assert x.value.code == code and not openai.antworten
    # Lange unbenutzte Konten erneuern
    await k.auffrischen()
    assert len(openai.token) == 1
    await k.setze("a", {**await k.hole("a"), "stand": time.time() - 8 * 86400, "ablauf": 0})
    await k.auffrischen()
    assert len(openai.token) == 2
    # Vorübergehender Fehler behält das Konto, ein endgültiger nicht
    for grund, bleibt, code in (("temporarily_unavailable", True, "upstream_error"), ("refresh_token_expired", False, "not_granted")):
        await k.setze("a", {**await k.hole("a"), "ablauf": 0})
        openai.fehler = grund
        with pytest.raises(KIFehler) as x:
            await m.frage("x")
        assert x.value.code == code and ("refresh_token" in await k.hole("a")) is bleibt
    assert (await k.hole("a"))["client_id"] == "c"
