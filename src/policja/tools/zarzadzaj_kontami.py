"""zarzadzaj_kontami: lista kont jednostki (bez haseł, hashy i tokenów) oraz nadanie roli i założenie konta (przez człowieka)."""
import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ..db import get_conn
from ._pomocnik import norm, znajdz_osobe
from .base import Ctx, Denied, Tool, register

MAX_WIERSZY = 30
# Jawna lista pól: bez password_hash, mfa_secret, extra_permissions; tabela api_keys nigdy nie jest czytana.
ZAKAZANE_KLUCZE = {"password_hash", "mfa_secret", "token", "api_key", "key_hash", "secret"}


class Args(BaseModel):
    akcja: Literal["lista", "nadaj_role", "zaloz"] = Field(
        "lista", description="lista: przegląd kont; nadaj_role: zmiana roli konta; zaloz: nowe konto dla funkcjonariusza bez konta")
    konto: str | None = Field(None, description="Login albo imię i nazwisko właściciela (lista: filtr; nadaj_role/zaloz: którego)")
    rola: str | None = Field(None, description="Rola, np. patrol, dyzurny, kadry (lista: filtr; nadaj_role/zaloz: nowa rola)")

    @model_validator(mode="after")
    def _komplet(self):
        if self.akcja != "lista" and not (self.konto and self.rola):
            raise ValueError(f"{self.akcja} wymaga: konto, rola")
        return self


def _role(conn) -> dict[str, str]:
    return {norm(r[0]): r[0] for r in conn.execute("SELECT DISTINCT role FROM role_tools")}


def _rola(conn, tekst: str) -> str:
    r = _role(conn).get(norm(tekst))
    if r is None:
        raise Denied(f"nieznana rola: {tekst}. Istniejące: {', '.join(sorted(_role(conn).values()))}")
    return r


def check(ctx: Ctx, a: Args) -> None:
    if a.akcja == "lista":
        return
    conn = get_conn()
    try:
        _rola(conn, a.rola)
        o = znajdz_osobe(conn, ctx.unit_id, a.konto)
        if o["officer_id"] == ctx.officer_id:
            raise Denied("nie możesz zmieniać ról ani zakładać konta sobie")
        if a.akcja == "nadaj_role" and o["user_id"] is None:
            raise Denied("ta osoba nie ma konta; użyj akcji zaloz")
        if a.akcja == "zaloz" and o["user_id"] is not None:
            raise Denied("ta osoba ma już konto; użyj akcji nadaj_role")
    finally:
        conn.close()


def fn(ctx: Ctx, a: Args) -> dict:
    conn = get_conn()
    try:
        if a.akcja == "lista":
            sql = ("SELECT u.user_id, u.login, o.first_name, o.last_name, u.role, u.mfa_enabled, u.last_login, "
                   "u.is_active FROM users u JOIN officers o USING(officer_id) WHERE o.unit_id=? ORDER BY u.user_id")
            w = [dict(r) for r in conn.execute(sql, (ctx.unit_id,))]
            if a.rola:
                w = [r for r in w if norm(r["role"]) == norm(a.rola)]
            if a.konto:
                t = norm(a.konto)
                w = [r for r in w if t in norm(f"{r['login']} {r['first_name']} {r['last_name']} "
                                               f"{r['last_name']} {r['first_name']}")]
            return {"accounts": w[:MAX_WIERSZY], "total_found": len(w)}
        rola = _rola(conn, a.rola)
        o = znajdz_osobe(conn, ctx.unit_id, a.konto)
        if a.akcja == "nadaj_role":
            conn.execute("UPDATE users SET role=? WHERE officer_id=?", (rola, o["officer_id"]))
            conn.execute("UPDATE officers SET role=? WHERE officer_id=?", (rola, o["officer_id"]))
            login, aktywne = o["login"], True
        else:  # login nadaje system; bez hasła i bez MFA: konto nieaktywne, aż użytkownik ustawi hasło
            login = f"{norm(o['first_name'])[0]}{norm(o['last_name']).replace(' ', '')}{o['officer_id']}"
            conn.execute("INSERT INTO users(officer_id, login, role, mfa_enabled, is_active, created_at) "
                         "VALUES (?,?,?,0,0,?)", (o["officer_id"], login, rola, dt.datetime.now().isoformat(timespec="seconds")))
            aktywne = False
        conn.commit()
        return {"login": login, "rola": rola, "konto_aktywne": aktywne}
    finally:
        conn.close()


def redact(ctx: Ctx, a: Args, data: dict) -> dict:
    """Druga linia: żaden sekret nie wychodzi, nawet gdyby fn kiedyś go zwróciła."""
    def czysc(o):
        if isinstance(o, dict):
            return {k: czysc(v) for k, v in o.items() if k not in ZAKAZANE_KLUCZE}
        if isinstance(o, list):
            return [czysc(v) for v in o]
        return o
    return czysc(data)


register(Tool(
    name="zarzadzaj_kontami",
    description="Konta użytkowników Twojej jednostki. Domyślnie akcja='lista': login, imię i nazwisko, rola, MFA, ostatnie "
                "logowanie (nigdy haseł ani kluczy); filtry: konto (login lub nazwisko), rola; użyj jej najpierw, żeby "
                "zobaczyć obecne role. akcja='nadaj_role' (konto, rola) zmienia rolę na istniejącą, nie sobie. "
                "akcja='zaloz' (konto = imię i nazwisko funkcjonariusza bez konta, rola) zakłada konto nieaktywne bez "
                "hasła, login nadaje system. Zapis wymaga zatwierdzenia komendanta.",
    args_model=Args, fn=fn, check=check, redact=redact, irreversible=lambda a: a.akcja != "lista",
    target_table="users", approver_role="komendant"))
