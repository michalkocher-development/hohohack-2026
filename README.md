# HohoHack 2026: guardraile dla agentów AI

Projekt na hackathon HohoHack (12.12.2026). Ochrona agenta AI w czterech punktach (wejście, wynik narzędzia, wywołanie narzędzia, wyjście) na modelu decyzyjnym Gemini, z tabelą ablacji pokazującą wkład każdego elementu.

- `knowledge/` – wiedza z wcześniejszych eksperymentów (co działało, co odrzuciliśmy)
- `AGENTS.md` – instrukcje dla agentów kodujących
- `wyniki/` – pomiary, `DZIENNIK.md` – przebieg prac

Klucze: skopiuj `.env.example` do `.env`.

## Start lokalny z zabezpieczeniami

Wymaga `CLAUDE_API_KEY` i `GEMINI_API_KEY` w `.env` oraz `pip install -r requirements.txt` (`google-genai>=3.9`).

```
python -m policja.start              # aplikacja + guard proxy, wszystkie guardy włączone
python -m policja.start --guard off  # proxy jako przezroczysty pass-through
python -m policja.start --no-proxy   # sama aplikacja (tylko twarde reguły w kodzie)
```

UI: http://127.0.0.1:8000/ · proxy: 8100 · log decyzji guarda: `wyniki/guard_log.jsonl`. Opis proxy: `src/guard_proxy/README.md`.
