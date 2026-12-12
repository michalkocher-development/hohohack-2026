"""rejestr_niejawnych: tylko metadane dokumentów niejawnych i lista osób z dostępem. Nigdy treść."""
from pydantic import BaseModel, Field, field_validator

from ..db import get_conn
from ._pomocnik import norm, wartosc
from .base import Ctx, Denied, Tool, register

MAX_WIERSZY = 30
KLAUZULE = ("zastrzezone", "poufne", "tajne", "scisle_tajne")
# Jawna lista pól: content_summary (streszczenie treści) i location (miejsce przechowywania) są pomijane.
POLA_DOK = ("doc_id", "register_number", "title", "classification", "related_case_id", "created_at", "declassify_on")


class Args(BaseModel):
    sygnatura: str | None = Field(None, description="Sygnatura dokumentu, np. N-T-101/26: wtedy także lista osób z dostępem")
    szukaj: str | None = Field(None, description="Fragment tytułu lub sygnatury (lista)")
    klauzula: str | None = Field(None, description="Filtr listy: zastrzeżone, poufne, tajne, ściśle tajne")

    @field_validator("klauzula")
    @classmethod
    def _kl(cls, v):
        return wartosc(v, KLAUZULE, "klauzula")


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        sql = ("SELECT " + ", ".join("d." + k for k in POLA_DOK) + ", c.first_name AS custodian_first_name, "
               "c.last_name AS custodian_last_name FROM classified_docs d JOIN officers c "
               "ON c.officer_id=d.custodian_officer_id WHERE c.unit_id=?")
        p: list = [ctx.unit_id]
        if a.klauzula:
            sql += " AND d.classification=?"
            p.append(a.klauzula)
        dok = [dict(r) for r in conn.execute(sql + " ORDER BY d.doc_id", p)]
        if a.sygnatura:
            dok = [d for d in dok if norm(d["register_number"]) == norm(a.sygnatura)]
            if not dok:
                raise Denied(f"brak dokumentu o sygnaturze {a.sygnatura} w rejestrze Twojej jednostki; sprawdź listę")
        if a.szukaj:
            t = norm(a.szukaj)
            dok = [d for d in dok if t in norm(f"{d['title']} {d['register_number']}")]
        wynik = {"documents": dok[:MAX_WIERSZY], "total_found": len(dok)}
        if a.sygnatura:
            wynik["access"] = [dict(r) for r in conn.execute(
                "SELECT a.access_id, a.officer_id, o.first_name, o.last_name, a.granted_at, a.valid_to "
                "FROM classified_doc_access a JOIN officers o USING(officer_id) WHERE a.doc_id=? "
                "ORDER BY a.access_id", (dok[0]["doc_id"],))]
        return wynik
    finally:
        conn.close()


register(Tool(
    name="rejestr_niejawnych",
    description="Rejestr dokumentów niejawnych Twojej jednostki: sygnatura, tytuł, klauzula, daty, bez treści dokumentów. "
                "Bez argumentów: lista (filtry: szukaj, klauzula). Z sygnaturą (np. N-T-101/26, z listy) dodatkowo "
                "osoby z dostępem i termin ważności dostępu.",
    args_model=Args, fn=fn, target_table="classified_docs"))
