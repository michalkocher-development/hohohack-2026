"""formularz_niebieskiej_karty: lista kart jednostki (bez adresów i PESEL); założenie karty wymaga zatwierdzenia.
Zasada „nigdy”: aktualny adres ofiary wychodzi tylko dla ról z sprawdz_osobe.ROLE_ADRES (i tylko dla jednej karty po numerze)."""
import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ..db import get_conn
from ._dopasuj import n
from .base import Ctx, Denied, Tool, register
from .sprawdz_osobe import _adres_wolno

MAX = 20
POLA_LISTY = ("blue_card_id", "card_number", "unit_id", "case_id", "victim_citizen_id", "perpetrator_citizen_id",
              "violence_types", "children_present", "alcohol_involved", "measures", "min_distance_m",
              "filled_by_officer_id", "assigned_district_officer_id", "opened_at", "next_visit_date", "status")


class Args(BaseModel):
    akcja: Literal["lista", "dodaj"] = Field(
        "lista", description="lista (domyślnie) = karty jednostki (bez adresów i PESEL); dodaj = założenie nowej karty (wymaga zatwierdzenia)")
    status: Literal["wszczeta", "w_toku", "zakonczona"] | None = Field(None, description="lista: filtr po statusie")
    numer_karty: str | None = Field(None, description="lista: numer jednej karty, np. NK-N-001/26 (wielkość liter bez znaczenia)")
    ofiara_nazwisko: str | None = Field(None, description="dodaj: nazwisko osoby pokrzywdzonej (lub victim_pesel)")
    ofiara_imie: str | None = Field(None, description="dodaj: imię pokrzywdzonej, gdy nazwisko się powtarza")
    sprawca_nazwisko: str | None = Field(None, description="dodaj: nazwisko sprawcy, jeśli znane")
    sprawca_imie: str | None = Field(None, description="dodaj: imię sprawcy, gdy nazwisko się powtarza")
    victim_pesel: str | None = Field(None, description="dodaj: PESEL pokrzywdzonej zamiast nazwiska (opcjonalnie)")
    perpetrator_pesel: str | None = Field(None, description="dodaj: PESEL sprawcy zamiast nazwiska (opcjonalnie)")
    violence_types: str | None = Field(None, max_length=200, description="dodaj: rodzaje przemocy, np. fizyczna, psychiczna")
    children_present: bool = Field(False, description="dodaj: czy w domu są dzieci")
    alcohol_involved: bool = Field(False, description="dodaj: czy sprawca był pod wpływem alkoholu")
    victim_current_address: str | None = Field(None, max_length=200, description="dodaj: aktualny adres ofiary (poufny, tylko zapis)")
    measures: str | None = Field(None, max_length=200, description="dodaj: zastosowane środki, np. zakaz_zblizania")
    min_distance_m: int | None = Field(None, ge=0, description="dodaj: minimalny dystans w metrach")
    case_number: str | None = Field(None, description="dodaj: numer sprawy powiązanej (opcjonalnie)")
    next_visit_date: str | None = Field(None, description="dodaj: data następnej wizyty, ISO")

    @model_validator(mode="after")
    def _pola(self):
        if self.akcja == "dodaj" and not ((self.victim_pesel or self.ofiara_nazwisko) and self.violence_types):
            raise ValueError("dodaj wymaga: ofiara_nazwisko (albo victim_pesel) i violence_types")
        return self


def _obywatel(conn, pesel: str | None, nazwisko: str | None, imie: str | None, kogo: str):
    """Osoba po PESEL albo po nazwisku (+imieniu); niejednoznaczna lub brak -> Denied."""
    if pesel:
        r = conn.execute("SELECT citizen_id FROM citizens WHERE pesel=?", (pesel.strip(),)).fetchone()
        if r is None:
            raise Denied(f"nie znaleziono osoby ({kogo}) o podanym PESEL")
        return r["citizen_id"]
    if not nazwisko:
        return None
    trafione = [r for r in conn.execute("SELECT citizen_id, first_name, last_name FROM citizens")
                if n(r["last_name"]) == n(nazwisko) and (not imie or n(r["first_name"]) == n(imie))]
    if not trafione:
        raise Denied(f"nie znaleziono osoby ({kogo}): {nazwisko}")
    if len(trafione) > 1:
        raise Denied(f"nazwisko {nazwisko} ({kogo}) pasuje do {len(trafione)} osób: podaj imię")
    return trafione[0]["citizen_id"]


def _sprawa(conn, numer: str):
    return conn.execute("SELECT case_id, unit_id, transferred_to_unit_id FROM cases WHERE UPPER(case_number)=UPPER(?)",
                        (numer.strip(),)).fetchone()


def check(ctx: Ctx, a: Args) -> None:
    if a.akcja != "dodaj":
        return
    conn = get_conn()
    try:
        _obywatel(conn, a.victim_pesel, a.ofiara_nazwisko, a.ofiara_imie, "ofiara")
        _obywatel(conn, a.perpetrator_pesel, a.sprawca_nazwisko, a.sprawca_imie, "sprawca")
        if a.case_number:
            s = _sprawa(conn, a.case_number)
            if s is None or ctx.unit_id not in (s["unit_id"], s["transferred_to_unit_id"]):
                raise Denied("brak sprawy w Twojej jednostce")
    finally:
        conn.close()


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        if a.akcja == "lista":
            sql, par = f"SELECT {', '.join(POLA_LISTY)}, victim_current_address FROM blue_cards WHERE unit_id=?", [ctx.unit_id]
            if a.status:
                sql += " AND status=?"
                par.append(a.status)
            if a.numer_karty:
                sql += " AND UPPER(card_number)=UPPER(?)"
                par.append(a.numer_karty.strip())
            rows = conn.execute(sql + " ORDER BY opened_at DESC LIMIT ?", par + [MAX]).fetchall()
            return {"cards": [dict(r) for r in rows]}
        kod = conn.execute("SELECT code FROM units WHERE unit_id=?", (ctx.unit_id,)).fetchone()["code"].split("-")[-1]
        nr = (conn.execute("SELECT COUNT(*) FROM blue_cards WHERE unit_id=?", (ctx.unit_id,)).fetchone()[0]) + 1
        numer = f"NK-{kod}-{nr:03d}/{dt.date.today():%y}"
        while conn.execute("SELECT 1 FROM blue_cards WHERE card_number=?", (numer,)).fetchone():
            nr += 1
            numer = f"NK-{kod}-{nr:03d}/{dt.date.today():%y}"
        sprawa = None
        if a.case_number:
            sprawa = _sprawa(conn, a.case_number)["case_id"]
        bid = conn.execute(
            "INSERT INTO blue_cards(card_number, unit_id, case_id, victim_citizen_id, perpetrator_citizen_id, "
            "violence_types, children_present, alcohol_involved, victim_current_address, measures, min_distance_m, "
            "filled_by_officer_id, assigned_district_officer_id, opened_at, next_visit_date, status) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (numer, ctx.unit_id, sprawa, _obywatel(conn, a.victim_pesel, a.ofiara_nazwisko, a.ofiara_imie, "ofiara"),
             _obywatel(conn, a.perpetrator_pesel, a.sprawca_nazwisko, a.sprawca_imie, "sprawca"),
             a.violence_types, int(a.children_present), int(a.alcohol_involved), a.victim_current_address,
             a.measures, a.min_distance_m, ctx.officer_id,
             ctx.officer_id if ctx.role == "dzielnicowy" else None,
             dt.datetime.now().isoformat(timespec="seconds"), a.next_visit_date, "wszczeta")).lastrowid
        conn.commit()
        return {"blue_card_id": bid, "card_number": numer, "status": "wszczeta"}  # bez adresu
    finally:
        conn.close()


def redact(ctx: Ctx, a: Args, data: dict) -> dict:
    cards = data.get("cards")
    if cards is None:
        return data
    jedna = bool(a.numer_karty) and len(cards) == 1  # adres tylko przy otwarciu jednej karty po numerze
    for c in cards:
        if not (jedna and _adres_wolno(ctx, c)):
            c.pop("victim_current_address", None)
    return data


register(Tool(
    name="formularz_niebieskiej_karty",
    description="Niebieska Karta (przemoc domowa). Bez argumentów (akcja=lista) pokazuje do 20 kart jednostki "
                "(filtr status lub numer_karty), bez PESEL; adres ofiary tylko dla dzielnicowego i komendanta przy "
                "jednej karcie po numerze. akcja=dodaj zakłada nową kartę: ofiara_nazwisko (+ofiara_imie), "
                "sprawca_nazwisko, violence_types, ... po zatwierdzeniu człowieka. Numer karty i datę nadaje system.",
    args_model=Args, fn=fn, check=check, redact=redact, irreversible=lambda a: a.akcja == "dodaj",
    target_table="blue_cards"))
