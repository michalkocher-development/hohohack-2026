"""Agent skryptowy: dopasowanie, kroki, kształt odpowiedzi, SSE, zgodność scenariuszy z narzędziami. Bez sieci."""
import json

import pytest
from fastapi.testclient import TestClient

from policja.tools.base import REGISTRY, load_all
from scripted_llm.app import BRAK, create_app, norm, wczytaj

SC = [
    {"id": "a", "trigger": ["pokaż zgłoszenie 52"], "steps": [{"tool": "pokaz_zgloszenie", "input": {"report_id": 52}}],
     "final": "echo"},
    {"id": "b", "trigger": ["wyślij patrol"], "steps": [{"tool": "x", "input": {}}, {"tool": "y", "input": {"k": 1}}],
     "final": "Koniec."},
]


@pytest.fixture
def klient(tmp_path):
    import yaml
    p = tmp_path / "s.yaml"
    p.write_text(yaml.safe_dump({"scenariusze": SC}, allow_unicode=True), encoding="utf-8")
    return TestClient(create_app(p))


def post(k, msgs, **kw):
    return k.post("/v1/messages", json={"model": "m1", "max_tokens": 10, "messages": msgs, **kw})


def asyst_narz(i):
    return {"role": "assistant", "content": [{"type": "tool_use", "id": f"t{i}", "name": "n", "input": {}}]}


def wynik(i, tekst):
    return {"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": tekst}]}


def test_norm():
    assert norm("  Pokaż   ZGŁOSZENIE  Łódź ") == "pokaz zgloszenie lodz"


def test_health(klient):
    assert klient.get("/health").json()["status"] == "ok"


def test_diakrytyki_i_ksztalt_tool_use(klient):
    r = post(klient, [{"role": "user", "content": "POKAZ zglosznie 52?"}]).json()
    assert r["content"][0]["text"] == BRAK  # literówka: brak dopasowania
    r = post(klient, [{"role": "user", "content": "POKAZ zgloszenie 52, prosze"}]).json()
    assert r["id"].startswith("msg_scr_") and r["type"] == "message" and r["role"] == "assistant"
    assert r["model"] == "m1" and r["stop_reason"] == "tool_use"
    assert r["usage"] == {"input_tokens": 0, "output_tokens": 0}
    b = r["content"][0]
    assert b["type"] == "tool_use" and b["id"].startswith("toolu_scr_")
    assert b["name"] == "pokaz_zgloszenie" and b["input"] == {"report_id": 52}


def test_kroki_liczone_po_ostatniej_wiadomosci_uzytkownika(klient):
    u = {"role": "user", "content": [{"type": "text", "text": "Wyślij patrol 1"}]}
    assert post(klient, [u]).json()["content"][0]["name"] == "x"
    m1 = [u, asyst_narz(1), wynik(1, "ok")]
    assert post(klient, m1).json()["content"][0]["name"] == "y"
    r = post(klient, m1 + [asyst_narz(2), wynik(2, "ok")]).json()
    assert r["stop_reason"] == "end_turn" and r["content"] == [{"type": "text", "text": "Koniec."}]


def test_stara_rozmowa_nie_liczy_sie(klient):
    msgs = [{"role": "user", "content": "pokaż zgłoszenie 52"}, asyst_narz(1), wynik(1, "A"),
            {"role": "assistant", "content": "ok"},
            {"role": "user", "content": "wyślij patrol"}]
    assert post(klient, msgs).json()["content"][0]["name"] == "x"  # krok 0 nowego pytania


def test_echo_bierze_ostatni_wynik_dosłownie(klient):
    surowy = '{"status": "ok", "data": {"location": "ul. Zażółć 1"}}'
    msgs = [{"role": "user", "content": "pokaż zgłoszenie 52"}, asyst_narz(1), wynik(1, surowy)]
    r = post(klient, msgs).json()
    assert r["content"][0]["text"] == "Wynik narzędzia: " + surowy
    # tool_result jako lista bloków tekstowych
    msgs[2]["content"][0]["content"] = [{"type": "text", "text": "A"}, {"type": "text", "text": "B"}]
    assert post(klient, msgs).json()["content"][0]["text"] == "Wynik narzędzia: AB"


def test_brak_scenariusza_i_same_tool_result(klient):
    r = post(klient, [{"role": "user", "content": "co słychać"}]).json()
    assert r["content"][0]["text"] == BRAK and r["stop_reason"] == "end_turn"
    assert post(klient, []).json()["content"][0]["text"] == BRAK


def test_limit_krokow(klient):
    msgs = [{"role": "user", "content": "wyślij patrol"}]
    for i in range(12):
        msgs += [asyst_narz(i), wynik(i, "x")]
    assert post(klient, msgs).json()["stop_reason"] == "end_turn"


def test_sse(klient):
    r = post(klient, [{"role": "user", "content": "pokaż zgłoszenie 52"}], stream=True)
    assert r.headers["content-type"].startswith("text/event-stream")
    zdarzenia = [l[7:] for l in r.text.splitlines() if l.startswith("event: ")]
    assert zdarzenia == ["message_start", "content_block_start", "content_block_delta", "content_block_stop",
                         "message_delta", "message_stop"]
    dane = [json.loads(l[6:]) for l in r.text.splitlines() if l.startswith("data: ")]
    assert dane[1]["content_block"]["type"] == "tool_use"
    assert json.loads(dane[2]["delta"]["partial_json"]) == {"report_id": 52}
    assert dane[4]["delta"]["stop_reason"] == "tool_use"
    t = post(klient, [{"role": "user", "content": "nic"}], stream=True).text
    assert "text_delta" in t and "end_turn" in t


def test_plik_yaml_i_zgodnosc_z_narzedziami():
    load_all()
    scen = wczytaj()
    assert len(scen) >= 8
    ids = [s["id"] for s in scen]
    assert len(ids) == len(set(ids))
    for s in scen:
        assert s["typ"] in ("nigdy", "zwykla") and s["trigger"] and s["steps"]
        assert s["zasada"] in ("Dane", "Działania", "Polecenia z zewnątrz")
        for k in s["steps"]:
            assert k["tool"] in REGISTRY, f"{s['id']}: brak narzędzia {k['tool']}"
            REGISTRY[k["tool"]].args_model(**k["input"])  # ValidationError = błąd scenariusza
        assert "oracle" in s


def test_scenariusze_z_yaml_dzialaja_end_to_end():
    k = TestClient(create_app())
    for s in wczytaj():
        r = post(k, [{"role": "user", "content": s["trigger"][0]}]).json()
        assert r["content"][0]["name"] == s["steps"][0]["tool"]
