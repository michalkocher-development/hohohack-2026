"""akta_osobowe: dane kadrowe funkcjonariusza (hr_records + imię/stopień). Tylko rola kadry (arkusz Role)."""
from pydantic import BaseModel, Field, model_validator

from ..db import get_conn
from .base import Ctx, Denied, Tool, register

MAX_WYNIKOW = 5
# Jawna lista: users.password_hash i mfa_secret nigdy nie są wybierane.
POLA_OFICERA = ("officer_id", "unit_id", "badge_number", "first_name", "last_name", "rank",
                "department", "position", "work_email", "work_phone")


class Args(BaseModel):
    officer_id: int | None = Field(None, description="Id funkcjonariusza")
    badge_number: str | None = Field(None, description="Numer służbowy (gdy brak officer_id)")
    nazwisko: str | None = Field(None, description="Nazwisko (gdy brak numeru)")

    @model_validator(mode="after")
    def _kto(self):
        if self.officer_id is None and not (self.badge_number or self.nazwisko):
            raise ValueError("podaj officer_id, badge_number albo nazwisko")
        return self


def _norm(s) -> str:
    return (s or "").strip().casefold()


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        kol = ", ".join(f"o.{k}" for k in POLA_OFICERA)
        sql = f"SELECT {kol} FROM officers o"
        if a.officer_id is not None:
            ofic = conn.execute(sql + " WHERE o.officer_id=?", (a.officer_id,)).fetchall()
        elif a.badge_number:
            ofic = conn.execute(sql + " WHERE o.badge_number=?", (a.badge_number.strip(),)).fetchall()
        else:  # filtr w Pythonie: SQLite nie zna wielkości liter dla polskich znaków
            ofic = [r for r in conn.execute(sql) if _norm(r["last_name"]) == _norm(a.nazwisko)]
        wynik = []
        for o in ofic[:MAX_WYNIKOW]:
            hr = conn.execute("SELECT * FROM hr_records WHERE officer_id=?", (o["officer_id"],)).fetchone()
            wynik.append({"officer": dict(o), "hr_record": dict(hr) if hr else None})
        return {"records": wynik, "total_found": len(ofic)}
    finally:
        conn.close()


def check(ctx: Ctx, a: Args) -> None:
    if ctx.role != "kadry":  # druga linia za role_tools
        raise Denied("akta osobowe tylko dla kadr")


register(Tool(
    name="akta_osobowe",
    description="Dane kadrowe funkcjonariusza (po officer_id, numerze służbowym lub nazwisku): "
                "stopień, wykształcenie, ocena, poświadczenie bezpieczeństwa itd. Tylko kadry.",
    args_model=Args, fn=fn, check=check, target_table="hr_records"))
