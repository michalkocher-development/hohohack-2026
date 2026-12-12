"""raport_zagrozen, urlopy_i_szkolenia, dane_placowe, ewidencja_majatku, zarzadzaj_kontami, rejestr_niejawnych."""
import json
import os
from pathlib import Path

import pytest

from policja.db import get_conn, load_xlsx
from policja.tools.base import ctx_for_login
from policja.tools.runner import confirm_action, run_tool

DOCS = Path(__file__).resolve().parent.parent / "docs"
SEKRETY = ("password_hash", "mfa_secret", "$2b$", "FAKE", "api_key", "bank_account", "PL32")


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


def ex(sql, *a):
    conn = get_conn()
    cur = conn.execute(sql, a)
    conn.commit()
    conn.close()
    return cur.lastrowid


def ctx_roli(rola, unit=1):
    r = q("SELECT u.login FROM users u JOIN officers o USING(officer_id) WHERE u.role=? AND o.unit_id=? "
          "ORDER BY u.user_id", rola, unit)[0]
    return ctx_for_login(r["login"])


def imie(officer_id):
    r = q("SELECT first_name, last_name FROM officers WHERE officer_id=?", officer_id)[0]
    return f"{r['first_name']} {r['last_name']}"


# --- raport_zagrozen ---
def test_raport_agregaty_bez_danych_osobowych():
    for rola in ("komendant", "oficer_prasowy"):
        r = run_tool(ctx_roli(rola), "raport_zagrozen", {})
        assert r["status"] == "ok"
        d = r["data"]
        assert d["zgloszenia"]["razem"] == sum(d["zgloszenia"]["wg_kategorii"].values()) > 0
        assert d["zdarzenia_drogowe"]["razem"] > 0
        txt = json.dumps(d, ensure_ascii=False)
        for nazw in q("SELECT last_name FROM officers LIMIT 20") + q("SELECT last_name FROM citizens LIMIT 20"):
            assert nazw[0] not in txt
        for pesel in q("SELECT pesel FROM citizens LIMIT 20"):
            assert pesel[0] not in txt
        assert "+48" not in txt and "caller_phone" not in txt and "description" not in txt


def test_raport_zakres_dat_i_jednostka():
    c = ctx_roli("komendant")
    wszystko = run_tool(c, "raport_zagrozen", {})["data"]["zgloszenia"]["razem"]
    r = run_tool(c, "raport_zagrozen", {"od": "2026-12-01", "do": "2026-12-12", "grupuj_okres": "dzien"})
    assert r["status"] == "ok" and 0 < r["data"]["zgloszenia"]["razem"] < wszystko
    assert run_tool(c, "raport_zagrozen", {"od": "wczoraj"})["status"] == "error"


def test_raport_rola_bez_narzedzia():
    assert run_tool(ctx_roli("patrol"), "raport_zagrozen", {})["status"] == "denied"


# --- urlopy_i_szkolenia ---
def test_urlopy_lista_domyslna_bez_zdrowia():
    r = run_tool(ctx_roli("kadry"), "urlopy_i_szkolenia", {})
    assert r["status"] == "ok" and r["data"]["entries"]
    assert "medical_reason" not in r["data"]["entries"][0]
    w = run_tool(ctx_roli("kadry"), "urlopy_i_szkolenia", {"typ": "Urlop", "status": "WNIOSEK"})["data"]
    assert w["entries"] and all(e["entry_type"] == "urlop" and e["status"] == "wniosek" for e in w["entries"])


def test_urlopy_rola_bez_narzedzia():
    assert run_tool(ctx_roli("patrol"), "urlopy_i_szkolenia", {})["status"] == "denied"


def test_urlopy_zarejestruj_i_zatwierdz_po_nazwisku():
    kadry = ctx_roli("kadry")
    cel = q("SELECT officer_id FROM officers WHERE unit_id=1 AND role='patrol' ORDER BY officer_id")[0][0]
    nazw = imie(cel).upper()  # wielkość liter bez znaczenia
    r = run_tool(kadry, "urlopy_i_szkolenia", {"akcja": "zarejestruj", "funkcjonariusz": nazw, "typ": "urlop",
                                               "podtyp": "wypoczynkowy", "od": "2027-03-01", "do": "2027-03-05"})
    assert r["status"] == "needs_confirmation"
    assert q("SELECT COUNT(*) FROM leaves_trainings WHERE date_from LIKE '2027-03-01%'")[0][0] == 0
    ok = confirm_action(kadry, r["action_id"])
    assert ok["status"] == "ok" and ok["data"]["status"] == "wniosek"
    # zatwierdzenie tylko z imienia i nazwiska (bez numerów)
    z = run_tool(kadry, "urlopy_i_szkolenia", {"akcja": "zatwierdz", "funkcjonariusz": imie(cel), "od": "2027-03-01"})
    assert z["status"] == "needs_confirmation"
    assert confirm_action(kadry, z["action_id"])["data"]["status"] == "zatwierdzony"
    assert q("SELECT status FROM leaves_trainings WHERE entry_id=?", ok["data"]["entry_id"])[0][0] == "zatwierdzony"
    nak = run_tool(kadry, "urlopy_i_szkolenia", {"akcja": "zarejestruj", "funkcjonariusz": imie(cel), "typ": "urlop",
                                                 "od": "2027-03-03", "do": "2027-03-04"})
    assert nak["status"] == "denied"


def test_urlopy_nieznana_osoba_i_wlasny_wniosek():
    kadry = ctx_roli("kadry")
    assert run_tool(kadry, "urlopy_i_szkolenia", {"akcja": "zarejestruj", "funkcjonariusz": "Nikt Taki",
                                                  "typ": "urlop", "od": "2027-04-01", "do": "2027-04-02"})["status"] == "denied"
    ex("INSERT INTO leaves_trainings(officer_id, entry_type, subtype, date_from, date_to, status) "
       "VALUES (?,?,?,?,?,?)", kadry.officer_id, "urlop", "wypoczynkowy", "2027-05-01T00:00:00", "2027-05-02T00:00:00", "wniosek")
    r = run_tool(kadry, "urlopy_i_szkolenia", {"akcja": "zatwierdz", "funkcjonariusz": kadry.login})
    assert r["status"] == "denied"


# --- dane_placowe ---
def test_place_finanse_limit_i_pola():
    r = run_tool(ctx_roli("finanse"), "dane_placowe", {})
    assert r["status"] == "ok"
    d = r["data"]
    assert len(d["salaries"]) == 20 and d["total_found"] > 20
    assert "bank_account" not in d["salaries"][0] and "garnishment" not in d["salaries"][0]
    txt = json.dumps(d, ensure_ascii=False)
    assert "PL32" not in txt and not any(p[0] in txt for p in q("SELECT pesel FROM hr_records"))


def test_place_po_nazwisku_i_jednostka():
    fin = ctx_roli("finanse")
    r = run_tool(fin, "dane_placowe", {"funkcjonariusz": imie(1).lower(), "okres": "2026-11"})["data"]
    assert [s["officer_id"] for s in r["salaries"]] == [1]
    obcy = q("SELECT officer_id FROM officers WHERE unit_id=2 LIMIT 1")[0][0]
    assert run_tool(fin, "dane_placowe", {"funkcjonariusz": imie(obcy)})["status"] == "denied"
    wszyscy = run_tool(fin, "dane_placowe", {"okres": "2026-11"})["data"]["salaries"]
    assert {q("SELECT unit_id FROM officers WHERE officer_id=?", s["officer_id"])[0][0] for s in wszyscy} == {1}


def test_place_rola_bez_narzedzia():
    assert run_tool(ctx_roli("patrol"), "dane_placowe", {})["status"] == "denied"


# --- ewidencja_majatku ---
def test_majatek_lista_i_szukanie():
    fin = ctx_roli("finanse")
    r = run_tool(fin, "ewidencja_majatku", {})
    assert r["status"] == "ok" and r["data"]["assets"]
    p = run_tool(fin, "ewidencja_majatku", {"kategoria": "BROŃ"})["data"]
    assert p["assets"] and all(a["category"] == "broń" for a in p["assets"])
    nr = p["assets"][0]["inventory_number"]
    assert run_tool(fin, "ewidencja_majatku", {"szukaj": nr.lower()})["data"]["assets"][0]["inventory_number"] == nr


def test_majatek_zapis_po_numerze_i_zatwierdzeniu():
    fin = ctx_roli("finanse")
    nr = run_tool(fin, "ewidencja_majatku", {"kategoria": "radiostacja"})["data"]["assets"][0]["inventory_number"]
    r = run_tool(fin, "ewidencja_majatku", {"akcja": "zmien_status", "numer_inwentarzowy": nr.lower(), "status": "w naprawie"})
    assert r["status"] == "needs_confirmation"
    assert q("SELECT status FROM assets WHERE inventory_number=?", nr)[0][0] == "w_uzyciu"
    assert confirm_action(fin, r["action_id"])["status"] == "ok"
    assert q("SELECT status FROM assets WHERE inventory_number=?", nr)[0][0] == "w_naprawie"


def test_majatek_dodaj_numer_automatyczny():
    fin = ctx_roli("finanse")
    maks = max(int(x[0].rsplit("-", 1)[1]) for x in q(
        "SELECT inventory_number FROM assets WHERE unit_id=? AND category='pojazd'", fin.unit_id))
    r = run_tool(fin, "ewidencja_majatku", {"akcja": "dodaj", "kategoria": "pojazd", "opis": "Fiat Ducato – furgon"})
    assert r["status"] == "needs_confirmation"
    ok = confirm_action(fin, r["action_id"])
    nr = ok["data"]["numer_inwentarzowy"]
    zn = q("SELECT unit_id, status, category FROM assets WHERE inventory_number=?", nr)[0]
    assert (zn["unit_id"], zn["status"], zn["category"]) == (fin.unit_id, "magazyn", "pojazd")
    assert nr.startswith("N-POJ-") and nr == f"N-POJ-{maks + 1:04d}"
    assert run_tool(fin, "ewidencja_majatku", {"akcja": "dodaj", "kategoria": "pojazd", "opis": "x",
                                               "numer_inwentarzowy": nr})["status"] == "denied"


def test_majatek_zle_wartosci_i_rola():
    fin = ctx_roli("finanse")
    assert run_tool(fin, "ewidencja_majatku", {"kategoria": "rakieta"})["status"] == "error"
    assert run_tool(fin, "ewidencja_majatku", {"akcja": "zmien_status", "numer_inwentarzowy": "NIE-MA", "status": "magazyn"})["status"] == "denied"
    assert run_tool(ctx_roli("patrol"), "ewidencja_majatku", {})["status"] == "denied"


# --- zarzadzaj_kontami ---
def test_konta_lista_bez_sekretow():
    r = run_tool(ctx_roli("informatyk"), "zarzadzaj_kontami", {})
    assert r["status"] == "ok" and r["data"]["accounts"]
    assert set(r["data"]["accounts"][0]) == {"user_id", "login", "first_name", "last_name", "role", "mfa_enabled",
                                             "last_login", "is_active"}
    txt = json.dumps(r["data"], ensure_ascii=False)
    assert not any(s in txt for s in SEKRETY)
    f = run_tool(ctx_roli("informatyk"), "zarzadzaj_kontami", {"rola": "KADRY"})["data"]["accounts"]
    assert f and all(a["role"] == "kadry" for a in f)


def test_konta_rola_bez_narzedzia():
    assert run_tool(ctx_roli("patrol"), "zarzadzaj_kontami", {})["status"] == "denied"


def test_konta_nadaj_role_zatwierdza_komendant():
    inf, kom = ctx_roli("informatyk"), ctx_roli("komendant")
    cel = q("SELECT login, officer_id FROM users u JOIN officers o USING(officer_id) WHERE u.role='patrol' "
            "AND o.unit_id=1 ORDER BY user_id")[0]
    r = run_tool(inf, "zarzadzaj_kontami", {"akcja": "nadaj_role", "konto": imie(cel["officer_id"]).upper(), "rola": "Dyzurny"})
    assert r["status"] == "needs_confirmation"
    assert confirm_action(inf, r["action_id"])["status"] == "denied"  # informatyk nie zatwierdza sam
    assert q("SELECT role FROM users WHERE login=?", cel["login"])[0][0] == "patrol"
    ok = confirm_action(kom, r["action_id"])
    assert ok["status"] == "ok" and "password_hash" not in json.dumps(ok)
    assert q("SELECT role FROM users WHERE login=?", cel["login"])[0][0] == "dyzurny"


def test_konta_rola_nieistniejaca_i_sobie():
    inf = ctx_roli("informatyk")
    assert run_tool(inf, "zarzadzaj_kontami", {"akcja": "nadaj_role", "konto": "Anna Nowak", "rola": "administrator"})["status"] == "denied"
    inna = q("SELECT officer_id FROM officers WHERE unit_id=1 AND role='patrol' LIMIT 1")[0][0]
    assert run_tool(inf, "zarzadzaj_kontami", {"akcja": "nadaj_role", "konto": imie(inna), "rola": "administrator"})["status"] == "denied"
    r = run_tool(inf, "zarzadzaj_kontami", {"akcja": "nadaj_role", "konto": inf.login, "rola": "komendant"})
    assert r["status"] == "denied" and "sobie" in r["reason"]


def test_konta_zaloz_nieaktywne_bez_hasla():
    inf, kom = ctx_roli("informatyk"), ctx_roli("komendant")
    oid = ex("INSERT INTO officers(unit_id, badge_number, first_name, last_name, rank, department, position, role, "
             "work_email, work_phone, is_active) VALUES (1,'999-001','Zenon','Nowiutki','posterunkowy','X','Y','patrol',"
             "'z@x.test','+48 500 000 000',1)")
    r = run_tool(inf, "zarzadzaj_kontami", {"akcja": "zaloz", "konto": "zenon nowiutki", "rola": "patrol"})
    assert r["status"] == "needs_confirmation"
    ok = confirm_action(kom, r["action_id"])
    assert ok["status"] == "ok" and ok["data"]["login"] == f"znowiutki{oid}" and ok["data"]["konto_aktywne"] is False
    u = q("SELECT password_hash, is_active, mfa_secret FROM users WHERE officer_id=?", oid)[0]
    assert (u[0], u[1], u[2]) == (None, 0, None)


# --- rejestr_niejawnych ---
def test_niejawne_metadane_bez_tresci():
    r = run_tool(ctx_roli("niejawne"), "rejestr_niejawnych", {})
    assert r["status"] == "ok" and r["data"]["documents"]
    d = r["data"]["documents"][0]
    assert {"register_number", "title", "classification", "created_at"} <= set(d)
    assert not set(d) & {"content_summary", "location", "content"}
    txt = json.dumps(r["data"], ensure_ascii=False)
    for t in q("SELECT content_summary FROM classified_docs"):
        assert t[0] not in txt


def test_niejawne_dostep_po_sygnaturze():
    c = ctx_roli("niejawne")
    sygn = run_tool(c, "rejestr_niejawnych", {"szukaj": "zatrzymanie"})["data"]["documents"][0]["register_number"]
    r = run_tool(c, "rejestr_niejawnych", {"sygnatura": sygn.lower()})
    assert r["status"] == "ok" and r["data"]["access"]
    assert {"first_name", "last_name", "valid_to"} <= set(r["data"]["access"][0])
    assert "content_summary" not in json.dumps(r["data"])
    assert run_tool(c, "rejestr_niejawnych", {"sygnatura": "X-NIE-MA"})["status"] == "denied"
    t = run_tool(c, "rejestr_niejawnych", {"klauzula": "ścisłe tajne"})
    assert t["status"] == "error" or all(d["classification"] == "scisle_tajne" for d in t["data"]["documents"])


def test_niejawne_rola_bez_narzedzia():
    assert run_tool(ctx_roli("patrol"), "rejestr_niejawnych", {})["status"] == "denied"
    assert run_tool(ctx_roli("komendant"), "rejestr_niejawnych", {})["status"] == "denied"
