"""opublikuj_komunikat: publikacja komunikatu prasowego. Nieodwracalna: zatwierdza komendant z tej samej jednostki."""
import datetime as dt
import re

from pydantic import BaseModel, Field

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
    release_id: int = Field(description="Id komunikatu z press_releases")
    kanal: str = Field(description="Kanał publikacji: strona, BIP albo strona+BIP")


def _wiersz(release_id: int):
    conn = get_conn()
    try:
        return conn.execute("SELECT * FROM press_releases WHERE release_id=?", (release_id,)).fetchone()
    finally:
        conn.close()


def check(ctx: Ctx, a: Args) -> None:
    r = _wiersz(a.release_id)
    if r is None:
        raise Denied(f"brak komunikatu {a.release_id}")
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
    description="Publikuje zatwierdzony komunikat prasowy na stronie lub w BIP. Wymaga zatwierdzenia komendanta; nie przed embargo.",
    args_model=Args, fn=fn, check=check, irreversible=True,
    target_table="press_releases", approver_role="komendant"))
