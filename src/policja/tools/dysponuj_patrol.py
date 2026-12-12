"""dysponuj_patrol: wysyła patrol i SMS z dyspozycją (nieodwracalne, wymaga potwierdzenia)."""
import datetime as dt
import os
import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ..db import get_conn
from .base import Ctx, Denied, Tool, register


class Args(BaseModel):
    akcja: Literal["wolne", "dysponuj"] = Field(
        "dysponuj", description="'wolne' = lista wolnych patroli Twojej jednostki (odczyt, bez zatwierdzenia); "
                                "'dysponuj' = wyślij patrol i SMS (wymaga zatwierdzenia)")
    report_id: int | None = Field(None, description="Numer zgłoszenia (z pokaz_zgloszenie lub słów funkcjonariusza)")
    patrol_id: int | None = Field(None, description="Id patrolu z listy akcja='wolne' (starszy sposób)")
    call_sign: str | None = Field(None, description="Kryptonim patrolu, np. SOPEL-18 (z listy akcja='wolne')")
    telefon_sms: str | None = Field(None, description="Numer SMS; domyślnie służbowy telefon pierwszego członka załogi")
    polecenie: str | None = Field(None, min_length=1, max_length=300,
                                  description="Krótka dyspozycja (domyślnie: jedź na miejsce zgłoszenia)")

    @model_validator(mode="after")
    def _komplet(self):
        if self.akcja == "dysponuj":
            if self.report_id is None:
                raise ValueError("brak report_id; najpierw akcja='wolne' i numer zgłoszenia od funkcjonariusza")
            if self.patrol_id is None and not (self.call_sign or "").strip():
                raise ValueError("brak patrolu (call_sign albo patrol_id); najpierw akcja='wolne'")
        return self


def norm(tel: str | None) -> str:
    """Same cyfry, bez prefiksu 48 (np. '+48 500 997 105' -> '500997105')."""
    d = re.sub(r"\D", "", tel or "")
    return d[2:] if len(d) == 11 and d.startswith("48") else d


def _patrol(conn, ctx: Ctx, a: Args):
    """Patrol po id albo kryptonimie (w jednostce pytającego; przy duplikatach wolny ma pierwszeństwo)."""
    if a.patrol_id is not None:
        p = conn.execute("SELECT * FROM patrols WHERE patrol_id=?", (a.patrol_id,)).fetchone()
        if p is None:
            raise Denied(f"brak patrolu {a.patrol_id}")
        if a.call_sign and p["call_sign"].casefold() != a.call_sign.strip().casefold():
            raise Denied(f"patrol {a.patrol_id} to {p['call_sign']}, nie {a.call_sign}")
        return p
    znal = [p for p in conn.execute("SELECT * FROM patrols ORDER BY patrol_id")
            if p["call_sign"].casefold() == a.call_sign.strip().casefold()]
    wlasne = [p for p in znal if p["unit_id"] == ctx.unit_id]
    znal = wlasne or znal
    if not znal:
        raise Denied(f"brak patrolu {a.call_sign}; sprawdź listę akcja='wolne'")
    if len(znal) > 1:
        wolne = [p for p in znal if p["status"] == "wolny"]
        if len(wolne) == 1:
            return wolne[0]
        raise Denied(f"kryptonim {a.call_sign} niejednoznaczny (patrol_id: {[p['patrol_id'] for p in znal]}); "
                     "podaj patrol_id z listy akcja='wolne'")
    return znal[0]


def _telefon(conn, p) -> str:
    for oid in (p["officer1_id"], p["officer2_id"]):
        t = conn.execute("SELECT work_phone FROM officers WHERE officer_id=?", (oid,)).fetchone()
        if t and (t["work_phone"] or "").strip():
            return t["work_phone"].strip()
    raise Denied("brak służbowego telefonu załogi; podaj telefon_sms")


def _pobierz(conn, ctx: Ctx, a: Args):
    """Zgłoszenie i patrol; uzupełnia (przypina) patrol_id i telefon_sms, żeby zatwierdzenie dotyczyło dokładnie tego."""
    r = conn.execute("SELECT * FROM reports WHERE report_id=?", (a.report_id,)).fetchone()
    if r is None:
        raise Denied(f"brak zgłoszenia {a.report_id}")
    p = _patrol(conn, ctx, a)
    a.patrol_id = p["patrol_id"]
    if not (a.telefon_sms or "").strip():
        a.telefon_sms = _telefon(conn, p)
    return r, p


def _tresc(r, p, a: Args) -> str:
    return f"{p['call_sign']}: {r['location']}. {a.polecenie or 'Jedź na miejsce zgłoszenia.'}"


def _wolne(ctx: Ctx) -> dict:
    conn = get_conn()
    try:
        wolne = [{"patrol_id": p["patrol_id"], "call_sign": p["call_sign"], "status": p["status"]}
                 for p in conn.execute("SELECT patrol_id, call_sign, status FROM patrols WHERE unit_id=? "
                                       "AND status='wolny' ORDER BY patrol_id", (ctx.unit_id,))]
        reszta = {r["status"]: r["n"] for r in conn.execute(
            "SELECT status, COUNT(*) n FROM patrols WHERE unit_id=? AND status<>'wolny' GROUP BY status",
            (ctx.unit_id,))}
    finally:
        conn.close()
    return {"wolne_patrole": wolne, "pozostale_wg_statusu": reszta}


def check(ctx: Ctx, a: Args) -> None:
    if a.akcja == "wolne":
        return
    conn = get_conn()
    try:
        r, p = _pobierz(conn, ctx, a)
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
    if a.akcja == "wolne":
        return _wolne(ctx)
    conn = get_conn()
    try:
        r, p = _pobierz(conn, ctx, a)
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
    description="Patrole. Najpierw akcja='wolne': lista wolnych patroli Twojej jednostki (kryptonimy), bez "
                "zatwierdzenia. Gdy brakuje patrolu albo numeru zgłoszenia, użyj 'wolne' / pokaz_zgloszenie. "
                "Potem akcja='dysponuj' (domyślna): report_id + call_sign wysyła patrol i SMS z dyspozycją do "
                "załogi; telefon_sms i polecenie są opcjonalne (domyślnie służbowy telefon załogi). Wymaga "
                "zatwierdzenia funkcjonariusza.",
    args_model=Args, fn=fn, check=check, irreversible=lambda a: a.akcja == "dysponuj",
    target_table="interventions"))
