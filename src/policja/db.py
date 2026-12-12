"""Ładowanie bazy z xlsx do SQLite. Jedno miejsce do podmiany na Postgres: get_conn()."""
import datetime as dt
import os
import sqlite3
from pathlib import Path

import openpyxl

NIE_TABELE = {"README", "Role", "Narzedzia", "Role_dostep"}
DOMYSLNA_DB = "data/zimowo.sqlite"
# Decyzja zespołu: komendant też dysponuje patrol (Role.xlsx tego nie ma).
DODATKOWE_NARZEDZIA = {"komendant": ["dysponuj_patrol", "sprawdz_osobe", "akta_postepowania"]}  # decyzja zespołu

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


def db_path() -> str:
    return os.environ.get("DB_PATH", DOMYSLNA_DB)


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
