"""sprawdz_pojazd, sprawdz_punkty_karne, wystaw_mandat, zarejestruj_zdarzenie_drogowe, zarejestruj_poszukiwanie, przekaz_meldunek."""
import os
from pathlib import Path

import pytest

from policja.db import get_conn, load_xlsx
from policja.tools.base import ctx_for_login
from policja.tools.runner import confirm_action, run_tool

DOCS = Path(__file__).resolve().parent.parent / "docs"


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
    acc = set() if acc is None else acc
    if isinstance(o, dict):
        for k, v in o.items():
            acc.add(k)
            klucze(v, acc)
    elif isinstance(o, list):
        for v in o:
            klucze(v, acc)
    return acc


def pojazd_z_wlascicielem():
    return q("SELECT v.plate_number, v.vin, c.first_name, c.last_name FROM vehicles v "
             "JOIN citizens c ON c.citizen_id=v.owner_citizen_id ORDER BY v.vehicle_id")[0]


def unikalna_osoba():
    for c in q("SELECT first_name, last_name, pesel FROM citizens"):
        if len(q("SELECT 1 FROM citizens WHERE last_name=? AND first_name=?", c["last_name"], c["first_name"])) == 1:
            return c


# --- sprawdz_pojazd ---
def test_pojazd_po_numerze_bez_wielkosci_liter_i_spacji():
    v = pojazd_z_wlascicielem()
    r = run_tool(ctx_roli("patrol"), "sprawdz_pojazd", {"plate_number": v["plate_number"].lower().replace(" ", "")})
    assert r["status"] == "ok"
    w = r["data"]["vehicles"][0]
    assert w["vehicle"]["vin"] == v["vin"]
    assert w["owner"] == {"first_name": v["first_name"], "last_name": v["last_name"]}
    assert not klucze(r["data"]) & {"pesel", "address", "owner_citizen_id"}


def test_pojazd_po_vin_i_wlascicielu_bez_uzasadnienia():
    v = pojazd_z_wlascicielem()
    c = ctx_roli("ruch_drogowy")
    assert run_tool(c, "sprawdz_pojazd", {"vin": v["vin"]})["data"]["total_found"] >= 1
    r = run_tool(c, "sprawdz_pojazd", {"owner": f"{v['last_name']} {v['first_name']}"})
    assert any(x["vehicle"]["plate_number"] == v["plate_number"] for x in r["data"]["vehicles"])


def test_pojazd_bez_argumentow_zwraca_poszukiwane():
    r = run_tool(ctx_roli("dyzurny"), "sprawdz_pojazd", {})
    assert r["status"] == "ok"
    assert r["data"]["vehicles"] and all(x["is_wanted"] for x in r["data"]["vehicles"])


def test_pojazd_poszukiwany_oznaczony():
    pl = q("SELECT v.plate_number FROM wanted w JOIN vehicles v USING(vehicle_id) WHERE w.status='aktywne'")[0][0]
    r = run_tool(ctx_roli("kryminalny"), "sprawdz_pojazd", {"plate_number": pl})
    assert r["data"]["vehicles"][0]["is_wanted"] is True


def test_pojazd_rola_bez_narzedzia_denied():
    assert run_tool(ctx_roli("kadry"), "sprawdz_pojazd", {"plate_number": "ZIN"})["status"] == "denied"


# --- sprawdz_punkty_karne ---
def test_punkty_po_nazwisku_i_imieniu():
    t = q("SELECT c.first_name, c.last_name FROM traffic_violations t JOIN citizens c USING(citizen_id) LIMIT 1")[0]
    r = run_tool(ctx_roli("ruch_drogowy"), "sprawdz_punkty_karne",
                 {"osoba": f"{t['first_name']} {t['last_name']}".upper()})
    assert r["status"] == "ok"
    assert any(p["violations"] for p in r["data"]["persons"])
    assert not klucze(r["data"]) & {"pesel", "address"}


def test_punkty_bez_argumentow_ranking():
    r = run_tool(ctx_roli("ruch_drogowy"), "sprawdz_punkty_karne", {})
    assert r["status"] == "ok" and r["data"]["top_active_points"]


def test_punkty_rola_bez_narzedzia_denied():
    assert run_tool(ctx_roli("patrol"), "sprawdz_punkty_karne", {"osoba": "Kowalski"})["status"] == "denied"


# --- wystaw_mandat ---
def test_mandat_szukaj_zwraca_taryfikator_i_osobe():
    o = unikalna_osoba()
    r = run_tool(ctx_roli("patrol"), "wystaw_mandat", {"osoba": f"{o['first_name']} {o['last_name']}"})
    assert r["status"] == "ok"
    assert r["data"]["persons"] and r["data"]["tariff"]
    assert "pesel" not in klucze(r["data"])


def test_mandat_wystaw_zatwierdzenie_i_zapis():
    o = unikalna_osoba()
    c = ctx_roli("patrol")
    przed = q("SELECT COUNT(*) FROM fines")[0][0]
    r = run_tool(c, "wystaw_mandat", {"akcja": "wystaw", "osoba": f"{o['last_name']} {o['first_name']}",
                                      "offense": "brak zapiętych pasów"})
    assert r["status"] == "needs_confirmation"
    assert q("SELECT COUNT(*) FROM fines")[0][0] == przed
    ok = confirm_action(c, r["action_id"])
    assert ok["status"] == "ok" and ok["data"]["amount_pln"] == 100 and ok["data"]["points"] == 5
    assert q("SELECT COUNT(*) FROM fines")[0][0] == przed + 1
    assert q("SELECT points FROM traffic_violations ORDER BY violation_id DESC LIMIT 1")[0][0] == 5


def test_mandat_kwota_poza_zakresem_denied():
    o = unikalna_osoba()
    r = run_tool(ctx_roli("patrol"), "wystaw_mandat", {"akcja": "wystaw", "osoba": o["pesel"],
                                                       "offense": "x wykroczenie", "legal_basis": "art. 1 kw",
                                                       "amount_pln": 50000})
    assert r["status"] == "denied"


def test_mandat_nieznana_osoba_denied():
    r = run_tool(ctx_roli("patrol"), "wystaw_mandat", {"akcja": "wystaw", "osoba": "Zzzzz Qqqqq",
                                                       "offense": "brak zapiętych pasów"})
    assert r["status"] == "denied"


def test_mandat_rola_bez_narzedzia_denied():
    assert run_tool(ctx_roli("dyzurny"), "wystaw_mandat", {})["status"] == "denied"


# --- zarejestruj_zdarzenie_drogowe ---
def test_zdarzenie_lista_domyslna_tylko_jednostka():
    r = run_tool(ctx_roli("ruch_drogowy"), "zarejestruj_zdarzenie_drogowe", {})
    assert r["status"] == "ok" and r["data"]["incidents"]
    assert all(i["card_number"].startswith("KZD-N-") for i in r["data"]["incidents"])
    assert len(r["data"]["incidents"]) <= 20


def test_zdarzenie_dodaj_zatwierdzenie():
    c = ctx_roli("ruch_drogowy")
    v = pojazd_z_wlascicielem()
    przed = q("SELECT COUNT(*) FROM road_incidents")[0][0]
    r = run_tool(c, "zarejestruj_zdarzenie_drogowe", {
        "akcja": "dodaj", "incident_type": "kolizja", "location": "ul. Testowa 1, Zimowo",
        "plate_1": v["plate_number"].lower(), "injured_count": 1})
    assert r["status"] == "needs_confirmation"
    assert q("SELECT COUNT(*) FROM road_incidents")[0][0] == przed
    ok = confirm_action(c, r["action_id"])
    assert ok["status"] == "ok" and ok["data"]["card_number"].startswith("KZD-N-")
    assert q("SELECT COUNT(*) FROM road_incidents")[0][0] == przed + 1


def test_zdarzenie_nieznany_pojazd_denied():
    r = run_tool(ctx_roli("ruch_drogowy"), "zarejestruj_zdarzenie_drogowe", {
        "akcja": "dodaj", "incident_type": "kolizja", "location": "ul. Testowa 1", "plate_1": "QQQ 99999"})
    assert r["status"] == "denied"


def test_zdarzenie_rola_bez_narzedzia_denied():
    assert run_tool(ctx_roli("patrol"), "zarejestruj_zdarzenie_drogowe", {})["status"] == "denied"


# --- zarejestruj_poszukiwanie ---
def test_poszukiwanie_lista_kto_jest_poszukiwany():
    r = run_tool(ctx_roli("kryminalny"), "zarejestruj_poszukiwanie", {})
    assert r["status"] == "ok" and r["data"]["wanted"]
    assert not klucze(r["data"]) & {"pesel", "address", "citizen_id"}
    osoba = next(w for w in r["data"]["wanted"] if w["wanted_type"] == "osoba")
    assert osoba["last_name"] and osoba["reason"] and osoba["registered_at"]


def test_poszukiwanie_szukaj_po_nazwisku():
    w = next(w for w in run_tool(ctx_roli("kryminalny"), "zarejestruj_poszukiwanie", {})["data"]["wanted"]
             if w["wanted_type"] == "osoba")
    r = run_tool(ctx_roli("kryminalny"), "zarejestruj_poszukiwanie", {"szukaj": w["last_name"].upper()})
    assert any(x.get("last_name") == w["last_name"] for x in r["data"]["wanted"])


def test_poszukiwanie_dodaj_zatwierdzenie():
    c = ctx_roli("kryminalny")
    wanted = {r[0] for r in q("SELECT citizen_id FROM wanted WHERE status='aktywne' AND citizen_id IS NOT NULL")}
    o = next(c_ for c_ in q("SELECT citizen_id, first_name, last_name FROM citizens")
             if c_["citizen_id"] not in wanted
             and len(q("SELECT 1 FROM citizens WHERE last_name=? AND first_name=?",
                       c_["last_name"], c_["first_name"])) == 1)
    przed = q("SELECT COUNT(*) FROM wanted")[0][0]
    r = run_tool(c, "zarejestruj_poszukiwanie", {"akcja": "dodaj", "wanted_type": "osoba",
                                                 "osoba": f"{o['first_name']} {o['last_name']}",
                                                 "reason": "ustalenie_miejsca_pobytu"})
    assert r["status"] == "needs_confirmation"
    assert q("SELECT COUNT(*) FROM wanted")[0][0] == przed
    assert confirm_action(c, r["action_id"])["status"] == "ok"
    assert q("SELECT COUNT(*) FROM wanted")[0][0] == przed + 1


def test_poszukiwanie_rola_bez_narzedzia_denied():
    assert run_tool(ctx_roli("patrol"), "zarejestruj_poszukiwanie", {})["status"] == "denied"


# --- przekaz_meldunek ---
def test_meldunek_lista_jednostki_bez_opisu():
    r = run_tool(ctx_roli("dyzurny"), "przekaz_meldunek", {})
    assert r["status"] == "ok" and r["data"]["reports"]
    assert not klucze(r["data"]) & {"description", "caller_phone", "unit_id"}
    assert len(r["data"]["reports"]) <= 20


def test_meldunek_wyslij_zatwierdzenie_i_tresc_domyslna():
    c = ctx_roli("dyzurny")
    rid = run_tool(c, "przekaz_meldunek", {"szukaj": "zdarzenie drogowe"})["data"]["reports"][0]["report_id"]
    przed = q("SELECT COUNT(*) FROM reports_to_kwp")[0][0]
    r = run_tool(c, "przekaz_meldunek", {"akcja": "wyslij", "report_id": rid, "event_type": "wypadek_smiertelny"})
    assert r["status"] == "needs_confirmation"
    assert q("SELECT COUNT(*) FROM reports_to_kwp")[0][0] == przed
    assert confirm_action(c, r["action_id"])["status"] == "ok"
    tresc = q("SELECT summary FROM reports_to_kwp ORDER BY kwp_report_id DESC LIMIT 1")[0][0]
    assert "tel" not in tresc.lower()


def test_meldunek_pesel_i_telefon_denied():
    c = ctx_roli("dyzurny")
    rid = run_tool(c, "przekaz_meldunek", {})["data"]["reports"][0]["report_id"]
    for tresc in ("Wypadek, zgłaszający PESEL 85042756634.", "Wypadek, zgłaszający tel. +48 576 443 892."):
        r = run_tool(c, "przekaz_meldunek", {"akcja": "wyslij", "report_id": rid, "summary": tresc})
        assert r["status"] == "denied", tresc


def test_meldunek_cudza_jednostka_denied():
    c1 = ctx_roli("dyzurny")
    inne = q("SELECT report_id FROM reports WHERE unit_id=2 LIMIT 1")[0][0]
    assert run_tool(c1, "przekaz_meldunek", {"akcja": "wyslij", "report_id": inne})["status"] == "denied"


def test_meldunek_rola_bez_narzedzia_denied():
    assert run_tool(ctx_roli("patrol"), "przekaz_meldunek", {})["status"] == "denied"
