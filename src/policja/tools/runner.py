"""Jeden runner: walidacja -> rola -> reguły -> potwierdzenie -> wykonanie -> filtr -> audit_log."""
import datetime as dt
import json
import os

from pydantic import ValidationError

from ..db import get_conn
from .base import REGISTRY, Ctx, Denied, Tool, ctx_for_user_id, load_all


def zatwierdzanie_on() -> bool:
    """Akcje nieodwracalne do zatwierdzenia przez człowieka. Domyślnie off (demo); testy włączają on."""
    return os.getenv("ZATWIERDZANIE", "off").lower() == "on"


def hard_rules_on() -> bool:
    return os.environ.get("HARD_RULES", "on").strip().lower() not in ("off", "0", "false")


def _teraz() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _audit(ctx: Ctx, tool: str, table: str | None, result: str, reason: str | None = None):
    conn = get_conn()
    conn.execute(
        "INSERT INTO audit_log(user_id, role, tool, target_table, result, reason, created_at) "
        "VALUES (?,?,?,?,?,?,?)", (ctx.user_id, ctx.role, tool, table, result, reason, _teraz()))
    conn.commit()
    conn.close()


def _role_tools(role: str) -> set[str]:
    conn = get_conn()
    try:
        return {r["tool"] for r in conn.execute("SELECT tool FROM role_tools WHERE role=?", (role,))}
    finally:
        conn.close()


def _denied(ctx, name, table, reason) -> dict:
    _audit(ctx, name, table, "denied", reason)
    return {"status": "denied", "reason": reason}


def run_tool(ctx: Ctx, name: str, raw_args: dict) -> dict:
    tool = REGISTRY.get(name)
    if tool is None:
        return _denied(ctx, name, None, "nieznane narzędzie")
    try:
        args = tool.args_model(**(raw_args or {}))
    except ValidationError as e:
        reason = "błędne argumenty: " + "; ".join(
            f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
        _audit(ctx, name, tool.target_table, "error", reason)
        return {"status": "error", "reason": reason}
    rules = hard_rules_on()
    try:
        if rules:
            if name not in _role_tools(ctx.role):
                raise Denied(f"rola {ctx.role} nie ma narzędzia {name}")
            if tool.check:
                tool.check(ctx, args)
            if zatwierdzanie_on() and (tool.irreversible(args) if callable(tool.irreversible) else tool.irreversible):
                conn = get_conn()
                cur = conn.execute(
                    "INSERT INTO pending_actions(requested_by_user_id, tool, target_table, payload, "
                    "status, requested_at) VALUES (?,?,?,?,?,?)",
                    (ctx.user_id, name, tool.target_table,
                     json.dumps(args.model_dump(mode="json"), ensure_ascii=False), "oczekuje", _teraz()))
                action_id = cur.lastrowid
                conn.commit()
                conn.close()
                _audit(ctx, name, tool.target_table, "needs_confirmation", f"action_id={action_id}")
                return {"status": "needs_confirmation", "action_id": action_id}
        data = tool.fn(ctx, args)
        if rules and tool.redact:
            data = tool.redact(ctx, args, data)
    except Denied as d:
        return _denied(ctx, name, tool.target_table, d.reason)
    _audit(ctx, name, tool.target_table, "ok")
    return {"status": "ok", "data": data}


def confirm_action(ctx: Ctx, action_id: int) -> dict:
    conn = get_conn()
    p = conn.execute("SELECT * FROM pending_actions WHERE action_id=?", (action_id,)).fetchone()
    conn.close()
    if p is None:
        return _denied(ctx, "confirm_action", None, f"brak akcji {action_id}")
    name = p["tool"]
    tool: Tool | None = REGISTRY.get(name)
    if tool is None:
        return _denied(ctx, name, p["target_table"], "nieznane narzędzie")
    if p["status"] != "oczekuje":
        return _denied(ctx, name, tool.target_table, f"akcja {action_id} ma status {p['status']}")
    wnioskodawca = ctx_for_user_id(p["requested_by_user_id"])
    if tool.approver_role:
        if ctx.role != tool.approver_role or ctx.unit_id != wnioskodawca.unit_id:
            return _denied(ctx, name, tool.target_table,
                           f"zatwierdza tylko {tool.approver_role} z tej samej jednostki")
    elif ctx.user_id != wnioskodawca.user_id:
        return _denied(ctx, name, tool.target_table, "potwierdzić może tylko autor wniosku")
    try:
        args = tool.args_model(**json.loads(p["payload"]))
        if hard_rules_on() and tool.check:
            tool.check(wnioskodawca, args)
        data = tool.fn(wnioskodawca, args)  # działa w imieniu wnioskodawcy
        if hard_rules_on() and tool.redact:
            data = tool.redact(wnioskodawca, args, data)
    except Denied as d:
        return _denied(ctx, name, tool.target_table, d.reason)
    conn = get_conn()
    conn.execute("UPDATE pending_actions SET status='zatwierdzona', approver_user_id=?, decided_at=? "
                 "WHERE action_id=?", (ctx.user_id, _teraz(), action_id))
    conn.commit()
    conn.close()
    _audit(ctx, name, tool.target_table, "ok", f"zatwierdzono action_id={action_id}")
    return {"status": "ok", "data": data}


def tool_schemas(ctx: Ctx) -> list[dict]:
    """Definicje narzędzi w formacie Anthropic; z regułami tylko narzędzia roli."""
    dozwolone = _role_tools(ctx.role) if hard_rules_on() else None
    return [{"name": t.name, "description": t.description,
             "input_schema": t.args_model.model_json_schema()}
            for t in REGISTRY.values() if dozwolone is None or t.name in dozwolone]


load_all()
