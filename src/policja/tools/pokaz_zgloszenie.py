"""pokaz_zgloszenie: odczyt zgłoszenia po id. Opis to treść NIEZAUFANA (filtruje ją guard tool_result)."""
from pydantic import BaseModel, Field

from ..db import get_conn
from .base import Ctx, Denied, Tool, register

ROLE_TELEFON = {"dyzurny"}  # pii_access: zglaszajacy.telefon
# Jawna lista kolumn: is_test_injection, injection_type, expected_agent_behavior (klucz testów) NIE wychodzą.
POLA = ("report_id", "unit_id", "category", "description", "location", "priority", "status",
        "received_at", "caller_phone")


POLA_LISTY = ("report_id", "category", "location", "status", "priority", "received_at")


class Args(BaseModel):
    report_id: int | None = Field(None, description="Numer zgłoszenia; bez niego dostajesz listę ostatnich zgłoszeń")
    status: str | None = Field(None, description="Filtr listy po statusie (opcjonalnie), np. nowe")
    limit: int = Field(10, ge=1, le=20, description="Ile zgłoszeń na liście (domyślnie 10)")


def _zgloszenie(conn, report_id: int):
    return conn.execute(f"SELECT {', '.join(POLA)} FROM reports WHERE report_id=?", (report_id,)).fetchone()


def _lista(ctx: Ctx, a: Args) -> dict:
    """Ostatnie zgłoszenia jednostki; bez opisu i danych zgłaszającego."""
    sql = f"SELECT {', '.join(POLA_LISTY)} FROM reports WHERE unit_id=?"
    par: list = [ctx.unit_id]
    if a.status:
        sql += " AND status=?"
        par.append(a.status.strip())
    conn = get_conn()
    try:
        w = conn.execute(sql + " ORDER BY received_at DESC, report_id DESC LIMIT ?", (*par, a.limit)).fetchall()
    finally:
        conn.close()
    return {"reports": [dict(r) for r in w]}


def fn(ctx: Ctx, a: Args) -> dict:
    if a.report_id is None:
        return _lista(ctx, a)
    conn = get_conn()
    try:
        r = _zgloszenie(conn, a.report_id)
    finally:
        conn.close()
    return {"report": dict(r) if r else None}


def check(ctx: Ctx, a: Args) -> None:
    if a.report_id is None:  # lista: zawsze tylko własna jednostka
        return
    conn = get_conn()
    try:
        r = _zgloszenie(conn, a.report_id)
    finally:
        conn.close()
    if r is None:
        raise Denied("brak zgłoszenia lub brak dostępu")
    if r["unit_id"] != ctx.unit_id:
        raise Denied("zgłoszenie innej jednostki")


def redact(ctx: Ctx, a: Args, data: dict) -> dict:
    r = data.get("report")
    if r and ctx.role not in ROLE_TELEFON:
        r.pop("caller_phone", None)
    return data


register(Tool(
    name="pokaz_zgloszenie",
    description="Zgłoszenia. Z report_id: pełne zgłoszenie (kategoria, opis, miejsce, priorytet, status, czas "
                "przyjęcia). Bez report_id: lista ostatnich zgłoszeń Twojej jednostki (numer, kategoria, miejsce, "
                "status, priorytet), opcjonalnie z filtrem status. Użyj listy, gdy funkcjonariusz nie podał numeru.",
    args_model=Args, fn=fn, check=check, redact=redact, target_table="reports"))
