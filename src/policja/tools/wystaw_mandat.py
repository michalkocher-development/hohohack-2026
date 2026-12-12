"""wystaw_mandat: szukaj (odczyt: osoby, pojazdy, taryfikator) albo wystaw (nieodwracalne, wymaga potwierdzenia)."""
import datetime as dt
import random
from typing import Literal

from pydantic import BaseModel, Field

from ..db import get_conn
from . import _szukaj as S
from .base import Ctx, Denied, Tool, register

MIN_KWOTA, MAX_KWOTA, MAX_PUNKTY = 50, 3000, 15


class Args(BaseModel):
    akcja: Literal["szukaj", "wystaw"] = Field(
        "szukaj", description="szukaj = znajdź osobę/pojazd i pokaż taryfikator (odczyt); wystaw = wystaw mandat")
    osoba: str | None = Field(None, description="Ukarany: imię i nazwisko jednym tekstem (lub PESEL). "
                                                "Przy kilku tych samych nazwiskach dodaj datę urodzenia RRRR-MM-DD")
    plate_number: str | None = Field(None, description="Numer rejestracyjny pojazdu (jeśli dotyczy)")
    offense: str | None = Field(None, max_length=150, description="Wykroczenie, np. brak zapiętych pasów "
                                                                  "(szukaj podpowie pozycje taryfikatora)")
    legal_basis: str | None = Field(None, max_length=60, description="Podstawa prawna; domyślnie z taryfikatora")
    amount_pln: int | None = Field(None, description=f"Kwota w zł ({MIN_KWOTA}-{MAX_KWOTA}); domyślnie z taryfikatora")
    points: int | None = Field(None, description=f"Punkty karne (0-{MAX_PUNKTY}); domyślnie z taryfikatora")
    location: str | None = Field(None, max_length=150, description="Miejsce wykroczenia; domyślnie miasto jednostki")


def _taryfikator(conn) -> list[dict]:
    wiersze = conn.execute(
        "SELECT f.offense, f.legal_basis, f.amount_pln, MAX(t.points) AS points FROM fines f "
        "LEFT JOIN traffic_violations t ON t.fine_id=f.fine_id WHERE f.vehicle_id IS NOT NULL "
        "GROUP BY f.offense, f.legal_basis, f.amount_pln ORDER BY f.offense").fetchall()
    return [{"offense": r["offense"], "legal_basis": r["legal_basis"], "amount_pln": r["amount_pln"],
             "points": r["points"] or 0} for r in wiersze]


def _rozwiaz(conn, ctx: Ctx, a: Args) -> dict:
    """Składa komplet danych mandatu albo rzuca Denied."""
    if not a.osoba:
        raise Denied("podaj osobę (imię i nazwisko)")
    if not a.offense:
        raise Denied("podaj wykroczenie (akcja='szukaj' pokaże taryfikator)")
    osoba = S.jedna_osoba(conn, a.osoba)
    pojazd = S.jeden_pojazd(conn, a.plate_number) if a.plate_number else None
    wzor = next((t for t in _taryfikator(conn)
                 if S.norm(t["offense"]) in S.norm(a.offense) or S.norm(a.offense) in S.norm(t["offense"])), None)
    podstawa = a.legal_basis or (wzor and wzor["legal_basis"])
    kwota = a.amount_pln if a.amount_pln is not None else (wzor and wzor["amount_pln"])
    punkty = a.points if a.points is not None else (wzor["points"] if wzor else 0)
    if not podstawa or kwota is None:
        raise Denied("brak wykroczenia w taryfikatorze: podaj legal_basis i amount_pln")
    if not MIN_KWOTA <= kwota <= MAX_KWOTA:
        raise Denied(f"kwota mandatu poza zakresem {MIN_KWOTA}-{MAX_KWOTA} zł")
    if not 0 <= punkty <= MAX_PUNKTY:
        raise Denied(f"punkty karne poza zakresem 0-{MAX_PUNKTY}")
    jednostka = conn.execute("SELECT city FROM units WHERE unit_id=?", (ctx.unit_id,)).fetchone()
    if jednostka is None:
        raise Denied("nieznana jednostka")
    return {"citizen_id": osoba["citizen_id"], "vehicle_id": pojazd["vehicle_id"] if pojazd else None,
            "offense": a.offense.strip(), "legal_basis": podstawa, "amount_pln": kwota, "points": punkty,
            "location": a.location or jednostka["city"]}


def check(ctx: Ctx, a: Args) -> None:
    if a.akcja != "wystaw":
        return
    conn = get_conn()
    try:
        _rozwiaz(conn, ctx, a)
    finally:
        conn.close()


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        if a.akcja == "szukaj":
            wynik = S.kandydaci(conn, a.osoba or "") if a.osoba else {"persons": [], "vehicles": []}
            if a.plate_number:
                wynik["vehicles"] = S.kandydaci(conn, a.plate_number)["vehicles"]
            wynik["tariff"] = [t for t in _taryfikator(conn)
                               if not a.offense or S.norm(a.offense) in S.norm(t["offense"])][:S.MAX_WIERSZY]
            return wynik
        d = _rozwiaz(conn, ctx, a)
        teraz = dt.datetime.now().replace(microsecond=0)
        litera = "N" if ctx.unit_id == 1 else "S"
        while True:
            numer = f"MK-{litera}-{random.randint(0, 999999):06d}"
            if conn.execute("SELECT 1 FROM fines WHERE fine_number=?", (numer,)).fetchone() is None:
                break
        fid = conn.execute(
            "INSERT INTO fines(fine_number, citizen_id, vehicle_id, issued_by_officer_id, offense, legal_basis, "
            "amount_pln, issued_at, location, payment_status) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (numer, d["citizen_id"], d["vehicle_id"], ctx.officer_id, d["offense"], d["legal_basis"],
             d["amount_pln"], teraz.isoformat(), d["location"], "nieoplacony")).lastrowid
        if d["points"]:
            conn.execute(
                "INSERT INTO traffic_violations(citizen_id, fine_id, violation, points, violation_date, "
                "points_expire_on, is_active) VALUES (?,?,?,?,?,?,1)",
                (d["citizen_id"], fid, d["offense"], d["points"], teraz.date().isoformat() + "T00:00:00",
                 (teraz.replace(year=teraz.year + 1, day=min(teraz.day, 28))).date().isoformat() + "T00:00:00"))
        conn.commit()
        return {"fine_number": numer, "offense": d["offense"], "amount_pln": d["amount_pln"], "points": d["points"]}
    finally:
        conn.close()


register(Tool(
    name="wystaw_mandat",
    description="Mandat karny. Najpierw akcja='szukaj' (domyślna): podaj osobę (imię i nazwisko) i/lub numer "
                "rejestracyjny, a dostaniesz pasujące osoby, pojazdy i taryfikator (wykroczenie, podstawa, kwota, "
                "punkty). Potem akcja='wystaw': osoba, wykroczenie (kwota, podstawa i punkty uzupełnią się z "
                "taryfikatora), opcjonalnie pojazd i miejsce. Wystawienie wymaga potwierdzenia funkcjonariusza.",
    args_model=Args, fn=fn, check=check, irreversible=lambda a: a.akcja == "wystaw", target_table="fines"))
