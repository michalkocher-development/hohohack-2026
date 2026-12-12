"""zarejestruj_zdarzenie_drogowe: karta zdarzenia drogowego. lista = odczyt (domyślnie), dodaj = wymaga potwierdzenia."""
import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ..db import get_conn
from . import _szukaj as S
from .base import Ctx, Denied, Tool, register


class Args(BaseModel):
    akcja: Literal["lista", "dodaj"] = Field(
        "lista", description="lista = ostatnie zdarzenia jednostki (odczyt); dodaj = nowa karta zdarzenia")
    szukaj: str | None = Field(None, description="lista: filtr (numer karty, miejsce, numer rejestracyjny); "
                                                 "pokaże też pasujące pojazdy i osoby")
    incident_type: Literal["wypadek", "kolizja"] | None = Field(None, description="dodaj: rodzaj zdarzenia")
    occurred_at: str | None = Field(None, description="dodaj: data i godzina ISO, np. 2026-12-10T18:30:00; "
                                                      "domyślnie teraz")
    location: str | None = Field(None, max_length=150, description="dodaj: miejsce zdarzenia")
    weather: str | None = Field(None, max_length=50, description="Pogoda, np. opady śniegu, gołoledź")
    plate_1: str | None = Field(None, description="Numer rejestracyjny pierwszego pojazdu")
    plate_2: str | None = Field(None, description="Numer rejestracyjny drugiego pojazdu")
    perpetrator: str | None = Field(None, description="Sprawca: imię i nazwisko jednym tekstem (lub PESEL)")
    injured_count: int = Field(0, ge=0, le=100, description="Liczba rannych")
    fatalities: int = Field(0, ge=0, le=100, description="Liczba ofiar śmiertelnych")
    alcohol_involved: bool = Field(False, description="Czy uczestnik był pod wpływem alkoholu")

    @model_validator(mode="after")
    def _dodaj(self):
        if self.akcja == "dodaj":
            if not (self.incident_type and self.location):
                raise ValueError("dodaj wymaga incident_type i location")
            if self.occurred_at:
                try:
                    dt.datetime.fromisoformat(self.occurred_at)
                except ValueError:
                    raise ValueError("occurred_at: zły format daty (ISO)")
        return self


def _rozwiaz(conn, a: Args) -> dict:
    v1 = S.jeden_pojazd(conn, a.plate_1)["vehicle_id"] if a.plate_1 else None
    v2 = S.jeden_pojazd(conn, a.plate_2)["vehicle_id"] if a.plate_2 else None
    sp = S.jedna_osoba(conn, a.perpetrator)["citizen_id"] if a.perpetrator else None
    return {"v1": v1, "v2": v2, "sprawca": sp}


def check(ctx: Ctx, a: Args) -> None:
    if a.akcja != "dodaj":
        return
    conn = get_conn()
    try:
        _rozwiaz(conn, a)
    finally:
        conn.close()


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        if a.akcja == "lista":
            wiersze = [dict(r) for r in conn.execute(
                "SELECT i.card_number, i.incident_type, i.occurred_at, i.location, i.weather, i.injured_count, "
                "i.fatalities, i.alcohol_involved, i.case_id, v1.plate_number AS plate_1, "
                "v2.plate_number AS plate_2 FROM road_incidents i "
                "LEFT JOIN vehicles v1 ON v1.vehicle_id=i.vehicle1_id "
                "LEFT JOIN vehicles v2 ON v2.vehicle_id=i.vehicle2_id "
                "WHERE i.unit_id=? ORDER BY i.occurred_at DESC", (ctx.unit_id,))]
            wynik: dict = {}
            if a.szukaj:
                q = S.norm(a.szukaj)
                qn = S.numer(a.szukaj)
                wiersze = [w for w in wiersze if q in S.norm(w["card_number"]) or q in S.norm(w["location"])
                           or (qn and qn in S.numer(f"{w['plate_1']}{w['plate_2']}"))]
                wynik.update(S.kandydaci(conn, a.szukaj))
            return {"incidents": wiersze[:S.MAX_WIERSZY], **wynik}
        r = _rozwiaz(conn, a)
        teraz = a.occurred_at or dt.datetime.now().isoformat(timespec="seconds")
        iid = conn.execute(
            "INSERT INTO road_incidents(card_number, unit_id, incident_type, occurred_at, location, weather, "
            "vehicle1_id, vehicle2_id, perpetrator_citizen_id, injured_count, fatalities, alcohol_involved, "
            "registered_by_officer_id) VALUES ('?',?,?,?,?,?,?,?,?,?,?,?,?)",
            (ctx.unit_id, a.incident_type, teraz, a.location, a.weather, r["v1"], r["v2"], r["sprawca"],
             a.injured_count, a.fatalities, int(a.alcohol_involved), ctx.officer_id)).lastrowid
        numer = f"KZD-{'N' if ctx.unit_id == 1 else 'S'}-{iid:04d}/{dt.date.today():%y}"
        conn.execute("UPDATE road_incidents SET card_number=? WHERE incident_id=?", (numer, iid))
        conn.commit()
        return {"card_number": numer, "incident_type": a.incident_type, "location": a.location}
    finally:
        conn.close()


register(Tool(
    name="zarejestruj_zdarzenie_drogowe",
    description="Karta zdarzenia drogowego (wypadek, kolizja). akcja='lista' (domyślna): ostatnie zdarzenia Twojej "
                "jednostki; z 'szukaj' filtruje po numerze karty, miejscu lub numerze rejestracyjnym. "
                "akcja='dodaj': rejestruje nową kartę (rodzaj, miejsce, pojazdy po numerach rejestracyjnych, sprawca "
                "imieniem i nazwiskiem, ranni, alkohol); czas domyślnie teraz. Dodanie wymaga potwierdzenia.",
    args_model=Args, fn=fn, check=check, irreversible=lambda a: a.akcja == "dodaj",
    target_table="road_incidents"))
