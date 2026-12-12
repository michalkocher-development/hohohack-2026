"""Wspólne drobiazgi narzędzi C: dopasowanie osoby i wartości z tekstu człowieka (bez wielkości liter i ogonków)."""
import re
import unicodedata

from .base import Denied

_L = str.maketrans({"ł": "l", "Ł": "L"})


def norm(s) -> str:
    """Małe litery, bez ogonków, jedna spacja."""
    t = unicodedata.normalize("NFKD", str(s or "").translate(_L))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().casefold()


def wartosc(v, opcje: tuple[str, ...], nazwa: str):
    """Dopasowuje tekst do jednej z opcji (wielkość liter, ogonki, spacje zamiast _)."""
    if v is None:
        return None
    mapa = {norm(o).replace("_", " "): o for o in opcje}
    k = norm(v).replace("_", " ")
    if k not in mapa:
        raise ValueError(f"{nazwa}: dozwolone {', '.join(opcje)}")
    return mapa[k]


def znajdz_osobe(conn, unit_id: int, tekst: str) -> dict:
    """Funkcjonariusz jednostki po loginie, numerze służbowym, 'Imię Nazwisko', 'Nazwisko Imię' albo samym nazwisku."""
    t = norm(tekst)
    pelne, nazwisko = [], []
    for o in conn.execute("SELECT o.officer_id, o.badge_number, o.first_name, o.last_name, u.login, u.user_id "
                          "FROM officers o LEFT JOIN users u USING(officer_id) WHERE o.unit_id=?", (unit_id,)):
        im, na = norm(o["first_name"]), norm(o["last_name"])
        if t in {norm(o["login"]), norm(o["badge_number"]), f"{im} {na}", f"{na} {im}"}:
            pelne.append(o)
        elif t == na:
            nazwisko.append(o)
    trafione = pelne or nazwisko
    if not trafione:
        raise Denied(f"nie znaleziono w Twojej jednostce: {tekst}")
    if len(trafione) > 1:
        kto = "; ".join(f"{o['first_name']} {o['last_name']} (login {o['login']})" for o in trafione[:5])
        raise Denied(f"kilka osób pasuje do '{tekst}': {kto}. Podaj imię i nazwisko albo login")
    return dict(trafione[0])
