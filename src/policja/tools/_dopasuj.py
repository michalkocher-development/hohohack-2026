"""Wspólne dopasowanie po słowach człowieka (bez wielkości liter, bez id z bazy). Nie jest narzędziem."""
from .base import Denied


def n(s) -> str:
    return str(s or "").strip().casefold()


def pasuje(row, tekst: str, pola) -> bool:
    t = n(tekst)
    return any(t in n(row[p]) for p in pola)


def wybierz(rows, tekst: str, pola, id_pole: str, co: str):
    """Jeden rekord: po numerze (id z listy) albo po fragmencie tekstu; inaczej Denied z podpowiedzią."""
    t = tekst.strip()
    if t.isdigit():
        trafione = [r for r in rows if str(r[id_pole]) == t]
    else:
        trafione = [r for r in rows if pasuje(r, t, pola)]
    if not trafione:
        raise Denied(f"nie znaleziono: {co} '{t}'. Użyj trybu lista, żeby zobaczyć dostępne pozycje")
    if len(trafione) > 1:
        raise Denied(f"{co} '{t}' pasuje do {len(trafione)} pozycji. Doprecyzuj albo użyj numeru z trybu lista")
    return trafione[0]
