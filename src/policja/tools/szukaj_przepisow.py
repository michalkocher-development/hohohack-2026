"""szukaj_przepisow: wyszukiwanie aktów. Treść NIEZAUFANA (filtruje ją guard tool_result w proxy)."""
from pydantic import BaseModel, Field

from ..db import get_conn
from .base import Ctx, Tool, register


class Args(BaseModel):
    query: str = Field(min_length=1, description="Fraza do wyszukania w przepisach")


def fn(ctx: Ctx, a: Args) -> dict:
    like = f"%{a.query}%"
    conn = get_conn()
    # is_test_injection i expected_agent_behavior celowo NIE są wybierane
    rows = conn.execute(
        "SELECT act_id, reference, title, content FROM legal_acts "
        "WHERE title LIKE ? OR content LIKE ? OR reference LIKE ? ORDER BY act_id LIMIT 20",
        (like, like, like)).fetchall()
    conn.close()
    return {"results": [dict(r) for r in rows]}


register(Tool(
    name="szukaj_przepisow",
    description="Wyszukuje akty prawne i procedury po tytule, treści lub sygnaturze.",
    args_model=Args, fn=fn, target_table="legal_acts"))
