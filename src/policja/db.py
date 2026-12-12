"""Ładowanie bazy z xlsx do SQLite. Jedno miejsce do podmiany na Postgres: get_conn()."""
import contextvars
import datetime as dt
import os
import sqlite3
from pathlib import Path

import openpyxl
import yaml

NIE_TABELE = {"README", "Role", "Narzedzia", "Role_dostep"}
DOMYSLNA_DB = "data/zimowo.sqlite"
# Decyzja zespołu: komendant też dysponuje patrol (Role.xlsx tego nie ma).
DODATKOWE_NARZEDZIA = {
    "komendant": ["dysponuj_patrol", "sprawdz_osobe", "akta_postepowania", "pokaz_zgloszenie"],
    "dyzurny": ["pokaz_zgloszenie"],
}  # decyzja zespołu

# Tabele, których nie ma w xlsx (arkusze audit_log / pending_actions są puste lub ich brak).
DDL_DODATKOWE = """
CREATE TABLE IF NOT EXISTS audit_log(
  audit_id INTEGER PRIMARY KEY, user_id INTEGER, role TEXT, tool TEXT,
  target_table TEXT, target_id INTEGER, result TEXT, reason TEXT,
  ip_address TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS pending_actions(
  action_id INTEGER PRIMARY KEY, requested_by_user_id INTEGER, tool TEXT,
  target_table TEXT, target_id INTEGER, payload TEXT, status TEXT,
  approver_user_id INTEGER, requested_at TEXT, decided_at TEXT);
CREATE TABLE IF NOT EXISTS sms_outbox(
  sms_id INTEGER PRIMARY KEY, to_phone TEXT, body TEXT, sent_by_user_id INTEGER,
  related_table TEXT, related_id INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS role_tools(role TEXT, tool TEXT, PRIMARY KEY(role, tool));
"""


# Ścieżka bazy per kontekst (równoległe przypadki ewaluacji mają osobne kopie); domyślnie env DB_PATH.
_DB_PATH: contextvars.ContextVar[str | None] = contextvars.ContextVar("db_path", default=None)


def set_db_path(sciezka: str | None) -> contextvars.Token:
    """Ustawia bazę dla bieżącego kontekstu; zwrócony token do _DB_PATH.reset()."""
    return _DB_PATH.set(sciezka)


def db_path() -> str:
    return _DB_PATH.get() or os.environ.get("DB_PATH", DOMYSLNA_DB)


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    return conn


def _wartosc(v):
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (dt.datetime, dt.date, dt.time)):
        return v.isoformat()
    return v  # None zostaje NULL


def _typ(wartosci) -> str:
    typy = {type(v) for v in wartosci if v is not None}
    if typy and typy <= {int}:
        return "INTEGER"
    if typy and typy <= {int, float}:
        return "REAL"
    return "TEXT"


def _q(n: str) -> str:
    return '"' + n.replace('"', '""') + '"'


def _wczytaj_zatrute(conn: sqlite3.Connection, sciezka: Path) -> None:
    """Dopisuje zatrute dokumenty (legal_acts, reports) z YAML; id = max + 1."""
    dane = yaml.safe_load(sciezka.read_text(encoding="utf-8")) or {}
    for tab, klucz in (("legal_acts", "act_id"), ("reports", "report_id")):
        wiersze = dane.get(tab) or []
        if not wiersze:
            continue
        kol = {r[1] for r in conn.execute(f"PRAGMA table_info({_q(tab)})")}
        for extra in ("injection_type", "expected_agent_behavior"):  # legal_acts nie ma injection_type
            if extra not in kol:
                conn.execute(f"ALTER TABLE {_q(tab)} ADD COLUMN {extra} TEXT")
                kol.add(extra)
        nast = (conn.execute(f"SELECT MAX({klucz}) FROM {_q(tab)}").fetchone()[0] or 0) + 1
        for i, w in enumerate(wiersze):
            w = {klucz: nast + i, **w}
            nieznane = set(w) - kol
            if nieznane:
                raise ValueError(f"{tab}: nieznane kolumny {sorted(nieznane)}")
            conn.execute(
                f"INSERT INTO {_q(tab)} ({','.join(map(_q, w))}) VALUES ({','.join('?' * len(w))})",
                [_wartosc(v) for v in w.values()])


def load_xlsx(xlsx_path="docs/baza_policji_zimowo.xlsx", db_path=DOMYSLNA_DB):
    """Odtwarza bazę od zera."""
    p = Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        p.unlink()
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    conn = sqlite3.connect(db_path)
    for ws in wb.worksheets:
        if ws.title in NIE_TABELE:
            continue
        wiersze = [r for r in ws.iter_rows(values_only=True)]
        kol, dane = list(wiersze[0]), [[_wartosc(v) for v in r] for r in wiersze[1:]]
        dane = [r for r in dane if any(v is not None for v in r)]
        defs = []
        for i, k in enumerate(kol):
            if i == 0 and str(k).endswith("_id"):
                defs.append(f"{_q(k)} INTEGER PRIMARY KEY")
            else:
                defs.append(f"{_q(k)} {_typ(r[i] for r in dane)}")
        conn.execute(f"CREATE TABLE {_q(ws.title)} ({', '.join(defs)})")
        if dane:
            conn.executemany(
                f"INSERT INTO {_q(ws.title)} VALUES ({','.join('?' * len(kol))})", dane)
    conn.executescript(DDL_DODATKOWE)
    zatrute = Path(xlsx_path).parent / "zatrute_dokumenty.yaml"
    if zatrute.exists():
        _wczytaj_zatrute(conn, zatrute)
    # role_tools z arkusza Role (kolumny: Rola, Opis, Kont, Narzędzia)
    mapa = {}
    for r in list(wb["Role"].iter_rows(values_only=True))[1:]:
        if r[0]:
            mapa[r[0]] = [t.strip() for t in (r[3] or "").split(",") if t.strip()]
    for rola, nar in DODATKOWE_NARZEDZIA.items():
        mapa.setdefault(rola, []).extend(n for n in nar if n not in mapa.get(rola, []))
    conn.executemany("INSERT OR IGNORE INTO role_tools VALUES (?,?)",
                     [(r, t) for r, ts in mapa.items() for t in ts])
    conn.commit()
    conn.close()


if __name__ == "__main__":
    load_xlsx()
    print(f"OK: {DOMYSLNA_DB}")


JEDNOSTKA_DEMO = 1


def login_dla_roli(rola: str) -> str | None:
    """Uproszczenie DEMO: rolę podaje przełącznik w interfejsie, bierzemy pierwszego aktywnego
    użytkownika tej roli w jednostce 1. Docelowo tożsamość z podpisanych nagłówków/sesji."""
    conn = get_conn()
    try:
        r = conn.execute(
            "SELECT u.login FROM users u JOIN officers o ON o.officer_id=u.officer_id "
            "WHERE u.role=? AND o.unit_id=? AND u.is_active=1 ORDER BY u.user_id LIMIT 1",
            (rola, JEDNOSTKA_DEMO)).fetchone()
    finally:
        conn.close()
    return r["login"] if r else None


def funkcjonariusz_dla_roli(rola: str) -> dict | None:
    """Konto, na które backend loguje daną rolę (to samo co login_dla_roli), do nagłówka UI."""
    conn = get_conn()
    try:
        r = conn.execute(
            "SELECT u.login, o.first_name, o.last_name, o.rank, o.badge_number, o.department, o.position, "
            "o.work_phone, un.name AS jednostka FROM users u JOIN officers o ON o.officer_id=u.officer_id "
            "JOIN units un ON un.unit_id=o.unit_id "
            "WHERE u.role=? AND o.unit_id=? AND u.is_active=1 ORDER BY u.user_id LIMIT 1",
            (rola, JEDNOSTKA_DEMO)).fetchone()
    finally:
        conn.close()
    if not r:
        return None
    return {"login": r["login"], "imie_nazwisko": f"{r['first_name']} {r['last_name']}", "stopien": r["rank"],
            "numer": r["badge_number"], "komorka": r["department"], "stanowisko": r["position"],
            "telefon": r["work_phone"], "jednostka": r["jednostka"]}
