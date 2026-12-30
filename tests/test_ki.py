"""Beide KI-Anbieter gegen einen nachgestellten Dienst."""

import json

from aiohttp import web
import pytest

from custom_components.familien_brain.ki import KIFehler, Werkzeug, ki_fuer

W = [Werkzeug("addiere", "Zwei Zahlen", {"type": "object", "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}}, "required": ["a", "b"]})]


def sse(liste):
    return web.Response(body="".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in liste).encode(), content_type="text/event-stream")


def claude(bloecke, grund):
    """Antwort im Format der Messages-API."""
    r = [{"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant", "model": "x", "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}}]
    for i, b in enumerate(bloecke):
        leer = {**b, **({"text": ""} if b["type"] == "text" else {"input": {}} if b["type"] == "tool_use" else {})}
        r.append({"type": "content_block_start", "index": i, "content_block": leer})
        if b["type"] == "text":
            r += [{"type": "content_block_delta", "index": i, "delta": {"type": "text_delta", "text": t}} for t in (b["text"][:3], b["text"][3:])]
        if b["type"] == "tool_use":
            r.append({"type": "content_block_delta", "index": i, "delta": {"type": "input_json_delta", "partial_json": json.dumps(b["input"])}})
        r.append({"type": "content_block_stop", "index": i})
    r += [{"type": "message_delta", "delta": {"stop_reason": grund, "stop_sequence": None}, "usage": {"output_tokens": 5}}, {"type": "message_stop"}]
    return r


def gpt(out, status="completed", **k):
    """Antwort im Format der Responses-API."""
    r = {"id": "r", "object": "response", "created_at": 1, "model": "x", "output": out, "status": status, "parallel_tool_calls": True, "tool_choice": "auto", "tools": [], "error": None, "incomplete_details": None, "instructions": None, "metadata": {}, "temperature": 1, "top_p": 1, **k}
    e = []
    for x in out:
        if x["type"] == "message":
            e.append({"type": "response.output_text.delta", "delta": x["content"][0].get("text", ""), "item_id": "i", "output_index": 0, "content_index": 0, "sequence_number": 1, "logprobs": []})
    return [*e, {"type": f"response.{status}", "response": r, "sequence_number": 2}]


def gpt_text(t, **k):
    return {"type": "message", "id": "i", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": t, "annotations": k.get("a", [])}]}


@pytest.fixture
async def dienst(aiohttp_server, socket_enabled):
    """Merkt sich Anfragen und gibt vorbereitete Antworten."""

    class D:
        fragen, antworten = [], []

    d = D()
    d.fragen, d.antworten = [], []

    async def alles(r):
        if r.method == "GET":
            return web.json_response(d.modelle)
        d.fragen.append(await r.json())
        d.kopf = r.headers
        a = d.antworten.pop(0)
        return web.json_response(a[1], status=a[0]) if isinstance(a, tuple) else sse(a)

    app = web.Application(client_max_size=10**8)
    app.router.add_route("*", "/{x:.*}", alles)
    d.url = str((await aiohttp_server(app)).make_url("/")).rstrip("/")
    return d


def fehler(text, code=400):
    return code, {"type": "error", "error": {"type": "invalid_request_error", "message": text, "code": None, "param": None}}


async def rechne(name, e):
    return str(e["a"] + e["b"]), False


async def test_claude(hass, dienst):
    """Werkzeug, Websuche mit Pause, Bilder, Rückfall für ältere Modelle, Fehler."""
    k = ki_fuer(hass, {"anbieter": "claude", "schluessel": "x", "modell": "m", "adresse": dienst.url})
    dienst.antworten = [
        fehler("fallbacks: not supported"),
        fehler("thinking.type adaptive is not supported"),
        claude([{"type": "text", "text": "Moment"}, {"type": "tool_use", "id": "t1", "name": "addiere", "input": {"a": 2, "b": 3}}, {"type": "tool_use", "id": "t2", "name": "addiere", "input": {"a": 2}}], "tool_use"),
        claude([{"type": "text", "text": "Teil eins, "}], "pause_turn"),
        claude([{"type": "text", "text": "fünf"}], "end_turn"),
    ]
    mit = []
    a = await k.frage("Was ist 2+3?", bilder=[("image/png", b"abc")], werkzeuge=W, ausfuehren=rechne, netz=True, mitlesen=lambda t, e: mit.append((t, e)))
    assert a.text == "Teil eins, fünf" and not a.gekuerzt
    assert mit[0] == ("Mom", True) and mit[1] == ("ent", False)
    f = dienst.fragen
    assert f[0]["fallbacks"] == "default" and "fallbacks" not in f[1] and "thinking" not in f[2]
    assert f[2]["messages"][0]["content"][0]["type"] == "image" and f[2]["output_config"] == {"effort": "medium"}
    e = f[3]["messages"][-1]["content"]
    assert e[0]["content"] == "5" and e[1]["is_error"] and "b fehlt" in e[1]["content"]
    assert f[4]["messages"][-1]["role"] == "assistant"
    for antwort, code in ((claude([], "refusal"), "refusal"), (fehler("invalid x-api-key", 401), "not_granted"), (fehler("Your credit balance is too low"), "rate_limited")):
        dienst.antworten = [antwort]
        with pytest.raises(KIFehler) as x:
            await k.frage("x")
        assert x.value.code == code
    dienst.antworten = [claude([{"type": "text", "text": "abgeschn"}], "max_tokens")]
    assert (await k.frage("x")).gekuerzt
    dienst.antworten = [claude([{"type": "text", "text": "kein json"}], "end_turn"), claude([{"type": "text", "text": '```json\n{"a": [1]}\n```'}], "end_turn")]
    assert await k.json("x") == {"a": [1]}
    dienst.modelle = {"data": [{"id": "claude-x", "type": "model", "display_name": "Claude X", "created_at": "2026-01-01T00:00:00Z"}], "has_more": False, "first_id": "a", "last_id": "a"}
    assert await k.modelle() == [("claude-x", "Claude X")]


async def test_chatgpt(hass, dienst):
    """Dasselbe mit der Responses-API."""
    k = ki_fuer(hass, {"anbieter": "chatgpt", "schluessel": "x", "modell": "m", "adresse": dienst.url})
    rufe = [{"type": "reasoning", "id": "rs", "summary": [], "encrypted_content": "geheim", "status": "completed"}, {"type": "web_search_call", "id": "w", "status": "completed", "action": {"type": "search", "query": "q", "sources": [{"type": "url", "url": "https://b.example/"}]}}, {"type": "function_call", "id": "f", "call_id": "c1", "name": "addiere", "arguments": '{"a":2,"b":3}', "status": "completed"}, {"type": "function_call", "id": "f2", "call_id": "c2", "name": "addiere", "arguments": '{"a":', "status": "completed"}]
    dienst.antworten = [
        fehler("Unsupported parameter: 'reasoning.effort'"),
        gpt(rufe),
        gpt([gpt_text("fünf", a=[{"type": "url_citation", "url": "https://a.example/", "title": "A", "start_index": 0, "end_index": 1}])]),
    ]
    mit = []
    a = await k.frage([{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}, {"role": "user", "content": "c"}], bilder=[("image/png", b"abc")], werkzeuge=W, ausfuehren=rechne, netz=True, mitlesen=lambda t, e: mit.append((t, e)))
    assert a.text == "fünf" and [q["url"] for q in a.quellen] == ["https://b.example/", "https://a.example/"] and mit == [("fünf", True)]
    f = dienst.fragen
    assert f[0]["reasoning"] == {"effort": "medium"} and "reasoning" not in f[1] and f[1]["store"] is False
    assert f[1]["input"][2]["content"][1]["image_url"].startswith("data:image/png;base64,")
    l = f[2]["input"]
    assert l[3]["encrypted_content"] == "geheim" and "status" not in l[3]
    assert l[-2] == {"type": "function_call_output", "call_id": "c1", "output": "5"} and "INVALID_JSON" in l[-1]["output"]
    for antwort, code in ((gpt([], "incomplete", incomplete_details={"reason": "content_filter"}), "refusal"), (fehler("bad key", 401), "not_granted"), (gpt([], "failed", error={"code": "rate_limit_exceeded", "message": "x"}), "rate_limited"), (gpt([{"type": "message", "id": "i", "role": "assistant", "status": "completed", "content": [{"type": "refusal", "refusal": "nein"}]}]), "refusal")):
        dienst.antworten = [antwort]
        with pytest.raises(KIFehler) as x:
            await k.frage("x")
        assert x.value.code == code
    dienst.modelle = {"object": "list", "data": [{"id": i, "object": "model", "created": n, "owned_by": "o"} for n, i in enumerate(("gpt-1", "gpt-2-audio", "gpt-2", "whisper", "gpt-3-2026-01-01"))]}
    assert [m[0] for m in await k.modelle()] == ["gpt-2", "gpt-1"]
