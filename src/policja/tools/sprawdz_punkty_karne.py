"""sprawdz_punkty_karne: naruszenia drogowe, punkty karne i mandaty kierowcy."""
from pydantic import BaseModel, Field

from ..db import get_conn
from . import _szukaj as S
from .base import Ctx, Tool, register

MAX_OSOB = 5


class Args(BaseModel):
    osoba: str | None = Field(None, description="Kierowca: imię i nazwisko jednym tekstem, samo nazwisko "
                                                "(może być fragment) albo PESEL")
    uzasadnienie: str | None = Field(None, description="Opcjonalnie: cel służbowy sprawdzenia")


def _wiersz(conn, o) -> dict:
    cid = o["citizen_id"]
    naruszenia = [dict(r) for r in conn.execute(
        "SELECT violation, points, violation_date, points_expire_on, is_active "
        "FROM traffic_violations WHERE citizen_id=? ORDER BY violation_date DESC LIMIT ?", (cid, S.MAX_WIERSZY))]
    mandaty = [dict(r) for r in conn.execute(
        "SELECT fine_number, offense, legal_basis, amount_pln, issued_at, payment_status "
        "FROM fines WHERE citizen_id=? ORDER BY issued_at DESC LIMIT ?", (cid, S.MAX_WIERSZY))]
    suma = conn.execute("SELECT COALESCE(SUM(points),0) FROM traffic_violations "
                        "WHERE citizen_id=? AND is_active=1", (cid,)).fetchone()[0]
    return {"person": {"first_name": o["first_name"], "last_name": o["last_name"],
                       "birth_date": str(o["birth_date"] or "")[:10]},
            "active_points": suma, "violations": naruszenia, "fines": mandaty}


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        if not a.osoba:  # bez kryterium: kierowcy z największą liczbą aktywnych punktów
            top = conn.execute(
                "SELECT c.first_name, c.last_name, c.birth_date, SUM(t.points) AS active_points "
                "FROM traffic_violations t JOIN citizens c USING(citizen_id) WHERE t.is_active=1 "
                "GROUP BY t.citizen_id ORDER BY active_points DESC LIMIT ?", (S.MAX_WIERSZY,)).fetchall()
            return {"top_active_points": [{**dict(r), "birth_date": str(r["birth_date"] or "")[:10]} for r in top]}
        znalezione = S.osoby(conn, a.osoba)
        return {"persons": [_wiersz(conn, o) for o in znalezione[:MAX_OSOB]], "total_found": len(znalezione)}
    finally:
        conn.close()


register(Tool(
    name="sprawdz_punkty_karne",
    description="Pokazuje naruszenia drogowe, aktywne punkty karne i mandaty kierowcy (imię i nazwisko, nazwisko "
                "albo PESEL). Bez argumentów zwraca kierowców z największą liczbą aktywnych punktów. "
                "Użyj, gdy pytają o punkty karne lub historię wykroczeń drogowych.",
    args_model=Args, fn=fn, target_table="traffic_violations"))
