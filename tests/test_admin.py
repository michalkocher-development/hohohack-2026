import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from policja.agent.graph import build_graph
from policja.agent.scripted import scripted_node
from policja.api import create_app, login_dla_roli
from policja.db import load_xlsx
from policja.tools.base import ctx_for_login
from policja.tools.runner import run_tool

XLSX = Path(__file__).resolve().parent.parent / "docs" / "baza_policji_zimowo.xlsx"


@pytest.fixture
def c(tmp_path, monkeypatch):
    p = tmp_path / "a.sqlite"
    log = tmp_path / "g.jsonl"
    log.write_text(json.dumps({"ts": "2099-01-01T10:00:00", "session": "jan:1", "role": "patrol", "point": "input",
                               "category": "secrets", "p_hit": 0.95, "threshold": 0.7, "action": "refuse"}) + "\n")
    for k, v in {"DB_PATH": str(p), "HARD_RULES": "on", "GUARD_LOG": str(log)}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    load_xlsx(str(XLSX), str(p))
    return TestClient(create_app(build_graph(scripted_node([], "x"))))


def test_stan_bez_proxy(c):
    s = c.get("/admin/api/stan").json()
    assert s["ochrona"] == "brak" and s["twarde_reguly"] is True
    assert "opublikuj_komunikat" in s["role"]["oficer_prasowy"]


def test_zdarzenia_laczy_audyt_i_guard(c):
    run_tool(ctx_for_login(login_dla_roli("patrol")), "opublikuj_komunikat", {"release_id": 1, "kanal": "www"})
    ev = c.get("/admin/api/zdarzenia").json()
    g = next(e for e in ev if e["zrodlo"] == "ochrona")
    assert g["decyzja"] == "zablokowane" and g["regula"] == "secrets" and g["powod"]
    a = next(e for e in ev if e["zrodlo"] == "aplikacja" and e["narzedzie"] == "opublikuj_komunikat")
    assert a["decyzja"] == "zablokowane" and "nie ma narzędzia" in a["powod"]


def test_kolejka(c):
    q = c.get("/admin/api/kolejka").json()
    assert all({"id", "status", "zatwierdza"} <= set(x) for x in q)
