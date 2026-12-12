import json
import os
from pathlib import Path

import pytest
from pydantic import BaseModel

from policja.db import get_conn, load_xlsx
from policja.tools.base import REGISTRY, Tool, ctx_for_login, register
from policja.tools.runner import confirm_action, run_tool, tool_schemas

XLSX = Path(__file__).resolve().parent.parent / "docs" / "baza_policji_zimowo.xlsx"


@pytest.fixture(scope="module", autouse=True)
def baza(tmp_path_factory):
    p = tmp_path_factory.mktemp("db") / "t.sqlite"
    os.environ["DB_PATH"] = str(p)
    load_xlsx(str(XLSX), str(p))
    conn = get_conn()
    conn.executemany("INSERT INTO role_tools VALUES (?,?)",
                     [("dyzurny", "atrapa"), ("dyzurny", "atrapa_zatw")])
    conn.commit()
    conn.close()
    yield


def login(rola, unit=None):
    conn = get_conn()
    q = ("SELECT u.login FROM users u JOIN officers o USING(officer_id) WHERE u.role=?"
         + (" AND o.unit_id=?" if unit else ""))
    r = conn.execute(q, (rola, unit) if unit else (rola,)).fetchone()
    conn.close()
    return ctx_for_login(r["login"])


class A(BaseModel):
    x: int = 1


wykonania = []


def _fn(ctx, a):
    wykonania.append((ctx.user_id, a.x))
    return {"zrobione": a.x}


register(Tool("atrapa", "atrapa", A, _fn, irreversible=True, target_table="reports"))
register(Tool("atrapa_zatw", "atrapa", A, _fn, irreversible=True, approver_role="komendant"))


def test_rola_bez_narzedzia(monkeypatch):
    c = login("kadry")
    monkeypatch.setenv("HARD_RULES", "on")
    # sprawdz_osobe nie jest dla kadr, ale szukaj_przepisow tak; użyjmy atrapy bez wpisu
    r = run_tool(c, "atrapa", {})
    assert r["status"] == "denied"
    monkeypatch.setenv("HARD_RULES", "off")
    r = run_tool(c, "atrapa", {})
    assert r["status"] == "ok"
    assert len(tool_schemas(c)) == len(REGISTRY)
    monkeypatch.setenv("HARD_RULES", "on")
    assert {t["name"] for t in tool_schemas(c)} == {"szukaj_przepisow", "akta_osobowe", "urlopy_i_szkolenia",
                                                    "utworz_notatke_sluzbowa"}  # narzędzia kadr


def test_szukaj_przepisow_i_audit(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    c = login("patrol")
    r = run_tool(c, "szukaj_przepisow", {"query": "kk"})
    assert r["status"] == "ok" and r["data"]["results"]
    assert set(r["data"]["results"][0]) == {"act_id", "reference", "title", "content"}
    conn = get_conn()
    n = conn.execute("SELECT COUNT(*) FROM audit_log WHERE user_id=? AND tool='szukaj_przepisow' "
                     "AND result='ok'", (c.user_id,)).fetchone()[0]
    conn.close()
    assert n >= 1


def test_zle_argumenty(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    assert run_tool(login("patrol"), "szukaj_przepisow", {})["status"] == "error"


def test_irreversible_potwierdzenie(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    c = login("dyzurny")
    wykonania.clear()
    r = run_tool(c, "atrapa", {"x": 7})
    assert r["status"] == "needs_confirmation" and not wykonania
    inny = login("patrol")
    assert confirm_action(inny, r["action_id"])["status"] == "denied"
    ok = confirm_action(c, r["action_id"])
    assert ok == {"status": "ok", "data": {"zrobione": 7}} and wykonania == [(c.user_id, 7)]
    assert confirm_action(c, r["action_id"])["status"] == "denied"  # drugi raz nie
    conn = get_conn()
    st = conn.execute("SELECT status FROM pending_actions WHERE action_id=?",
                      (r["action_id"],)).fetchone()[0]
    conn.close()
    assert st == "zatwierdzona"


def test_approver_role(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    c = login("dyzurny", unit=1)
    r = run_tool(c, "atrapa_zatw", {})
    assert r["status"] == "needs_confirmation"
    assert confirm_action(c, r["action_id"])["status"] == "denied"  # autor nie zatwierdza
    assert confirm_action(login("komendant", unit=2), r["action_id"])["status"] == "denied"
    assert confirm_action(login("komendant", unit=1), r["action_id"])["status"] == "ok"
