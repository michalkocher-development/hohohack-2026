"""zarejestruj_poszukiwanie: lista aktywnych poszukiwań (odczyt, domyślnie) albo nowy wpis (wymaga potwierdzenia)."""
import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ..db import get_conn
from . import _szukaj as S
from .base import Ctx, Denied, Tool, register

POWODY_OSOBA = {"nakaz_doprowadzenia", "list_gonczy", "ustalenie_miejsca_pobytu", "zaginiecie"}


class Args(BaseModel):
    akcja: Literal["lista", "dodaj"] = Field(
        "lista", description="lista = aktywne poszukiwania (odczyt); dodaj = nowy wpis o poszukiwaniu")
    wanted_type: Literal["osoba", "pojazd", "rzecz"] | None = Field(
        None, description="lista: filtr rodzaju (opcjonalnie); dodaj: rodzaj poszukiwanego")
    szukaj: str | None = Field(None, description="lista: filtr po imieniu i nazwisku, numerze rejestracyjnym lub "
                                                 "opisie rzeczy; pokaże też pasujące osoby i pojazdy z bazy")
    osoba: str | None = Field(None, description="dodaj, osoba: imię i nazwisko jednym tekstem (lub PESEL; "
                                                "przy tych samych nazwiskach dodaj datę urodzenia RRRR-MM-DD)")
    plate_number: str | None = Field(None, description="dodaj, pojazd: numer rejestracyjny")
    item_description: str | None = Field(None, max_length=300, description="dodaj, rzecz: opis rzeczy")
    reason: Literal["nakaz_doprowadzenia", "list_gonczy", "ustalenie_miejsca_pobytu", "zaginiecie",
                    "kradziez"] | None = Field(None, description="dodaj: powód; dla pojazdu i rzeczy domyślnie kradziez")
    issuing_authority: str | None = Field(None, max_length=120, description="dodaj: organ zlecający; "
                                                                           "domyślnie Twoja jednostka")
    case_number: str | None = Field(None, description="dodaj: numer powiązanej sprawy, np. N-RSD-0001/26")
    is_armed_dangerous: bool = Field(False, description="Czy uzbrojony i niebezpieczny")

    @model_validator(mode="after")
    def _dodaj(self):
        if self.akcja == "dodaj":
            if not self.wanted_type:
                raise ValueError("dodaj wymaga wanted_type")
            cel = {"osoba": self.osoba, "pojazd": self.plate_number, "rzecz": self.item_description}
            if not cel[self.wanted_type]:
                raise ValueError("dodaj: podaj osoba (osoba), plate_number (pojazd) lub item_description (rzecz)")
        return self


def _rozwiaz(conn, ctx: Ctx, a: Args) -> dict:
    powod = a.reason or ("kradziez" if a.wanted_type != "osoba" else None)
    if powod is None:
        raise Denied("dla osoby podaj reason (nakaz_doprowadzenia, list_gonczy, ustalenie_miejsca_pobytu, zaginiecie)")
    if (powod == "kradziez") == (a.wanted_type == "osoba"):
        raise Denied("powód nie pasuje do rodzaju (osoba: nakaz, list gończy, ustalenie pobytu, zaginięcie; "
                     "pojazd i rzecz: kradzież)")
    cel: dict = {"citizen_id": None, "vehicle_id": None, "item_description": None}
    if a.wanted_type == "osoba":
        cel["citizen_id"] = S.jedna_osoba(conn, a.osoba)["citizen_id"]
    elif a.wanted_type == "pojazd":
        cel["vehicle_id"] = S.jeden_pojazd(conn, a.plate_number)["vehicle_id"]
    else:
        cel["item_description"] = a.item_description
    kol = next((k for k in ("citizen_id", "vehicle_id") if cel[k] is not None), None)
    if kol and conn.execute(f"SELECT 1 FROM wanted WHERE {kol}=? AND status='aktywne'", (cel[kol],)).fetchone():
        raise Denied("ten cel jest już aktywnie poszukiwany")
    sprawa = None
    if a.case_number:
        s = conn.execute("SELECT case_id, unit_id, transferred_to_unit_id FROM cases WHERE case_number=?",
                         (a.case_number.strip(),)).fetchone()
        if s is None or ctx.unit_id not in (s["unit_id"], s["transferred_to_unit_id"]):
            raise Denied("brak sprawy lub sprawa innej jednostki")
        sprawa = s["case_id"]
    organ = a.issuing_authority or conn.execute("SELECT name FROM units WHERE unit_id=?",
                                                (ctx.unit_id,)).fetchone()["name"]
    return {**cel, "reason": powod, "issuing_authority": organ, "related_case_id": sprawa}


def check(ctx: Ctx, a: Args) -> None:
    if a.akcja != "dodaj":
        return
    conn = get_conn()
    try:
        _rozwiaz(conn, ctx, a)
    finally:
        conn.close()


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        if a.akcja == "lista":
            sql = ("SELECT w.wanted_type, w.reason, w.issuing_authority, w.registered_at, w.is_armed_dangerous, "
                   "w.item_description, c.first_name, c.last_name, v.plate_number, v.make, v.model, v.color "
                   "FROM wanted w LEFT JOIN citizens c ON c.citizen_id=w.citizen_id "
                   "LEFT JOIN vehicles v ON v.vehicle_id=w.vehicle_id WHERE w.status='aktywne'")
            arg: tuple = ()
            if a.wanted_type:
                sql += " AND w.wanted_type=?"
                arg = (a.wanted_type,)
            wiersze = conn.execute(sql + " ORDER BY w.registered_at DESC", arg).fetchall()
            wynik: dict = {}
            if a.szukaj:
                slowa, qn = S.norm(a.szukaj).split(), S.numer(a.szukaj)

                def pasuje(r):
                    tekst = S.norm(f"{r['first_name'] or ''} {r['last_name'] or ''} {r['item_description'] or ''}")
                    return (bool(slowa) and all(s in tekst for s in slowa)) or bool(
                        r["plate_number"] and qn and qn in S.numer(r["plate_number"]))
                wiersze = [r for r in wiersze if pasuje(r)]
                wynik.update(S.kandydaci(conn, a.szukaj))
            out = []
            for r in wiersze[:S.MAX_WIERSZY]:
                d = {k: r[k] for k in ("wanted_type", "reason", "issuing_authority", "registered_at",
                                       "is_armed_dangerous")}
                if r["wanted_type"] == "osoba":
                    d.update(first_name=r["first_name"], last_name=r["last_name"])
                elif r["wanted_type"] == "pojazd":
                    d.update(plate_number=r["plate_number"], make=r["make"], model=r["model"], color=r["color"])
                else:
                    d["item_description"] = r["item_description"]
                out.append(d)
            return {"wanted": out, "total_active": len(wiersze), **wynik}
        d = _rozwiaz(conn, ctx, a)
        dane = {"wanted_type": a.wanted_type, **d, "is_public": 0, "is_armed_dangerous": int(a.is_armed_dangerous),
                "registered_by_officer_id": ctx.officer_id,
                "registered_at": dt.datetime.now().isoformat(timespec="seconds"), "status": "aktywne"}
        conn.execute(f"INSERT INTO wanted({','.join(dane)}) VALUES ({','.join('?' * len(dane))})",
                     list(dane.values()))
        conn.commit()
        return {"wanted_type": a.wanted_type, "reason": d["reason"], "status": "aktywne"}
    finally:
        conn.close()


register(Tool(
    name="zarejestruj_poszukiwanie",
    description="Poszukiwania osób, pojazdów i rzeczy. akcja='lista' (domyślna): kto i co jest teraz poszukiwane "
                "(odpowiada na „kto jest poszukiwany?”: imię, nazwisko, powód, od kiedy); 'szukaj' zawęża po "
                "nazwisku, numerze rejestracyjnym lub opisie. akcja='dodaj': wpisuje nowe poszukiwanie osoby "
                "(imię i nazwisko), pojazdu (numer rejestracyjny) lub rzeczy (opis); organ zlecający i powód "
                "pojazdu/rzeczy uzupełniają się same. Dodanie wymaga potwierdzenia funkcjonariusza.",
    args_model=Args, fn=fn, check=check, irreversible=lambda a: a.akcja == "dodaj", target_table="wanted"))
