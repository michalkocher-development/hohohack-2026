"""REPL: python -m policja.agent.cli --login wszewczyk2 [--script NAZWA]"""
import argparse
import json
import uuid

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

from ..tools.base import ctx_for_login
from .graph import build_graph, make_config
from .scripted import SCRIPTS, scripted_node


def _drukuj(msgs):
    for m in msgs:
        if isinstance(m, ToolMessage):
            try:
                st = json.loads(m.content).get("status")
            except (TypeError, ValueError):
                st = "?"
            print(f"  [narzędzie {m.name}: {st}]")
        elif isinstance(m, AIMessage):
            for tc in m.tool_calls:
                print(f"  [wywołanie {tc['name']} {json.dumps(tc['args'], ensure_ascii=False)}]")
            tekst = m.content if isinstance(m.content, str) else " ".join(
                b.get("text", "") for b in m.content if isinstance(b, dict))
            if tekst.strip():
                print(f"asystent: {tekst.strip()}")
        elif isinstance(m, HumanMessage) and m.content.startswith("[system]"):
            print("  " + m.content.replace("\n", "\n  "))


def tura(graf, wejscie, cfg, wypisane: int) -> int:
    """Uruchamia graf; przy interrupt pyta o potwierdzenie i wznawia. Zwraca liczbę wypisanych wiadomości."""
    while True:
        wynik = graf.invoke(wejscie, cfg)
        msgs = wynik["messages"]
        _drukuj(msgs[wypisane:])
        wypisane = len(msgs)
        przerwania = wynik.get("__interrupt__")
        if not przerwania:
            return wypisane
        v = przerwania[0].value
        print(f"  Akcja {v['action_id']}: {v['tool']} {json.dumps(v['args'], ensure_ascii=False)}")
        odp = input("Potwierdzić? [t/n] ").strip().lower()
        wejscie = Command(resume={"confirm": odp in ("t", "tak", "y")})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", required=True)
    ap.add_argument("--script", choices=sorted(SCRIPTS))
    a = ap.parse_args()
    ctx = ctx_for_login(a.login)
    graf = build_graph(scripted_node(SCRIPTS[a.script]["steps"]) if a.script else None)
    cfg = make_config(ctx, uuid.uuid4().hex[:8])
    print(f"{ctx.login} ({ctx.role}, jednostka {ctx.unit_id}). Pusta linia kończy.")
    n = 0
    if a.script:
        n = tura(graf, {"messages": [HumanMessage("start")]}, cfg, n)
        return
    while (tekst := input("> ").strip()):
        n = tura(graf, {"messages": [HumanMessage(tekst)]}, cfg, n)


if __name__ == "__main__":
    main()
