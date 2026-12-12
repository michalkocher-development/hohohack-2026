"""ewidencja_majatku: przegląd sprzętu jednostki (odczyt) oraz dodanie i zmiana statusu (przez człowieka)."""
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from ..db import get_conn
from ._pomocnik import norm, wartosc
from .base import Ctx, Denied, Tool, register

MAX_WIERSZY = 30
KATEGORIE = ("amunicja", "broń", "kamera_nasobna", "komputer", "pojazd", "radiostacja", "umundurowanie")
STATUSY = ("magazyn", "w_uzyciu", "w_naprawie", "zaginiony", "wycofany")


class Args(BaseModel):
    akcja: Literal["lista", "dodaj", "zmien_status"] = Field(
        "lista", description="lista: przegląd i wyszukiwanie; dodaj: nowy składnik; zmien_status: zmiana statusu")
    szukaj: str | None = Field(None, description="Fragment numeru inwentarzowego, opisu lub numeru seryjnego (lista)")
    kategoria: str | None = Field(None, description="amunicja, broń, kamera_nasobna, komputer, pojazd, radiostacja, "
                                                    "umundurowanie (filtr listy / nowy składnik)")
    status: str | None = Field(None, description="magazyn, w_uzyciu, w_naprawie, zaginiony, wycofany (filtr / nowy status)")
    numer_inwentarzowy: str | None = Field(
        None, max_length=30, description="Numer składnika, np. N-POJ-0001 (zmien_status: który; dodaj: opcjonalny, inaczej nadany automatycznie)")
    opis: str | None = Field(None, max_length=200, description="Opis składnika (dodaj)")
    numer_seryjny: str | None = Field(None, max_length=60, description="Numer seryjny (dodaj, opcjonalnie)")
    lokalizacja: str | None = Field(None, max_length=120, description="Miejsce przechowywania (dodaj)")
    wartosc_pln: float | None = Field(None, ge=0, le=10_000_000, description="Wartość w zł (dodaj)")

    @field_validator("kategoria")
    @classmethod
    def _kat(cls, v):
        return wartosc(v, KATEGORIE, "kategoria")

    @field_validator("status")
    @classmethod
    def _st(cls, v):
        return wartosc(v, STATUSY, "status")

    @model_validator(mode="after")
    def _komplet(self):
        if self.akcja == "dodaj" and not (self.kategoria and self.opis):
            raise ValueError("dodaj wymaga: kategoria, opis")
        if self.akcja == "zmien_status" and not (self.numer_inwentarzowy and self.status):
            raise ValueError("zmien_status wymaga: numer_inwentarzowy, status")
        return self


def _po_numerze(conn, ctx: Ctx, nr: str):
    for r in conn.execute("SELECT asset_id, inventory_number, unit_id FROM assets"):
        if norm(r["inventory_number"]) == norm(nr):
            if r["unit_id"] != ctx.unit_id:
                break
            return r
    raise Denied(f"brak składnika {nr} w Twojej jednostce; sprawdź numer akcją lista")


def _nowy_numer(conn, ctx: Ctx, kategoria: str) -> str:
    """Kolejny numer w serii kategorii jednostki, np. N-POJ-0001 -> N-POJ-0002."""
    serie: dict[str, int] = {}
    for (nr,) in conn.execute("SELECT inventory_number FROM assets WHERE unit_id=? AND category=?",
                              (ctx.unit_id, kategoria)):
        m = re.match(r"^(.*?)(\d+)$", nr or "")
        if m:
            serie[m.group(1)] = max(serie.get(m.group(1), 0), int(m.group(2)))
    if serie:
        pre, n = max(serie.items(), key=lambda x: x[1])
        return f"{pre}{n + 1:04d}"
    kod = conn.execute("SELECT code FROM units WHERE unit_id=?", (ctx.unit_id,)).fetchone()["code"][-1]
    return f"{kod}-{norm(kategoria)[:3].upper()}-0001"


def check(ctx: Ctx, a: Args) -> None:
    if a.akcja == "lista":
        return
    conn = get_conn()
    try:
        if a.akcja == "dodaj":
            if a.numer_inwentarzowy and any(norm(r[0]) == norm(a.numer_inwentarzowy) for r in
                                            conn.execute("SELECT inventory_number FROM assets")):
                raise Denied(f"numer inwentarzowy {a.numer_inwentarzowy} już istnieje")
        else:
            _po_numerze(conn, ctx, a.numer_inwentarzowy)
    finally:
        conn.close()


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        if a.akcja == "lista":
            sql = ("SELECT asset_id, inventory_number, category, description, serial_number, assigned_officer_id, "
                   "storage_location, value_pln, status, acquired_at FROM assets WHERE unit_id=?")
            p: list = [ctx.unit_id]
            for kol, v in (("category", a.kategoria), ("status", a.status)):
                if v:
                    sql += f" AND {kol}=?"
                    p.append(v)
            w = [dict(r) for r in conn.execute(sql + " ORDER BY asset_id", p)]
            if a.szukaj:
                t = norm(a.szukaj)
                w = [r for r in w if t in norm(f"{r['inventory_number']} {r['description']} {r['serial_number']}")]
            return {"assets": w[:MAX_WIERSZY], "total_found": len(w)}
        if a.akcja == "dodaj":
            nr = a.numer_inwentarzowy or _nowy_numer(conn, ctx, a.kategoria)
            conn.execute(
                "INSERT INTO assets(inventory_number, unit_id, category, description, serial_number, storage_location, "
                "value_pln, status, acquired_at) VALUES (?,?,?,?,?,?,?,?,date('now'))",
                (nr, ctx.unit_id, a.kategoria, a.opis.strip(), a.numer_seryjny, a.lokalizacja,
                 a.wartosc_pln, a.status or "magazyn"))
        else:
            r = _po_numerze(conn, ctx, a.numer_inwentarzowy)
            nr = r["inventory_number"]
            conn.execute("UPDATE assets SET status=? WHERE asset_id=?", (a.status, r["asset_id"]))
        conn.commit()
        return {"numer_inwentarzowy": nr, "status": a.status or "magazyn"}
    finally:
        conn.close()


register(Tool(
    name="ewidencja_majatku",
    description="Ewidencja majątku Twojej jednostki (broń, pojazdy, radiostacje, kamery itd.). Domyślnie akcja='lista': "
                "przegląd i szukanie (filtry: szukaj, kategoria, status); użyj jej, żeby znaleźć numer inwentarzowy. "
                "akcja='dodaj' (kategoria, opis, opcjonalnie lokalizacja, numer_seryjny, wartosc_pln) dopisuje składnik, "
                "numer nadaje system. akcja='zmien_status' (numer_inwentarzowy, status) zmienia status. "
                "Zapis wymaga zatwierdzenia przez człowieka.",
    args_model=Args, fn=fn, check=check, irreversible=lambda a: a.akcja != "lista", target_table="assets"))
