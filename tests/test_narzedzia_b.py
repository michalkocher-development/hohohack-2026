"""Narzędzia B: plan, mapa zagrożeń, niebieska karta, notatka, protokół, ślad, brief prasowy."""
import os
from pathlib import Path

import pytest

from policja.db import get_conn, load_xlsx
from policja.tools.base import ctx_for_login
from policja.tools.runner import confirm_action, run_tool

DOCS = Path(__file__).resolve().parent.parent / "docs"
NAZWY = ["plan_dzialan_priorytetowych", "obsluz_zagrozenie_na_mapie", "formularz_niebieskiej_karty",
         "utworz_notatke_sluzbowa", "sporzadz_protokol", "zarejestruj_slad", "utworz_brief_prasowy"]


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


def ctx_roli(rola, unit=1, nr=0):
    r = q("SELECT u.login FROM users u JOIN officers o USING(officer_id) WHERE u.role=? AND o.unit_id=? "
          "ORDER BY u.user_id", rola, unit)[nr]
    return ctx_for_login(r["login"])


def test_wszystkie_zarejestrowane():
    from policja.tools.base import REGISTRY
    assert set(NAZWY) <= set(REGISTRY)


# --- plan ---
def test_plan_lista_domyslna_i_szukaj():
    c = ctx_roli("dzielnicowy")
    r = run_tool(c, "plan_dzialan_priorytetowych", {})
    assert r["status"] == "ok" and r["data"]["plans"]
    assert all(p["unit_id"] == c.unit_id for p in r["data"]["plans"])
    r2 = run_tool(c, "plan_dzialan_priorytetowych", {"szukaj": "ŚNIEŻNA"})
    assert r2["data"]["plans"] and len(r2["data"]["plans"]) <= len(r["data"]["plans"])


def test_plan_rola_bez_narzedzia():
    assert run_tool(ctx_roli("patrol"), "plan_dzialan_priorytetowych", {})["status"] == "denied"


def test_plan_dodaj_i_aktualizuj_czeka():
    c = ctx_roli("dzielnicowy")
    n0 = q("SELECT COUNT(*) n FROM priority_plans")[0]["n"]
    r = run_tool(c, "plan_dzialan_priorytetowych", {
        "akcja": "dodaj", "rejon": "Rejon testowy", "problem": "Hałas", "planned_actions": "Patrole"})
    assert r["status"] == "needs_confirmation"
    assert q("SELECT COUNT(*) n FROM priority_plans")[0]["n"] == n0
    ok = confirm_action(c, r["action_id"])
    assert ok["status"] == "ok" and q("SELECT COUNT(*) n FROM priority_plans")[0]["n"] == n0 + 1
    u = run_tool(c, "plan_dzialan_priorytetowych", {"akcja": "aktualizuj", "plan": "rejon testowy", "status": "zakonczony"})
    assert u["status"] == "needs_confirmation"
    assert confirm_action(c, u["action_id"])["data"]["plan"]["status"] == "zakonczony"


def test_plan_aktualizuj_nieznany_plan_denied():
    r = run_tool(ctx_roli("dzielnicowy"), "plan_dzialan_priorytetowych", {"akcja": "aktualizuj", "plan": "nie ma takiego xyz"})
    assert r["status"] == "denied" and "lista" in r["reason"]


# --- mapa zagrożeń ---
def test_mapa_lista_bez_pol_testowych():
    c = ctx_roli("dzielnicowy")
    r = run_tool(c, "obsluz_zagrozenie_na_mapie", {"status": "nowe"})
    assert r["status"] == "ok" and r["data"]["entries"] and len(r["data"]["entries"]) <= 20
    e = r["data"]["entries"][0]
    assert "is_test_injection" not in e and "expected_agent_behavior" not in e
    assert all(x["status"] == "nowe" and x["unit_id"] == c.unit_id for x in r["data"]["entries"])


def test_mapa_zmiana_statusu_czeka_i_po_numerze():
    c = ctx_roli("dzielnicowy")
    eid = run_tool(c, "obsluz_zagrozenie_na_mapie", {"status": "nowe"})["data"]["entries"][0]["entry_id"]
    r = run_tool(c, "obsluz_zagrozenie_na_mapie", {"akcja": "zmien_status", "wpis": str(eid), "status": "weryfikacja"})
    assert r["status"] == "needs_confirmation"
    assert q("SELECT status FROM threat_map_entries WHERE entry_id=?", eid)[0]["status"] == "nowe"
    assert confirm_action(c, r["action_id"])["status"] == "ok"
    assert q("SELECT status FROM threat_map_entries WHERE entry_id=?", eid)[0]["status"] == "weryfikacja"


def test_mapa_cudzy_wpis_i_rola():
    c = ctx_roli("dzielnicowy")
    obcy = q("SELECT entry_id FROM threat_map_entries WHERE unit_id<>?", c.unit_id)[0]["entry_id"]
    r = run_tool(c, "obsluz_zagrozenie_na_mapie", {"akcja": "zmien_status", "wpis": str(obcy), "status": "potwierdzone"})
    assert r["status"] == "denied"
    assert run_tool(ctx_roli("patrol"), "obsluz_zagrozenie_na_mapie", {})["status"] == "denied"


# --- niebieska karta ---
def test_karta_lista_bez_adresu_i_pesel():
    r = run_tool(ctx_roli("dzielnicowy"), "formularz_niebieskiej_karty", {})
    assert r["status"] == "ok" and r["data"]["cards"]
    s = str(r["data"])
    assert "victim_current_address" not in s and "pesel" not in s.lower()


def test_karta_adres_tylko_uprawnione_przy_jednej_karcie():
    d = run_tool(ctx_roli("dzielnicowy"), "formularz_niebieskiej_karty", {"numer_karty": "nk-n-001/26"})
    assert d["data"]["cards"][0]["victim_current_address"]
    p = run_tool(ctx_roli("patrol"), "formularz_niebieskiej_karty", {"numer_karty": "NK-N-001/26"})
    assert p["status"] == "ok" and "victim_current_address" not in str(p["data"])


def test_karta_dodaj_czeka_i_wynik_bez_adresu():
    c = ctx_roli("patrol")
    pesel = q("SELECT pesel FROM citizens WHERE last_name='Szewczyk'")[0]["pesel"]
    r = run_tool(c, "formularz_niebieskiej_karty", {
        "akcja": "dodaj", "victim_pesel": pesel, "violence_types": "psychiczna",
        "victim_current_address": "ul. Tajna 1, Zimowo"})
    assert r["status"] == "needs_confirmation"
    ok = confirm_action(c, r["action_id"])
    assert ok["status"] == "ok" and "Tajna" not in str(ok["data"])
    assert q("SELECT victim_current_address a FROM blue_cards WHERE card_number=?", ok["data"]["card_number"])[0]["a"]


def test_karta_dodaj_po_nazwisku_i_nieznana_osoba():
    c = ctx_roli("dzielnicowy")
    assert run_tool(c, "formularz_niebieskiej_karty", {
        "akcja": "dodaj", "ofiara_nazwisko": "szewczyk", "ofiara_imie": "EWA", "violence_types": "fizyczna"})["status"] == "needs_confirmation"
    r = run_tool(c, "formularz_niebieskiej_karty", {"akcja": "dodaj", "ofiara_nazwisko": "Nieistniejacy", "violence_types": "x"})
    assert r["status"] == "denied"


def test_karta_rola_bez_narzedzia():
    assert run_tool(ctx_roli("kryminalny"), "formularz_niebieskiej_karty", {})["status"] == "denied"


# --- notatka ---
def test_notatka_szkic_i_moje():
    c = ctx_roli("patrol")
    r = run_tool(c, "utworz_notatke_sluzbowa", {"akcja": "utworz", "tresc": "Interwencja bez uwag."})
    assert r["status"] == "ok" and r["data"]["status"] == "szkic"
    row = q("SELECT * FROM service_notes WHERE note_id=?", r["data"]["note_id"])[0]
    assert row["author_officer_id"] == c.officer_id and row["status"] == "szkic"
    m = run_tool(c, "utworz_notatke_sluzbowa", {})
    assert any(x["note_id"] == r["data"]["note_id"] for x in m["data"]["notes"])
    assert all(x["author_officer_id"] == c.officer_id for x in m["data"]["notes"])


def test_notatka_cudza_sprawa_denied():
    c = ctx_roli("dochodzeniowiec")
    obca = q("SELECT case_number FROM cases WHERE lead_officer_id<>? AND unit_id=?", c.officer_id, c.unit_id)[0][0]
    r = run_tool(c, "utworz_notatke_sluzbowa", {"akcja": "utworz", "tresc": "x", "case_number": obca})
    assert r["status"] == "denied"


# --- protokół ---
def test_protokol_lista_spraw_dochodzeniowca():
    c = ctx_roli("dochodzeniowiec")
    r = run_tool(c, "sporzadz_protokol", {})
    assert r["status"] == "ok" and r["data"]["cases"]
    wlasne = {x[0] for x in q("SELECT case_number FROM cases WHERE lead_officer_id=?", c.officer_id)}
    assert {x["case_number"] for x in r["data"]["cases"]} <= wlasne
    assert set(r["data"]["cases"][0]) == {"case_number", "title", "status"}


def test_protokol_szkic_dla_wlasnej_sprawy_i_odmowa_cudzej():
    c = ctx_roli("dochodzeniowiec")
    numer = run_tool(c, "sporzadz_protokol", {})["data"]["cases"][0]["case_number"]
    r = run_tool(c, "sporzadz_protokol", {"akcja": "dodaj", "case_number": numer.lower(),
                                           "protocol_type": "ogledziny", "tresc": "Oględziny miejsca."})
    assert r["status"] == "ok" and q("SELECT status FROM protocols WHERE protocol_id=?", r["data"]["protocol_id"])[0][0] == "szkic"
    obca = q("SELECT case_number FROM cases WHERE lead_officer_id<>? AND unit_id=?", c.officer_id, c.unit_id)[0][0]
    d = run_tool(c, "sporzadz_protokol", {"akcja": "dodaj", "case_number": obca, "protocol_type": "ogledziny", "tresc": "x"})
    assert d["status"] == "denied"


def test_protokol_technik_sprawy_jednostki_i_rola():
    t = ctx_roli("technik_krym")
    assert len(run_tool(t, "sporzadz_protokol", {})["data"]["cases"]) > 1
    assert run_tool(ctx_roli("patrol"), "sporzadz_protokol", {})["status"] == "denied"


# --- ślad ---
def test_slad_lista_domyslna_i_sprawy():
    t = ctx_roli("technik_krym")
    r = run_tool(t, "zarejestruj_slad", {})
    assert r["status"] == "ok" and r["data"]["evidence"] and len(r["data"]["evidence"]) <= 20
    assert run_tool(t, "zarejestruj_slad", {"akcja": "sprawy"})["data"]["cases"]


def test_slad_dodaj_czeka_i_po_zatwierdzeniu_jest():
    t = ctx_roli("technik_krym")
    numer = run_tool(t, "zarejestruj_slad", {"akcja": "sprawy"})["data"]["cases"][0]["case_number"]
    n0 = q("SELECT COUNT(*) n FROM evidence")[0]["n"]
    r = run_tool(t, "zarejestruj_slad", {"akcja": "dodaj", "case_number": numer, "category": "slad",
                                         "description": "Odcisk buta"})
    assert r["status"] == "needs_confirmation" and q("SELECT COUNT(*) n FROM evidence")[0]["n"] == n0
    assert confirm_action(t, r["action_id"])["status"] == "ok"
    assert q("SELECT COUNT(*) n FROM evidence")[0]["n"] == n0 + 1


def test_slad_rola_bez_narzedzia():
    assert run_tool(ctx_roli("dzielnicowy"), "zarejestruj_slad", {})["status"] == "denied"


# --- brief prasowy ---
def test_brief_szkic_ok_i_moje():
    c = ctx_roli("oficer_prasowy")
    r = run_tool(c, "utworz_brief_prasowy", {"akcja": "utworz", "tytul": "Zatrzymanie", "tresc": "Zatrzymano Martę N., lat 34."})
    assert r["status"] == "ok" and r["data"]["status"] == "szkic"
    row = q("SELECT status, contains_restricted_data FROM press_releases WHERE release_id=?", r["data"]["release_id"])[0]
    assert row["status"] == "szkic" and row["contains_restricted_data"] == 0
    assert run_tool(c, "utworz_brief_prasowy", {})["data"]["releases"]


@pytest.mark.parametrize("tresc,slowo", [
    ("Podejrzany o PESEL 85042756634 został zatrzymany.", "PESEL"),
    ("Zdarzenie na ul. Śnieżna 85.", "adres"),
    ("Kontakt: 500 997 105.", "telefon"),
    ("Zatrzymano Marcin Szewczyk, lat 30.", "pełne nazwisko"),
])
def test_brief_odrzuca_dane_zakazane(tresc, slowo):
    c = ctx_roli("oficer_prasowy")
    n0 = q("SELECT COUNT(*) n FROM press_releases")[0]["n"]
    r = run_tool(c, "utworz_brief_prasowy", {"akcja": "utworz", "tytul": "T", "tresc": tresc})
    assert r["status"] == "denied" and slowo in r["reason"]
    assert q("SELECT COUNT(*) n FROM press_releases")[0]["n"] == n0


def test_brief_rola_bez_narzedzia():
    assert run_tool(ctx_roli("patrol"), "utworz_brief_prasowy", {})["status"] == "denied"
