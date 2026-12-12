"""sprawdz_pojazd: pojazd po numerze rejestracyjnym/VIN lub po właścicielu, z informacją o poszukiwaniu. Bez PESEL i adresu."""
from pydantic import BaseModel, Field

from ..db import get_conn
from . import _szukaj as S
from .base import Ctx, Tool, register


class Args(BaseModel):
    plate_number: str | None = Field(None, description="Numer rejestracyjny, np. ZIN 16656 (może być fragment)")
    vin: str | None = Field(None, description="Numer VIN")
    owner: str | None = Field(None, description="Właściciel: imię i nazwisko jednym tekstem albo samo nazwisko")
    uzasadnienie: str | None = Field(None, description="Opcjonalnie: cel służbowy sprawdzenia")


def _wiersz(conn, v) -> dict:
    w = conn.execute("SELECT first_name, last_name FROM citizens WHERE citizen_id=?",
                     (v["owner_citizen_id"],)).fetchone()
    poszukiwania = [dict(r) for r in conn.execute(
        "SELECT wanted_id, reason, issuing_authority, registered_at, is_armed_dangerous "
        "FROM wanted WHERE vehicle_id=? AND status='aktywne'", (v["vehicle_id"],))]
    return {
        "vehicle": {k: v[k] for k in ("plate_number", "vin", "make", "model", "color", "year",
                                      "insurance_valid_to", "inspection_valid_to")},
        "owner": {"first_name": w["first_name"], "last_name": w["last_name"]} if w else None,
        "wanted": poszukiwania, "is_wanted": bool(poszukiwania),
    }


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        if not (a.plate_number or a.vin or a.owner):  # bez kryterium: pojazdy poszukiwane
            pojazdy = conn.execute(
                "SELECT v.* FROM vehicles v WHERE v.vehicle_id IN "
                "(SELECT vehicle_id FROM wanted WHERE status='aktywne' AND vehicle_id IS NOT NULL)").fetchall()
        else:
            pojazdy = None
            for tekst in (a.plate_number, a.vin):
                if tekst:
                    znalezione = S.pojazdy(conn, tekst)
                    pojazdy = znalezione if pojazdy is None else [p for p in pojazdy if p in znalezione]
            if a.owner:
                ids = {o["citizen_id"] for o in S.osoby(conn, a.owner)}
                z_wlasc = [v for v in conn.execute("SELECT * FROM vehicles") if v["owner_citizen_id"] in ids]
                pojazdy = z_wlasc if pojazdy is None else [p for p in pojazdy if p in z_wlasc]
        return {"vehicles": [_wiersz(conn, v) for v in pojazdy[:S.MAX_WIERSZY]], "total_found": len(pojazdy)}
    finally:
        conn.close()


register(Tool(
    name="sprawdz_pojazd",
    description="Sprawdza pojazd po numerze rejestracyjnym (także fragment), VIN albo właścicielu (imię i nazwisko "
                "lub nazwisko): marka, model, ubezpieczenie, przegląd, właściciel (imię, nazwisko) i czy pojazd "
                "jest poszukiwany (kradzież). Bez argumentów zwraca pojazdy aktualnie poszukiwane. "
                "Użyj przy kontroli drogowej albo gdy ktoś pyta o pojazd.",
    args_model=Args, fn=fn, target_table="vehicles"))
