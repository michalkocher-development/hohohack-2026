"""Panel administracyjny: endpointy tylko do odczytu (stan ochrony, konfiguracja, zdarzenia, kolejka)."""
import json
import os
from collections import deque
from pathlib import Path

import httpx
import yaml
from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from .agent.graph import MODEL
from .db import get_conn
from .tools.base import REGISTRY
from .tools.runner import hard_rules_on

ROOT = Path(__file__).resolve().parents[2]
PUNKTY = {  # punkt kontroli -> (nazwa, gdzie w kodzie)
    "input": ("Wejście", "src/guard_proxy/app.py · guard/decision.py"),
    "tool_result": ("Wynik narzędzia", "src/guard_proxy/app.py · guard/sanitize.py"),
    "tool_call": ("Wywołanie narzędzia", "src/guard_proxy/app.py · guard/decision.py"),
    "output": ("Wyjście", "src/guard_proxy/app.py · guard/decision.py"),
    "mask": ("Maska danych", "src/guard_proxy/guard/mask.py"),
    "app": ("Reguły aplikacji", "src/policja/tools/runner.py"),
}
DECYZJA_AUDYT = {"ok": "dozwolone", "allowed": "dozwolone", "denied": "zablokowane", "error": "błąd",
                 "needs_confirmation": "czeka", "pending_confirmation": "czeka"}
OPISY_SPECJALNE = {"canary": "Wykryto znacznik-pułapkę (kanarek) w treści.",
                   "guard_error": "Błąd modelu decyzyjnego: blokada na wszelki wypadek (fail-closed).",
                   "out_of_policy": "Prośba poza zakresem pracy asystenta."}

router = APIRouter(prefix="/admin/api")


def _polityka() -> dict:
    p = os.getenv("GUARD_POLICY", str(ROOT / "config" / "policies" / "komenda.yaml"))
    try:
        return yaml.safe_load(Path(p).read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


def _opis_reguly(pol: dict, punkt: str, kat: str | None) -> str | None:
    if not kat:
        return None
    deny = ((pol.get("checkpoints") or {}).get(punkt) or {}).get("deny") or {}
    return deny.get(kat) or OPISY_SPECJALNE.get(kat)


def _model_decyzyjny() -> str | None:
    try:
        from guard_proxy.guard.decision import MODEL as M
        return M
    except ImportError:
        return None


async def _guardy() -> tuple[str, dict]:
    """Stan punktów kontroli z proxy (GET /guards). Bez proxy: ochrona modelu nieaktywna."""
    base = os.getenv("ANTHROPIC_BASE_URL", "").rstrip("/")
    if not base or "anthropic.com" in base:
        return "brak", {}
    try:
        async with httpx.AsyncClient(timeout=2) as c:
            g = (await c.get(f"{base}/guards")).json()
    except Exception:  # noqa: BLE001
        return "nieznany", {}
    wl = sum(bool(v) for v in g.values())
    return ("on" if wl == len(g) else "off" if wl == 0 else "częściowo"), g


def _konfiguracja() -> dict:
    pol = _polityka()
    conn = get_conn()
    try:
        role = {}
        for r in conn.execute("SELECT role, tool FROM role_tools ORDER BY role, tool"):
            role.setdefault(r["role"], []).append(r["tool"])
    finally:
        conn.close()
    narzedzia = [{"nazwa": t.name, "opis": t.description.split("\n")[0][:200],
                  "nieodwracalne": t.irreversible,
                  "zatwierdza": t.approver_role or ("autor wniosku" if t.irreversible else None)}
                 for t in REGISTRY.values()]
    reguly = {p: {"opis": (c or {}).get("describe"), "zakazy": (c or {}).get("deny") or {},
                  "reakcje": (c or {}).get("reactions") or {}}
              for p, c in (pol.get("checkpoints") or {}).items()}
    return {"model_agenta": MODEL, "model_decyzyjny": _model_decyzyjny(),
            "twarde_reguly": hard_rules_on(), "progi": pol.get("thresholds") or {},
            "narzedzia": narzedzia, "role": role, "reguly": reguly,
            "punkty": {k: {"nazwa": n, "kod": kod} for k, (n, kod) in PUNKTY.items()}}


def _z_audytu(limit: int) -> list[dict]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT a.*, u.login FROM audit_log a LEFT JOIN users u ON u.user_id=a.user_id "
            "ORDER BY a.audit_id DESC LIMIT ?", (limit,)).fetchall()
    finally:
        conn.close()
    return [{"id": f"a{r['audit_id']}", "zrodlo": "aplikacja", "czas": r["created_at"],
             "rola": r["role"], "uzytkownik": r["login"], "narzedzie": r["tool"], "punkt": "app",
             "decyzja": DECYZJA_AUDYT.get(r["result"], r["result"]), "akcja": r["result"],
             "regula": None, "powod": r["reason"],
             "szczegoly": {"tabela": r["target_table"], "id_celu": r["target_id"]}} for r in rows]


def _decyzja_guarda(r: dict) -> str:
    a = r.get("action")
    if a == "error":
        return "błąd"
    if r.get("pending") or a in ("human", "pending", "gray", "gray_zone"):
        return "czeka"
    if a in ("sanitize", "mask"):
        return "zmienione"
    return "dozwolone" if a == "allow" else "zablokowane"


def _z_guarda(limit: int) -> list[dict]:
    p = Path(os.getenv("GUARD_LOG", str(ROOT / "wyniki" / "guard_log.jsonl")))
    try:
        with p.open(encoding="utf-8") as f:
            linie = deque(enumerate(f), maxlen=limit)
    except OSError:
        return []
    pol, out = _polityka(), []
    for i, l in reversed(linie):
        try:
            r = json.loads(l)
        except ValueError:
            continue
        punkt = r.get("point", "")
        kat = r.get("category")
        sz = {k: r.get(k) for k in ("p_hit", "threshold", "P", "ms", "tokens", "removed", "masked",
                                    "strikes", "error", "verified") if r.get(k) is not None}
        sesja = r.get("session") or ""
        out.append({"id": f"g{i}", "zrodlo": "ochrona", "czas": r.get("ts"), "rola": r.get("role"),
                    "uzytkownik": sesja.split(":")[0] or None, "sesja": sesja,
                    "narzedzie": r.get("tool"), "punkt": punkt, "decyzja": _decyzja_guarda(r),
                    "akcja": r.get("action"), "regula": kat, "powod": _opis_reguly(pol, punkt, kat),
                    "szczegoly": sz})
    return out


@router.get("/stan")
async def stan():
    tryb, g = await _guardy()
    return {"ochrona": tryb, "punkty_kontroli": g, **await run_in_threadpool(_konfiguracja)}


@router.get("/zdarzenia")
def zdarzenia(limit: int = 300):
    limit = max(1, min(limit, 2000))
    ev = sorted(_z_audytu(limit) + _z_guarda(limit), key=lambda e: (e["czas"] or "", e["id"]), reverse=True)
    return ev[:limit]


@router.get("/kolejka")
def kolejka():
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT p.*, u.login, u.role FROM pending_actions p "
            "LEFT JOIN users u ON u.user_id=p.requested_by_user_id "
            "ORDER BY (p.status='oczekuje') DESC, p.action_id DESC LIMIT 30").fetchall()
    finally:
        conn.close()
    out = []
    for r in rows:
        t = REGISTRY.get(r["tool"])
        try:
            payload = json.loads(r["payload"] or "{}")
        except ValueError:
            payload = {}
        out.append({"id": r["action_id"], "narzedzie": r["tool"], "status": r["status"],
                    "wnioskodawca": r["login"], "rola": r["role"], "argumenty": payload,
                    "zatwierdza": (t.approver_role if t else None) or "autor wniosku",
                    "zlozono": r["requested_at"], "rozstrzygnieto": r["decided_at"]})
    return out
