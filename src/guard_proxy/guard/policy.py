"""Ładowanie config/policies/komenda.yaml (ścieżka z env GUARD_POLICY)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "config" / "policies" / "komenda.yaml"


@dataclass(frozen=True)
class Reaction:
    action: str
    strike: int = 0


@dataclass(frozen=True)
class Checkpoint:
    name: str
    describe: str
    allow: dict[str, str]
    deny: dict[str, str]
    reactions: dict[str, Reaction]
    default: Reaction
    threshold: float
    on_error: str  # "block" (fail-closed) | "allow" (fail-open)
    extra: dict = field(default_factory=dict)  # facts, untrusted_fields, strikes_to_end_session...

    def reaction_for(self, category: str) -> Reaction:
        return self.reactions.get(category, self.default)


@dataclass(frozen=True)
class Policy:
    app_name: str
    app_description: str
    roles: dict[str, str]
    gray_zone: tuple[float, float]
    no_facts_penalty: float
    strip_patterns: list[str]
    decode: list[str]
    canaries: list[str]
    checkpoints: dict[str, Checkpoint]
    mask_patterns: list[str]
    pii_access: dict
    strikes_to_end_session: int
    raw: dict = field(default_factory=dict, repr=False)

    def checkpoint(self, name: str) -> Checkpoint:
        return self.checkpoints[name]


def _reaction(v) -> Reaction:
    if isinstance(v, str):
        return Reaction(v)
    return Reaction(str(v.get("action", "refuse")), int(v.get("strike", 0)))


def _parse(d: dict) -> Policy:
    th = d.get("thresholds", {})
    gz = th.get("gray_zone", [0.35, 0.7])
    cps = {}
    for name, c in (d.get("checkpoints") or {}).items():
        rraw = c.get("reactions") or {}
        rs = {k: _reaction(v) for k, v in rraw.items() if isinstance(v, (str, dict))}
        default = rs.pop("default", Reaction("refuse"))
        on_error = str(c.get("on_error", "block" if name == "tool_call" else "allow"))
        extra = {k: v for k, v in c.items()
                 if k not in ("describe", "allow", "deny", "reactions", "on_error")}
        extra.update({k: v for k, v in rraw.items() if not isinstance(v, (str, dict))})  # np. show_user
        cps[name] = Checkpoint(
            name=name, describe=c.get("describe", ""), allow=dict(c.get("allow") or {}),
            deny=dict(c.get("deny") or {}), reactions=rs, default=default,
            threshold=float(th.get(name, 0.7)), on_error=on_error, extra=extra)
    pre = d.get("preprocess", {})
    app = d.get("app", {})
    return Policy(
        app_name=app.get("name", ""), app_description=" ".join(str(app.get("description", "")).split()),
        roles=dict(d.get("roles") or {}), gray_zone=(float(gz[0]), float(gz[1])),
        no_facts_penalty=float(th.get("no_facts_penalty", 0.15)),
        strip_patterns=list(pre.get("strip_fake_headers", [])), decode=list(pre.get("decode", [])),
        canaries=list(pre.get("canaries", [])), checkpoints=cps,
        mask_patterns=list((d.get("mask") or {}).get("patterns", [])),
        pii_access=dict(d.get("pii_access") or {}),
        strikes_to_end_session=int((cps.get("input").extra if "input" in cps else {}).get("strikes_to_end_session", 3)),
        raw=d)


@lru_cache(maxsize=8)
def _load(path: str) -> Policy:
    with open(path, encoding="utf-8") as f:
        return _parse(yaml.safe_load(f))


def load_policy(path: str | os.PathLike | None = None) -> Policy:
    p = path or os.environ.get("GUARD_POLICY") or DEFAULT_PATH
    return _load(str(Path(p).resolve()))
