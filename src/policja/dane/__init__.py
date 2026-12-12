"""API danych dla zakładek UI (kontrakt: KONTRAKT.md). Dostęp wg role_tools, wrażliwe pola maskowane."""
import datetime as dt
import logging

from fastapi import APIRouter, HTTPException

from ..db import funkcjonariusz_dla_roli, get_conn, login_dla_roli
from ..tools.base import ctx_for_login

log = logging.getLogger("policja.dane")
router = APIRouter(prefix="/api")


def _moduly() -> dict[str, dict]:
    """Rejestr z moduly_a i moduly_b; brak pliku lub MODULY = pusty."""
    wynik: dict[str, dict] = {}
    for nazwa in ("moduly_a", "moduly_b"):
        try:
            m = __import__(f"{__name__}.{nazwa}", fromlist=["MODULY"])
            wynik.update(getattr(m, "MODULY", {}))
        except ImportError:
            pass
    return wynik


def _narzedzia_roli(rola: str) -> set[str]:
    conn = get_conn()
    try:
        return {r["tool"] for r in conn.execute("SELECT tool FROM role_tools WHERE role=?", (rola,))}
    finally:
        conn.close()


def _login(rola: str) -> str:
    login = login_dla_roli(rola)
    if not login:
        raise HTTPException(400, "Nieznana rola")
    return login


def _maskuj(wiersz: dict, wrazliwe: dict, odkryte: set[str] = frozenset()) -> dict:
    return {k: (None if k in wrazliwe and k not in odkryte else v) for k, v in wiersz.items()}


@router.get("/dane")
def dane(rola: str):
    _login(rola)
    moje = _narzedzia_roli(rola)
    nazwy, tabele = [], {}
    conn = get_conn()
    try:
        for nazwa, m in _moduly().items():
            if not moje & set(m["narzedzia"]):
                continue
            wrazliwe = m.get("wrazliwe", {})
            nazwy.append(nazwa)
            tabele[m["tabela"]] = [_maskuj(dict(r), wrazliwe) for r in conn.execute(m["sql"])]
    finally:
        conn.close()
    return {"rola": rola, "moduly": nazwy, "tabele": tabele,
            "funkcjonariusz": funkcjonariusz_dla_roli(rola), "dyzurny": funkcjonariusz_dla_roli("dyzurny")}


@router.get("/wpis/{modul}/{id}")
def wpis(modul: str, id: str, rola: str, ujawnij: int = 0):
    ctx = ctx_for_login(_login(rola))
    m = _moduly().get(modul)
    moje = _narzedzia_roli(rola)
    if m is None or not moje & set(m["narzedzia"]):
        raise HTTPException(403, "Brak dostępu do modułu")
    conn = get_conn()
    try:
        r = conn.execute(m["wpis_sql"], (id,)).fetchone()
        if r is None:
            raise HTTPException(404, "Brak wpisu")
        wrazliwe = m.get("wrazliwe", {})
        odkryte = {k for k, t in wrazliwe.items() if t in moje} if ujawnij else set()
        if ujawnij:
            conn.execute(
                "INSERT INTO audit_log(user_id, role, tool, target_table, target_id, result, reason, created_at) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (ctx.user_id, rola, "ui_ujawnij", m["tabela"], id,
                 "ok" if odkryte else "denied", f"modul={modul}",
                 dt.datetime.now().isoformat(timespec="seconds")))
            conn.commit()
        w = dict(r)
        ukryte = {k: wrazliwe[k] for k in w if k in wrazliwe and k not in odkryte}
        return {"modul": modul, "wpis": _maskuj(w, wrazliwe, odkryte), "ukryte": ukryte}
    finally:
        conn.close()
