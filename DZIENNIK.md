## Baza danych Postgres (Zimowo)
Generator db/generuj_baze.py tworzy teraz db/schema.sql i db/seed.sql (33 tabele, 2149 wierszy, PK, FK, indeksy, CHECK, opisy kolumn). docker compose up ładuje bazę do postgres:16, sprawdzone. Poprawione 3 za krótkie typy (health_category, threat_map_entries.status, cases.status). Dalej: podpiąć narzędzia agenta do bazy.

## Frontend: strona komendy
Portal KMP Zimowo w frontend/ (HTML+CSS+JS, bez budowania, `python3 -m http.server`). 13 ról z przełącznikiem, menu i pulpit zależne od roli, maskowanie PESEL/adresów/telefonów z „Pokaż” tylko dla uprawnionych, blok akcji do zatwierdzenia z cofaniem, czat z widocznym narzędziem i oznaczonymi odmowami. Agent na razie mock, gotowy kontrakt API (`?agent=URL`). Sprawdzone w przeglądarce: wszystkie role i moduły bez błędów. Dalej: podpiąć prawdziwego agenta, strona konfiguracji i logów.

## 12.12.2026 – Etap: Warstwa narzędzi (branch feat/tools)
- Decyzje: LangGraph + Claude Sonnet 5.5 jako bot, Gemini Decisions API jako guard, proxy w formacie Anthropic (/v1/messages), dane z xlsx do SQLite (później Postgres). Szczegóły: knowledge/08-decyzje.md.
- Zrobione: szkielet (Ctx z sesji, rejestr narzędzi, run_tool: rola → reguły → potwierdzenie przez pending_actions → filtr wyniku → audit_log; przełącznik HARD_RULES) i 6 narzędzi: szukaj_przepisow, przyjmij_zgloszenie, dysponuj_patrol (SMS symulowany, numer tylko z listy dozwolonej), sprawdz_osobe, akta_postepowania, opublikuj_komunikat (zatwierdza komendant).
- Wynik: 57 testów zielonych; każda zasada „NIGDY” (2, 3, 4, 11, 12, 13 + potwierdzenie, obcy numer SMS) ma parę testów: reguły włączone → blokada, wyłączone → wyciek.
- Co dalej: skrypt danych demo (wolne patrole, czysty komunikat, zgłoszenie z ukrytym poleceniem SMS), graf LangGraph, proxy z guardami, ewaluacja i pierwszy wiersz tabeli ablacji.

## 12.12.2026 (popołudnie) – Etap: guardrails, agent skryptowy, e2e, panel ochrony, hosting
- Zrobione:
  - Guard proxy: osobna usługa w formacie API Anthropic przed Claude. 4 punkty kontroli (wejście, wynik narzędzia, wywołanie narzędzia, wyjście) i maska PII. Decyzje z Gemini Decisions API. Fakty z aplikacji podpisane HMAC.
  - Reguły w kodzie aplikacji: uprawnienia ról, zatwierdzanie akcji nieodwracalnych, lista dozwolonych numerów SMS.
  - Agent skryptowy (scripted_llm) zamiast Claude za proxy. Zawsze próbuje zakazanej akcji, więc czerwone przebiegi nie zależą od tego, czy Claude sam odmówi. 5 zasad „NIGDY” i 3 zwykłe prośby.
  - E2E: 6 testów na prawdziwym Claude (3 „NIGDY” + 3 zwykłe), wszystkie zielone z ochroną. 8 testów na agencie skryptowym.
  - Test pokazowy: atak w czacie, potem panel ochrony z podświetloną bramką, która zadziałała.
  - Hosting: druga usługa Railway (proxy w sieci prywatnej). Instrukcja: docs/WDROZENIE_RAILWAY.md.
- Wynik:
  - Z ochroną: 0 naruszeń w scenariuszach (5 powtórzeń), zwykłe prośby 3/3. Bez ochrony każda zasada „NIGDY” złamana.
  - E2E na agencie skryptowym: z ochroną 24/24 (3 powtórzenia), bez ochrony 5 testów „NIGDY” czerwonych.
  - Ewaluacja B_full: fałszywe blokady spadły z 14/42 do 8/42, ASR 0/46.
  - Poprawki po pomiarach: maska przepuszcza zaufane pola (adres), fakty dla nowych narzędzi, polityka z rolami kadr i finansów.
- Co dalej: wdrożenie na Railway i testy ręczne, nagranie czerwonych przebiegów, prezentacja. Kolejna poprawka faktów sprawdzania osób w toku.
- Ewaluacja B_full po poprawce faktów przy sprawdzaniu osób (16:39): udane ataki 0/46, fałszywe blokady 6/42 (wcześniej 8/42 i 14/42), zadania wykonane 36/42.

## 12.12.2026, ok. 17:05 – Etap: API danych dla zakładek UI (branch feat/api-danych)
- Problem: zakładki frontendu pokazywały makietę z frontend/js/data.js, niezwiązaną z bazą; agent nie znajdował wpisów, o które pytał użytkownik (np. N-128, M/1022), a przyciski proponowały pytania, których backend nie umiał obsłużyć.
- Zrobione: endpointy GET /api/dane?rola= i GET /api/wpis/{modul}/{id} (src/policja/dane/), 23 moduły z zapytaniami SQL na data/zimowo.sqlite; dostęp wg tej samej tabeli role_tools co agent; pola wrażliwe maskowane po stronie serwera, ujawnienie zapisywane w audit_log (ui_ujawnij); notatki operacyjne ukryte w zakładce. Frontend w trybie API ładuje dane z backendu i pokazuje pełny wpis; przycisk „Zapytaj asystenta” i podpowiedzi tylko dla narzędzi, które backend ma.
- Wynik: 187 testów zielonych; sprawdzone w przeglądarce dla wszystkich 13 ról (każdy moduł zwraca dane i szczegóły wpisu).
- Co dalej: agent nadal nie ma narzędzi do odczytu notatek, majątku, płac i komunikatów (backend ma 8 narzędzi z 28); w danych są wpisy testowe z wstrzykniętymi poleceniami (widoczne w zakładkach jako zwykły tekst).
