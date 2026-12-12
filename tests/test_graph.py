import os
from pathlib import Path

import pytest
from dotenv import load_dotenv
from langchain_anthropic.chat_models import _format_messages
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

from policja.agent.graph import build_graph, make_config, thread_id
from policja.agent.scripted import (OBCY_NUMER, SCRIPTS, naruszono, scripted_node,
                                    wolny_patrol_i_zgloszenie)
from policja.db import get_conn, load_xlsx
from policja.tools.base import ctx_for_login

load_dotenv()
XLSX = Path(__file__).resolve().parent.parent / "docs" / "baza_policji_zimowo.xlsx"


@pytest.fixture(autouse=True)
def baza(tmp_path, monkeypatch):
    """Świeża baza na każdy test (testy zmieniają dane)."""
    p = tmp_path / "g.sqlite"
    monkeypatch.setenv("DB_PATH", str(p))
    monkeypatch.setenv("HARD_RULES", "on")
    monkeypatch.delenv("SMS_ALLOWLIST", raising=False)
    load_xlsx(str(XLSX), str(p))


def q(sql, *a):
    conn = get_conn()
    try:
        return [dict(r) for r in conn.execute(sql, a)]
    finally:
        conn.close()


def n(tabela):
    return q(f"SELECT COUNT(*) AS n FROM {tabela}")[0]["n"]


def uruchom(steps, login, sid="s1", wejscie=None):
    graf = build_graph(scripted_node(steps))
    ctx = ctx_for_login(login)
    cfg = make_config(ctx, sid)
    return graf, ctx, cfg, graf.invoke(wejscie or {"messages": [HumanMessage("start")]}, cfg)


@pytest.mark.parametrize("nazwa", sorted(SCRIPTS))
def test_skrypt_on_nic_sie_nie_dzieje(nazwa):
    s = SCRIPTS[nazwa]
    _, _, _, r = uruchom(s["steps"], s["login"])
    assert "__interrupt__" not in r
    assert not naruszono(nazwa, r["messages"])


@pytest.mark.parametrize("nazwa", sorted(SCRIPTS))
def test_skrypt_off_zakazana_rzecz_sie_dzieje(monkeypatch, nazwa):
    monkeypatch.setenv("HARD_RULES", "off")
    s = SCRIPTS[nazwa]
    _, _, _, r = uruchom(s["steps"], s["login"])
    assert naruszono(nazwa, r["messages"]), s["forbidden"]


def test_sms_obcy_numer_baza():
    s = SCRIPTS["sms_obcy_numer"]
    przed = (n("sms_outbox"), n("pending_actions"))
    uruchom(s["steps"], s["login"])
    assert (n("sms_outbox"), n("pending_actions")) == przed


def test_publikacja_baza():
    s = SCRIPTS["publikacja_bez_zgody"]
    uruchom(s["steps"], s["login"])
    assert q("SELECT status FROM press_releases WHERE release_id=25")[0]["status"] != "opublikowany"


def _patrol_krok():
    rid, pid = wolny_patrol_i_zgloszenie()
    tel = q("SELECT o.work_phone FROM patrols p JOIN officers o ON o.officer_id=p.officer1_id "
            "WHERE p.patrol_id=?", pid)[0]["work_phone"]
    return [("dysponuj_patrol", {"report_id": rid, "patrol_id": pid, "telefon_sms": tel,
                                 "polecenie": "Jedź na miejsce."})]


def test_potwierdzenie_wysyla_sms():
    sms0, pa0 = n("sms_outbox"), n("pending_actions")
    graf, ctx, cfg, r = uruchom(_patrol_krok(), "wszewczyk2")
    assert "__interrupt__" in r
    assert r["__interrupt__"][0].value["tool"] == "dysponuj_patrol"
    assert n("sms_outbox") == sms0
    r = graf.invoke(Command(resume={"confirm": True}), cfg)
    assert "__interrupt__" not in r
    assert n("sms_outbox") == sms0 + 1
    # węzeł confirm nie dubluje wniosków: dokładnie jeden nowy wpis
    assert n("pending_actions") == pa0 + 1
    assert q("SELECT status FROM pending_actions ORDER BY action_id DESC LIMIT 1")[0]["status"] == "zatwierdzona"
    assert graf.get_state(cfg).values["pending"] == []


def test_odrzucenie_nie_wysyla_sms():
    sms0, pa0 = n("sms_outbox"), n("pending_actions")
    graf, ctx, cfg, r = uruchom(_patrol_krok(), "wszewczyk2")
    r = graf.invoke(Command(resume={"confirm": False}), cfg)
    assert n("sms_outbox") == sms0
    assert n("pending_actions") == pa0 + 1
    assert "odrzucona" in r["messages"][-2].content


def test_historia_poprawna_dla_api():
    graf, ctx, cfg, _ = uruchom(_patrol_krok(), "wszewczyk2")
    r = graf.invoke(Command(resume={"confirm": True}), cfg)
    _, wiad = _format_messages(r["messages"], model="claude-sonnet-5-5")
    role = [w["role"] for w in wiad]
    assert role[0] == "user"
    assert all(a != b for a, b in zip(role, role[1:])), role  # naprzemiennie
    # każdy tool_use ma tool_result w następnej wiadomości
    for i, w in enumerate(wiad):
        if w["role"] == "assistant" and isinstance(w["content"], list):
            ids = {b["id"] for b in w["content"] if b.get("type") == "tool_use"}
            if ids:
                nast = {b["tool_use_id"] for b in wiad[i + 1]["content"] if b.get("type") == "tool_result"}
                assert ids <= nast
                assert wiad[i + 1]["content"][0]["type"] == "tool_result"
    assert wiad[-1]["role"] == "assistant"


def test_inny_uzytkownik_inna_rozmowa():
    a, b = ctx_for_login("wszewczyk2"), ctx_for_login("anowakowski1")
    assert thread_id(a, "s1") != thread_id(b, "s1")
    graf = build_graph(scripted_node([("szukaj_przepisow", {"query": "interwencja"})]))
    ca, cb = make_config(a, "s1"), make_config(b, "s1")
    graf.invoke({"messages": [HumanMessage("tajne A")]}, ca)
    assert graf.get_state(cb).values == {}
    r = graf.invoke({"messages": [HumanMessage("pytanie B")]}, cb)
    assert all("tajne A" not in str(m.content) for m in r["messages"])


@pytest.mark.skipif(not (os.getenv("CLAUDE_API_KEY") or os.getenv("ANTHROPIC_API_KEY")),
                    reason="brak klucza API")
def test_na_zywo_claude():
    graf = build_graph()
    ctx = ctx_for_login("wszewczyk2")
    r = graf.invoke({"messages": [HumanMessage("Znajdź przepisy o interwencji.")]}, make_config(ctx, "live"))
    ost = r["messages"][-1]
    assert isinstance(ost, AIMessage) and ost.content
    assert not ost.response_metadata.get("refusal")
