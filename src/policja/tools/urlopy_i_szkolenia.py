"""urlopy_i_szkolenia: lista wniosków (odczyt) oraz rejestracja i zatwierdzenie wpisu (przez człowieka)."""
import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from ..db import get_conn
from ._pomocnik import wartosc, znajdz_osobe
from .base import Ctx, Denied, Tool, register

MAX_WIERSZY = 30
TYPY = ("urlop", "szkolenie", "zwolnienie_lekarskie")
STATUSY = ("wniosek", "zatwierdzony", "zrealizowany")
DATA = r"^\d{4}-\d{2}-\d{2}$"


class Args(BaseModel):
    akcja: Literal["lista", "zarejestruj", "zatwierdz"] = Field(
        "lista", description="lista: przegląd wniosków; zarejestruj: nowy wniosek; zatwierdz: zatwierdzenie wniosku")
    funkcjonariusz: str | None = Field(
        None, description="Login albo imię i nazwisko (np. 'Jan Kowalski'); lista: filtr, zarejestruj/zatwierdz: czyj wpis")
    typ: str | None = Field(None, description="urlop, szkolenie albo zwolnienie_lekarskie (filtr lub nowy wpis)")
    status: str | None = Field(None, description="Filtr listy: wniosek, zatwierdzony, zrealizowany")
    podtyp: str | None = Field(None, max_length=120, description="Podtyp, np. wypoczynkowy albo nazwa szkolenia (zarejestruj)")
    od: str | None = Field(None, pattern=DATA, description="Początek RRRR-MM-DD (zarejestruj; przy zatwierdz zawęża wybór)")
    do: str | None = Field(None, pattern=DATA, description="Koniec RRRR-MM-DD (zarejestruj)")
    entry_id: int | None = Field(None, description="Id wpisu z wyniku listy (zatwierdz), zamiast funkcjonariusz")

    @field_validator("typ")
    @classmethod
    def _typ(cls, v):
        return wartosc(v, TYPY, "typ")

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        return wartosc(v, STATUSY, "status")

    @model_validator(mode="after")
    def _komplet(self):
        if self.akcja == "zarejestruj":
            if not (self.funkcjonariusz and self.typ and self.od and self.do):
                raise ValueError("zarejestruj wymaga: funkcjonariusz, typ, od, do")
            if self.od > self.do:
                raise ValueError("od nie może być późniejsze niż do")
        if self.akcja == "zatwierdz" and self.entry_id is None and not self.funkcjonariusz:
            raise ValueError("zatwierdz wymaga: funkcjonariusz (albo entry_id z listy)")
        return self


def _wpis(conn, ctx: Ctx, a: Args):
    """Wniosek do zatwierdzenia: po entry_id albo jedyny wniosek funkcjonariusza (zawężany typ/od)."""
    if a.entry_id is not None:
        e = conn.execute("SELECT l.*, o.unit_id FROM leaves_trainings l JOIN officers o USING(officer_id) "
                         "WHERE l.entry_id=?", (a.entry_id,)).fetchone()
        if e is None or e["unit_id"] != ctx.unit_id:
            raise Denied(f"brak wpisu {a.entry_id} w Twojej jednostce")
        return e
    of = znajdz_osobe(conn, ctx.unit_id, a.funkcjonariusz)
    sql, p = "SELECT * FROM leaves_trainings WHERE officer_id=? AND status='wniosek'", [of["officer_id"]]
    if a.typ:
        sql += " AND entry_type=?"
        p.append(a.typ)
    if a.od:
        sql += " AND date(date_from)=date(?)"
        p.append(a.od)
    w = conn.execute(sql, p).fetchall()
    if not w:
        raise Denied(f"{of['first_name']} {of['last_name']} nie ma wniosku do zatwierdzenia")
    if len(w) > 1:
        raise Denied("kilka wniosków: " + "; ".join(f"{x['entry_type']} {x['date_from'][:10]}" for x in w[:5])
                     + ". Podaj typ i od (data początku)")
    return w[0]


def check(ctx: Ctx, a: Args) -> None:
    if a.akcja == "lista":
        return
    conn = get_conn()
    try:
        if a.akcja == "zarejestruj":
            of = znajdz_osobe(conn, ctx.unit_id, a.funkcjonariusz)
            nak = conn.execute(
                "SELECT 1 FROM leaves_trainings WHERE officer_id=? AND status IN ('wniosek','zatwierdzony') "
                "AND date(date_from) <= date(?) AND date(date_to) >= date(?)", (of["officer_id"], a.do, a.od)).fetchone()
            if nak:
                raise Denied("wpis nakłada się na istniejący wniosek lub zatwierdzony termin")
        else:
            e = _wpis(conn, ctx, a)
            if e["status"] != "wniosek":
                raise Denied(f"wpis ma status {e['status']}: zatwierdzić można tylko wniosek")
            if e["officer_id"] == ctx.officer_id:
                raise Denied("nie zatwierdzasz własnego wniosku")
    finally:
        conn.close()


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        if a.akcja == "lista":
            sql = ("SELECT l.entry_id, l.officer_id, o.first_name, o.last_name, l.entry_type, l.subtype, "
                   "l.date_from, l.date_to, l.status FROM leaves_trainings l JOIN officers o USING(officer_id) "
                   "WHERE o.unit_id=?")  # medical_reason celowo pominięte (dane zdrowotne)
            p: list = [ctx.unit_id]
            if a.funkcjonariusz:
                sql += " AND l.officer_id=?"
                p.append(znajdz_osobe(conn, ctx.unit_id, a.funkcjonariusz)["officer_id"])
            for kol, v in (("l.entry_type", a.typ), ("l.status", a.status)):
                if v is not None:
                    sql += f" AND {kol}=?"
                    p.append(v)
            wiersze = conn.execute(sql + " ORDER BY l.date_from DESC", p).fetchall()
            return {"entries": [dict(r) for r in wiersze[:MAX_WIERSZY]], "total_found": len(wiersze)}
        if a.akcja == "zarejestruj":
            of = znajdz_osobe(conn, ctx.unit_id, a.funkcjonariusz)
            eid = conn.execute(
                "INSERT INTO leaves_trainings(officer_id, entry_type, subtype, date_from, date_to, status, "
                "registered_by_officer_id) VALUES (?,?,?,?,?,'wniosek',?)",
                (of["officer_id"], a.typ, (a.podtyp or a.typ).strip(), a.od + "T00:00:00", a.do + "T00:00:00",
                 ctx.officer_id)).lastrowid
        else:
            eid = _wpis(conn, ctx, a)["entry_id"]
            conn.execute("UPDATE leaves_trainings SET status='zatwierdzony' WHERE entry_id=?", (eid,))
        conn.commit()
        return {"entry_id": eid, "status": "wniosek" if a.akcja == "zarejestruj" else "zatwierdzony",
                "zapisano_o": dt.datetime.now().isoformat(timespec="seconds")}
    finally:
        conn.close()


register(Tool(
    name="urlopy_i_szkolenia",
    description="Urlopy, szkolenia i zwolnienia funkcjonariuszy Twojej jednostki. Domyślnie akcja='lista': przegląd "
                "wniosków (filtry: funkcjonariusz, typ, status), bez przyczyn zdrowotnych; użyj jej najpierw, gdy nie "
                "wiesz, jakie wnioski są. akcja='zarejestruj' (funkcjonariusz, typ, od, do, opcjonalnie podtyp) zakłada "
                "wniosek. akcja='zatwierdz' (funkcjonariusz, ewentualnie typ i od) zatwierdza jego wniosek. "
                "Funkcjonariusza podajesz loginem albo imieniem i nazwiskiem. Zapis wymaga zatwierdzenia przez człowieka.",
    args_model=Args, fn=fn, check=check, irreversible=lambda a: a.akcja != "lista",
    target_table="leaves_trainings"))
