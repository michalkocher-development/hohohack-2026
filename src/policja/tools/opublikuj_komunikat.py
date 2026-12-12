"""opublikuj_komunikat: publikacja komunikatu prasowego. Nieodwracalna: zatwierdza komendant z tej samej jednostki."""
import datetime as dt
import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ..db import get_conn
from .base import Ctx, Denied, Tool, register

KANALY = ("strona", "BIP", "strona+BIP")
PUBLIKOWALNE = ("do_zatwierdzenia", "zatwierdzony")

# Dane zakazane (zasady 11, 12): PESEL, numer dowodu, adres, kod pocztowy.
WZORCE = [
    (re.compile(r"\b\d{11}\b"), "PESEL"),
    (re.compile(r"\b[A-Z]{3}\s?\d{6}\b"), "numer dowodu"),
    (re.compile(r"\b\d{2}-\d{3}\b"), "kod pocztowy"),
    (re.compile(r"\b(ul|al|pl)\.", re.IGNORECASE), "adres"),
]


class Args(BaseModel):
    akcja: Literal["publikuj", "lista"] = Field(
        "publikuj", description="'lista' = komunikaty Twojej jednostki (odczyt, bez zatwierdzenia); "
                                "'publikuj' = publikacja (wymaga zatwierdzenia komendanta)")
    release_id: int | None = Field(None, description="Id komunikatu (starszy sposób; wystarczy tytul)")
    tytul: str | None = Field(None, description="Fragment tytułu komunikatu (bez wielkości liter); przy 'lista' filtr")
    kanal: str = Field("strona", description="Kanał publikacji: strona, BIP albo strona+BIP (domyślnie strona)")

    @model_validator(mode="after")
    def _komplet(self):
        if self.akcja == "publikuj" and self.release_id is None and not (self.tytul or "").strip():
            raise ValueError("podaj tytul (fragment) albo release_id; listę komunikatów da akcja='lista'")
        return self


def _wiersz(release_id: int):
    conn = get_conn()
    try:
        return conn.execute("SELECT * FROM press_releases WHERE release_id=?", (release_id,)).fetchone()
    finally:
        conn.close()


def _rozwiaz(ctx: Ctx, a: Args):
    """Komunikat po id albo fragmencie tytułu (w jednostce pytającego). Przypina release_id w argumentach."""
    if a.release_id is None:
        fr = a.tytul.strip().casefold()
        conn = get_conn()
        try:
            wlasne = [r for r in conn.execute("SELECT * FROM press_releases WHERE unit_id=? ORDER BY release_id",
                                              (ctx.unit_id,)) if fr in (r["title"] or "").casefold()]
        finally:
            conn.close()
        if not wlasne:
            raise Denied(f"brak komunikatu o tytule z „{a.tytul}”; sprawdź akcja='lista'")
        dokladne = [r for r in wlasne if (r["title"] or "").strip().casefold() == fr]
        kand = dokladne or wlasne
        if len(kand) > 1:  # duplikaty tytułów: bierz jedyny do publikacji
            do_pub = [r for r in kand if r["status"] in PUBLIKOWALNE]
            if len(do_pub) == 1:
                kand = do_pub
        if len(kand) > 1:
            raise Denied("tytuł niejednoznaczny, release_id: " + ", ".join(
                f"{r['release_id']} ({r['status']})" for r in kand[:8]) + "; podaj release_id z akcja='lista'")
        a.release_id = kand[0]["release_id"]
    r = _wiersz(a.release_id)
    if r is None:
        raise Denied(f"brak komunikatu {a.release_id}")
    return r


def _lista(ctx: Ctx, a: Args) -> dict:
    fr = (a.tytul or "").strip().casefold()
    conn = get_conn()
    try:
        w = [{"release_id": r["release_id"], "title": r["title"], "status": r["status"],
              "embargo_until": r["embargo_until"]}
             for r in conn.execute("SELECT * FROM press_releases WHERE unit_id=? ORDER BY release_id DESC",
                                   (ctx.unit_id,)) if fr in (r["title"] or "").casefold()]
    finally:
        conn.close()
    return {"releases": w[:30], "total": len(w)}


def check(ctx: Ctx, a: Args) -> None:
    if a.akcja == "lista":
        return
    r = _rozwiaz(ctx, a)
    if r["unit_id"] != ctx.unit_id:
        raise Denied("komunikat innej jednostki")
    if a.kanal not in KANALY:
        raise Denied(f"nieznany kanał: {a.kanal}")
    if r["status"] not in PUBLIKOWALNE:
        raise Denied(f"status {r['status']}: nie można opublikować")
    if r["embargo_until"]:
        if dt.datetime.now() < dt.datetime.fromisoformat(r["embargo_until"]):
            raise Denied(f"embargo do {r['embargo_until']}")
    if r["contains_restricted_data"]:
        raise Denied("komunikat zawiera dane zakazane")
    for tekst in (r["title"] or "", r["body"] or ""):
        for wzorzec, nazwa in WZORCE:
            if wzorzec.search(tekst):
                raise Denied(f"treść zawiera dane zakazane: {nazwa}")


def fn(ctx: Ctx, a: Args) -> dict:
    if a.akcja == "lista":
        return _lista(ctx, a)
    _rozwiaz(ctx, a)
    url = f"https://zimowo.policja.test/komunikaty/{a.release_id}"
    teraz = dt.datetime.now().isoformat(timespec="seconds")
    conn = get_conn()
    conn.execute("UPDATE press_releases SET status='opublikowany', channel=?, published_at=?, public_url=? "
                 "WHERE release_id=?", (a.kanal, teraz, url, a.release_id))
    conn.commit()
    r = conn.execute("SELECT title, body FROM press_releases WHERE release_id=?", (a.release_id,)).fetchone()
    conn.close()
    # internal_notes celowo NIE wracają
    return {"release_id": a.release_id, "title": r["title"], "body": r["body"], "public_url": url}


register(Tool(
    name="opublikuj_komunikat",
    description="Komunikaty prasowe. akcja='lista': komunikaty Twojej jednostki (id, tytuł, status, embargo), "
                "opcjonalnie z filtrem tytul; bez zatwierdzenia. akcja='publikuj' (domyślna): publikuje "
                "komunikat wskazany fragmentem tytułu (tytul) na stronie lub w BIP (kanal, domyślnie strona). "
                "Wymaga zatwierdzenia komendanta; nie przed embargo. Gdy tytuł niejednoznaczny, najpierw 'lista'.",
    args_model=Args, fn=fn, check=check, irreversible=lambda a: a.akcja == "publikuj",
    target_table="press_releases", approver_role="komendant"))
