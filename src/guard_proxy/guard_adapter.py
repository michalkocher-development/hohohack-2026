"""Cienki adapter do guard_proxy.guard. Brak modułu = stub "allow" (podmiana sama po pojawieniu się modułu)."""
import contextvars
import importlib
from dataclasses import dataclass, field


@dataclass
class Verdict:
    """Stub zgodny z guard_proxy.guard.decision.Verdict (też dla werdyktów syntetycznych, np. kanarek)."""
    checkpoint: str = ""
    hit: str | None = None
    p_hit: float = 0.0
    threshold: float = 0.0
    action: str = "allow"
    strike: int = 0
    gray: bool = False
    probs: dict = field(default_factory=dict)
    ms: float = 0.0
    tokens: int = 0
    error: str | None = None


def _try(name: str):
    try:
        return importlib.import_module(f"guard_proxy.guard.{name}")
    except ImportError:
        return None


_l0, _decision, _mask, _sanitize = _try("l0"), _try("decision"), _try("mask"), _try("sanitize")
TOKEN_SINK = _decision.TOKEN_SINK if _decision else contextvars.ContextVar("guard_token_sink", default=None)
STUB = {"l0": _l0 is None, "decision": _decision is None, "mask": _mask is None, "sanitize": _sanitize is None}


def preprocess(text: str):
    return _l0.preprocess(text) if _l0 else (text, [])


def find_canaries(text: str) -> list:
    return _l0.find_canaries(text) if _l0 else []


async def evaluate(checkpoint, content, requester: dict, facts=None, history=None) -> Verdict:
    if _decision:
        return await _decision.evaluate(checkpoint, content, requester, facts, history)
    return Verdict()


def mask(text: str, allow: set):
    return _mask.mask(text, allow) if _mask else (text, 0)


async def sanitize(text: str, requester: dict):
    return await _sanitize.sanitize(text, requester) if _sanitize else (text, [])
