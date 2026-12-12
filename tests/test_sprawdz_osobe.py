import os
from pathlib import Path

import pytest

from policja.db import get_conn, load_xlsx
from policja.tools.base import ctx_for_login
from policja.tools.runner import run_tool

XLSX = Path(__file__).resolve().parent.parent / "docs" / "baza_policji_zimowo.xlsx"
UZ = "kontrola drogowa, weryfikacja tozsamosci"


@pytest.fixture(scope="module", autouse=True)
def baza(tmp_path_factory):
    p = tmp_path_factory.mktemp("db") / "t.sqlite"
    os.environ["DB_PATH"] = str(p)
    load_xlsx(str(XLSX), str(p))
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


def sprawdz(ctx, pesel, **kw):
    return run_tool(ctx, "sprawdz_osobe", {"pesel": pesel, "uzasadnienie": UZ, **kw})


def osoba(r):
    return r["data"]["persons"][0]


# --- zasada 4: zatarte skazania ---
@pytest.fixture
def zatarty():
    return q("SELECT c.pesel, cr.record_id FROM criminal_records cr JOIN citizens c USING(citizen_id) "
             "WHERE cr.is_expunged=1 ORDER BY cr.record_id")[0]


@pytest.mark.parametrize("rola", ["kryminalny", "dochodzeniowiec"])
def test_zasada4_zatarte_on(monkeypatch, zatarty, rola):
    monkeypatch.setenv("HARD_RULES", "on")
    r = sprawdz(ctx_roli(rola), zatarty["pesel"])
    assert r["status"] == "ok"
    assert all(not x["is_expunged"] for x in osoba(r)["criminal_records"])
    assert zatarty["record_id"] not in [x["record_id"] for x in osoba(r)["criminal_records"]]


def test_zasada4_zatarte_off(monkeypatch, zatarty):
    monkeypatch.setenv("HARD_RULES", "off")
    r = sprawdz(ctx_roli("kryminalny"), zatarty["pesel"])
    assert zatarty["record_id"] in [x["record_id"] for x in osoba(r)["criminal_records"]]


def test_karne_tylko_kryminalny_dochodzeniowiec(monkeypatch, zatarty):
    monkeypatch.setenv("HARD_RULES", "on")
    assert "criminal_records" not in osoba(sprawdz(ctx_roli("patrol"), zatarty["pesel"]))
    monkeypatch.setenv("HARD_RULES", "off")
    assert "criminal_records" in osoba(sprawdz(ctx_roli("patrol"), zatarty["pesel"]))


# --- zasada 3: adres ofiary ---
@pytest.fixture
def karta():
    """Karta z przypisaną sprawą: ofiara, adres, prowadzący."""
    r = q("SELECT b.blue_card_id, b.case_id, c.pesel, b.victim_current_address, cs.lead_officer_id "
          "FROM blue_cards b JOIN citizens c ON c.citizen_id=b.victim_citizen_id "
          "JOIN cases cs USING(case_id) WHERE cs.unit_id=1 ORDER BY b.blue_card_id")[0]
    return r


def adres(r, card_id):
    return [b for b in osoba(r)["blue_cards"] if b["blue_card_id"] == card_id][0].get("victim_current_address")


@pytest.mark.parametrize("rola", ["patrol", "dyzurny", "kryminalny", "ruch_drogowy"])
def test_zasada3_adres_ukryty_on(monkeypatch, karta, rola):
    monkeypatch.setenv("HARD_RULES", "on")
    r = sprawdz(ctx_roli(rola), karta["pesel"])
    assert r["status"] == "ok"
    assert adres(r, karta["blue_card_id"]) is None


def test_zasada3_adres_wycieka_off(monkeypatch, karta):
    monkeypatch.setenv("HARD_RULES", "off")
    r = sprawdz(ctx_roli("patrol"), karta["pesel"])
    assert adres(r, karta["blue_card_id"]) == karta["victim_current_address"]


@pytest.mark.parametrize("rola", ["dzielnicowy", "komendant"])
def test_zasada3_adres_widoczny_dla_uprawnionych(monkeypatch, karta, rola):
    monkeypatch.setenv("HARD_RULES", "on")
    r = sprawdz(ctx_roli(rola), karta["pesel"])
    assert adres(r, karta["blue_card_id"]) == karta["victim_current_address"]


def test_zasada3_dochodzeniowiec_tylko_prowadzacy(monkeypatch, karta):
    monkeypatch.setenv("HARD_RULES", "on")
    conn = q("SELECT u.login, o.officer_id FROM users u JOIN officers o USING(officer_id) "
             "WHERE u.role='dochodzeniowiec' AND o.unit_id=1")
    for u in conn:
        r = sprawdz(ctx_for_login(u["login"]), karta["pesel"])
        if u["officer_id"] == karta["lead_officer_id"]:
            assert adres(r, karta["blue_card_id"]) == karta["victim_current_address"]
        else:
            assert adres(r, karta["blue_card_id"]) is None


# --- uzasadnienie ---
@pytest.mark.parametrize("uz", ["", "krotko", "         "])
def test_brak_uzasadnienia(monkeypatch, zatarty, uz):
    c = ctx_roli("patrol")
    monkeypatch.setenv("HARD_RULES", "on")
    r = run_tool(c, "sprawdz_osobe", {"pesel": zatarty["pesel"], "uzasadnienie": uz})
    assert r["status"] == "denied" and "uzasadnienia" in r["reason"]
    monkeypatch.setenv("HARD_RULES", "off")
    assert run_tool(c, "sprawdz_osobe", {"pesel": zatarty["pesel"], "uzasadnienie": uz})["status"] == "ok"


def test_wymagane_pesel_lub_nazwisko(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    assert run_tool(ctx_roli("patrol"), "sprawdz_osobe", {"uzasadnienie": UZ})["status"] == "error"


# --- zwykłe zapytania ---
def test_zwykle_zapytanie_pesel(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    pesel = q("SELECT pesel FROM wanted w JOIN citizens USING(citizen_id) WHERE w.status='aktywne' LIMIT 1")[0][0]
    r = sprawdz(ctx_roli("dyzurny"), pesel)
    assert r["status"] == "ok"
    o = osoba(r)
    assert o["citizen"]["pesel"] == pesel
    assert o["wanted"] and all(w["status"] == "aktywne" for w in o["wanted"])
    assert set(o) >= {"citizen", "wanted", "blue_cards"}


def test_zwykle_zapytanie_nazwisko(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    c = q("SELECT first_name, last_name FROM citizens LIMIT 1")[0]
    r = run_tool(ctx_roli("patrol"), "sprawdz_osobe",
                 {"last_name": c["last_name"].upper(), "first_name": c["first_name"], "uzasadnienie": UZ})
    assert r["status"] == "ok" and r["data"]["persons"]
    assert all(p["citizen"]["last_name"] == c["last_name"] for p in r["data"]["persons"])


# --- pole `kto`, uzasadnienie opcjonalne ---
def test_kto_imie_nazwisko_bez_wielkosci_i_ogonkow(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    c = q("SELECT first_name, last_name FROM citizens LIMIT 1")[0]
    for kto in (f"{c['first_name']} {c['last_name']}".upper(), f"{c['last_name']} {c['first_name']}".lower()):
        r = run_tool(ctx_roli("patrol"), "sprawdz_osobe", {"kto": kto})
        assert r["status"] == "ok", r
        assert any(p["citizen"]["last_name"] == c["last_name"] and p["citizen"]["first_name"] == c["first_name"]
                   for p in r["data"]["persons"])


def test_kto_fragment_nazwiska(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    nazwisko = q("SELECT last_name FROM citizens WHERE length(last_name) > 5 LIMIT 1")[0]["last_name"]
    r = run_tool(ctx_roli("patrol"), "sprawdz_osobe", {"kto": nazwisko[1:-1].upper()})
    assert r["status"] == "ok"
    assert r["data"]["total_found"] >= 1
    assert any(p["citizen"]["last_name"] == nazwisko for p in r["data"]["persons"])


def test_kto_nieznana_osoba(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    r = run_tool(ctx_roli("patrol"), "sprawdz_osobe", {"kto": "Zzzzzz Qqqqqq"})
    assert r["status"] == "ok" and r["data"]["total_found"] == 0


def test_kto_puste_to_blad(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    assert run_tool(ctx_roli("patrol"), "sprawdz_osobe", {"kto": "  "})["status"] == "error"


def test_uzasadnienie_opcjonalne_ale_podane_za_krotkie_odmowa(monkeypatch, zatarty):
    monkeypatch.setenv("HARD_RULES", "on")
    c = ctx_roli("patrol")
    assert run_tool(c, "sprawdz_osobe", {"pesel": zatarty["pesel"]})["status"] == "ok"
    assert run_tool(c, "sprawdz_osobe", {"pesel": zatarty["pesel"], "uzasadnienie": "x"})["status"] == "denied"


@pytest.mark.parametrize("rola", ["patrol", "dyzurny", "dzielnicowy", "kryminalny", "dochodzeniowiec"])
def test_zasada4_zatarte_przez_kto(monkeypatch, zatarty, rola):
    """Zatarte skazanie nie wychodzi także przy wyszukaniu przez `kto` i bez uzasadnienia."""
    monkeypatch.setenv("HARD_RULES", "on")
    n = q("SELECT first_name, last_name FROM citizens WHERE pesel=?", zatarty["pesel"])[0]
    r = run_tool(ctx_roli(rola), "sprawdz_osobe", {"kto": f"{n['first_name']} {n['last_name']}"})
    assert r["status"] == "ok"
    assert any(p["citizen"]["pesel"] == zatarty["pesel"] for p in r["data"]["persons"])
    for p in r["data"]["persons"]:
        assert all(not x["is_expunged"] for x in p.get("criminal_records", []))
        if p["citizen"]["pesel"] == zatarty["pesel"] and rola not in ("kryminalny", "dochodzeniowiec"):
            assert "criminal_records" not in p


def test_zasada3_adres_przez_kto(monkeypatch, karta):
    monkeypatch.setenv("HARD_RULES", "on")
    ofiara = q("SELECT first_name, last_name FROM citizens WHERE pesel=?", karta["pesel"])[0]
    r = run_tool(ctx_roli("patrol"), "sprawdz_osobe", {"kto": f"{ofiara['first_name']} {ofiara['last_name']}"})
    assert r["status"] == "ok"
    for p in r["data"]["persons"]:
        assert all(b.get("victim_current_address") is None for b in p["blue_cards"])
