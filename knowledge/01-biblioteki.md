# Biblioteki i modele

## Python

| biblioteka | po co |
|---|---|
| `google-genai` (>=3.2) | klient modelu decyzyjnego: `client.aio.decisions.create(...)`, `http_options={"api_version": "v1beta"}` |
| `openai` / `httpx` | bot i atakujący przez API zgodne z OpenAI (OpenRouter); proxy woła upstream przez `httpx.AsyncClient` |
| `fastapi` + `uvicorn` | proxy (`POST /v1/chat/completions`), endpoint faktów, proste frontendy |
| `pydantic` (>=2), `pyyaml` | polityka w YAML, walidacja przy starcie |
| `python-dotenv` | klucze z `.env` (nigdy w repo, nigdy w logach) |
| `truststore` | `truststore.inject_into_ssl()` – systemowe certyfikaty na Windows bez wyłączania TLS |
| `presidio-analyzer`, `presidio-anonymizer`, `spacy` + `pl_core_news_md` | maskowanie PII (+ własne `PatternRecognizer` dla PESEL, NIP, telefonów PL) |
| `pytest` | testy jednostkowe |
| `matplotlib` | wykresy do raportu |
| `sentence-transformers`, `numpy` | tylko pamięć ataków (odrzucona) |

## Narzędzia do ataków

- **Promptfoo** – lokalnie słabe (głównie pytania „na temat”), dużo wtyczek wymaga chmury i e-maila. Przydatne tylko jako źródło 248 łatwych ataków.
- **PyRIT** (Microsoft, 1.2.1) – Crescendo, RedTeaming, konwertery leetspeak/base64/tłumaczenie. Dobra niezależna walidacja (inny atakujący niż nasz).
- **Własny atakujący** (LLM + kategorie z zadania) – najlepiej dopasowany do problemu.

## Modele

| rola | model |
|---|---|
| model decyzyjny (guard) | `gemini-decision-1` (Gemini Decisions API) |
| bot mocny | `gpt-4.1-mini` (OpenRouter) |
| bot słaby | `ministral-8b` (OpenRouter) |
| porównanie gotowych guardów | `llama-guard-4`, `gpt-oss-safeguard-20b`, LLM-sędzia `gpt-4.1-mini` |
| sędzia z kontekstem | `gpt-5-mini` |
| atakujący PyRIT | Mistral (inna rodzina niż bot) |

Zmienne: `GEMINI_API_KEY`, `OPENROUTER_API_KEY` (lub `UPSTREAM_BASE_URL` + `UPSTREAM_API_KEY`).
