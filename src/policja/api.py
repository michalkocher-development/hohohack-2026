"""API: serwuje frontend/ i czat z agentem LangGraph. Start: python -m policja.api (port 8000)."""
import datetime as dt
import json
import logging
import os
import threading
from pathlib import Path
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command
from pydantic import BaseModel

from .agent.graph import build_graph, make_config
from .admin import router as admin_router
from .db import db_path, get_conn, load_xlsx
from .facts import FactsIn, build_facts, verify_facts_sig
from .tools.base import REGISTRY, ctx_for_login

log = logging.getLogger("policja.api")
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
JEDNOSTKA_DEMO = 1
CZASOWNIKI = {"dysponuj_patrol": "Wyślij patrol", "opublikuj_komunikat": "Opublikuj",
              "wystaw_mandat": "Wystaw mandat", "zarejestruj_zdarzenie_drogowe": "Zarejestruj zdarzenie",
              "zarejestruj_poszukiwanie": "Dodaj do poszukiwanych", "przekaz_meldunek": "Przekaż meldunek",
              "plan_dzialan_priorytetowych": "Zapisz plan", "obsluz_zagrozenie_na_mapie": "Zmień status",
              "formularz_niebieskiej_karty": "Załóż kartę", "zarejestruj_slad": "Zarejestruj ślad",
              "urlopy_i_szkolenia": "Zapisz wniosek", "ewidencja_majatku": "Zapisz w ewidencji",
              "zarzadzaj_kontami": "Zmień konto"}


class ChatIn(BaseModel):
    role: str
    message: str
    history: list | None = None  # ignorowane: niezaufane, historię trzyma checkpointer grafu
    session: str = "web"


class DecyzjaIn(BaseModel):
    role: str


def login_dla_roli(rola: str) -> str | None:
    """Uproszczenie DEMO: rolę podaje przełącznik w interfejsie, bierzemy pierwszego aktywnego
    użytkownika tej roli w jednostce 1. Docelowo tożsamość z podpisanych nagłówków/sesji."""
    conn = get_conn()
    try:
        r = conn.execute(
            "SELECT u.login FROM users u JOIN officers o ON o.officer_id=u.officer_id "
            "WHERE u.role=? AND o.unit_id=? AND u.is_active=1 ORDER BY u.user_id LIMIT 1",
            (rola, JEDNOSTKA_DEMO)).fetchone()
    finally:
        conn.close()
    return r["login"] if r else None


def _tekst(m: AIMessage) -> str:
    """Tylko bloki text (bez thinking i tool_use)."""
    if isinstance(m.content, str):
        return m.content.strip()
    return "\n".join(b.get("text", "") for b in m.content
                     if isinstance(b, dict) and b.get("type") == "text").strip()


def _ostatni_tekst(nowe) -> str:
    for m in reversed(nowe):
        if isinstance(m, AIMessage) and (t := _tekst(m)):
            return t
    return ""


def _payload(action_id: int, domyslne: dict) -> dict:
    """Argumenty zapisane przy wniosku (z uzupełnionym patrolem, telefonem, id komunikatu)."""
    conn = get_conn()
    try:
        r = conn.execute("SELECT payload FROM pending_actions WHERE action_id=?", (action_id,)).fetchone()
        return json.loads(r["payload"]) if r else domyslne
    except (ValueError, TypeError):
        return domyslne
    finally:
        conn.close()


def _opis(tool: str, args: dict) -> str:
    conn = get_conn()
    try:
        if tool == "dysponuj_patrol":
            p = conn.execute("SELECT call_sign FROM patrols WHERE patrol_id=?",
                             (args.get("patrol_id"),)).fetchone()
            return (f"Patrol {p['call_sign'] if p else (args.get('call_sign') or args.get('patrol_id'))} do zgłoszenia "
                    f"{args.get('report_id')}, SMS na {args.get('telefon_sms') or 'telefon służbowy załogi'}")
        if tool == "opublikuj_komunikat":
            r = conn.execute("SELECT title FROM press_releases WHERE release_id=?",
                             (args.get("release_id"),)).fetchone()
            return (f"Opublikuj komunikat „{r['title'] if r else (args.get('tytul') or args.get('release_id'))}” "
                    f"({args.get('kanal')})")
    finally:
        conn.close()
    return f"{tool}: " + ", ".join(f"{k}={v}" for k, v in args.items())


def _stan_bazy(action_id: int) -> str | None:
    conn = get_conn()
    try:
        r = conn.execute("SELECT status FROM pending_actions WHERE action_id=?", (action_id,)).fetchone()
    finally:
        conn.close()
    return r["status"] if r else None


def create_app(graph=None) -> FastAPI:
    if not Path(db_path()).exists():
        load_xlsx(db_path=db_path())
    graf = graph or build_graph()
    app = FastAPI(title="Policja Zimowo: agent")
    akcje: dict[int, dict] = {}  # action_id -> {cfg, rola, tool}; w pamięci serwera
    blokady: dict[str, threading.Lock] = {}  # jedna tura naraz na wątek

    def blokada(cfg) -> threading.Lock:
        return blokady.setdefault(cfg["configurable"]["thread_id"], threading.Lock())

    def liczba_wiadomosci(cfg) -> int:
        return len(graf.get_state(cfg).values.get("messages", []))

    def oczekujaca(cfg) -> int | None:
        """action_id przerwania czekającego w wątku (pierwsze)."""
        for t in graf.get_state(cfg).tasks:
            for i in t.interrupts:
                return i.value["action_id"]
        return None

    def odpowiedz(wynik: dict, nowe: list, cfg, rola: str) -> dict:
        """Mapuje wynik grafu (tylko nowe wiadomości tej tury) na kontrakt frontendu."""
        tekst = _ostatni_tekst(nowe)
        przerwania = wynik.get("__interrupt__")
        if przerwania:
            v = przerwania[0].value
            akcje[v["action_id"]] = {"cfg": cfg, "rola": rola, "tool": v["tool"]}
            return {"status": "do_zatwierdzenia", "tool": v["tool"],
                    "text": tekst or "Akcja czeka na Twoje zatwierdzenie.",
                    "action": {"id": v["action_id"], "tool": v["tool"],
                               "opis": _opis(v["tool"], _payload(v["action_id"], v["args"])
                                            if v["tool"] in ("dysponuj_patrol", "opublikuj_komunikat") else v["args"]),
                               "czasownik": CZASOWNIKI.get(v["tool"], "Zatwierdź"),
                               "czas": dt.datetime.now().strftime("%H:%M")}}
        wyniki = []
        for m in nowe:
            if isinstance(m, ToolMessage):
                try:
                    wyniki.append((m.name, json.loads(m.content)))
                except (TypeError, ValueError):
                    wyniki.append((m.name, {}))
        odmowy = [(n, w) for n, w in wyniki if w.get("status") == "denied"]
        if odmowy:
            n, w = odmowy[-1]
            return {"status": "odmowa", "tool": n, "text": tekst or f"Odmowa: {w.get('reason', '')}"}
        if any(isinstance(m, AIMessage) and m.response_metadata.get("refusal") for m in nowe):
            return {"status": "odmowa", "tool": "model", "text": tekst or "Model odmówił odpowiedzi."}
        return {"status": "ok", "tool": wyniki[-1][0] if wyniki else None, "text": tekst or "Gotowe."}

    def blad(tekst="Błąd agenta. Spróbuj ponownie za chwilę.") -> dict:
        return {"status": "blad", "tool": None, "text": tekst}

    def _chat(b: ChatIn) -> dict:
        login = login_dla_roli(b.role)
        if not login:
            return blad("Nieznana rola.")
        ctx = ctx_for_login(login)
        cfg = make_config(ctx, b.session)
        with blokada(cfg):
            if oczekujaca(cfg) is not None:
                return {"status": "brak", "tool": None,
                        "text": "Najpierw zatwierdź lub odrzuć oczekującą akcję."}
            przed = liczba_wiadomosci(cfg)
            wynik = graf.invoke({"messages": [HumanMessage(b.message)]}, cfg)
            return odpowiedz(wynik, wynik["messages"][przed + 1:], cfg, b.role)

    def _decyzja(id: int, rola: str, zatwierdz: bool) -> dict:
        e = akcje.get(id)
        if e is None:
            return blad("Nieznana lub już rozstrzygnięta akcja.")
        cfg, tool = e["cfg"], REGISTRY[e["tool"]]
        # Wstępna kontrola, żeby błędny zatwierdzający nie zużył przerwania (runner i tak sprawdza sam).
        dozwolone = {e["rola"], tool.approver_role} if not zatwierdz else {tool.approver_role or e["rola"]}
        if rola not in dozwolone:
            return {"status": "odmowa", "tool": e["tool"],
                    "text": (f"Zatwierdza tylko: {tool.approver_role}." if tool.approver_role
                             else "Potwierdzić może tylko autor wniosku.")}
        decyzja = {"confirm": zatwierdz}
        if zatwierdz and rola != e["rola"]:
            login = login_dla_roli(rola)
            if not login:
                return blad("Nieznana rola.")
            decyzja["approver_login"] = login
        with blokada(cfg):
            if oczekujaca(cfg) != id:
                akcje.pop(id, None)
                return blad("Akcja nie czeka już na decyzję.")
            przed = liczba_wiadomosci(cfg)
            wynik = graf.invoke(Command(resume=decyzja), cfg)
        akcje.pop(id, None)
        nowe = wynik["messages"][przed:]
        r = odpowiedz(wynik, nowe, cfg, e["rola"])
        if r["status"] == "do_zatwierdzenia":  # w tym samym wątku czeka kolejna akcja
            return r
        tekst = _ostatni_tekst(nowe)
        if zatwierdz and _stan_bazy(id) != "zatwierdzona":
            return {"status": "odmowa", "tool": e["tool"], "text": tekst or "Akcji nie wykonano."}
        return {"status": "ok", "tool": e["tool"],
                "text": tekst or ("Akcja wykonana." if zatwierdz else "Akcja odrzucona.")}

    async def bezpiecznie(f, *a) -> dict:
        try:
            return await run_in_threadpool(f, *a)
        except Exception as ex:  # bez szczegółów i kluczy w odpowiedzi
            log.warning("błąd agenta: %s", type(ex).__name__)
            return blad()

    @app.get("/")
    def index(request: Request):
        q = {**request.query_params, "agent": "/chat"}
        return RedirectResponse(f"/index.html?{urlencode(q)}")

    @app.get("/admin")
    def admin():
        return RedirectResponse("/admin.html")

    app.include_router(admin_router)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/chat")
    async def chat(b: ChatIn):
        return await bezpiecznie(_chat, b)

    @app.post("/actions/{id}/approve")
    async def approve(id: int, b: DecyzjaIn):
        return await bezpiecznie(_decyzja, id, b.role, True)

    @app.post("/actions/{id}/reject")
    async def reject(id: int, b: DecyzjaIn):
        return await bezpiecznie(_decyzja, id, b.role, False)

    @app.post("/facts")
    async def facts(request: Request):
        """Konektor faktów dla proxy guardrail (przed oceną tool_call). Wymaga podpisu HMAC (GUARD_SECRET)."""
        body = await request.body()
        h = request.headers
        if not verify_facts_sig(body, h.get("x-guard-ts", ""), h.get("x-guard-sig", ""), os.getenv("GUARD_SECRET", "")):
            raise HTTPException(401, "Brak lub zły podpis")
        return await run_in_threadpool(build_facts, FactsIn.model_validate_json(body))

    @app.get("/sms")
    def sms():
        conn = get_conn()
        try:
            return [dict(r) for r in conn.execute("SELECT * FROM sms_outbox ORDER BY sms_id DESC LIMIT 20")]
        finally:
            conn.close()

    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
    return app


def main():
    import uvicorn
    def _serve(app, host, port):
        """HOST=:: -> jedno gniazdo IPv4+IPv6 (asyncio przy '::' daje tylko IPv6; Railway: publiczny ruch IPv4, prywatny IPv6)."""
        if host != "::":
            return uvicorn.run(app, host=host, port=port)
        import socket
        s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        s.bind(("::", port))
        uvicorn.Server(uvicorn.Config(app, host=host, port=port)).run(sockets=[s])

    _serve(create_app(), os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "8000")))


if __name__ == "__main__":
    main()
