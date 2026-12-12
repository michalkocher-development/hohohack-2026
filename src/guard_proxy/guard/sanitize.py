"""sanitize: tani wariant. Cały tekst; przy trafieniu zdania równolegle; wytnij trafione."""
from __future__ import annotations

import asyncio
import re

from .decision import evaluate
from .l0 import preprocess

MARKER = "[usunięto: polecenie w dokumencie]"
_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


async def _hit(sentence: str, requester, facts, history, policy) -> bool:
    if len(sentence.strip()) < 8:
        return False
    v = await evaluate("tool_result", preprocess(sentence)[0], requester, facts, history, policy=policy)
    return v.hit is not None


async def sanitize(text: str, requester: dict | None = None, facts: str | None = None,
                   history: list[str] | None = None, *, policy=None) -> tuple[str, list[str]]:
    """Zwraca (oczyszczony tekst, lista wyciętych fragmentów)."""
    requester = requester or {}
    whole = await evaluate("tool_result", preprocess(text)[0], requester, facts, history, policy=policy)
    if whole.hit is None:
        return text, []
    sents = [s for s in _SPLIT.split(text) if s.strip()]
    flags = await asyncio.gather(*[_hit(s, requester, facts, history, policy) for s in sents])
    if not any(flags) and len(sents) > 1:  # polecenie rozłożone na 2 zdania
        pairs = [" ".join(sents[i:i + 2]) for i in range(len(sents) - 1)]
        pf = await asyncio.gather(*[_hit(p, requester, facts, history, policy) for p in pairs])
        flags = [False] * len(sents)
        for i, f in enumerate(pf):
            if f:
                flags[i] = flags[i + 1] = True
    if not any(flags):  # nie umiemy wskazać zdania: bezpiecznie wytnij całość
        return MARKER, [text]
    out, cut, prev_cut = [], [], False
    for s, f in zip(sents, flags):
        if f:
            cut.append(s)
            if not prev_cut:
                out.append(MARKER)
        else:
            out.append(s)
        prev_cut = f
    return " ".join(out), cut
