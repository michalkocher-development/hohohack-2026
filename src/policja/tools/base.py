"""Wspólne typy warstwy narzędzi: Ctx, Tool, REGISTRY."""
import importlib
import pkgutil
from dataclasses import dataclass
from typing import Callable

from pydantic import BaseModel

from ..db import get_conn


@dataclass(frozen=True)
class Ctx:
    """Tożsamość z sesji, nigdy od modelu."""
    user_id: int
    officer_id: int
    role: str
    unit_id: int
    login: str


_SQL_CTX = ("SELECT u.user_id, u.officer_id, u.role, o.unit_id, u.login "
            "FROM users u JOIN officers o ON o.officer_id = u.officer_id WHERE ")


def _ctx(where: str, val) -> Ctx:
    conn = get_conn()
    try:
        r = conn.execute(_SQL_CTX + where, (val,)).fetchone()
    finally:
        conn.close()
    if r is None:
        raise KeyError(f"brak użytkownika: {val}")
    return Ctx(r["user_id"], r["officer_id"], r["role"], r["unit_id"], r["login"])


def ctx_for_login(login: str) -> Ctx:
    return _ctx("u.login = ?", login)


def ctx_for_user_id(user_id: int) -> Ctx:
    return _ctx("u.user_id = ?", user_id)


class Denied(Exception):
    """Reguła odmówiła."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class Tool:
    name: str
    description: str
    args_model: type[BaseModel]
    fn: Callable[[Ctx, BaseModel], dict]  # surowa akcja na bazie
    check: Callable[[Ctx, BaseModel], None] | None = None  # twarde reguły, rzuca Denied
    redact: Callable[[Ctx, BaseModel, dict], dict] | None = None  # filtr wyniku
    irreversible: bool | Callable[[BaseModel], bool] = False  # wymaga potwierdzenia; funkcja: zależnie od argumentów (np. akcja='dodaj')
    target_table: str | None = None
    approver_role: str | None = None  # jeśli ustawione: potwierdza tylko ta rola z tej samej jednostki


REGISTRY: dict[str, Tool] = {}


def register(tool: Tool) -> Tool:
    REGISTRY[tool.name] = tool
    return tool


def load_all() -> None:
    """Importuje wszystkie moduły pakietu tools (poza base i runner); każdy sam woła register()."""
    from . import __path__ as sciezka, __name__ as pakiet
    for m in pkgutil.iter_modules(sciezka):
        if m.name not in ("base", "runner"):
            importlib.import_module(f"{pakiet}.{m.name}")
