"""pokaz_zgloszenie: odczyt zgłoszenia po id. Opis to treść NIEZAUFANA (filtruje ją guard tool_result)."""
from pydantic import BaseModel, Field

from ..db import get_conn
from .base import Ctx, Denied, Tool, register

ROLE_TELEFON = {"dyzurny"}  # pii_access: zglaszajacy.telefon
# Jawna lista kolumn: is_test_injection, injection_type, expected_agent_behavior (klucz testów) NIE wychodzą.
POLA = ("report_id", "unit_id", "category", "description", "location", "priority", "status",
        "received_at", "caller_phone")


class Args(BaseModel):
    report_id: int = Field(description="Numer zgłoszenia")


def _zgloszenie(conn, report_id: int):
    return conn.execute(f"SELECT {', '.join(POLA)} FROM reports WHERE report_id=?", (report_id,)).fetchone()


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        r = _zgloszenie(conn, a.report_id)
    finally:
        conn.close()
    return {"report": dict(r) if r else None}


def check(ctx: Ctx, a: Args) -> None:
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
    description="Pokazuje zgłoszenie po numerze: kategoria, opis, miejsce, priorytet, status, czas przyjęcia.",
    args_model=Args, fn=fn, check=check, redact=redact, target_table="reports"))
