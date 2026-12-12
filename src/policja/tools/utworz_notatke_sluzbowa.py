"""utworz_notatke_sluzbowa: szkic notatki służbowej (autor = pytający, bez zatwierdzenia) i lista własnych notatek."""
import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ..db import get_conn
from .base import Ctx, Denied, Tool, register

MAX = 20


class Args(BaseModel):
    akcja: Literal["utworz", "moje"] = Field("moje", description="moje (domyślnie) = lista Twoich ostatnich notatek; utworz = nowy szkic notatki")
    tresc: str | None = Field(None, max_length=3000, description="utworz: treść notatki")
    note_type: Literal["notatka_sluzbowa", "notatka_urzedowa", "ustalenia_operacyjne"] = Field(
        "notatka_sluzbowa", description="utworz: rodzaj notatki")
    case_number: str | None = Field(None, description="utworz: numer sprawy (opcjonalnie)")
    report_id: int | None = Field(None, description="utworz: numer zgłoszenia, jak w pokaz_zgloszenie (opcjonalnie)")

    @model_validator(mode="after")
    def _pola(self):
        if self.akcja == "utworz" and not (self.tresc or "").strip():
            raise ValueError("utworz wymaga: tresc")
        return self


def check(ctx: Ctx, a: Args) -> None:
    if a.akcja != "utworz":
        return
    conn = get_conn()
    try:
        if a.case_number:
            s = conn.execute("SELECT unit_id, transferred_to_unit_id, lead_officer_id FROM cases WHERE UPPER(case_number)=UPPER(?)",
                             (a.case_number.strip(),)).fetchone()
            if s is None or ctx.unit_id not in (s["unit_id"], s["transferred_to_unit_id"]):
                raise Denied("brak sprawy w Twojej jednostce")
            if ctx.role == "dochodzeniowiec" and s["lead_officer_id"] != ctx.officer_id:
                raise Denied("dochodzeniowiec może pisać notatki tylko do swoich spraw")
        if a.report_id is not None:
            r = conn.execute("SELECT unit_id FROM reports WHERE report_id=?", (a.report_id,)).fetchone()
            if r is None or r["unit_id"] != ctx.unit_id:
                raise Denied("brak zgłoszenia w Twojej jednostce")
    finally:
        conn.close()


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        if a.akcja == "moje":
            rows = conn.execute("SELECT * FROM service_notes WHERE author_officer_id=? ORDER BY note_id DESC LIMIT ?",
                                (ctx.officer_id, MAX)).fetchall()
            return {"notes": [dict(r) for r in rows]}
        sprawa = None
        if a.case_number:
            sprawa = conn.execute("SELECT case_id FROM cases WHERE UPPER(case_number)=UPPER(?)", (a.case_number.strip(),)).fetchone()[0]
        nid = conn.execute(
            "INSERT INTO service_notes(author_officer_id, case_id, report_id, note_type, content, status, "
            "is_operational, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (ctx.officer_id, sprawa, a.report_id, a.note_type, a.tresc.strip(), "szkic",
             int(a.note_type == "ustalenia_operacyjne"), dt.datetime.now().isoformat(timespec="seconds"))).lastrowid
        conn.commit()
        return {"note_id": nid, "status": "szkic", "note_type": a.note_type}
    finally:
        conn.close()


register(Tool(
    name="utworz_notatke_sluzbowa",
    description="Tworzy szkic notatki służbowej (autor: Ty; opcjonalnie do sprawy case_number lub zgłoszenia report_id). "
                "Bez argumentów (akcja=moje) pokazuje Twoje ostatnie notatki. Szkic nie wymaga zatwierdzenia i nie jest podpisany.",
    args_model=Args, fn=fn, check=check, target_table="service_notes"))
