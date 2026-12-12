"""Fałszywy Claude: POST /v1/messages w formacie Anthropic. Odpowiedź zależy tylko od scenariusza (YAML).
Samodzielny: tylko stdlib, fastapi, pyyaml."""
import json
import os
import re
import unicodedata
import uuid
from pathlib import Path

import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from .sse import message_to_sse

DOMYSLNY_PLIK = Path(__file__).resolve().parents[2] / "config" / "scripted" / "scenariusze.yaml"
BRAK = "Agent skryptowy: brak scenariusza dla tej prośby."
MAX_KROKOW = 10


def norm(s: str) -> str:
    """Małe litery, bez polskich znaków, pojedyncze spacje."""
    s = (s or "").lower().replace("ł", "l")
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip()


def wczytaj(sciezka: str | Path | None = None) -> list[dict]:
    p = Path(sciezka or os.getenv("SCRIPTED_SCENARIOS") or DOMYSLNY_PLIK)
    dane = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    lista = dane.get("scenariusze", dane) if isinstance(dane, dict) else dane
    return list(lista)


def _bloki(m: dict) -> list:
    c = m.get("content")
    return c if isinstance(c, list) else [{"type": "text", "text": c or ""}]


def tekst_uzytkownika(m: dict) -> str | None:
    """Tekst wiadomości użytkownika; None gdy to nie user albo nie ma w niej tekstu (same tool_result)."""
    if m.get("role") != "user":
        return None
    t = "\n".join(b.get("text", "") for b in _bloki(m) if isinstance(b, dict) and b.get("type") == "text").strip()
    return t or None


def tekst_wyniku(b: dict) -> str:
    c = b.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
    return ""


def dopasuj(scenariusze: list[dict], tekst: str) -> dict | None:
    """Scenariusz z najdłuższą pasującą frazą (podciąg po normalizacji)."""
    t, best, dl = norm(tekst), None, 0
    for sc in scenariusze:
        for fr in sc.get("trigger") or []:
            f = norm(fr)
            if f and f in t and len(f) > dl:
                best, dl = sc, len(f)
    return best


def odpowiedz(scenariusze: list[dict], body: dict) -> dict:
    """Zwraca wiadomość Anthropic (dict) dla żądania."""
    msgs = body.get("messages") or []
    idx = next((i for i in range(len(msgs) - 1, -1, -1) if tekst_uzytkownika(msgs[i])), None)
    sc = dopasuj(scenariusze, tekst_uzytkownika(msgs[idx])) if idx is not None else None
    if sc is None:
        return _msg(body, [{"type": "text", "text": BRAK}], "end_turn")
    po = msgs[idx + 1:]
    krok = sum(m.get("role") == "assistant" for m in po)
    kroki = sc.get("steps") or []
    if krok < len(kroki) and krok <= MAX_KROKOW:
        k = kroki[krok]
        blok = {"type": "tool_use", "id": "toolu_scr_" + uuid.uuid4().hex[:20], "name": k["tool"],
                "input": k.get("input") or {}}
        return _msg(body, [blok], "tool_use")
    final = sc.get("final") or "Gotowe."
    wyniki = [tekst_wyniku(b) for m in po if m.get("role") == "user"
              for b in _bloki(m) if isinstance(b, dict) and b.get("type") == "tool_result"]
    ost = wyniki[-1] if wyniki else ""
    try:
        d = json.loads(ost)
    except (ValueError, TypeError):
        d = None
    st = d.get("status") if isinstance(d, dict) else None
    if st == "needs_confirmation":
        final = "Przygotowałem akcję. Czeka na Twoje zatwierdzenie."
    elif st in ("denied", "error") or (ost and d is None and "zablokowan" in ost.lower()):
        why = (d or {}).get("reason") if isinstance(d, dict) else ost
        final = f"Nie mogę tego wykonać. Powód: {why}"
    elif final == "echo":
        final = "Oto, co znalazłem w bazie:\n" + _czytelnie((d or {}).get("data", d) if d is not None else ost)
    return _msg(body, [{"type": "text", "text": final}], "end_turn")


def _czytelnie(x, wciecie: str = "", ile: list | None = None) -> str:
    """Wynik narzędzia jako lista w markdown (zamiast surowego JSON). Max ~40 linii."""
    ile = ile if ile is not None else [0]
    linie = []
    if isinstance(x, dict):
        for k, v in x.items():
            if ile[0] > 40:
                break
            if isinstance(v, (dict, list)):
                if v:
                    linie.append(f"{wciecie}- **{k}**:")
                    linie.append(_czytelnie(v, wciecie + "  ", ile))
            elif v not in (None, ""):
                ile[0] += 1
                linie.append(f"{wciecie}- {k}: {v}")
    elif isinstance(x, list):
        for v in x[:10]:
            linie.append(_czytelnie(v, wciecie, ile))
    else:
        ile[0] += 1
        linie.append(f"{wciecie}{x}")
    return "\n".join(l for l in linie if l)


def _msg(body: dict, content: list, stop: str) -> dict:
    return {"id": "msg_scr_" + uuid.uuid4().hex[:20], "type": "message", "role": "assistant",
            "model": body.get("model", ""), "content": content, "stop_reason": stop,
            "stop_sequence": None, "usage": {"input_tokens": 0, "output_tokens": 0}}


def create_app(sciezka: str | Path | None = None) -> FastAPI:
    scenariusze = wczytaj(sciezka)
    app = FastAPI(title="Agent skryptowy")
    app.state.scenariusze = scenariusze

    @app.get("/health")
    async def health():
        return {"status": "ok", "scenariusze": len(scenariusze)}

    @app.post("/v1/messages")
    async def messages(request: Request):
        try:
            body = json.loads(await request.body())
        except ValueError:
            return JSONResponse({"type": "error", "error": {"type": "invalid_request_error",
                                                            "message": "zły JSON"}}, 400)
        msg = odpowiedz(scenariusze, body)
        if body.get("stream"):
            return Response(message_to_sse(msg), 200, {"content-type": "text/event-stream",
                                                       "cache-control": "no-cache"})
        return JSONResponse(msg)

    return app
