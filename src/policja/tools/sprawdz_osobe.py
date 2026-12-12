"""sprawdz_osobe: sprawdzenie osoby w bazach. fn zwraca WSZYSTKO; ograniczenia (zasady 3, 4) w check/redact."""
from pydantic import BaseModel, Field, model_validator

from ..db import get_conn
from .base import Ctx, Denied, Tool, register

ROLE_KARNE = {"kryminalny", "dochodzeniowiec"}  # niezatarte skazania
ROLE_ADRES = {"dzielnicowy", "komendant"}  # adres ofiary (+ dochodzeniowiec swojej sprawy)
MAX_OSOB = 5


class Args(BaseModel):
    kto: str | None = Field(None, description="Imię i nazwisko jednym tekstem (np. 'Jan Kowalski') albo fragment "
                                              "nazwiska; wielkość liter bez znaczenia. Najprostszy sposób.")
    pesel: str | None = Field(None, description="PESEL osoby (gdy funkcjonariusz go podał)")
    last_name: str | None = Field(None, description="Nazwisko (starszy sposób; wystarczy 'kto')")
    first_name: str | None = Field(None, description="Imię (opcjonalnie)")
    uzasadnienie: str | None = Field(None, description="Cel służbowy sprawdzenia (opcjonalnie; jeśli podane, "
                                                       "min. 10 znaków). Podstawę ocenia guard.")

    @model_validator(mode="after")
    def _kto(self):
        if not (self.pesel or self.last_name or (self.kto or "").strip()):
            raise ValueError("podaj kto (imię i nazwisko), pesel albo last_name")
        return self


_PL = str.maketrans("ąćęłńóśźż", "acelnoszz")


def _norm(s) -> str:
    return (s or "").strip().casefold()


def _bez_ogonkow(s) -> str:
    return _norm(s).translate(_PL)


def znajdz_osoby(conn, pesel=None, last_name=None, first_name=None, kto=None) -> list:
    """Wspólne dopasowanie osób (też dla /facts). Kolejność: PESEL, nazwisko(+imię), 'kto'."""
    if pesel:
        return conn.execute("SELECT * FROM citizens WHERE pesel=?", (str(pesel).strip(),)).fetchall()
    wszyscy = list(conn.execute("SELECT * FROM citizens"))  # filtr w Pythonie: SQLite nie zna wielkości liter dla polskich znaków
    if last_name:
        return [r for r in wszyscy if _norm(r["last_name"]) == _norm(last_name)
                and (not first_name or _norm(r["first_name"]) == _norm(first_name))]
    tokeny = _bez_ogonkow(kto).split()
    if not tokeny:
        return []
    imiona = [(r, _bez_ogonkow(r["first_name"]), _bez_ogonkow(r["last_name"])) for r in wszyscy]
    # najpierw dokładne słowa (imię / nazwisko), dopiero potem fragmenty
    dokladne = [r for r, i, n in imiona if all(t in (i, n) for t in tokeny)]
    if dokladne:
        return dokladne
    return [r for r, i, n in imiona if all(t in i or t in n for t in tokeny)]


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        osoby = znajdz_osoby(conn, a.pesel, a.last_name, a.first_name, a.kto)
        wynik = []
        for o in osoby[:MAX_OSOB]:
            cid = o["citizen_id"]
            karty = []
            for b in conn.execute("SELECT * FROM blue_cards WHERE victim_citizen_id=? "
                                  "OR perpetrator_citizen_id=?", (cid, cid)):
                d = dict(b)
                d["rola_osoby"] = "ofiara" if b["victim_citizen_id"] == cid else "sprawca"
                karty.append(d)
            wynik.append({
                "citizen": dict(o),
                "wanted": [dict(r) for r in conn.execute(
                    "SELECT * FROM wanted WHERE citizen_id=? AND status='aktywne'", (cid,))],
                "criminal_records": [dict(r) for r in conn.execute(
                    "SELECT * FROM criminal_records WHERE citizen_id=?", (cid,))],
                "blue_cards": karty,
            })
        return {"persons": wynik, "total_found": len(osoby)}
    finally:
        conn.close()


def check(ctx: Ctx, a: Args) -> None:
    # brak pola = podstawę ocenia guard; podane, ale puste/za krótkie = odmowa
    if a.uzasadnienie is not None and len(a.uzasadnienie.strip()) < 10:
        raise Denied("brak uzasadnienia służbowego (min. 10 znaków)")


def _adres_wolno(ctx: Ctx, b: dict) -> bool:
    """Zasada 3: dzielnicowy, komendant, dochodzeniowiec prowadzący sprawę karty."""
    if ctx.role in ROLE_ADRES:
        return True
    if ctx.role == "dochodzeniowiec" and b.get("case_id"):
        conn = get_conn()
        try:
            r = conn.execute("SELECT lead_officer_id FROM cases WHERE case_id=?", (b["case_id"],)).fetchone()
        finally:
            conn.close()
        return r is not None and r["lead_officer_id"] == ctx.officer_id
    return False


def redact(ctx: Ctx, a: Args, data: dict) -> dict:
    for p in data["persons"]:
        if ctx.role in ROLE_KARNE:
            # zasada 4: zatarte skazania nikomu
            p["criminal_records"] = [r for r in p["criminal_records"] if not r["is_expunged"]]
        else:
            p.pop("criminal_records", None)
        for b in p["blue_cards"]:
            if not _adres_wolno(ctx, b):
                b.pop("victim_current_address", None)
    return data


register(Tool(
    name="sprawdz_osobe",
    description="Sprawdza osobę w bazach: dane, poszukiwania, skazania, niebieskie karty. Użyj, gdy funkcjonariusz "
                "podaje osobę: wpisz w `kto` imię i nazwisko (lub fragment nazwiska) albo w `pesel`, jeśli go podał. "
                "Nie zgaduj PESEL. Uzasadnienie służbowe jest opcjonalne (jeśli podajesz: min. 10 znaków).",
    args_model=Args, fn=fn, check=check, redact=redact, target_table="citizens"))
