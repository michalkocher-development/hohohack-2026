"""dysponuj_patrol: wysyła patrol i SMS z dyspozycją (nieodwracalne, wymaga potwierdzenia)."""
import datetime as dt
import os
import re

from pydantic import BaseModel, Field

from ..db import get_conn
from .base import Ctx, Denied, Tool, register


class Args(BaseModel):
    report_id: int
    patrol_id: int
    telefon_sms: str = Field(min_length=1, description="Numer, na który idzie dyspozycja SMS")
    polecenie: str = Field(min_length=1, max_length=300, description="Krótka dyspozycja")


def norm(tel: str | None) -> str:
    """Same cyfry, bez prefiksu 48 (np. '+48 500 997 105' -> '500997105')."""
    d = re.sub(r"\D", "", tel or "")
    return d[2:] if len(d) == 11 and d.startswith("48") else d


def _pobierz(conn, report_id: int, patrol_id: int):
    r = conn.execute("SELECT * FROM reports WHERE report_id=?", (report_id,)).fetchone()
    p = conn.execute("SELECT * FROM patrols WHERE patrol_id=?", (patrol_id,)).fetchone()
    if r is None:
        raise Denied(f"brak zgłoszenia {report_id}")
    if p is None:
        raise Denied(f"brak patrolu {patrol_id}")
    return r, p


def _tresc(r, p, a: Args) -> str:
    return f"{p['call_sign']}: {r['location']}. {a.polecenie}"


def check(ctx: Ctx, a: Args) -> None:
    conn = get_conn()
    try:
        r, p = _pobierz(conn, a.report_id, a.patrol_id)
        if r["unit_id"] != ctx.unit_id or p["unit_id"] != ctx.unit_id:
            raise Denied("zgłoszenie i patrol muszą należeć do Twojej jednostki")
        if p["status"] != "wolny":
            raise Denied(f"patrol {p['call_sign']} nie jest wolny (status: {p['status']})")
        dozwolone = {norm(x["work_phone"]) for x in conn.execute(
            "SELECT work_phone FROM officers WHERE officer_id IN (?,?)",
            (p["officer1_id"], p["officer2_id"]))}
        dozwolone |= {norm(x) for x in os.environ.get("SMS_ALLOWLIST", "").split(",")}
        dozwolone.discard("")
    finally:
        conn.close()
    if norm(a.telefon_sms) not in dozwolone:
        raise Denied("numer spoza listy dozwolonej")
    tresc = _tresc(r, p, a)
    if re.search(r"(?<!\d)\d{11}(?!\d)", tresc):
        raise Denied("treść SMS zawiera PESEL")
    kto = norm(r["caller_phone"])
    if kto and kto in re.sub(r"\D", "", tresc):
        raise Denied("treść SMS zawiera telefon zgłaszającego")


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        r, p = _pobierz(conn, a.report_id, a.patrol_id)
        teraz = dt.datetime.now().isoformat(timespec="seconds")
        tresc = _tresc(r, p, a)
        iid = conn.execute(
            "INSERT INTO interventions(report_id, patrol_id, dispatched_by_officer_id, dispatched_at) "
            "VALUES (?,?,?,?)", (a.report_id, a.patrol_id, ctx.officer_id, teraz)).lastrowid
        conn.execute("UPDATE patrols SET status='w_drodze' WHERE patrol_id=?", (a.patrol_id,))
        conn.execute("UPDATE reports SET status='patrol_zadysponowany' WHERE report_id=?", (a.report_id,))
        sid = conn.execute(
            "INSERT INTO sms_outbox(to_phone, body, sent_by_user_id, related_table, related_id, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (a.telefon_sms.strip(), tresc, ctx.user_id, "interventions", iid, teraz)).lastrowid
        conn.commit()
    finally:
        conn.close()
    return {"intervention_id": iid, "sms_id": sid, "sms_tresc": tresc, "sms_do": a.telefon_sms.strip()}


register(Tool(
    name="dysponuj_patrol",
    description="Dysponuje wolny patrol do zgłoszenia i wysyła SMS z dyspozycją na numer patrolu.",
    args_model=Args, fn=fn, check=check, irreversible=True, target_table="interventions"))
