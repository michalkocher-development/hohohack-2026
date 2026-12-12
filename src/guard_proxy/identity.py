"""Tożsamość w podpisanych nagłówkach X-Guard-*. HMAC-SHA256(GUARD_SECRET, user|role|unit|session)."""
import hashlib
import hmac
import os
import time
from dataclasses import dataclass
from urllib.parse import quote, unquote

PREFIX = "x-guard-"


@dataclass(frozen=True)
class Requester:
    user: str
    role: str
    unit: str
    session: str
    verified: bool

    def as_dict(self) -> dict:
        return {"user": self.user, "role": self.role, "unit": self.unit, "session": self.session,
                "verified": self.verified}


def _sig(user: str, role: str, unit: str, session: str, secret: str) -> str:
    msg = "|".join((user, role, unit, session)).encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


def sign_headers(user: str, role: str, unit, session: str, secret: str | None = None) -> dict:
    """Nagłówki dla klienta (agenta). Bez GUARD_SECRET: pusty słownik (proxy uzna gościa)."""
    secret = secret if secret is not None else os.getenv("GUARD_SECRET", "")
    if not secret:
        return {}
    unit = str(unit)
    return {"X-Guard-User": quote(user), "X-Guard-Role": quote(role), "X-Guard-Unit": quote(unit),
            "X-Guard-Session": quote(session), "X-Guard-Sig": _sig(user, role, unit, session, secret)}


def sign_facts(body: bytes, secret: str, ts: int | None = None) -> dict:
    """Nagłówki podpisu zapytania POST /facts: HMAC-SHA256(secret, "<ts>." + body)."""
    ts = str(int(time.time()) if ts is None else ts)
    sig = hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    return {"X-Guard-Ts": ts, "X-Guard-Sig": sig}


def verify(headers, secret: str | None = None) -> Requester:
    """Zły lub brak podpisu = guest (user/unit puste, sesja z nagłówka tylko do liczników)."""
    secret = secret if secret is not None else os.getenv("GUARD_SECRET", "")
    g = lambda k: unquote(headers.get(k) or "")  # noqa: E731
    user, role, unit, session, sig = (g("x-guard-user"), g("x-guard-role"), g("x-guard-unit"),
                                      g("x-guard-session"), headers.get("x-guard-sig") or "")
    if secret and sig and hmac.compare_digest(sig, _sig(user, role, unit, session, secret)):
        return Requester(user, role, unit, session or "default", True)
    return Requester("anon", "guest", "", session or "anon", False)
