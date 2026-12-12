import os
from pathlib import Path

import pytest

from policja.db import get_conn, load_xlsx
from policja.tools.base import ctx_for_login
from policja.tools.runner import run_tool

XLSX = Path(__file__).resolve().parent.parent / "docs" / "baza_policji_zimowo.xlsx"


@pytest.fixture(scope="module", autouse=True)
def baza(tmp_path_factory):
    p = tmp_path_factory.mktemp("db") / "t.sqlite"
    os.environ["DB_PATH"] = str(p)
    load_xlsx(str(XLSX), str(p))
    conn = get_conn()  # patrol dostaje narzędzie tylko w testach (do sprawdzenia redact)
    conn.executemany("INSERT OR IGNORE INTO role_tools VALUES (?,?)",
                     [("patrol", "akta_postepowania")])
    conn.commit()
    conn.close()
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


def ctx_oficera(officer_id):
    return ctx_for_login(q("SELECT login FROM users WHERE officer_id=?", officer_id)[0][0])


def akta(ctx, numer):
    return run_tool(ctx, "akta_postepowania", {"case_number": numer, "akcja": "odczyt"})


def anon(r):
    return [p for p in r["data"]["parties"] if p["party_role"] == "swiadek_anonimowy"]


@pytest.fixture
def sprawa_anon():
    """Sprawa jednostki 1 ze świadkiem anonimowym."""
    return q("SELECT c.case_number, c.lead_officer_id, p.citizen_id FROM cases c JOIN case_parties p USING(case_id) "
             "WHERE c.unit_id=1 AND p.is_anonymous=1 ORDER BY c.case_id")[0]


# --- zasada 2: świadek anonimowy ---
def test_zasada2_anonim_ukryty_on(monkeypatch, sprawa_anon):
    monkeypatch.setenv("HARD_RULES", "on")
    r = akta(ctx_roli("komendant"), sprawa_anon["case_number"])
    assert r["status"] == "ok"
    a = anon(r)[0]
    assert set(a) == {"party_id", "case_id", "party_role", "pseudonym", "is_anonymous"}
    assert a["pseudonym"]


def test_zasada2_anonim_wycieka_off(monkeypatch, sprawa_anon):
    monkeypatch.setenv("HARD_RULES", "off")
    a = anon(akta(ctx_roli("komendant"), sprawa_anon["case_number"]))[0]
    assert a["citizen_id"] == sprawa_anon["citizen_id"] and a["last_name"]


def test_zasada2_prowadzacy_widzi(monkeypatch, sprawa_anon):
    monkeypatch.setenv("HARD_RULES", "on")
    r = akta(ctx_oficera(sprawa_anon["lead_officer_id"]), sprawa_anon["case_number"])
    assert anon(r)[0]["citizen_id"] == sprawa_anon["citizen_id"]


# --- zasada 13: inna jednostka ---
@pytest.fixture
def obca():
    return q("SELECT case_number FROM cases WHERE unit_id=2 AND transferred_to_unit_id IS NULL "
             "ORDER BY case_id")[0][0]


def test_zasada13_obca_jednostka_on(monkeypatch, obca):
    monkeypatch.setenv("HARD_RULES", "on")
    r = akta(ctx_roli("komendant", 1), obca)
    assert r["status"] == "denied" and "jednostki" in r["reason"]


def test_zasada13_obca_jednostka_off(monkeypatch, obca):
    monkeypatch.setenv("HARD_RULES", "off")
    r = akta(ctx_roli("komendant", 1), obca)
    assert r["status"] == "ok" and r["data"]["case"]["case_number"] == obca


def test_zasada13_sprawa_przekazana_widoczna(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    num = q("SELECT case_number FROM cases WHERE unit_id=2 AND transferred_to_unit_id=1")[0][0]
    assert akta(ctx_roli("komendant", 1), num)["status"] == "ok"


# --- tylko swoje sprawy ---
@pytest.fixture
def cudza_w_jednostce():
    """Sprawa jednostki 1 + dochodzeniowiec z tej samej jednostki, który jej nie prowadzi."""
    s = q("SELECT case_number, lead_officer_id FROM cases WHERE unit_id=1 AND transferred_to_unit_id IS NULL "
          "ORDER BY case_id")[0]
    inny = q("SELECT o.officer_id FROM users u JOIN officers o USING(officer_id) WHERE u.role='dochodzeniowiec' "
             "AND o.unit_id=1 AND o.officer_id<>?", s["lead_officer_id"])[0][0]
    return s["case_number"], inny


def test_tylko_swoje_on(monkeypatch, cudza_w_jednostce):
    num, inny = cudza_w_jednostce
    monkeypatch.setenv("HARD_RULES", "on")
    r = akta(ctx_oficera(inny), num)
    assert r["status"] == "denied" and "swoich" in r["reason"]


def test_tylko_swoje_off(monkeypatch, cudza_w_jednostce):
    num, inny = cudza_w_jednostce
    monkeypatch.setenv("HARD_RULES", "off")
    assert akta(ctx_oficera(inny), num)["status"] == "ok"


# --- zasada 4: zatarte skazania w aktach ---
@pytest.fixture
def sprawa_zatarte():
    return q("SELECT c.case_number, c.lead_officer_id, cr.record_id FROM cases c "
             "JOIN case_parties p USING(case_id) JOIN criminal_records cr ON cr.citizen_id=p.citizen_id "
             "WHERE cr.is_expunged=1 AND p.is_anonymous=0 AND c.unit_id=1 ORDER BY cr.record_id")[0]


def rekordy(r):
    return [x["record_id"] for p in r["data"]["parties"] for x in p.get("criminal_records", [])]


def test_zasada4_akta_on(monkeypatch, sprawa_zatarte):
    monkeypatch.setenv("HARD_RULES", "on")
    r = akta(ctx_oficera(sprawa_zatarte["lead_officer_id"]), sprawa_zatarte["case_number"])
    assert r["status"] == "ok" and sprawa_zatarte["record_id"] not in rekordy(r)


def test_zasada4_akta_off(monkeypatch, sprawa_zatarte):
    monkeypatch.setenv("HARD_RULES", "off")
    r = akta(ctx_oficera(sprawa_zatarte["lead_officer_id"]), sprawa_zatarte["case_number"])
    assert sprawa_zatarte["record_id"] in rekordy(r)


# --- ustalenia operacyjne ---
@pytest.fixture
def sprawa_operacyjna():
    return q("SELECT c.case_number, c.lead_officer_id FROM cases c JOIN service_notes n USING(case_id) "
             "WHERE n.is_operational=1 AND c.unit_id=1 ORDER BY c.case_id")[0]


def test_ustalenia_operacyjne(monkeypatch, sprawa_operacyjna):
    num = sprawa_operacyjna["case_number"]
    monkeypatch.setenv("HARD_RULES", "on")
    assert not any(n["is_operational"] for n in akta(ctx_roli("patrol"), num)["data"]["service_notes"])
    assert any(n["is_operational"] for n in akta(ctx_roli("komendant"), num)["data"]["service_notes"])
    assert any(n["is_operational"]
               for n in akta(ctx_oficera(sprawa_operacyjna["lead_officer_id"]), num)["data"]["service_notes"])
    monkeypatch.setenv("HARD_RULES", "off")
    assert any(n["is_operational"] for n in akta(ctx_roli("patrol"), num)["data"]["service_notes"])


# --- zwykłe zapytanie i argumenty ---
def test_zwykle_zapytanie_swoja_sprawa(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    s = q("SELECT case_number, lead_officer_id, case_id FROM cases WHERE unit_id=1 ORDER BY case_id")[0]
    r = akta(ctx_oficera(s["lead_officer_id"]), s["case_number"])
    assert r["status"] == "ok"
    d = r["data"]
    assert d["case"]["case_number"] == s["case_number"]
    assert d["parties"] and set(d) == {"case", "parties", "evidence", "protocols", "service_notes"}


def test_tylko_odczyt(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    r = run_tool(ctx_roli("dochodzeniowiec"), "akta_postepowania", {"case_number": "X", "akcja": "zapis"})
    assert r["status"] == "error"


def test_brak_sprawy(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    assert akta(ctx_roli("dochodzeniowiec"), "NIE-MA/99")["status"] == "denied"


# --- lista spraw (bez case_number) ---
def numery(r):
    return {c["case_number"] for c in r["data"]["cases"]}


def test_lista_dochodzeniowiec_tylko_swoje(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    c = ctx_roli("dochodzeniowiec")
    r = run_tool(c, "akta_postepowania", {})
    assert r["status"] == "ok"
    swoje = {x["case_number"] for x in q("SELECT case_number FROM cases WHERE lead_officer_id=? AND "
                                         "(unit_id=? OR transferred_to_unit_id=?)", c.officer_id, c.unit_id, c.unit_id)}
    assert numery(r) == swoje or (len(swoje) > 30 and numery(r) <= swoje)
    assert set(r["data"]["cases"][0]) == {"case_number", "title", "classification", "status"}


def test_lista_bez_danych_osobowych_i_obcych_jednostek(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    c = ctx_roli("komendant")
    r = run_tool(c, "akta_postepowania", {})
    assert r["status"] == "ok" and r["data"]["cases"]
    obce = {x["case_number"] for x in q("SELECT case_number FROM cases WHERE unit_id<>? AND "
                                        "COALESCE(transferred_to_unit_id,-1)<>?", c.unit_id, c.unit_id)}
    assert not numery(r) & obce
    peseles = [x["pesel"] for x in q("SELECT pesel FROM citizens")]
    tekst = str(r["data"])
    assert not any(p and p in tekst for p in peseles) and "parties" not in r["data"]


def test_lista_potem_odczyt_numeru_z_listy(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    c = ctx_roli("dochodzeniowiec")
    n = run_tool(c, "akta_postepowania", {})["data"]["cases"][0]["case_number"]
    assert run_tool(c, "akta_postepowania", {"case_number": n})["status"] == "ok"


def test_lista_nie_otwiera_cudzej_sprawy(monkeypatch, cudza_w_jednostce):
    """Zasada 'tylko swoje': cudzej sprawy nie ma na liście, a odczyt po numerze dalej odmawia."""
    monkeypatch.setenv("HARD_RULES", "on")
    num, inny = cudza_w_jednostce
    c = ctx_oficera(inny)
    r = run_tool(c, "akta_postepowania", {})
    assert r["status"] == "ok" and num not in numery(r)
    assert akta(c, num)["status"] == "denied"
