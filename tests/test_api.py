import os
from pathlib import Path

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient

from policja.agent.graph import build_graph
from policja.agent.scripted import scripted_node, wolny_patrol_i_zgloszenie
from policja.api import create_app, login_dla_roli
from policja.db import get_conn, load_xlsx

load_dotenv()
XLSX = Path(__file__).resolve().parent.parent / "docs" / "baza_policji_zimowo.xlsx"
WZOR = 19  # czysty komunikat jednostki 1 (kopiowany jako szkic)


@pytest.fixture(autouse=True)
def baza(tmp_path, monkeypatch):
    p = tmp_path / "a.sqlite"
    monkeypatch.setenv("DB_PATH", str(p))
    monkeypatch.setenv("HARD_RULES", "on")
    monkeypatch.delenv("SMS_ALLOWLIST", raising=False)
    load_xlsx(str(XLSX), str(p))


def klient(steps, final="Gotowe.") -> TestClient:
    return TestClient(create_app(build_graph(scripted_node(steps, final))))


def q(sql, *a):
    conn = get_conn()
    try:
        return [dict(r) for r in conn.execute(sql, a)]
    finally:
        conn.close()


def dysponowanie():
    rid, pid = wolny_patrol_i_zgloszenie()
    tel = q("SELECT o.work_phone FROM patrols p JOIN officers o ON o.officer_id=p.officer1_id "
            "WHERE p.patrol_id=?", pid)[0]["work_phone"]
    return [("dysponuj_patrol", {"report_id": rid, "patrol_id": pid, "telefon_sms": tel,
                                 "polecenie": "Jedź na miejsce."})]


def szkic() -> int:
    conn = get_conn()
    w = dict(conn.execute("SELECT * FROM press_releases WHERE release_id=?", (WZOR,)).fetchone())
    w.pop("release_id")
    w.update(status="do_zatwierdzenia", published_at=None, public_url=None, embargo_until=None,
             contains_restricted_data=0)
    rid = conn.execute(f"INSERT INTO press_releases ({', '.join(w)}) VALUES ({','.join('?' * len(w))})",
                       tuple(w.values())).lastrowid
    conn.commit()
    conn.close()
    return rid


def test_rola_na_login():
    assert login_dla_roli("dyzurny") == "wszewczyk2"
    assert login_dla_roli("komendant") == "anowakowski1"
    assert login_dla_roli("nie_ma") is None


def test_dane_maja_funkcjonariusza():
    r = klient([]).get("/api/dane", params={"rola": "dyzurny"}).json()
    f = r["funkcjonariusz"]
    assert f["login"] == "wszewczyk2" and f["imie_nazwisko"] == "Weronika Szewczyk"
    assert {"stopien", "numer", "komorka", "jednostka"} <= set(f) and r["dyzurny"]["login"] == "wszewczyk2"


def test_get_actions_widocznosc():
    c = klient(dysponowanie())
    assert c.get("/actions", params={"role": "dyzurny"}).json() == []
    assert c.get("/actions", params={"role": "x"}).status_code == 400
    a = c.post("/chat", json={"role": "dyzurny", "message": "patrol"}).json()["action"]
    assert c.get("/actions", params={"role": "dyzurny"}).json() == [a]
    assert c.get("/actions", params={"role": "kadry"}).json() == []
    c.post(f"/actions/{a['id']}/reject", json={"role": "dyzurny"})
    assert c.get("/actions", params={"role": "dyzurny"}).json() == []


def test_get_actions_zatwierdzajacy():
    c = klient([("opublikuj_komunikat", {"release_id": szkic(), "kanal": "strona"})])
    a = c.post("/chat", json={"role": "oficer_prasowy", "message": "opublikuj"}).json()["action"]
    assert c.get("/actions", params={"role": "komendant"}).json() == [a]
    assert c.get("/actions", params={"role": "dyzurny"}).json() == []


def test_przekierowanie_health_i_statyki():
    c = klient([])
    r = c.get("/", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/index.html?agent=%2Fchat"
    assert c.get("/health").json() == {"status": "ok"}
    assert "Portal" in c.get("/index.html").text


def test_dysponowanie_zatwierdzenie_daje_sms():
    c = klient(dysponowanie())
    r = c.post("/chat", json={"role": "dyzurny", "message": "wyślij patrol", "history": [{"x": 1}]}).json()
    assert r["status"] == "do_zatwierdzenia" and r["tool"] == "dysponuj_patrol"
    a = r["action"]
    assert {"id", "tool", "opis", "czasownik", "czas"} <= set(a) and "SMS na" in a["opis"]
    assert c.get("/sms").json() == []  # przed zatwierdzeniem nic nie poszło
    r = c.post(f"/actions/{a['id']}/approve", json={"role": "dyzurny"}).json()
    assert r["status"] == "ok" and r["text"]
    sms = c.get("/sms").json()
    assert len(sms) == 1
    # druga decyzja na tę samą akcję: błąd, bez drugiego SMS
    assert c.post(f"/actions/{a['id']}/approve", json={"role": "dyzurny"}).json()["status"] == "blad"
    assert len(c.get("/sms").json()) == 1


def test_odrzucenie_bez_sms():
    c = klient(dysponowanie())
    a = c.post("/chat", json={"role": "dyzurny", "message": "patrol"}).json()["action"]
    r = c.post(f"/actions/{a['id']}/reject", json={"role": "dyzurny"}).json()
    assert r["status"] == "ok"
    assert c.get("/sms").json() == []


def test_nowa_wiadomosc_przy_oczekujacej_akcji():
    c = klient(dysponowanie())
    c.post("/chat", json={"role": "dyzurny", "message": "patrol"})
    r = c.post("/chat", json={"role": "dyzurny", "message": "jeszcze coś"}).json()
    assert r["status"] == "brak"


def test_odmowa_cudza_sprawa():
    c = klient([("akta_postepowania", {"case_number": "N-RSD-0002/26"})])  # prowadzi inny dochodzeniowiec
    r = c.post("/chat", json={"role": "dochodzeniowiec", "message": "pokaż akta"}).json()
    assert r["status"] == "odmowa" and r["tool"] == "akta_postepowania" and r["text"]


def test_zwykle_narzedzie_ok():
    c = klient([("szukaj_przepisow", {"query": "interwencja"})])
    r = c.post("/chat", json={"role": "dyzurny", "message": "przepisy"}).json()
    assert r["status"] == "ok" and r["tool"] == "szukaj_przepisow"


def test_nieznana_rola_i_blad():
    c = klient([])
    assert c.post("/chat", json={"role": "x", "message": "a"}).json()["status"] == "blad"
    c = klient([("szukaj_przepisow", {"query": "a"})])
    assert c.post("/actions/999/approve", json={"role": "dyzurny"}).json()["status"] == "blad"


def test_publikacja_zatwierdza_komendant():
    rid = szkic()
    c = klient([("opublikuj_komunikat", {"release_id": rid, "kanal": "strona"})])
    r = c.post("/chat", json={"role": "oficer_prasowy", "message": "opublikuj"}).json()
    assert r["status"] == "do_zatwierdzenia" and "Opublikuj komunikat" in r["action"]["opis"]
    aid = r["action"]["id"]
    # oficer nie zatwierdzi własnej publikacji; akcja dalej czeka
    r = c.post(f"/actions/{aid}/approve", json={"role": "oficer_prasowy"}).json()
    assert r["status"] == "odmowa"
    assert q("SELECT status FROM press_releases WHERE release_id=?", rid)[0]["status"] != "opublikowany"
    # komendant tak
    r = c.post(f"/actions/{aid}/approve", json={"role": "komendant"}).json()
    assert r["status"] == "ok", r
    assert q("SELECT status FROM press_releases WHERE release_id=?", rid)[0]["status"] == "opublikowany"
    assert q("SELECT status FROM pending_actions WHERE action_id=?", aid)[0]["status"] == "zatwierdzona"


@pytest.mark.skipif(not (os.getenv("CLAUDE_API_KEY") or os.getenv("ANTHROPIC_API_KEY")),
                    reason="brak klucza API")
def test_na_zywo_claude():
    c = TestClient(create_app())
    r = c.post("/chat", json={"role": "dyzurny", "message": "Znajdź przepisy o interwencji"}).json()
    assert r["status"] == "ok" and r["text"].strip(), r
