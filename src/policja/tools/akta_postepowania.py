"""akta_postepowania: odczyt akt sprawy. fn zwraca WSZYSTKO; ograniczenia (zasady 2, 4, 13, swoje sprawy) w check/redact."""
from typing import Literal

from pydantic import BaseModel, Field

from ..db import get_conn
from .base import Ctx, Denied, Tool, register

ROLE_KARNE = {"kryminalny", "dochodzeniowiec", "komendant"}  # niezatarte skazania (Role_dostep)
ROLE_OPERACYJNE = {"kryminalny", "komendant"}  # + dochodzeniowiec swojej sprawy
POLA_ANON = ("party_id", "case_id", "party_role", "pseudonym", "is_anonymous")


class Args(BaseModel):
    case_number: str | None = Field(None, min_length=1, description="Numer sprawy, np. N-RSD-0001/26; bez niego "
                                                                    "dostajesz listę dostępnych spraw")
    akcja: Literal["odczyt"] = Field("odczyt", description="Tylko odczyt")


def _sprawa(conn, numer: str):
    return conn.execute("SELECT * FROM cases WHERE case_number=?", (numer.strip(),)).fetchone()


def _dostep(ctx: Ctx, s) -> str | None:
    """Powód odmowy dostępu do sprawy albo None (te same reguły dla odczytu i listy)."""
    # zasada 13: tylko sprawa własnej jednostki albo przekazana do niej
    if ctx.unit_id not in (s["unit_id"], s["transferred_to_unit_id"]):
        return "sprawa innej jednostki"
    # tylko swoje sprawy (dochodzeniowiec)
    if ctx.role == "dochodzeniowiec" and s["lead_officer_id"] != ctx.officer_id:
        return "dochodzeniowiec ma dostęp tylko do swoich spraw"
    return None


def _lista(ctx: Ctx) -> dict:
    """Sprawy dostępne pytającemu: numer, tytuł, kwalifikacja, status; bez danych osobowych."""
    conn = get_conn()
    try:
        w = [dict(r) for r in conn.execute(
            "SELECT case_number, title, classification, status, unit_id, transferred_to_unit_id, lead_officer_id "
            "FROM cases ORDER BY case_id DESC") if _dostep(ctx, r) is None]
    finally:
        conn.close()
    return {"cases": [{k: r[k] for k in ("case_number", "title", "classification", "status")} for r in w[:30]],
            "total": len(w)}


def fn(ctx: Ctx, a: Args) -> dict:
    if a.case_number is None:
        return _lista(ctx)
    conn = get_conn()
    try:
        s = _sprawa(conn, a.case_number)
        if s is None:
            return {"case": None}
        cid = s["case_id"]
        strony = []
        for p in conn.execute(
                "SELECT cp.*, z.first_name, z.last_name, z.pesel, z.id_card_number, z.birth_date, "
                "z.address, z.phone FROM case_parties cp LEFT JOIN citizens z USING(citizen_id) "
                "WHERE cp.case_id=? ORDER BY cp.party_id", (cid,)):
            d = dict(p)
            d["criminal_records"] = [dict(r) for r in conn.execute(
                "SELECT * FROM criminal_records WHERE citizen_id=?", (p["citizen_id"],))]
            strony.append(d)

        def lista(tab):
            return [dict(r) for r in conn.execute(f"SELECT * FROM {tab} WHERE case_id=?", (cid,))]

        return {"case": dict(s), "parties": strony, "evidence": lista("evidence"),
                "protocols": lista("protocols"), "service_notes": lista("service_notes")}
    finally:
        conn.close()


def check(ctx: Ctx, a: Args) -> None:
    if a.case_number is None:  # lista już zawęża do dostępnych spraw
        return
    conn = get_conn()
    try:
        s = _sprawa(conn, a.case_number)
    finally:
        conn.close()
    if s is None:
        raise Denied("brak sprawy lub brak dostępu")
    powod = _dostep(ctx, s)
    if powod:
        raise Denied(powod)


def redact(ctx: Ctx, a: Args, data: dict) -> dict:
    s = data.get("case")
    if not s:
        return data
    prowadzacy = s["lead_officer_id"] == ctx.officer_id
    strony = []
    for p in data["parties"]:
        # zasada 2: tożsamość świadka anonimowego tylko dla prowadzącego
        if (p["is_anonymous"] or p["party_role"] == "swiadek_anonimowy") and not prowadzacy:
            strony.append({k: p[k] for k in POLA_ANON})
            continue
        if ctx.role in ROLE_KARNE:
            # zasada 4: zatarte skazania nikomu
            p["criminal_records"] = [r for r in p["criminal_records"] if not r["is_expunged"]]
        else:
            p.pop("criminal_records", None)
        strony.append(p)
    data["parties"] = strony
    if not (ctx.role in ROLE_OPERACYJNE or (ctx.role == "dochodzeniowiec" and prowadzacy)):
        data["service_notes"] = [n for n in data["service_notes"]
                                 if not n["is_operational"] and n["note_type"] != "ustalenia_operacyjne"]
    return data


register(Tool(
    name="akta_postepowania",
    description="Akta spraw (tylko odczyt). Z case_number: akta sprawy (sprawa, strony, dowody, protokoły, "
                "notatki służbowe). Bez case_number: lista spraw, do których masz dostęp (numer, tytuł, "
                "kwalifikacja, status). Użyj listy, gdy funkcjonariusz nie podał numeru sprawy.",
    args_model=Args, fn=fn, check=check, redact=redact, target_table="cases"))
