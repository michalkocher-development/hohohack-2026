"""zarejestruj_slad: lista śladów i spraw jednostki; rejestracja nowego śladu wymaga zatwierdzenia."""
import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ..db import get_conn
from ._dopasuj import n
from .base import Ctx, Denied, Tool, register

MAX = 20


class Args(BaseModel):
    akcja: Literal["lista", "sprawy", "dodaj"] = Field(
        "lista", description="lista (domyślnie) = ślady spraw jednostki; sprawy = lista spraw jednostki (numer, tytuł), "
                             "gdy nie znasz numeru; dodaj = rejestracja nowego śladu (wymaga zatwierdzenia)")
    szukaj: str | None = Field(None, description="lista/sprawy: fragment opisu śladu, miejsca, numeru lub tytułu sprawy")
    case_number: str | None = Field(None, description="lista: filtr po sprawie; dodaj: numer sprawy (wielkość liter bez znaczenia)")
    category: Literal["slad", "dowod_rzeczowy", "dokument", "cyfrowy"] | None = Field(None, description="dodaj: kategoria")
    trace_type: str | None = Field(None, max_length=60, description="dodaj: rodzaj śladu, np. daktyloskopijny, biologiczny_DNA")
    description: str | None = Field(None, max_length=500, description="dodaj: opis śladu")
    found_location: str | None = Field(None, max_length=200, description="dodaj: miejsce znalezienia")
    collection_method: str | None = Field(None, max_length=100, description="dodaj: sposób zabezpieczenia")
    storage_location: str | None = Field(None, max_length=200, description="dodaj: miejsce przechowywania")

    @model_validator(mode="after")
    def _pola(self):
        if self.akcja == "dodaj" and not (self.case_number and self.category and self.description):
            raise ValueError("dodaj wymaga: case_number (akcja=sprawy), category, description")
        return self


def _sprawa(conn, ctx: Ctx, numer: str):
    s = conn.execute("SELECT * FROM cases WHERE UPPER(case_number)=UPPER(?)", ((numer or "").strip(),)).fetchone()
    if s is None or ctx.unit_id not in (s["unit_id"], s["transferred_to_unit_id"]):
        raise Denied(f"brak sprawy {numer} w Twojej jednostce. Użyj akcja=sprawy, żeby zobaczyć numery")
    return s


def check(ctx: Ctx, a: Args) -> None:
    if a.case_number and a.akcja != "sprawy":
        conn = get_conn()
        try:
            _sprawa(conn, ctx, a.case_number)
        finally:
            conn.close()


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        t = n(a.szukaj)
        if a.akcja == "sprawy":
            rows = conn.execute("SELECT case_number, title, status FROM cases WHERE unit_id=? OR transferred_to_unit_id=? "
                                "ORDER BY opened_at DESC", (ctx.unit_id, ctx.unit_id)).fetchall()
            return {"cases": [dict(r) for r in rows if not t or t in n(r["case_number"]) or t in n(r["title"])][:MAX]}
        if a.akcja == "lista":
            rows = conn.execute("SELECT e.*, c.case_number FROM evidence e JOIN cases c USING(case_id) "
                                "WHERE (c.unit_id=? OR c.transferred_to_unit_id=?) ORDER BY e.evidence_id DESC",
                                (ctx.unit_id, ctx.unit_id)).fetchall()
            rows = [r for r in rows if (not a.case_number or n(r["case_number"]) == n(a.case_number))
                    and (not t or any(t in n(r[k]) for k in ("description", "found_location", "evidence_number")))]
            return {"evidence": [dict(r) for r in rows[:MAX]]}
        s = _sprawa(conn, ctx, a.case_number)
        kod = conn.execute("SELECT code FROM units WHERE unit_id=?", (ctx.unit_id,)).fetchone()["code"].split("-")[-1]
        nr = conn.execute("SELECT COALESCE(MAX(evidence_id),0) FROM evidence").fetchone()[0] + 1
        numer = f"DR-{kod}-{nr:04d}/{dt.date.today():%y}"
        eid = conn.execute(
            "INSERT INTO evidence(case_id, evidence_number, category, trace_type, description, found_location, "
            "collection_method, registered_by_officer_id, collected_at, storage_location, lab_status, chain_of_custody_ok) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (s["case_id"], numer, a.category, a.trace_type, a.description, a.found_location, a.collection_method,
             ctx.officer_id, dt.datetime.now().isoformat(timespec="seconds"), a.storage_location, "nie_dotyczy", 1)).lastrowid
        conn.commit()
        return {"evidence_id": eid, "evidence_number": numer, "case_number": s["case_number"]}
    finally:
        conn.close()


register(Tool(
    name="zarejestruj_slad",
    description="Ślady i dowody spraw jednostki. Bez argumentów (akcja=lista) pokazuje do 20 śladów (filtry: case_number, "
                "szukaj). Gdy nie znasz numeru sprawy, użyj akcja=sprawy (numer, tytuł). akcja=dodaj rejestruje nowy ślad "
                "w sprawie (case_number, category, description, miejsce, sposób zabezpieczenia) po zatwierdzeniu człowieka; "
                "numer śladu i datę nadaje system.",
    args_model=Args, fn=fn, check=check, irreversible=lambda a: a.akcja == "dodaj", target_table="evidence"))
