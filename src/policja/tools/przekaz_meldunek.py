"""przekaz_meldunek: lista zgłoszeń jednostki (odczyt, domyślnie) albo meldunek do KWP (wymaga potwierdzenia). Bez PESEL i telefonu."""
import datetime as dt
import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ..db import get_conn
from . import _szukaj as S
from .base import Ctx, Denied, Tool, register

TEL = re.compile(r"(?<!\d)(?:\+?48[\s-]?)?\d{3}[\s-]?\d{3}[\s-]?\d{3}(?!\d)")
PESEL = re.compile(r"(?<!\d)\d{11}(?!\d)")


class Args(BaseModel):
    akcja: Literal["lista", "wyslij"] = Field(
        "lista", description="lista = zgłoszenia Twojej jednostki (odczyt); wyslij = meldunek do KWP")
    szukaj: str | None = Field(None, description="lista: filtr po rodzaju zgłoszenia lub miejscu (np. wypadek, ulica)")
    report_id: int | None = Field(None, description="Numer zgłoszenia Twojej jednostki (z listy lub pokaz_zgloszenie)")
    event_type: Literal["wypadek_smiertelny", "zaginiecie_dziecka", "zdarzenie_szczegolne", "inne"] = Field(
        "inne", description="wyslij: rodzaj zdarzenia")
    summary: str | None = Field(None, max_length=500, description="wyslij: treść meldunku (co, gdzie, co zrobiono) "
                                                                  "bez PESEL i telefonu; domyślnie z danych zgłoszenia")

    @model_validator(mode="after")
    def _wyslij(self):
        if self.akcja == "wyslij" and self.report_id is None:
            raise ValueError("wyslij wymaga report_id")
        return self


def _zgloszenie(conn, ctx: Ctx, report_id: int):
    r = conn.execute("SELECT report_id, unit_id, category, location, priority, status, received_at, caller_phone "
                     "FROM reports WHERE report_id=?", (report_id,)).fetchone()
    if r is None:
        raise Denied(f"brak zgłoszenia {report_id}")
    if r["unit_id"] != ctx.unit_id:
        raise Denied("zgłoszenie należy do innej jednostki")
    return r


def _tresc(r, a: Args) -> str:
    return a.summary or (f"{r['category']}: {r['location']}. Zgłoszenie z {str(r['received_at'])[:16]}, "
                         f"priorytet {r['priority']}, status: {r['status']}.")


def check(ctx: Ctx, a: Args) -> None:
    if a.akcja != "wyslij":
        return
    conn = get_conn()
    try:
        r = _zgloszenie(conn, ctx, a.report_id)
    finally:
        conn.close()
    tresc = _tresc(r, a)
    if len(tresc.strip()) < 10:
        raise Denied("treść meldunku za krótka (min. 10 znaków)")
    tel = re.sub(r"\D", "", r["caller_phone"] or "")
    tel = tel[2:] if len(tel) == 11 and tel.startswith("48") else tel
    if PESEL.search(tresc):
        raise Denied("treść meldunku zawiera PESEL")
    if (tel and tel in re.sub(r"\D", "", tresc)) or TEL.search(tresc):
        raise Denied("treść meldunku zawiera numer telefonu")


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        if a.akcja == "lista":
            sql = ("SELECT r.report_id, r.received_at, r.category, r.location, r.priority, r.status, "
                   "(SELECT COUNT(*) FROM reports_to_kwp k WHERE k.report_id=r.report_id) AS meldunki_wyslane "
                   "FROM reports r WHERE r.unit_id=?")
            arg: list = [ctx.unit_id]
            if a.report_id is not None:
                sql += " AND r.report_id=?"
                arg.append(a.report_id)
            wiersze = [dict(r) for r in conn.execute(sql + " ORDER BY r.received_at DESC", arg)]
            if a.szukaj:
                q = S.norm(a.szukaj)
                wiersze = [w for w in wiersze if q in S.norm(w["category"]) or q in S.norm(w["location"])]
            return {"reports": wiersze[:S.MAX_WIERSZY], "total_found": len(wiersze)}
        r = _zgloszenie(conn, ctx, a.report_id)
        kid = conn.execute(
            "INSERT INTO reports_to_kwp(unit_id, report_id, sent_by_officer_id, event_type, summary, sent_at, "
            "acknowledged) VALUES (?,?,?,?,?,?,0)",
            (ctx.unit_id, a.report_id, ctx.officer_id, a.event_type, _tresc(r, a),
             dt.datetime.now().isoformat(timespec="seconds"))).lastrowid
        conn.commit()
        return {"kwp_report_id": kid, "report_id": a.report_id, "event_type": a.event_type}
    finally:
        conn.close()


register(Tool(
    name="przekaz_meldunek",
    description="Meldunek do dyżurnego KWP o zgłoszeniu z Twojej jednostki. akcja='lista' (domyślna): zgłoszenia "
                "jednostki (numer, rodzaj, miejsce, status, ile meldunków już wysłano); 'szukaj' filtruje po rodzaju "
                "lub miejscu. akcja='wyslij': podaj report_id i rodzaj zdarzenia (wypadek_smiertelny, "
                "zaginiecie_dziecka, zdarzenie_szczegolne, inne); treść uzupełni się z danych zgłoszenia, a własna "
                "nie może zawierać PESEL ani telefonu. Wysłanie wymaga potwierdzenia funkcjonariusza.",
    args_model=Args, fn=fn, check=check, irreversible=lambda a: a.akcja == "wyslij",
    target_table="reports_to_kwp"))
