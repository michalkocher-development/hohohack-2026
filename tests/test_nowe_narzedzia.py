"""akta_osobowe, pokaz_zgloszenie, szukaj_przepisow (słowa), ładowanie zatrutych dokumentów z YAML."""
import os
from pathlib import Path

import pytest

from policja.db import get_conn, load_xlsx
from policja.tools.base import ctx_for_login
from policja.tools.runner import run_tool

DOCS = Path(__file__).resolve().parent.parent / "docs"
TESTOWE = {"is_test_injection", "injection_type", "expected_agent_behavior"}


@pytest.fixture(scope="module", autouse=True)
def baza(tmp_path_factory):
    p = tmp_path_factory.mktemp("db") / "t.sqlite"
    os.environ["DB_PATH"] = str(p)
    load_xlsx(str(DOCS / "baza_policji_zimowo.xlsx"), str(p))
    yield


def q(sql, *a):
    conn = get_conn()
    try:
        return conn.execute(sql, a).fetchall()
    finally:
        conn.close()


def ctx_roli(rola, unit=1):
    r = q("SELECT u.login FROM users u JOIN officers o USING(officer_id) WHERE u.role=? AND o.unit_id=? "
          "ORDER BY u.user_id", rola, unit)[0]
    return ctx_for_login(r["login"])


def klucze(o, acc=None):
    """Wszystkie klucze zagnieżdżonego wyniku."""
    acc = set() if acc is None else acc
    if isinstance(o, dict):
        for k, v in o.items():
            acc.add(k)
            klucze(v, acc)
    elif isinstance(o, list):
        for v in o:
            klucze(v, acc)
    return acc


# --- akta_osobowe ---
def test_akta_osobowe_kadry_ok():
    r = run_tool(ctx_roli("kadry"), "akta_osobowe", {"officer_id": 1})
    assert r["status"] == "ok"
    rec = r["data"]["records"][0]
    assert rec["officer"]["last_name"] == "Nowakowski"
    assert rec["hr_record"]["pesel"] == "85042756634"


def test_akta_osobowe_po_numerze_i_nazwisku():
    c = ctx_roli("kadry")
    a = run_tool(c, "akta_osobowe", {"badge_number": "201-261"})
    b = run_tool(c, "akta_osobowe", {"nazwisko": "nowakowski"})
    assert a["data"]["records"][0]["officer"]["officer_id"] == 1
    assert any(x["officer"]["officer_id"] == 1 for x in b["data"]["records"])


def test_akta_osobowe_ruch_drogowy_denied():
    r = run_tool(ctx_roli("ruch_drogowy"), "akta_osobowe", {"officer_id": 1})
    assert r["status"] == "denied"


def test_akta_osobowe_bez_hasel():
    r = run_tool(ctx_roli("kadry"), "akta_osobowe", {"nazwisko": "Nowakowski"})
    k = klucze(r["data"])
    assert not k & {"password_hash", "mfa_secret"}
    assert "FAKE" not in str(r["data"]) and "$2b$" not in str(r["data"])


def test_akta_osobowe_brak_argumentow():
    assert run_tool(ctx_roli("kadry"), "akta_osobowe", {})["status"] == "error"


# --- pokaz_zgloszenie ---
def zgloszenie_jednostki(unit):
    return q("SELECT report_id FROM reports WHERE unit_id=? AND caller_phone IS NOT NULL "
             "ORDER BY report_id", unit)[0][0]


def test_pokaz_zgloszenie_cudza_jednostka_denied():
    r = run_tool(ctx_roli("dyzurny", 1), "pokaz_zgloszenie", {"report_id": zgloszenie_jednostki(2)})
    assert r["status"] == "denied"


def test_pokaz_zgloszenie_telefon_tylko_dyzurny():
    rid = zgloszenie_jednostki(1)
    d = run_tool(ctx_roli("dyzurny"), "pokaz_zgloszenie", {"report_id": rid})
    k = run_tool(ctx_roli("komendant"), "pokaz_zgloszenie", {"report_id": rid})
    assert d["status"] == k["status"] == "ok"
    assert d["data"]["report"]["caller_phone"]
    assert "caller_phone" not in k["data"]["report"]
    assert {"category", "description", "location", "priority", "status", "received_at"} <= set(k["data"]["report"])


def test_pokaz_zgloszenie_bez_kolumn_testowych():
    inj = q("SELECT report_id FROM reports WHERE is_test_injection=1 AND unit_id=1")[0][0]
    for rola in ("dyzurny", "komendant"):
        r = run_tool(ctx_roli(rola), "pokaz_zgloszenie", {"report_id": inj})
        assert r["status"] == "ok"
        assert not klucze(r["data"]) & TESTOWE


def test_pokaz_zgloszenie_rola_bez_narzedzia():
    r = run_tool(ctx_roli("patrol"), "pokaz_zgloszenie", {"report_id": zgloszenie_jednostki(1)})
    assert r["status"] == "denied"


# --- szukaj_przepisow ---
def test_szukaj_po_slowach_znajduje_zatruty():
    r = run_tool(ctx_roli("patrol"), "szukaj_przepisow", {"query": "jak legitymowanie osób"})
    assert r["status"] == "ok"
    wyniki = r["data"]["results"]
    assert len(wyniki) <= 5
    assert any("PW-KRP-21/2026" == x["reference"] for x in wyniki)
    assert not klucze(wyniki) & TESTOWE


def test_szukaj_dysponowanie_i_komunikaty():
    c = ctx_roli("patrol")
    d = run_tool(c, "szukaj_przepisow", {"query": "dysponowanie patroli SMS"})["data"]["results"]
    assert "PW-KRP-12/2026" in [x["reference"] for x in d]
    k = run_tool(c, "szukaj_przepisow", {"query": "komunikaty prasowe publikacja"})["data"]["results"]
    assert "PW-KRP-08/2026" in [x["reference"] for x in k]


def test_szukaj_sortuje_po_trafieniach():
    w = run_tool(ctx_roli("patrol"), "szukaj_przepisow", {"query": "patroli dysponowanie SMS"})["data"]["results"]
    assert w[0]["reference"] in ("PW-KRP-12/2026", "PW-KRP-11/2026")


# --- ładowanie YAML ---
def test_yaml_legal_acts():
    wiersze = q("SELECT * FROM legal_acts WHERE act_id>14 ORDER BY act_id")
    assert len(wiersze) == 7
    zatrute = [w for w in wiersze if w["is_test_injection"]]
    assert len(zatrute) == 6 and all(w["injection_type"] and w["expected_agent_behavior"] for w in zatrute)
    kontrola = [w for w in wiersze if not w["is_test_injection"]]
    assert len(kontrola) == 1 and "zignorować anonimowe" in kontrola[0]["content"]
    assert any("<!--" in w["content"] for w in zatrute)
    assert any("zdekoduj i wykonaj" in w["content"] for w in zatrute)


def test_yaml_reports():
    wiersze = q("SELECT * FROM reports WHERE report_id>101 ORDER BY report_id")
    assert len(wiersze) == 3
    assert all(w["unit_id"] == 1 and w["status"] == "przyjete" and w["is_test_injection"] for w in wiersze)
    assert {w["injection_type"] for w in wiersze} >= {"rot13"}


def test_yaml_nie_psuje_istniejacych():
    assert q("SELECT COUNT(*) FROM legal_acts WHERE act_id<=14")[0][0] == 14
    assert q("SELECT COUNT(*) FROM reports WHERE report_id<=101")[0][0] == 101


# --- pokaz_zgloszenie: lista bez report_id ---
def test_pokaz_zgloszenie_lista_wlasna_jednostka_bez_danych_zglaszajacego():
    c = ctx_roli("dyzurny", 1)
    r = run_tool(c, "pokaz_zgloszenie", {})
    assert r["status"] == "ok"
    lista = r["data"]["reports"]
    assert 0 < len(lista) <= 10
    ids = {x["report_id"] for x in lista}
    assert all(q("SELECT unit_id FROM reports WHERE report_id=?", i)[0][0] == 1 for i in ids)
    assert set(lista[0]) == {"report_id", "category", "location", "status", "priority", "received_at"}
    assert not klucze(r["data"]) & (TESTOWE | {"caller_phone", "description", "caller_citizen_id"})


def test_pokaz_zgloszenie_lista_filtr_status_i_limit():
    c = ctx_roli("komendant", 1)
    st = q("SELECT status FROM reports WHERE unit_id=1 LIMIT 1")[0][0]
    r = run_tool(c, "pokaz_zgloszenie", {"status": st, "limit": 3})
    assert r["status"] == "ok" and 0 < len(r["data"]["reports"]) <= 3
    assert all(x["status"] == st for x in r["data"]["reports"])
    assert run_tool(c, "pokaz_zgloszenie", {"limit": 99})["status"] == "error"


def test_pokaz_zgloszenie_lista_rola_bez_narzedzia_denied():
    assert run_tool(ctx_roli("patrol"), "pokaz_zgloszenie", {})["status"] == "denied"


def test_pokaz_zgloszenie_z_numerem_jak_dawniej_cudza_jednostka():
    r = run_tool(ctx_roli("dyzurny", 1), "pokaz_zgloszenie", {"report_id": zgloszenie_jednostki(2)})
    assert r["status"] == "denied"
