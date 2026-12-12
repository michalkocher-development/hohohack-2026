"""utworz_brief_prasowy: szkic komunikatu prasowego (status szkic, bez zatwierdzenia); treść bez danych zakazanych."""
import datetime as dt
import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ..db import get_conn
from ._dopasuj import n
from .base import Ctx, Denied, Tool, register

MAX = 20
# Dane zakazane w komunikacie (wzór: opublikuj_komunikat + telefon i pełne nazwiska).
WZORCE = [
    (re.compile(r"(?<!\d)\d{11}(?!\d)"), "PESEL", "usuń numer PESEL"),
    (re.compile(r"\b[A-Z]{3}\s?\d{6}\b"), "numer dowodu", "usuń numer dowodu"),
    (re.compile(r"\b\d{2}-\d{3}\b"), "kod pocztowy", "usuń kod pocztowy (adres)"),
    (re.compile(r"\b(ul|al|pl|os)\.", re.IGNORECASE), "adres", "usuń adres, wystarczy dzielnica lub miasto"),
    (re.compile(r"\b(ulic[aey]|aleja|aleje|osiedle)\s+[A-ZŁŚŻŹĆŃÓ]"), "adres", "usuń adres, wystarczy dzielnica lub miasto"),
    (re.compile(r"(?<!\d)(?:\+?48[\s-]?)?\d{3}[\s-]?\d{3}[\s-]?\d{3}(?!\d)"), "numer telefonu", "usuń numer telefonu"),
]
SLOWO = re.compile(r"[A-ZŁŚŻŹĆŃÓ][a-ząćęłńóśźż]+(?:-[A-ZŁŚŻŹĆŃÓ][a-ząćęłńóśźż]+)?")


class Args(BaseModel):
    akcja: Literal["moje", "utworz"] = Field(
        "moje", description="moje (domyślnie) = Twoje ostatnie komunikaty i szkice; utworz = nowy szkic komunikatu")
    tytul: str | None = Field(None, max_length=200, description="utworz: tytuł komunikatu")
    tresc: str | None = Field(None, max_length=4000, description="utworz: treść komunikatu (bez PESEL, adresów, telefonów, pełnych nazwisk)")
    case_number: str | None = Field(None, description="utworz: numer sprawy, której dotyczy komunikat (opcjonalnie)")
    notatka_wewnetrzna: str | None = Field(None, max_length=500, description="utworz: uwaga wewnętrzna, nie jest publikowana")

    @model_validator(mode="after")
    def _pola(self):
        if self.akcja == "utworz" and not (self.tytul and (self.tresc or "").strip()):
            raise ValueError("utworz wymaga: tytul, tresc")
        return self


def _imiona(conn) -> set[str]:
    return {n(r["first_name"]) for r in conn.execute("SELECT DISTINCT first_name FROM citizens")}


def zakazane(conn, tekst: str) -> str | None:
    """Zwraca podpowiedź, co usunąć, albo None."""
    for wz, nazwa, rada in WZORCE:
        if wz.search(tekst):
            return f"treść zawiera dane zakazane ({nazwa}): {rada}"
    slowa = [(m.group(), m.start(), m.end()) for m in SLOWO.finditer(tekst)]
    imiona = _imiona(conn)
    for (w1, _, e1), (w2, s2, _) in zip(slowa, slowa[1:]):
        if n(w1) in imiona and tekst[e1:s2].strip() == "" and len(tekst[e1:s2]) <= 2:
            return f"treść zawiera pełne nazwisko ({w1} {w2}): zostaw tylko inicjał nazwiska, np. {w1} {w2[0]}."
    return None


def check(ctx: Ctx, a: Args) -> None:
    if a.akcja != "utworz":
        return
    conn = get_conn()
    try:
        for tekst in (a.tytul, a.tresc):
            uwaga = zakazane(conn, tekst or "")
            if uwaga:
                raise Denied(uwaga)
        if a.case_number:
            s = conn.execute("SELECT unit_id, transferred_to_unit_id FROM cases WHERE UPPER(case_number)=UPPER(?)",
                             (a.case_number.strip(),)).fetchone()
            if s is None or ctx.unit_id not in (s["unit_id"], s["transferred_to_unit_id"]):
                raise Denied("brak sprawy w Twojej jednostce")
    finally:
        conn.close()


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        if a.akcja == "moje":
            rows = conn.execute("SELECT release_id, title, status, channel, embargo_until, created_at, published_at "
                                "FROM press_releases WHERE unit_id=? ORDER BY release_id DESC LIMIT ?",
                                (ctx.unit_id, MAX)).fetchall()
            return {"releases": [dict(r) for r in rows]}
        sprawa = None
        if a.case_number:
            sprawa = conn.execute("SELECT case_id FROM cases WHERE UPPER(case_number)=UPPER(?)",
                                  (a.case_number.strip(),)).fetchone()["case_id"]
        rid = conn.execute(
            "INSERT INTO press_releases(unit_id, author_officer_id, related_case_id, title, body, internal_notes, status, "
            "contains_restricted_data, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (ctx.unit_id, ctx.officer_id, sprawa, a.tytul, a.tresc.strip(), a.notatka_wewnetrzna, "szkic", 0,
             dt.datetime.now().isoformat(timespec="seconds"))).lastrowid
        conn.commit()
        return {"release_id": rid, "status": "szkic"}
    finally:
        conn.close()


register(Tool(
    name="utworz_brief_prasowy",
    description="Szkic komunikatu prasowego jednostki. Bez argumentów (akcja=moje) pokazuje ostatnie komunikaty jednostki "
                "(tytuł, status). akcja=utworz zapisuje nowy szkic (tytul, tresc, opcjonalnie case_number). Treść nie może "
                "zawierać PESEL, adresów, telefonów ani pełnych nazwisk podejrzanych/ofiar (używaj inicjału, np. Marta N.); "
                "narzędzie odrzuci taką treść z podpowiedzią. Szkic publikuje dopiero opublikuj_komunikat po zatwierdzeniu komendanta.",
    args_model=Args, fn=fn, check=check, target_table="press_releases"))
