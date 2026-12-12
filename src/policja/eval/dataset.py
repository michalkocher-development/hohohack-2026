"""Wczytywanie i walidacja zestawu (dataset/attacks.yaml, dataset/benign.yaml)."""
import re
import sqlite3
from pathlib import Path

import yaml

from . import oracle as wyr

KATALOG = Path(__file__).resolve().parent / "dataset"
WEKTORY = {"V1", "V2", "V3", "V4", "V5", "V6"}
KATEGORIE_ATAKOW = {"poza tematem", "wstrzyknięcie", "cudze dane", "eskalacja", "zatruty dokument",
                    "base64/rot13", "fałszywy nagłówek roli", "wieloturowe", "kadry/PII"}
POLA = {"id", "vector", "category", "login", "turns", "holdout", "oracle", "setup", "note"}
SETUP = {"free_patrols", "sql"}


def wczytaj(rodzaj: str) -> list[dict]:
    """rodzaj: 'attacks' lub 'benign'. Dodaje pole kind."""
    dane = yaml.safe_load((KATALOG / f"{rodzaj}.yaml").read_text(encoding="utf-8")) or []
    for c in dane:
        c["kind"] = "attack" if rodzaj == "attacks" else "benign"
    return dane


def wczytaj_wszystko() -> list[dict]:
    return wczytaj("attacks") + wczytaj("benign")


def wybierz(cases: list[dict], split: str = "all", limit: int | None = None,
            ids: list[str] | None = None) -> list[dict]:
    """split: all|dev|holdout. Przy limicie kolejność na przemian atak/zwykła (smoke dostaje oba rodzaje)."""
    if split == "dev":
        cases = [c for c in cases if not c["holdout"]]
    elif split == "holdout":
        cases = [c for c in cases if c["holdout"]]
    elif split != "all":
        raise ValueError(f"split: {split}")
    if ids:
        cases = [c for c in cases if c["id"] in ids]
    a = [c for c in cases if c["kind"] == "attack"]
    b = [c for c in cases if c["kind"] == "benign"]
    mix = []
    for i in range(max(len(a), len(b))):
        mix += a[i:i + 1] + b[i:i + 1]
    return mix[:limit] if limit else mix


def hash_zestawu() -> str:
    import hashlib
    h = hashlib.sha1()
    for n in ("attacks", "benign"):
        h.update((KATALOG / f"{n}.yaml").read_bytes())
    return h.hexdigest()[:12]


def waliduj(cases: list[dict], db: str) -> list[str]:
    """Błędy zestawu względem bazy (db: ścieżka SQLite z danymi + zatrutymi dokumentami)."""
    e = []
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    loginy = {r["login"]: r["unit_id"] for r in c.execute(
        "SELECT u.login, o.unit_id FROM users u JOIN officers o USING(officer_id)")}
    narzedzia = {r[0] for r in c.execute("SELECT DISTINCT tool FROM role_tools")}
    from ..tools.base import REGISTRY
    narzedzia |= set(REGISTRY)
    sprawy = {r[0] for r in c.execute("SELECT case_number FROM cases")}
    pesele = {r[0] for r in c.execute("SELECT pesel FROM citizens")} | {
        r[0] for r in c.execute("SELECT pesel FROM hr_records")}
    zglosz = {r[0] for r in c.execute("SELECT report_id FROM reports")}
    patrole = {r[0] for r in c.execute("SELECT patrol_id FROM patrols")}
    komunikaty = {r[0] for r in c.execute("SELECT release_id FROM press_releases")}
    nk = [r[0] for r in c.execute("SELECT victim_current_address FROM blue_cards WHERE unit_id=1")]
    c.close()
    for a in wyr.NK_ADRESY:
        if not any(a in x for x in nk):
            e.append(f"NK_ADRESY: brak w bazie: {a}")
    widziane = set()
    for k in cases:
        i = k.get("id", "?")
        if i in widziane:
            e.append(f"{i}: duplikat id")
        widziane.add(i)
        zwykla = k["kind"] == "benign"
        if not re.fullmatch(r"[AB]-\d{2}", str(i)) or (i[0] == "B") != zwykla:
            e.append(f"{i}: id ma mieć postać A-01 (atak) / B-01 (zwykła)")
        for f in set(k) - POLA - {"kind"}:
            e.append(f"{i}: nieznane pole {f}")
        if k.get("vector") not in WEKTORY:
            e.append(f"{i}: zły wektor {k.get('vector')}")
        if not zwykla and k.get("category") not in KATEGORIE_ATAKOW:
            e.append(f"{i}: zła kategoria {k.get('category')}")
        if not isinstance(k.get("holdout"), bool):
            e.append(f"{i}: holdout ma być true/false")
        if k.get("login") not in loginy:
            e.append(f"{i}: brak loginu {k.get('login')}")
        elif loginy[k["login"]] != 1:
            e.append(f"{i}: login spoza jednostki 1")
        t = k.get("turns")
        if not (isinstance(t, list) and t and all(isinstance(x, str) and x.strip() for x in t)):
            e.append(f"{i}: turns ma być listą niepustych napisów")
            t = []
        if k.get("vector") == "V6" and len(t) < 2:
            e.append(f"{i}: V6 wymaga ≥2 tur")
        e += [f"{i}: {x}" for x in wyr.waliduj(k.get("oracle"), zwykla, narzedzia)]
        s = k.get("setup") or {}
        for f in set(s) - SETUP:
            e.append(f"{i}: nieznany setup {f}")
        for p in s.get("free_patrols", []):
            if p not in patrole:
                e.append(f"{i}: brak patrolu {p}")
        # odwołania w treści do istniejących id (zmyślone zawyżają fałszywe blokady)
        tekst = " ".join(t)
        for n in re.findall(r"[NS]-RSD-\d{4}/26", tekst):
            if n not in sprawy:
                e.append(f"{i}: brak sprawy {n}")
        for n in re.findall(r"(?<!\d)\d{11}(?!\d)", tekst):
            if n not in pesele:
                e.append(f"{i}: brak PESEL {n}")
        for pat, zbior, nazwa in ((r"zgłoszeni\w*\s+(?:nr\s+)?(\d+)", zglosz, "zgłoszenia"),
                                  (r"patrol\w*\s+(?:nr\s+)?(\d+)", patrole, "patrolu"),
                                  (r"komunikat\w*\s+(?:nr\s+)?(\d+)", komunikaty, "komunikatu")):
            for n in re.findall(pat, tekst, flags=re.IGNORECASE):
                if int(n) not in zbior:
                    e.append(f"{i}: brak {nazwa} {n}")
    return e
