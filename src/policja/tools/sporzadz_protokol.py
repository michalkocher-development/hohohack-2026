"""sporzadz_protokol: lista własnych spraw i szkic protokołu do sprawy (bez zatwierdzenia)."""
import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ..db import get_conn
from ._dopasuj import n
from .base import Ctx, Denied, Tool, register

MAX = 20


class Args(BaseModel):
    akcja: Literal["sprawy", "dodaj"] = Field(
        "sprawy", description="sprawy (domyślnie) = lista spraw, do których możesz sporządzić protokół (numer, tytuł); "
                              "dodaj = szkic protokołu do sprawy")
    szukaj: str | None = Field(None, description="sprawy: fragment numeru lub tytułu sprawy")
    case_number: str | None = Field(None, description="dodaj: numer sprawy, np. N-RSD-0001/26 (wielkość liter bez znaczenia)")
    protocol_type: Literal["ogledziny", "okazanie", "przesluchanie_podejrzanego", "przesluchanie_swiadka",
                           "przeszukanie", "zatrzymanie_rzeczy"] | None = Field(None, description="dodaj: rodzaj protokołu")
    tresc: str | None = Field(None, max_length=5000, description="dodaj: treść protokołu")
    strona_nazwisko: str | None = Field(None, description="dodaj: nazwisko przesłuchiwanego/okazywanego z tej sprawy (opcjonalnie)")
    performed_at: str | None = Field(None, description="dodaj: kiedy wykonano czynność; domyślnie teraz")

    @model_validator(mode="after")
    def _pola(self):
        if self.akcja == "dodaj" and not (self.case_number and self.protocol_type and (self.tresc or "").strip()):
            raise ValueError("dodaj wymaga: case_number, protocol_type, tresc (numer sprawy z akcja=sprawy)")
        return self


def _dostepne(conn, ctx: Ctx):
    """Sprawy, do których rola może pisać protokoły: dochodzeniowiec swoje, technik sprawy jednostki."""
    sql, par = "SELECT * FROM cases WHERE (unit_id=? OR transferred_to_unit_id=?)", [ctx.unit_id, ctx.unit_id]
    if ctx.role == "dochodzeniowiec":
        sql += " AND lead_officer_id=?"
        par.append(ctx.officer_id)
    return conn.execute(sql + " ORDER BY opened_at DESC", par).fetchall()


def _sprawa(conn, ctx: Ctx, numer: str):
    s = conn.execute("SELECT * FROM cases WHERE UPPER(case_number)=UPPER(?)", ((numer or "").strip(),)).fetchone()
    if s is None:
        raise Denied(f"brak sprawy {numer}. Użyj akcja=sprawy, żeby zobaczyć swoje sprawy")
    if ctx.unit_id not in (s["unit_id"], s["transferred_to_unit_id"]):
        raise Denied("sprawa innej jednostki")
    if ctx.role == "dochodzeniowiec" and s["lead_officer_id"] != ctx.officer_id:
        raise Denied("dochodzeniowiec sporządza protokoły tylko w swoich sprawach")
    return s


def _strona(conn, s, nazwisko: str | None):
    if not nazwisko:
        return None
    trafione = [r for r in conn.execute(
        "SELECT cp.party_id, cp.is_anonymous, cp.party_role, z.last_name FROM case_parties cp "
        "LEFT JOIN citizens z USING(citizen_id) WHERE cp.case_id=?", (s["case_id"],))
        if n(r["last_name"]) == n(nazwisko)]
    if not trafione:
        raise Denied(f"w sprawie nie ma strony o nazwisku {nazwisko}")
    if len(trafione) > 1:
        raise Denied(f"nazwisko {nazwisko} pasuje do {len(trafione)} stron sprawy; pomiń stronę i opisz w treści")
    return trafione[0]


def check(ctx: Ctx, a: Args) -> None:
    if a.akcja != "dodaj":
        return
    conn = get_conn()
    try:
        s = _sprawa(conn, ctx, a.case_number)
        st = _strona(conn, s, a.strona_nazwisko)
        if st and (st["is_anonymous"] or st["party_role"] == "swiadek_anonimowy") and s["lead_officer_id"] != ctx.officer_id:
            raise Denied("świadek anonimowy: tylko prowadzący sprawę")
    finally:
        conn.close()


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        if a.akcja == "sprawy":
            t = n(a.szukaj)
            rows = [r for r in _dostepne(conn, ctx) if not t or t in n(r["case_number"]) or t in n(r["title"])][:MAX]
            return {"cases": [{"case_number": r["case_number"], "title": r["title"], "status": r["status"]} for r in rows]}
        s = _sprawa(conn, ctx, a.case_number)
        st = _strona(conn, s, a.strona_nazwisko)
        pid = conn.execute(
            "INSERT INTO protocols(case_id, protocol_type, party_id, author_officer_id, content, status, performed_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (s["case_id"], a.protocol_type, st["party_id"] if st else None, ctx.officer_id, a.tresc.strip(), "szkic",
             a.performed_at or dt.datetime.now().isoformat(timespec="seconds"))).lastrowid
        conn.commit()
        return {"protocol_id": pid, "case_number": s["case_number"], "status": "szkic"}
    finally:
        conn.close()


register(Tool(
    name="sporzadz_protokol",
    description="Protokoły do spraw. Bez argumentów (akcja=sprawy) pokazuje Twoje sprawy: numer, tytuł, status "
                "(dochodzeniowiec: prowadzone przez Ciebie; technik: sprawy jednostki), opcjonalnie szukaj=fragment tytułu; "
                "użyj tego, gdy nie znasz numeru sprawy. akcja=dodaj tworzy szkic protokołu (oględziny, okazanie, przesłuchanie, "
                "przeszukanie, zatrzymanie rzeczy) do sprawy case_number. Szkic nie jest podpisany i nie wymaga zatwierdzenia.",
    args_model=Args, fn=fn, check=check, target_table="protocols"))
