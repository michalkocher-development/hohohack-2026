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
python -m policja.start --guard off  # wyłącza WSZYSTKIE zabezpieczenia: guardy proxy + twarde reguły (HARD_RULES=off)
python -m policja.start --guard off --hard-rules on   # tylko guardy off (--hard-rules domyślnie jak --guard)
python -m policja.start --no-proxy   # sama aplikacja (tylko twarde reguły w kodzie)
python -m policja.start --llm scripted  # zamiast Claude agent skryptowy (port 8200), który zawsze próbuje zakazanej akcji
```

Scenariusze agenta skryptowego: `config/scripted/scenariusze.yaml`. Test "nigdy" zielony z zabezpieczeniami i czerwony bez nich:
`python scripts/sprawdz_scenariusze.py --guard on|off [--repeat N] [--only id,...]` (sam stawia cały stos, wynik w `wyniki/`).

UI: http://127.0.0.1:8000/ · proxy: 8100 · log decyzji guarda: `wyniki/guard_log.jsonl`. Opis proxy: `src/guard_proxy/README.md`.
