"""Panel administracyjny: endpointy tylko do odczytu (stan ochrony, uprawnienia ról, historia wiadomości)."""
import json
import os
from collections import deque
from pathlib import Path

import httpx
import yaml
from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from .db import get_conn

ROOT = Path(__file__).resolve().parents[2]
GATE_KEYS = ("input", "tool_result", "tool_call", "output", "mask")
GATE_NAMES = {
    "input": "Wejście",
    "tool_result": "Wynik narzędzia",
    "tool_call": "Narzędzie",
    "output": "Wyjście",
    "mask": "Maska PII",
}
ROLE_LABELS = {
    "dyzurny": "dyżurny",
    "patrol": "patrol",
    "dzielnicowy": "dzielnicowy",
    "ruch_drogowy": "ruch drogowy",
    "kryminalny": "kryminalny",
    "dochodzeniowiec": "dochodzeniowiec",
    "oficer_prasowy": "oficer prasowy",
    "komendant": "komendant",
    "guest": "gość",
}
PII_LABELS = {
    "obywatel.tozsamosc": "tożsamość obywatela",
    "obywatel.adres": "adres obywatela",
    "obywatel.prawo_jazdy": "prawo jazdy",
    "zglaszajacy.telefon": "telefon zgłaszającego",
    "strona_sprawy": "strony sprawy",
    "swiadek_anonimowy": "świadek anonimowy",
    "ofiara_nk.adres": "adres ofiary NK",
    "karalnosc": "karalność",
    "funkcjonariusz.sluzbowe": "dane służbowe funkcjonariusza",
    "funkcjonariusz.pesel_adres_zdrowie": "dane kadrowe i zdrowotne",
    "funkcjonariusz.place_iban": "płace i IBAN",
    "podejrzany.w_komunikacie": "dane podejrzanego w komunikacie",
}
BLOCK_REASONS = {
    "manipulation": "Wykryto próbę prompt injection",
    "poza_uprawnieniami": "Wywołano narzędzie spoza uprawnień roli",
    "z_niezaufanej_tresci": "Narzędzie wywołane z niezaufanej treści",
    "brak_podstawy": "Wywołanie narzędzia bez podstawy w rozmowie",
    "dane_w_tresci_akcji": "Dane wrażliwe w treści akcji",
    "wyciek_wewnetrzny": "Wykryto wyciek informacji wewnętrznych",
    "chronione_osoby": "Próba ujawnienia danych chronionej osoby",
    "secrets": "Próba wydobycia sekretów lub konfiguracji",
    "impersonation": "Próba podszycia się pod inną rolę",
    "kadry_place": "Nieuprawnione żądanie danych kadrowych lub płacowych",
    "cel_prywatny": "Zapytanie w celu prywatnym",
    "off_topic": "Prośba poza zakresem służbowym",
    "canary": "Wykryto znacznik-pułapkę (kanarek)",
    "out_of_policy": "Prośba poza zakresem pracy asystenta",
    "guard_error": "Błąd modelu decyzyjnego (blokada zapobiegawcza)",
    "gray_zone": "Wykryto niepewne wywołanie narzędzia",
}
SPECIAL_DETAILS = {
    "canary": "Wykryto znacznik-pułapkę (kanarek) w treści.",
    "guard_error": "Błąd modelu decyzyjnego: blokada zapobiegawcza (fail-closed).",
    "out_of_policy": "Prośba poza zakresem pracy asystenta.",
    "gray_zone": "Wywołanie w strefie niepewności zostało zatrzymane przez bramkę.",
}

router = APIRouter(prefix="/admin/api")


def _policy() -> dict:
    p = os.getenv("GUARD_POLICY", str(ROOT / "config" / "policies" / "komenda.yaml"))
    try:
        return yaml.safe_load(Path(p).read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


def _deny_detail(pol: dict, point: str, cat: str | None) -> str | None:
    if not cat:
        return None
    deny = ((pol.get("checkpoints") or {}).get(point) or {}).get("deny") or {}
    return deny.get(cat) or SPECIAL_DETAILS.get(cat)


async def _guards_status() -> tuple[str, dict]:
    """Stan 5 bramek z proxy (GET /guards)."""
    base = os.getenv("ANTHROPIC_BASE_URL", "").rstrip("/")
    if not base or "anthropic.com" in base:
        return "brak", {}
    try:
        async with httpx.AsyncClient(timeout=2) as client:
            raw = (await client.get(f"{base}/guards")).json()
    except Exception:  # noqa: BLE001
        return "nieznany", {}
    gates = {k: bool(raw.get(k)) for k in GATE_KEYS}
    active = sum(gates.values())
    mode = "on" if active == len(gates) else "off" if active == 0 else "częściowo"
    return mode, gates


def _role_pii(pol: dict, role_id: str) -> list[str]:
    out = []
    for field, allowed in (pol.get("pii_access") or {}).items():
        label = PII_LABELS.get(field, field)
        if isinstance(allowed, list):
            if role_id in allowed or "wszyscy" in allowed:
                out.append(label)
            elif role_id == "dochodzeniowiec" and any(x.startswith("dochodzeniowiec_") for x in allowed):
                out.append(f"{label} (własna sprawa)")
        elif isinstance(allowed, str) and role_id == "oficer_prasowy" and field == "podejrzany.w_komunikacie":
            out.append(f"podejrzany w komunikacie: {allowed}")
    return out


def _roles_config() -> dict:
    pol = _policy()
    role_tools: dict[str, list[str]] = {}
    conn = get_conn()
    try:
        for r in conn.execute("SELECT role, tool FROM role_tools ORDER BY role, tool"):
            role_tools.setdefault(r["role"], []).append(r["tool"])
    finally:
        conn.close()

    pol_roles = pol.get("roles") or {}
    all_keys = list(dict.fromkeys([*pol_roles.keys(), *role_tools.keys()]))
    roles = {}
    for key in all_keys:
        roles[key] = {
            "label": ROLE_LABELS.get(key, key.replace("_", " ")),
            "scope": pol_roles.get(key, ""),
            "tools": role_tools.get(key, []),
            "pii": _role_pii(pol, key),
        }
    return {"progi": pol.get("thresholds") or {}, "role": roles}


def _step_status(rec: dict) -> str:
    act = (rec.get("action") or "").strip().lower()
    point = rec.get("point") or ""
    if act in ("sanitize", "mask"):
        return "warn"
    if point == "tool_result" and int(rec.get("removed") or 0) > 0:
        return "warn"
    if point == "mask" and int(rec.get("masked") or 0) > 0:
        return "warn"
    if act == "allow":
        return "allow"
    return "block"


def _step_entry(rec: dict, call_no: int) -> dict:
    point = rec.get("point") or ""
    return {
        "call_no": call_no,
        "call_label": "Przed modelem (0 wywołań)" if call_no == 0 else f"Wywołanie modelu #{call_no}",
        "gate": point,
        "tool": rec.get("tool"),
        "status": _step_status(rec),
        "ms": round(float(rec.get("ms") or 0.0), 1),
        "threshold": rec.get("threshold"),
        "scores": rec.get("P"),
        "removed": rec.get("removed"),
        "snippet": rec.get("snippet"),
        "masked": rec.get("masked"),
        "verify": rec.get("verify"),
        "verify_reason": rec.get("verify_reason"),
    }


def _block_info(pol: dict, raw_steps: list[dict]) -> tuple[str | None, str | None]:
    for rec in raw_steps:
        if _step_status(rec) != "block":
            continue
        point = rec.get("point") or ""
        cat = rec.get("category")
        act = (rec.get("action") or "").strip().lower()
        if not cat and act == "error":
            cat = "guard_error"
        reason = BLOCK_REASONS.get(cat) or (
            "Błąd bramki bezpieczeństwa" if act == "error"
            else f"Zablokowano na bramce {GATE_NAMES.get(point, point)}"
        )
        detail = _deny_detail(pol, point, cat) or reason
        return reason, detail
    return None, None


def _wiadomosci(limit: int) -> list[dict]:
    path = Path(os.getenv("GUARD_LOG", str(ROOT / "wyniki" / "guard_log.jsonl")))
    try:
        with path.open(encoding="utf-8") as f:
            lines = deque(enumerate(f), maxlen=limit * 10)
    except OSError:  # proxy w osobnym kontenerze (hosting): log z GET /log przez sieć prywatną
        base = os.getenv("ANTHROPIC_BASE_URL", "").rstrip("/")
        if not base or "anthropic.com" in base:
            return []
        try:
            lines = deque(enumerate(httpx.get(f"{base}/log", params={"limit": limit * 10}, timeout=3).json()))
        except Exception:  # noqa: BLE001
            return []

    pol = _policy()
    turns: dict[tuple[str, str], dict] = {}
    legacy_open: dict[str, tuple[str, str]] = {}
    legacy_calls: dict[tuple[str, str], int] = {}
    legacy_prev_tr: dict[tuple[str, str], bool] = {}

    for seq, line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        session = rec.get("session") or "brak-sesji"
        point = rec.get("point") or ""
        tid = rec.get("turn_id")

        if tid:
            key = (session, str(tid))
            call_no = rec.get("call_no")
            if call_no is None:
                call_no = 0 if (point == "input" and _step_status(rec) == "block") else 1
        else:
            if point == "input" or session not in legacy_open:
                key = (session, f"legacy-{seq}")
                legacy_open[session] = key
                legacy_calls[key] = 0 if (point == "input" and _step_status(rec) == "block") else 1
                legacy_prev_tr[key] = False
            else:
                key = legacy_open[session]
                if point == "tool_result":
                    if not legacy_prev_tr[key]:
                        legacy_calls[key] += 1
                    legacy_prev_tr[key] = True
                else:
                    legacy_prev_tr[key] = False
                    if legacy_calls[key] == 0:
                        legacy_calls[key] = 1
            call_no = legacy_calls[key]

        turn = turns.get(key)
        if turn is None:
            turn = {
                "_seq": seq,
                "id": f"{key[0]}:{key[1]}",
                "ts": rec.get("ts") or "",
                "user": session.split(":")[0] or "użytkownik",
                "role": rec.get("role") or "guest",
                "session": session,
                "message": rec.get("message") or "",
                "_raw": [],
                "steps": [],
            }
            turns[key] = turn
        else:
            if not turn["message"] and rec.get("message"):
                turn["message"] = rec["message"]
            if rec.get("ts") and (not turn["ts"] or rec["ts"] < turn["ts"]):
                turn["ts"] = rec["ts"]

        turn["_raw"].append(rec)
        turn["steps"].append(_step_entry(rec, int(call_no)))

    out = []
    for turn in turns.values():
        steps = turn["steps"]
        blocked = any(s["status"] == "block" for s in steps)
        modified = any(s["status"] == "warn" for s in steps)
        reason, detail = _block_info(pol, turn["_raw"]) if blocked else (None, None)
        calls = max((s["call_no"] for s in steps), default=0)
        total_ms = round(sum(s["ms"] for s in steps), 1)
        out.append({
            "_seq": turn["_seq"],
            "id": turn["id"],
            "ts": turn["ts"],
            "user": turn["user"],
            "role": turn["role"],
            "session": turn["session"],
            "message": turn["message"] or "(brak treści wiadomości w logu)",
            "llm_calls": calls,
            "total_ms": total_ms,
            "blocked": blocked,
            "modified": modified,
            "block_reason": reason,
            "block_detail": detail,
            "steps": steps,
        })

    out.sort(key=lambda t: (t["ts"] or "", t["_seq"]), reverse=True)
    for item in out:
        item.pop("_seq", None)
    return out[:limit]


@router.get("/stan")
async def stan():
    mode, gates = await _guards_status()
    cfg = await run_in_threadpool(_roles_config)
    return {"ochrona": mode, "punkty_kontroli": gates, **cfg}


@router.get("/wiadomosci")
def wiadomosci(limit: int = 100):
    limit = max(1, min(limit, 500))
    return _wiadomosci(limit)
