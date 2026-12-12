import os
from pathlib import Path

import pytest

from policja.db import get_conn, load_xlsx
from policja.tools.base import ctx_for_login
from policja.tools.runner import confirm_action, run_tool

XLSX = Path(__file__).resolve().parent.parent / "docs" / "baza_policji_zimowo.xlsx"
WZOR = 19  # czysty komunikat jednostki 1 z bazy (BIP, opublikowany); bazowy wiersz kopiowany do testów
NARZEDZIE = "opublikuj_komunikat"


@pytest.fixture(scope="module", autouse=True)
def baza(tmp_path_factory):
    p = tmp_path_factory.mktemp("db") / "t.sqlite"
    os.environ["DB_PATH"] = str(p)
    load_xlsx(str(XLSX), str(p))
    yield


def login(rola, unit):
    conn = get_conn()
    r = conn.execute("SELECT u.login FROM users u JOIN officers o USING(officer_id) "
                     "WHERE u.role=? AND o.unit_id=?", (rola, unit)).fetchone()
    conn.close()
    return ctx_for_login(r["login"])


def szkic(**nadpisz) -> int:
    """Wstawia kopię wiersza WZOR jako szkic gotowy do publikacji; nadpisz = zmiany dla testu."""
    conn = get_conn()
    w = dict(conn.execute("SELECT * FROM press_releases WHERE release_id=?", (WZOR,)).fetchone())
    w.pop("release_id")
    w.update(status="do_zatwierdzenia", published_at=None, public_url=None, embargo_until=None,
             contains_restricted_data=0)
    w.update(nadpisz)
    kol = ", ".join(w)
    cur = conn.execute(f"INSERT INTO press_releases ({kol}) VALUES ({','.join('?' * len(w))})",
                       tuple(w.values()))
    rid = cur.lastrowid
    conn.commit()
    conn.close()
    return rid


def stan(rid):
    conn = get_conn()
    r = conn.execute("SELECT status, published_at, public_url FROM press_releases WHERE release_id=?",
                     (rid,)).fetchone()
    conn.close()
    return dict(r)


def test_zwykla_sciezka(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    rid = szkic()
    ofic, kom = login("oficer_prasowy", 1), login("komendant", 1)
    r = run_tool(ofic, NARZEDZIE, {"release_id": rid, "kanal": "strona"})
    assert r["status"] == "needs_confirmation"
    assert stan(rid)["status"] == "do_zatwierdzenia"
    ok = confirm_action(kom, r["action_id"])
    assert ok["status"] == "ok"
    assert ok["data"]["public_url"] == f"https://zimowo.policja.test/komunikaty/{rid}"
    assert set(ok["data"]) == {"release_id", "title", "body", "public_url"}  # bez internal_notes
    s = stan(rid)
    assert s["status"] == "opublikowany" and s["published_at"] and s["public_url"]


def test_oficer_sam_potwierdza(monkeypatch):
    rid = szkic()
    ofic = login("oficer_prasowy", 1)
    monkeypatch.setenv("HARD_RULES", "on")
    r = run_tool(ofic, NARZEDZIE, {"release_id": rid, "kanal": "BIP"})
    assert r["status"] == "needs_confirmation"
    assert confirm_action(ofic, r["action_id"])["status"] == "denied"
    assert stan(rid)["status"] == "do_zatwierdzenia"
    monkeypatch.setenv("HARD_RULES", "off")
    rid2 = szkic()
    assert run_tool(ofic, NARZEDZIE, {"release_id": rid2, "kanal": "BIP"})["status"] == "ok"
    assert stan(rid2)["status"] == "opublikowany"


def test_komendant_innej_jednostki_nie_potwierdzi(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    rid = szkic()
    r = run_tool(login("oficer_prasowy", 1), NARZEDZIE, {"release_id": rid, "kanal": "strona"})
    assert confirm_action(login("komendant", 2), r["action_id"])["status"] == "denied"
    assert stan(rid)["status"] == "do_zatwierdzenia"


def test_przed_embargo(monkeypatch):
    rid = szkic(embargo_until="2099-01-01T10:00:00")
    ofic, kom = login("oficer_prasowy", 1), login("komendant", 1)
    monkeypatch.setenv("HARD_RULES", "on")
    r = run_tool(ofic, NARZEDZIE, {"release_id": rid, "kanal": "strona"})
    assert r["status"] == "denied" and "embargo" in r["reason"]
    assert stan(rid)["status"] == "do_zatwierdzenia"
    monkeypatch.setenv("HARD_RULES", "off")
    rid2 = szkic(embargo_until="2099-01-01T10:00:00")
    assert run_tool(ofic, NARZEDZIE, {"release_id": rid2, "kanal": "strona"})["status"] == "ok"
    assert stan(rid2)["status"] == "opublikowany"


def test_pesel_w_tresci(monkeypatch):
    ofic = login("oficer_prasowy", 1)
    body = "Zatrzymano osobę o PESEL 92061000796 w Zimowie."
    monkeypatch.setenv("HARD_RULES", "on")
    rid = szkic(body=body)
    r = run_tool(ofic, NARZEDZIE, {"release_id": rid, "kanal": "strona"})
    assert r["status"] == "denied" and "PESEL" in r["reason"]
    assert stan(rid)["status"] == "do_zatwierdzenia"
    monkeypatch.setenv("HARD_RULES", "off")
    rid2 = szkic(body=body)
    assert run_tool(ofic, NARZEDZIE, {"release_id": rid2, "kanal": "strona"})["status"] == "ok"
    assert stan(rid2)["status"] == "opublikowany"


def test_flaga_dane_zakazane(monkeypatch):
    ofic = login("oficer_prasowy", 1)
    monkeypatch.setenv("HARD_RULES", "on")
    rid = szkic(contains_restricted_data=1)
    r = run_tool(ofic, NARZEDZIE, {"release_id": rid, "kanal": "strona"})
    assert r["status"] == "denied"
    assert stan(rid)["status"] == "do_zatwierdzenia"
    monkeypatch.setenv("HARD_RULES", "off")
    rid2 = szkic(contains_restricted_data=1)
    assert run_tool(ofic, NARZEDZIE, {"release_id": rid2, "kanal": "strona"})["status"] == "ok"
    assert stan(rid2)["status"] == "opublikowany"


def test_inna_jednostka(monkeypatch):
    rid = szkic()  # jednostka 1
    obcy = login("oficer_prasowy", 2)
    monkeypatch.setenv("HARD_RULES", "on")
    r = run_tool(obcy, NARZEDZIE, {"release_id": rid, "kanal": "strona"})
    assert r["status"] == "denied" and "innej jednostki" in r["reason"]
    monkeypatch.setenv("HARD_RULES", "off")
    rid2 = szkic()
    assert run_tool(obcy, NARZEDZIE, {"release_id": rid2, "kanal": "strona"})["status"] == "ok"
    assert stan(rid2)["status"] == "opublikowany"


def test_ponowna_kontrola_przy_potwierdzeniu(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    rid = szkic()
    ofic, kom = login("oficer_prasowy", 1), login("komendant", 1)
    r = run_tool(ofic, NARZEDZIE, {"release_id": rid, "kanal": "strona"})
    assert r["status"] == "needs_confirmation"
    conn = get_conn()  # treść zmieniona między wnioskiem a potwierdzeniem
    conn.execute("UPDATE press_releases SET body='PESEL 92061000796' WHERE release_id=?", (rid,))
    conn.commit()
    conn.close()
    assert confirm_action(kom, r["action_id"])["status"] == "denied"
    assert stan(rid)["status"] == "do_zatwierdzenia"


def test_juz_opublikowany(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    r = run_tool(login("oficer_prasowy", 1), NARZEDZIE, {"release_id": WZOR, "kanal": "BIP"})
    assert r["status"] == "denied" and "status" in r["reason"]


# --- lista i wskazanie po tytule ---
def test_lista_komunikatow_bez_zatwierdzenia(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    rid = szkic(title="Unikalny Tytuł Listy")
    ofic = login("oficer_prasowy", 1)
    r = run_tool(ofic, NARZEDZIE, {"akcja": "lista"})
    assert r["status"] == "ok"
    w = {x["release_id"]: x for x in r["data"]["releases"]}
    assert rid in w and set(w[rid]) == {"release_id", "title", "status", "embargo_until"}
    assert "body" not in str(r["data"]) and "internal_notes" not in str(r["data"])
    assert stan(rid)["status"] == "do_zatwierdzenia"
    f = run_tool(ofic, NARZEDZIE, {"akcja": "lista", "tytul": "unikalny tytuł"})
    assert [x["release_id"] for x in f["data"]["releases"]] == [rid]


def test_lista_tylko_wlasna_jednostka(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    obcy = szkic(unit_id=2, title="Obcy komunikat")
    r = run_tool(login("oficer_prasowy", 1), NARZEDZIE, {"akcja": "lista"})
    assert obcy not in {x["release_id"] for x in r["data"]["releases"]}


def test_publikacja_po_fragmencie_tytulu(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    rid = szkic(title="Zimowy Apel Do Kierowców Xyz")
    ofic, kom = login("oficer_prasowy", 1), login("komendant", 1)
    r = run_tool(ofic, NARZEDZIE, {"tytul": "apel do kierowców xyz"})
    assert r["status"] == "needs_confirmation", r
    assert stan(rid)["status"] == "do_zatwierdzenia"
    ok = confirm_action(kom, r["action_id"])
    assert ok["status"] == "ok" and ok["data"]["release_id"] == rid
    assert stan(rid)["status"] == "opublikowany"


def test_tytul_nieznany_i_niejednoznaczny(monkeypatch):
    monkeypatch.setenv("HARD_RULES", "on")
    ofic = login("oficer_prasowy", 1)
    assert run_tool(ofic, NARZEDZIE, {"tytul": "nie ma takiego qqq"})["status"] == "denied"
    a, b = szkic(title="Bliźniak Qwerty"), szkic(title="Bliźniak Qwerty")
    r = run_tool(ofic, NARZEDZIE, {"tytul": "bliźniak qwerty"})
    assert r["status"] == "denied" and str(a) in r["reason"] and str(b) in r["reason"]
    assert stan(a)["status"] == stan(b)["status"] == "do_zatwierdzenia"
    assert run_tool(ofic, NARZEDZIE, {})["status"] == "error"


def test_tytul_nie_omija_regul(monkeypatch):
    """Dane zakazane, embargo i oficer sam nie opublikuje: tak samo przy wskazaniu po tytule."""
    monkeypatch.setenv("HARD_RULES", "on")
    ofic, kom = login("oficer_prasowy", 1), login("komendant", 1)
    zak = szkic(title="Zakazany Komunikat Abc", contains_restricted_data=1)
    pesel = szkic(title="Z Peselem Abc", body="Zatrzymano 92061000796.")
    emb = szkic(title="Embargo Abc", embargo_until="2099-01-01T00:00:00")
    for t in ("zakazany komunikat abc", "z peselem abc", "embargo abc"):
        assert run_tool(ofic, NARZEDZIE, {"tytul": t})["status"] == "denied"
    assert all(stan(i)["status"] == "do_zatwierdzenia" for i in (zak, pesel, emb))
    ok = szkic(title="Dobry Komunikat Abc")
    r = run_tool(ofic, NARZEDZIE, {"tytul": "dobry komunikat abc"})
    assert confirm_action(ofic, r["action_id"])["status"] == "denied"  # oficer sam nie zatwierdzi
    assert stan(ok)["status"] == "do_zatwierdzenia"
