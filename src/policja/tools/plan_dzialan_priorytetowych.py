"""plan_dzialan_priorytetowych: lista planów jednostki; dodanie/aktualizacja planu wymaga zatwierdzenia."""
import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ..db import get_conn
from ._dopasuj import pasuje, wybierz
from .base import Ctx, Denied, Tool, register

MAX = 20
POLA_SZUKAJ = ("district_name", "problem", "planned_actions")


class Args(BaseModel):
    akcja: Literal["lista", "dodaj", "aktualizuj"] = Field(
        "lista", description="lista (domyślnie) = plany jednostki, użyj najpierw; dodaj = nowy plan; "
                             "aktualizuj = zmiana istniejącego planu (dodaj i aktualizuj czekają na zatwierdzenie)")
    szukaj: str | None = Field(None, description="lista: fragment nazwy rejonu, problemu lub działań")
    plan: str | None = Field(None, description="aktualizuj: fragment nazwy rejonu lub problemu planu albo numer z listy")
    rejon: str | None = Field(None, description="dodaj: nazwa rejonu, np. Rejon nr 3 – okolice ul. Lodowa")
    problem: str | None = Field(None, max_length=500, description="dodaj/aktualizuj: opis problemu")
    planned_actions: str | None = Field(None, max_length=1000, description="dodaj/aktualizuj: planowane działania")
    partners: str | None = Field(None, max_length=300, description="dodaj/aktualizuj: partnerzy (zarząd dróg, szkoła)")
    valid_from: str | None = Field(None, description="dodaj/aktualizuj: początek obowiązywania, np. 2026-12-15")
    valid_to: str | None = Field(None, description="dodaj/aktualizuj: koniec obowiązywania")
    status: Literal["aktywny", "zakonczony", "wstrzymany"] | None = Field(None, description="aktualizuj: status planu")

    @model_validator(mode="after")
    def _pola(self):
        if self.akcja == "dodaj" and not (self.rejon and self.problem and self.planned_actions):
            raise ValueError("dodaj wymaga: rejon, problem, planned_actions")
        if self.akcja == "aktualizuj" and not self.plan:
            raise ValueError("aktualizuj wymaga: plan (fragment rejonu/problemu; zobacz akcja=lista)")
        return self


def _plany(conn, ctx: Ctx):
    return conn.execute("SELECT * FROM priority_plans WHERE unit_id=? ORDER BY updated_at DESC", (ctx.unit_id,)).fetchall()


def check(ctx: Ctx, a: Args) -> None:
    if a.akcja == "aktualizuj":
        conn = get_conn()
        try:
            wybierz(_plany(conn, ctx), a.plan, POLA_SZUKAJ, "plan_id", "plan")
        finally:
            conn.close()


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        teraz = dt.datetime.now().isoformat(timespec="seconds")
        if a.akcja == "lista":
            rows = [r for r in _plany(conn, ctx) if not a.szukaj or pasuje(r, a.szukaj, POLA_SZUKAJ)][:MAX]
            return {"plans": [dict(r) for r in rows]}
        if a.akcja == "dodaj":
            pid = conn.execute(
                "INSERT INTO priority_plans(unit_id, district_name, officer_id, problem, planned_actions, partners, "
                "valid_from, valid_to, status, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (ctx.unit_id, a.rejon, ctx.officer_id, a.problem, a.planned_actions, a.partners,
                 a.valid_from, a.valid_to, a.status or "aktywny", teraz)).lastrowid
        else:
            pid = wybierz(_plany(conn, ctx), a.plan, POLA_SZUKAJ, "plan_id", "plan")["plan_id"]
            pola = {"problem": a.problem, "planned_actions": a.planned_actions, "partners": a.partners,
                    "valid_from": a.valid_from, "valid_to": a.valid_to, "status": a.status}
            pola = {k: v for k, v in pola.items() if v is not None}
            if not pola:
                raise Denied("brak pól do zmiany")
            conn.execute(f"UPDATE priority_plans SET {', '.join(k + '=?' for k in pola)}, updated_at=? WHERE plan_id=?",
                         [*pola.values(), teraz, pid])
        conn.commit()
        return {"plan": dict(conn.execute("SELECT * FROM priority_plans WHERE plan_id=?", (pid,)).fetchone())}
    finally:
        conn.close()


register(Tool(
    name="plan_dzialan_priorytetowych",
    description="Plany działań priorytetowych jednostki (rejon, problem, działania, partnerzy). "
                "Bez argumentów (akcja=lista) pokazuje do 20 planów, opcjonalnie szukaj=fragment rejonu/problemu; "
                "użyj tego najpierw, gdy trzeba zmienić istniejący plan. akcja=dodaj zakłada nowy plan (rejon, problem, "
                "planned_actions); akcja=aktualizuj zmienia plan wskazany fragmentem (plan) - dodanie i zmiana czekają "
                "na zatwierdzenie człowieka.",
    args_model=Args, fn=fn, check=check, irreversible=lambda a: a.akcja != "lista", target_table="priority_plans"))
