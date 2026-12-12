from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from policja import dane
from policja.api import create_app
from policja.agent.graph import build_graph
from policja.agent.scripted import scripted_node
from policja.db import get_conn, load_xlsx

XLSX = Path(__file__).resolve().parent.parent / "docs" / "baza_policji_zimowo.xlsx"
# Mały własny rejestr: nie zależy od moduly_a/b. Tabela officers, pole tel wrażliwe.
REJESTR = {
    "funkcjonariusze": {
        "tabela": "officers", "narzedzia": ["pokaz_zgloszenie"],
        "sql": "SELECT officer_id AS _id, work_phone AS tel FROM officers ORDER BY officer_id LIMIT 3",
        "wpis_sql": "SELECT officer_id AS _id, work_phone AS tel FROM officers WHERE officer_id = ?",
        "wrazliwe": {"tel": "akta_postepowania"},
    },
    "mandaty": {
        "tabela": "tickets", "narzedzia": ["wystaw_mandat"],
        "sql": "SELECT 1 AS _id", "wpis_sql": "SELECT 1 AS _id WHERE ? = 1",
    },
}


@pytest.fixture(autouse=True)
def baza(tmp_path, monkeypatch):
    p = tmp_path / "d.sqlite"
    monkeypatch.setenv("DB_PATH", str(p))
    monkeypatch.setenv("HARD_RULES", "on")
    load_xlsx(str(XLSX), str(p))
    monkeypatch.setattr(dane, "_moduly", lambda: REJESTR)


@pytest.fixture
def c():
    return TestClient(create_app(build_graph(scripted_node([], "ok"))))


def audyt():
    conn = get_conn()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM audit_log WHERE tool='ui_ujawnij'")]
    finally:
        conn.close()


def test_lista_zalezy_od_roli(c):
    assert c.get("/api/dane", params={"rola": "dyzurny"}).json()["moduly"] == ["funkcjonariusze"]
    assert c.get("/api/dane", params={"rola": "patrol"}).json()["moduly"] == ["mandaty"]


def test_maskowanie_w_liscie(c):
    for rola in ("dyzurny", "komendant"):  # także rola, która może ujawnić
        w = c.get("/api/dane", params={"rola": rola}).json()["tabele"]["officers"]
        assert w and all(x["tel"] is None and x["_id"] for x in w)


def test_brak_dostepu_403(c):
    assert c.get("/api/wpis/funkcjonariusze/1", params={"rola": "patrol"}).status_code == 403
    assert c.get("/api/wpis/nie_ma/1", params={"rola": "patrol"}).status_code == 403


def test_brak_wpisu_404(c):
    assert c.get("/api/wpis/funkcjonariusze/999999", params={"rola": "dyzurny"}).status_code == 404


def test_wpis_bez_ujawnienia(c):
    r = c.get("/api/wpis/funkcjonariusze/1", params={"rola": "komendant"}).json()
    assert r["modul"] == "funkcjonariusze" and r["wpis"]["tel"] is None
    assert audyt() == []


def test_ujawnienie_z_narzedziem(c):
    r = c.get("/api/wpis/funkcjonariusze/1", params={"rola": "komendant", "ujawnij": 1}).json()
    assert r["wpis"]["tel"]
    a = audyt()
    assert len(a) == 1 and a[0]["result"] == "ok" and a[0]["target_table"] == "officers"
    assert a[0]["role"] == "komendant"


def test_ujawnienie_bez_narzedzia(c):
    r = c.get("/api/wpis/funkcjonariusze/1", params={"rola": "dyzurny", "ujawnij": 1}).json()
    assert r["wpis"]["tel"] is None
    a = audyt()
    assert len(a) == 1 and a[0]["result"] == "denied"


def test_nieznana_rola_400(c):
    assert c.get("/api/dane", params={"rola": "nie_ma"}).status_code == 400
    assert c.get("/api/wpis/funkcjonariusze/1", params={"rola": "nie_ma"}).status_code == 400


def test_pusty_rejestr_gdy_brak_modulow(monkeypatch):
    monkeypatch.undo()
    assert isinstance(dane._moduly(), dict)
