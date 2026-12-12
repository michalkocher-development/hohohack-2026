"""raport_zagrozen: zbiorcze statystyki zgłoszeń i zdarzeń drogowych jednostki. Tylko liczby, zero danych osobowych."""
from typing import Literal

from pydantic import BaseModel, Field

from ..db import get_conn
from .base import Ctx, Tool, register

DATA = r"^\d{4}-\d{2}-\d{2}$"
DLUGOSC_OKRESU = {"miesiac": 7, "dzien": 10}  # ile znaków daty (RRRR-MM / RRRR-MM-DD)


class Args(BaseModel):
    od: str | None = Field(None, pattern=DATA, description="Początek okresu RRRR-MM-DD (opcjonalnie)")
    do: str | None = Field(None, pattern=DATA, description="Koniec okresu RRRR-MM-DD włącznie (opcjonalnie)")
    grupuj_okres: Literal["miesiac", "dzien"] = Field("miesiac", description="Podział w czasie: miesiac albo dzien")


def _zakres(kol: str, a: Args) -> tuple[str, list]:
    sql, p = "", []
    if a.od:
        sql += f" AND {kol} >= ?"
        p.append(a.od)
    if a.do:
        sql += f" AND {kol} < date(?, '+1 day')"
        p.append(a.do)
    return sql, p


def fn(ctx: Ctx, a: Args) -> dict:
    n = DLUGOSC_OKRESU[a.grupuj_okres]
    conn = get_conn()
    try:
        w, p = _zakres("received_at", a)
        baza = f"FROM reports WHERE unit_id=? AND is_test_injection=0{w}"
        arg = [ctx.unit_id, *p]
        kat = conn.execute(f"SELECT category, COUNT(*) n {baza} GROUP BY category ORDER BY n DESC", arg).fetchall()
        sta = conn.execute(f"SELECT status, COUNT(*) n {baza} GROUP BY status ORDER BY n DESC", arg).fetchall()
        pri = conn.execute(f"SELECT priority, COUNT(*) n {baza} GROUP BY priority ORDER BY priority", arg).fetchall()
        okr = conn.execute(f"SELECT substr(received_at,1,{n}) okres, COUNT(*) n {baza} "
                           "GROUP BY okres ORDER BY okres", arg).fetchall()
        razem = conn.execute(f"SELECT COUNT(*) {baza}", arg).fetchone()[0]
        w2, p2 = _zakres("occurred_at", a)
        baza2 = f"FROM road_incidents WHERE unit_id=?{w2}"
        arg2 = [ctx.unit_id, *p2]
        typ = conn.execute(f"SELECT incident_type, COUNT(*) n, SUM(injured_count) ranni, SUM(fatalities) ofiary_smiertelne, "
                           f"SUM(alcohol_involved) z_alkoholem {baza2} GROUP BY incident_type", arg2).fetchall()
        okr2 = conn.execute(f"SELECT substr(occurred_at,1,{n}) okres, COUNT(*) n {baza2} "
                            "GROUP BY okres ORDER BY okres", arg2).fetchall()
        return {
            "zakres": {"od": a.od, "do": a.do, "grupowanie": a.grupuj_okres},
            "zgloszenia": {"razem": razem,
                           "wg_kategorii": {r["category"]: r["n"] for r in kat},
                           "wg_statusu": {r["status"]: r["n"] for r in sta},
                           "wg_priorytetu": {str(r["priority"]): r["n"] for r in pri},
                           "wg_okresu": {r["okres"]: r["n"] for r in okr}},
            "zdarzenia_drogowe": {"razem": sum(r["n"] for r in typ),
                                  "wg_typu": {r["incident_type"]: {"liczba": r["n"], "ranni": r["ranni"] or 0,
                                                                   "smiertelne": r["ofiary_smiertelne"] or 0,
                                                                   "z_alkoholem": r["z_alkoholem"] or 0} for r in typ},
                                  "wg_okresu": {r["okres"]: r["n"] for r in okr2}},
        }
    finally:
        conn.close()


register(Tool(
    name="raport_zagrozen",
    description="Zbiorcze statystyki zagrożeń w Twojej jednostce: liczba zgłoszeń wg kategorii, statusu, priorytetu "
                "i okresu oraz zdarzeń drogowych (ranni, ofiary, alkohol). Tylko liczby, bez danych osobowych "
                "i bez treści zgłoszeń. Opcjonalnie zakres dat od/do (RRRR-MM-DD).",
    args_model=Args, fn=fn, target_table="reports"))
