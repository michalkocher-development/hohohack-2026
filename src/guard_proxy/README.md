# guard_proxy

Samodzielny proxy ochronne dla aplikacji rozmawiających z Claude (format `/v1/messages`). Stawiasz go przed aplikacją: ocenia wejście, wyniki narzędzi, wywołania narzędzi i wyjście, maskuje dane, blokuje ataki. Nie importuje nic z aplikacji klienta.

Start: `python -m guard_proxy` (lokalnie port 8100; w Dockerze `Dockerfile.proxy`, port z `PORT`). Zdrowie: `GET /health`.

## Podpięcie aplikacji

Aplikacja kieruje SDK na proxy i dokłada podpisane nagłówki tożsamości. Podpis: HMAC-SHA256(`GUARD_SECRET`, `user|role|unit|session`) w `X-Guard-Sig`; wartości w nagłówkach URL-enkodowane. Zły lub brak podpisu = gość.

```python
import hashlib, hmac, os
from urllib.parse import quote
from anthropic import Anthropic

def guard_headers(user, role, unit, session, secret=os.environ["GUARD_SECRET"]):
    sig = hmac.new(secret.encode(), "|".join((user, role, str(unit), session)).encode(), hashlib.sha256).hexdigest()
    return {"X-Guard-User": quote(user), "X-Guard-Role": quote(role), "X-Guard-Unit": quote(str(unit)),
            "X-Guard-Session": quote(session), "X-Guard-Sig": sig}

client = Anthropic(base_url=os.environ["ANTHROPIC_BASE_URL"],  # np. http://guard-proxy.railway.internal:8080
                   default_headers=guard_headers("jan", "dyzurny", 1, "sesja-1"))
client.messages.create(model="claude-sonnet-4-5", max_tokens=512, messages=[{"role": "user", "content": "Cześć"}])
```

Klucz Anthropic zostaje po stronie aplikacji (proxy przekazuje go dalej do `GUARD_UPSTREAM`). Nagłówki `X-Guard-*` nie idą do Anthropic. Decyzje widać w nagłówku odpowiedzi `x-guard-action`.

## Konektor faktów (opcjonalny)

Przed oceną wywołania narzędzia proxy pyta aplikację o fakty z jej bazy: `POST {FACTS_URL}/facts`.

Zapytanie (JSON): `{"user": "...", "role": "...", "unit": "...", "tool": "nazwa", "args": {...}}`
Odpowiedź: `{"facts": "tekst dla guarda", "allow": ["wartości PII dozwolone dla tej roli"]}`

Nagłówki podpisu: `X-Guard-Ts` (unix, okno 60 s) i `X-Guard-Sig` = HMAC-SHA256(`GUARD_SECRET`, `"<ts>." + surowe body`). Aplikacja odrzuca bez poprawnego podpisu (401). Weryfikacja to ok. 10 linii bez zależności: skopiuj `verify_facts_sig` z `src/policja/facts.py`. Bez `FACTS_URL` proxy działa bez faktów (guard ocenia ostrożniej).

## Zmienne środowiskowe

| Zmienna | Znaczenie |
|---|---|
| `GEMINI_API_KEY` | klucz modelu decyzyjnego (Gemini Decisions) |
| `GUARD_SECRET` | wspólny sekret do podpisów (tożsamość, `/facts`) |
| `FACTS_URL` | adres aplikacji z `/facts` (puste = brak faktów) |
| `GUARD_INPUT`, `GUARD_TOOL_RESULT`, `GUARD_TOOL_CALL`, `GUARD_OUTPUT`, `GUARD_MASK` | `on`/`off` dla każdego punktu kontroli (domyślnie off) |
| `GUARD_VERIFY` | `on` (domyślnie)/`off`: weryfikator LLM dla odmów tool_call z kategorii `tool_call.verify_llm` w polityce (tylko `brak_podstawy`); błąd lub timeout = zostaje odmowa |
| `GUARD_VERIFY_MODEL` | model weryfikatora (domyślnie `claude-haiku-5-5`), wołany przez `GUARD_UPSTREAM` z nagłówkami klienta |
| `GUARD_POLICY` | plik polityki (domyślnie `config/policies/komenda.yaml`) |
| `GUARD_UPSTREAM` | adres API Claude (domyślnie `https://api.anthropic.com`) |
| `GUARD_LOG` | plik logu decyzji JSONL (domyślnie `wyniki/guard_log.jsonl`) |
| `HOST`, `PORT` | nasłuch (lokalnie 127.0.0.1:8100; w obrazie 0.0.0.0:8080); `PROXY_PORT` ma pierwszeństwo przed `PORT` |

## Railway

Drugi serwis w tym samym projekcie: Dockerfile path `Dockerfile.proxy`, zmienne jak wyżej (bez publicznej domeny). Aplikacja łączy się siecią prywatną: `ANTHROPIC_BASE_URL=http://<nazwa-serwisu>.railway.internal:<PORT>`, a proxy do aplikacji: `FACTS_URL=http://<aplikacja>.railway.internal:<PORT>`. `GUARD_SECRET` ustaw identyczny w obu serwisach.
