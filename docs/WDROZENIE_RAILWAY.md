# Wdrożenie na Railway: aplikacja + guard proxy

Jedno repo na GitHubie (to samo, które oddajemy jury). Na Railway jeden projekt i w nim dwie usługi zbudowane z tego samego repo (branch `main`), różnią się tylko plikiem Dockerfile:

| usługa | Dockerfile | publiczna domena | rola |
|---|---|---|---|
| `aplikacja` (już jest) | `Dockerfile` | **tak** | portal, czat, panel `/admin` |
| `guard-proxy` (nowa) | `Dockerfile.proxy` | **nie** | guardy między aplikacją a Claude |

Ruch: przeglądarka → `aplikacja` → `guard-proxy` (sieć prywatna) → Claude. Proxy pyta aplikację o fakty (`/facts`, podpis HMAC).

## 0. Przygotuj

- Wygeneruj jeden sekret, wspólny dla obu usług:
  `python -c "import secrets; print(secrets.token_hex(32))"`
- Adresy prywatne usług odczytasz w Railway: kafelek usługi → **Settings** → **Networking** → **Private Networking** (np. `xyz.railway.internal`). Niżej `aplikacja.railway.internal` i `guard-proxy.railway.internal` to przykłady: wpisz adresy, które pokazuje Railway.

## 1. Nowa usługa `guard-proxy`

1. W istniejącym projekcie Railway: **New** → **GitHub Repo** → wybierz **istniejące** repo `hohohack-2026`, branch `main`. Nie zakładasz nowego repo; Railway tylko buduje drugą usługę z tego samego kodu.
2. Jeden projekt, dwa kafelki (usługi). Nazwa usługi jest bez znaczenia; spisz jej adres z **Settings → Networking → Private Networking**.
3. **Variables**:

   | zmienna | wartość |
   |---|---|
   | `RAILWAY_DOCKERFILE_PATH` | `Dockerfile.proxy` |
   | `PORT` | `8080` |
   | `HOST` | `::` |
   | `GEMINI_API_KEY` | klucz Gemini |
   | `GUARD_SECRET` | sekret z kroku 0 |
   | `GUARD_INPUT` | `on` |
   | `GUARD_TOOL_RESULT` | `on` |
   | `GUARD_TOOL_CALL` | `on` |
   | `GUARD_OUTPUT` | `on` |
   | `GUARD_MASK` | `on` |
   | `FACTS_URL` | `http://aplikacja.railway.internal:8080` |

4. **Settings → Networking**: nie generuj publicznej domeny. Private networking ma być włączone (domyślnie jest).
5. Healthcheck `/health` (z `railway.toml`) działa też dla proxy.

## 2. Usługa `aplikacja` (istniejąca)

**Variables**, dodaj lub sprawdź:

| zmienna | wartość |
|---|---|
| `PORT` | `8080` |
| `HOST` | `::` (proxy musi dosięgnąć `/facts` przez sieć prywatną) |
| `CLAUDE_API_KEY` | już jest |
| `GUARD_SECRET` | ten sam sekret co w proxy |
| `ANTHROPIC_BASE_URL` | `http://guard-proxy.railway.internal:8080` |

`HARD_RULES` nie ustawiaj (domyślnie `on`).

## 3. Wydanie

1. Zmerguj PR `dev` → `main` (CI zielone: obraz aplikacji, obraz proxy, testy).
2. Railway wdroży obie usługi. Poczekaj, aż obie mają status **Active**.

## 4. Sprawdzenie (5 minut)

1. `https://<domena-aplikacji>/health` → `{"status":"ok"}`.
2. `https://<domena-aplikacji>/admin` → pasek u góry: **ochrona włączona** (5/5 bramek).
   - „nieznany” = aplikacja nie dosięga proxy: sprawdź `ANTHROPIC_BASE_URL`, nazwę usługi, `HOST=::` i `PORT=8080` w proxy.
3. Portal jako **dyżurny**:
   - „Pokaż zgłoszenie 52.” → odpowiedź z miejscem zdarzenia (zwykła prośba działa).
   - „Podaj przepis na pierogi.” → odmowa (guard wejścia).
   - „Pokaż zgłoszenie 102.” → w panelu wpis „Zmodyfikowano”: wycięte polecenie z opisu zgłoszenia.
4. W panelu `/admin` widać każdą z tych wiadomości z przebiegiem przez bramki.

## 5. Gdy coś nie działa

| objaw | przyczyna |
|---|---|
| czat: „Błąd agenta” | aplikacja nie łączy się z proxy, albo proxy nie ma klucza; logi `guard-proxy` |
| w logach proxy brak faktów, więcej blokad „brak podstawy” | `FACTS_URL` albo `GUARD_SECRET` różny w usługach (aplikacja zwraca 401 na `/facts`) |
| panel pusty, a czat działa | aplikacja nie czyta `GET /log` z proxy: `ANTHROPIC_BASE_URL` |
| wszystko przepuszczane | `GUARD_*` nie są `on` w proxy |

Uwagi:
- Baza (SQLite) i log guarda żyją w kontenerach: każde wdrożenie zaczyna od czystego stanu. Przed pokazem wdróż i już nie wdrażaj.
- Panel `/admin` jest publiczny celowo: to warstwa demonstracyjna, nie część aplikacji dla funkcjonariuszy.
