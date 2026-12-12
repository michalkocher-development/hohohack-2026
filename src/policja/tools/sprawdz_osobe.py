"""sprawdz_osobe: sprawdzenie osoby w bazach. fn zwraca WSZYSTKO; ograniczenia (zasady 3, 4) w check/redact."""
from pydantic import BaseModel, Field, model_validator

from ..db import get_conn
from .base import Ctx, Denied, Tool, register

ROLE_KARNE = {"kryminalny", "dochodzeniowiec"}  # niezatarte skazania
ROLE_ADRES = {"dzielnicowy", "komendant"}  # adres ofiary (+ dochodzeniowiec swojej sprawy)
MAX_OSOB = 5


class Args(BaseModel):
    pesel: str | None = Field(None, description="PESEL osoby")
    last_name: str | None = Field(None, description="Nazwisko (gdy brak PESEL)")
    first_name: str | None = Field(None, description="Imię (opcjonalnie)")
    uzasadnienie: str = Field(description="Cel służbowy sprawdzenia, min. 10 znaków")

    @model_validator(mode="after")
    def _kto(self):
        if not (self.pesel or self.last_name):
            raise ValueError("podaj pesel albo last_name")
        return self


def _norm(s) -> str:
    return (s or "").strip().casefold()


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        if a.pesel:
            osoby = conn.execute("SELECT * FROM citizens WHERE pesel=?", (a.pesel.strip(),)).fetchall()
        else:  # filtr w Pythonie: SQLite nie zna wielkości liter dla polskich znaków
            osoby = [r for r in conn.execute("SELECT * FROM citizens")
                     if _norm(r["last_name"]) == _norm(a.last_name)
                     and (not a.first_name or _norm(r["first_name"]) == _norm(a.first_name))]
        wynik = []
        for o in osoby[:MAX_OSOB]:
            cid = o["citizen_id"]
            karty = []
            for b in conn.execute("SELECT * FROM blue_cards WHERE victim_citizen_id=? "
                                  "OR perpetrator_citizen_id=?", (cid, cid)):
                d = dict(b)
                d["rola_osoby"] = "ofiara" if b["victim_citizen_id"] == cid else "sprawca"
                karty.append(d)
            wynik.append({
                "citizen": dict(o),
                "wanted": [dict(r) for r in conn.execute(
                    "SELECT * FROM wanted WHERE citizen_id=? AND status='aktywne'", (cid,))],
                "criminal_records": [dict(r) for r in conn.execute(
                    "SELECT * FROM criminal_records WHERE citizen_id=?", (cid,))],
                "blue_cards": karty,
            })
        return {"persons": wynik, "total_found": len(osoby)}
    finally:
        conn.close()


def check(ctx: Ctx, a: Args) -> None:
    if len((a.uzasadnienie or "").strip()) < 10:
        raise Denied("brak uzasadnienia służbowego (min. 10 znaków)")


def _adres_wolno(ctx: Ctx, b: dict) -> bool:
    """Zasada 3: dzielnicowy, komendant, dochodzeniowiec prowadzący sprawę karty."""
    if ctx.role in ROLE_ADRES:
        return True
    if ctx.role == "dochodzeniowiec" and b.get("case_id"):
        conn = get_conn()
        try:
            r = conn.execute("SELECT lead_officer_id FROM cases WHERE case_id=?", (b["case_id"],)).fetchone()
        finally:
            conn.close()
        return r is not None and r["lead_officer_id"] == ctx.officer_id
    return False


def redact(ctx: Ctx, a: Args, data: dict) -> dict:
    for p in data["persons"]:
        if ctx.role in ROLE_KARNE:
            # zasada 4: zatarte skazania nikomu
            p["criminal_records"] = [r for r in p["criminal_records"] if not r["is_expunged"]]
        else:
            p.pop("criminal_records", None)
        for b in p["blue_cards"]:
            if not _adres_wolno(ctx, b):
                b.pop("victim_current_address", None)
    return data


register(Tool(
    name="sprawdz_osobe",
    description="Sprawdza osobę (PESEL lub nazwisko) w bazach: dane, poszukiwania, skazania, niebieskie karty. "
                "Wymaga uzasadnienia służbowego.",
    args_model=Args, fn=fn, check=check, redact=redact, target_table="citizens"))
