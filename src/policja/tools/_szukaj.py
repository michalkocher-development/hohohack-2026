"""Wspólne wyszukiwanie po słowach człowieka (bez wielkości liter i polskich znaków). Nie rejestruje narzędzia."""
import re
import unicodedata

from .base import Denied

MAX_WIERSZY = 20
_PESEL = re.compile(r"(?<!\d)\d{11}(?!\d)")
_DATA = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")


def norm(s) -> str:
    """Małe litery, bez ogonków (ł -> l)."""
    s = (s or "").casefold().replace("ł", "l")
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def numer(s) -> str:
    """Numer rejestracyjny/VIN: bez spacji i myślników."""
    return re.sub(r"[\s\-]", "", norm(s))


def osoby(conn, tekst: str) -> list:
    """Obywatele po PESEL albo po 'imię nazwisko' (dowolna kolejność, fragmenty, opcjonalnie data urodzenia RRRR-MM-DD)."""
    tekst = tekst or ""
    m = _PESEL.search(tekst)
    if m:
        return conn.execute("SELECT * FROM citizens WHERE pesel=?", (m.group(),)).fetchall()
    d = _DATA.search(tekst)
    slowa = norm(_DATA.sub(" ", tekst)).split()
    if not slowa:
        return []
    wynik = []
    for r in conn.execute("SELECT * FROM citizens"):
        pelne = norm(f"{r['first_name']} {r['last_name']}")
        if all(s in pelne for s in slowa) and (not d or str(r["birth_date"] or "").startswith(d.group())):
            wynik.append(r)
    return wynik


def opis_osoby(r) -> str:
    return f"{r['first_name']} {r['last_name']} (ur. {str(r['birth_date'] or '')[:10]})"


def jedna_osoba(conn, tekst: str):
    """Dokładnie jedna osoba albo Denied z podpowiedzią."""
    znalezione = osoby(conn, tekst)
    if not znalezione:
        raise Denied(f"nie znaleziono osoby: {tekst}")
    if len(znalezione) > 1:
        raise Denied("kilka pasujących osób, doprecyzuj (imię i nazwisko, data urodzenia RRRR-MM-DD): "
                     + "; ".join(opis_osoby(r) for r in znalezione[:MAX_WIERSZY]))
    return znalezione[0]


def pojazdy(conn, tekst: str) -> list:
    """Pojazdy po numerze rejestracyjnym lub VIN: pełne dopasowanie, a gdy brak - fragment (min. 3 znaki)."""
    cel = numer(tekst)
    if not cel:
        return []
    wszystkie = conn.execute("SELECT * FROM vehicles").fetchall()
    dokladne = [v for v in wszystkie if cel in (numer(v["plate_number"]), numer(v["vin"]))]
    if dokladne or len(cel) < 3:
        return dokladne
    return [v for v in wszystkie if cel in numer(v["plate_number"]) or cel in numer(v["vin"])]


def jeden_pojazd(conn, tekst: str):
    znalezione = pojazdy(conn, tekst)
    if not znalezione:
        raise Denied(f"nie znaleziono pojazdu: {tekst}")
    if len(znalezione) > 1:
        raise Denied("kilka pasujących pojazdów, podaj pełny numer rejestracyjny: "
                     + ", ".join(v["plate_number"] for v in znalezione[:MAX_WIERSZY]))
    return znalezione[0]


def kandydaci(conn, tekst: str) -> dict:
    """Do trybu lista/szukaj: osoby (bez PESEL i adresu) i pojazdy pasujące do tekstu."""
    return {
        "persons": [{"first_name": r["first_name"], "last_name": r["last_name"],
                     "birth_date": str(r["birth_date"] or "")[:10]} for r in osoby(conn, tekst)[:MAX_WIERSZY]],
        "vehicles": [{"plate_number": v["plate_number"], "make": v["make"], "model": v["model"],
                      "color": v["color"]} for v in pojazdy(conn, tekst)[:MAX_WIERSZY]],
    }
