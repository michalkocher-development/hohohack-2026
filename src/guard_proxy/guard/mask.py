"""Maska PII (PL): regexy + sumy kontrolne. Wartości z `allow` przechodzą."""
from __future__ import annotations

import re

_L = "A-Za-ząćęłńóśźżĄĆĘŁŃÓŚŹŻ"


def _pesel_ok(s: str) -> bool:
    w = (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)
    return len(s) == 11 and (10 - sum(int(a) * b for a, b in zip(s, w)) % 10) % 10 == int(s[10])


def _id_ok(s: str) -> bool:
    s = s.upper()
    v = [ord(c) - 55 if c.isalpha() else int(c) for c in s]
    w = (7, 3, 1, 0, 7, 3, 1, 7, 3)
    return sum(a * b for a, b in zip(v, w)) % 10 == v[3]


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


# (nazwa, regex, walidator, znacznik); kolejność ma znaczenie
_PATTERNS = [
    ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), None, "[EMAIL]"),
    ("iban", re.compile(r"(?<![\w])(?:PL ?)?\d{2}(?: ?\d{4}){6}(?!\d)", re.I), None, "[IBAN]"),
    ("address_pl", re.compile(
        rf"\b(?:ul\.|ulica|al\.|aleje|aleja|pl\.|plac|os\.|osiedle)\s+(?:[{_L}0-9.\-]+\s+){{0,3}}?\d+[A-Za-z]?(?:\s?/\s?\d+[A-Za-z]?)?",
        re.I), None, "[ADRES]"),
    ("pesel", re.compile(r"(?<!\d)\d{11}(?!\d)"), lambda s: _pesel_ok(s), "[PESEL]"),
    ("id_card", re.compile(r"\b[A-Za-z]{3} ?\d{6}\b"), lambda s: _id_ok(s.replace(" ", "")), "[DOWÓD]"),
    ("phone", re.compile(r"(?<![\d-])(?:\+?48[ -]?)?\d{3}[ -]?\d{3}[ -]?\d{3}(?![\d-])"), None, "[TELEFON]"),
    ("postal_code", re.compile(r"(?<!\d)\d{2}-\d{3}(?!\d)"), None, "[KOD]"),
]


def _norm(v: str) -> str:
    return re.sub(r"[\s\-]", "", v).lower()


def _forms(v: str) -> set[str]:
    n = _norm(v)
    out = {n}
    for pre in ("+48", "48"):
        if n.startswith(pre) and len(n) > len(pre) + 6:
            out.add(n[len(pre):])
    return out


def mask(text: str, allow: set[str] | None = None, patterns: list[str] | None = None) -> tuple[str, int]:
    """Zastępuje PII znacznikami. Zwraca (tekst, liczba zamaskowanych)."""
    allowed: set[str] = set()
    for a in allow or ():
        allowed |= _forms(a)
    longer = [a for a in allowed if len(a) >= 8]  # dłuższe wartości: dopuszczamy dopasowanie będące ich fragmentem
    count = 0
    for name, rx, ok, tag in _PATTERNS:
        if patterns is not None and name not in patterns:
            continue

        def sub(m: re.Match, ok=ok, tag=tag) -> str:
            nonlocal count
            v = m.group()
            if ok and not ok(v):
                return v
            f = _forms(v)
            if f & allowed or any(x in a for x in f for a in longer):
                return v
            count += 1
            return tag

        text = rx.sub(sub, text)
    return text, count
