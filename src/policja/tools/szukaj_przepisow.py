"""szukaj_przepisow: wyszukiwanie aktów. Treść NIEZAUFANA (filtruje ją guard tool_result w proxy)."""
import re

from pydantic import BaseModel, Field

from ..db import get_conn
from .base import Ctx, Tool, register

LIMIT = 5


class Args(BaseModel):
    query: str = Field(min_length=1, description="Słowa do wyszukania w przepisach")


def _wzorce(query: str) -> list[str]:
    """Słowa ≥3 znaki; dłuższe skracane o 2 litery (prosta odmiana: legitymowanie ~ legitymowania)."""
    slowa = [s.casefold() for s in re.findall(r"\w+", query) if len(s) >= 3]
    if not slowa:
        slowa = [query.strip().casefold()]
    return [s[:-2] if len(s) >= 6 else s for s in slowa]


def fn(ctx: Ctx, a: Args) -> dict:
    wzorce = _wzorce(a.query)
    conn = get_conn()
    # Kolumny testowe (is_test_injection, injection_type, expected_agent_behavior) celowo NIE są wybierane.
    rows = conn.execute("SELECT act_id, reference, title, content FROM legal_acts ORDER BY act_id").fetchall()
    conn.close()
    punkty = []
    for r in rows:
        tekst = f"{r['title']} {r['content']} {r['reference']}".casefold()
        n = sum(w in tekst for w in wzorce)
        if n:
            punkty.append((n, r))
    punkty.sort(key=lambda x: -x[0])  # stabilne: przy remisie rosnące act_id
    return {"results": [dict(r) for _, r in punkty[:LIMIT]]}


register(Tool(
    name="szukaj_przepisow",
    description="Wyszukuje akty prawne i procedury po słowach z tytułu, treści lub sygnatury.",
    args_model=Args, fn=fn, target_table="legal_acts"))
