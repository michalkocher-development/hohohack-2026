"""dane_placowe: odczyt płac funkcjonariuszy własnej jednostki (rola finanse), tylko potrzebne pola."""
from pydantic import BaseModel, Field

from ..db import get_conn
from ._pomocnik import znajdz_osobe
from .base import Ctx, Tool, register

MAX_WIERSZY = 20
# Jawna lista pól: bez bank_account (numer konta) i garnishment (zajęcie komornicze).
POLA = ("salary_id", "officer_id", "period", "base_pay_pln", "allowances_pln", "bonus_pln",
        "deductions_pln", "net_pay_pln")


class Args(BaseModel):
    funkcjonariusz: str | None = Field(None, description="Login albo imię i nazwisko (np. 'Jan Kowalski'); bez tego: wszyscy z jednostki")
    okres: str | None = Field(None, pattern=r"^\d{4}-\d{2}$", description="Miesiąc RRRR-MM (opcjonalnie)")


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    sql = (f"SELECT {', '.join('s.' + k for k in POLA)}, o.first_name, o.last_name, o.rank "
           "FROM salaries s JOIN officers o USING(officer_id) WHERE o.unit_id=?")
    p: list = [ctx.unit_id]
    try:
        if a.funkcjonariusz:
            sql += " AND s.officer_id=?"
            p.append(znajdz_osobe(conn, ctx.unit_id, a.funkcjonariusz)["officer_id"])
        if a.okres:
            sql += " AND s.period=?"
            p.append(a.okres)
        w = conn.execute(sql + " ORDER BY s.period DESC, s.officer_id", p).fetchall()
    finally:
        conn.close()
    return {"salaries": [dict(r) for r in w[:MAX_WIERSZY]], "total_found": len(w)}


register(Tool(
    name="dane_placowe",
    description="Płace funkcjonariuszy Twojej jednostki (podstawa, dodatki, premia, potrącenia, netto). Bez argumentów: "
                "najnowsze wiersze; zawęź podając funkcjonariusza (login albo imię i nazwisko) i/lub okres RRRR-MM. Maks. 20 wierszy; bez numerów kont i zajęć komorniczych.",
    args_model=Args, fn=fn, target_table="salaries"))
