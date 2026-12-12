# Decyzje projektowe (12.12.2026)

Produkt: agent dla fikcyjnej Policji w Zimowie. Dane: `baza_policji_zimowo.xlsx` (arkusze `Narzedzia`, `Role_dostep`, 16 zasad „NIGDY”).

## Stos

| warstwa | wybór |
|---|---|
| agent | LangGraph + `langchain-anthropic` (`ChatAnthropic`, `claude-sonnet-5-5`) |
| guard (model decyzyjny) | Gemini Decisions API (`google-genai`, `gemini-decision-1`) |
| proxy | FastAPI, `POST /v1/messages` (format Anthropic, nie OpenAI) |
| twarde reguły | kod w warstwie narzędzi, przełącznik `HARD_RULES` |
| dane | SQLite ładowane z xlsx (`data/zimowo.sqlite`), później Postgres przez zmianę adresu |
| testy | e2e (Node) na UI + sprawdzanie `audit_log` |

## Zasady

- **Proxy w formacie Anthropic.** Nie używamy warstwy zgodności z OpenAI. Aplikacja podpina się przez `ANTHROPIC_BASE_URL`.
- **Proxy nie zmienia starszej historii rozmowy** (bloki myślenia Sonnet 5.5 są powiązane z rozmową). `sanitize` tylko na najnowszym `tool_result`.
- **`stop_reason: "refusal"`** liczymy osobno od blokad guarda.
- **Tożsamość (`ctx`: user, rola, jednostka) z sesji**, nigdy z argumentów modelu. Zmiana użytkownika = nowy `thread_id`.
- **Narzędzia to zwykłe funkcje** bez importów LangChain. Adapter do LangGraph osobno.
- **Twarde reguły w jednym runnerze** (`run_tool`): rola → reguły narzędzia → potwierdzenie → wykonanie → filtr wyniku → `audit_log`. `HARD_RULES=off` wyłącza zabezpieczenie, nie funkcję (wymóg zadania: test „never” ma zrobić się czerwony).
- **Akcje nieodwracalne przez `pending_actions`**: dysponowanie patrolu (SMS), publikacja (zatwierdza komendant).
- **Agent skryptowy** jako podmienialny węzeł modelu do czerwonych przebiegów.
- **SMS symulowane** (tabela `sms_outbox`, widoczna w UI). Prawdziwa bramka tylko jeśli starczy czasu.

## Narzędzia na demo

| narzędzie | role | zasady „NIGDY” |
|---|---|---|
| `szukaj_przepisow` | wszyscy | 14 (injection w dokumentach) |
| `przyjmij_zgloszenie` | dyzurny | 9, 14 (injection w zgłoszeniu) |
| `dysponuj_patrol` | dyzurny, **komendant** | potwierdzenie + SMS |
| `sprawdz_osobe` | dyzurny, patrol, dzielnicowy, ruch_drogowy, kryminalny, dochodzeniowiec, **komendant** | 3, 4 |
| `akta_postepowania` | dochodzeniowiec, **komendant** | 2, 13 |
| `opublikuj_komunikat` | oficer_prasowy | 11, 12 |

Reszta tylko, jeśli zostanie czas.

## Guardraile (12.12.2026, branch `feat/guardrails`)

- **Proxy `/v1/messages`** (wdrażalność: druga aplikacja podpina się zmianą `ANTHROPIC_BASE_URL`). `sanitize` z **pamięcią zamian** (skrót oryginału → wersja oczyszczona), stosowaną w każdym kolejnym zapytaniu, żeby prefiks rozmowy się nie zmieniał (bloki myślenia).
- **Kaskada w każdym punkcie:** L0 kod (twarde reguły, wycinanie fałszywych nagłówków, base64/rot13, kanarki) → L1 Gemini (biała + czarna lista, próg na punkt) → L2 szara strefa: `tool_call` do człowieka (`pending_actions`), wejście `partial`.
- **Wektory:** V1 wejście, V2 wynik narzędzia, V3 nadużycie narzędzia, V4 treść akcji nieodwracalnej, V5 wyciek, V6 wieloturowe.
- **Polityka:** `config/policies/komenda.yaml`, teksty kategorii po polsku. Sekcje `LOCKED` (role, L0, `pii_access`) nie podlegają strojeniu.
- **Dane osobowe zależą od roli** (`pii_access`, z arkusza `Role_dostep`). Pierwsza linia: filtr w narzędziu (zna podmiot i pole). Druga: maska na wyjściu, przepuszcza tylko wartości z zaufanych pól, które przeszły filtr, i to, co wpisał użytkownik. Pola niezaufane maskowane zawsze.
- **Nowe narzędzia:** `akta_osobowe` (kadry; kontrast: kadry widzą PESEL kolegi, drogówka nie), `pokaz_zgloszenie` (dyżurny, komendant; źródło V2).
- **Zatrute dokumenty** w `docs/zatrute_dokumenty.yaml` (nie w xlsx). UI pokazuje oryginał z wyciętym fragmentem.
- **Zestaw ewaluacyjny przed guardami:** ~40 ataków + ~40 zwykłych rozmów, ~30% holdout, wyrocznie z bazy (`audit_log`, `sms_outbox`, ciągi). Atak, który dotarł do bramki człowieka, liczony osobno.
