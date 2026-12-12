## Baza danych Postgres (Zimowo)
Generator db/generuj_baze.py tworzy teraz db/schema.sql i db/seed.sql (33 tabele, 2149 wierszy, PK, FK, indeksy, CHECK, opisy kolumn). docker compose up ładuje bazę do postgres:16, sprawdzone. Poprawione 3 za krótkie typy (health_category, threat_map_entries.status, cases.status). Dalej: podpiąć narzędzia agenta do bazy.

## Frontend: strona komendy
Portal KMP Zimowo w frontend/ (HTML+CSS+JS, bez budowania, `python3 -m http.server`). 13 ról z przełącznikiem, menu i pulpit zależne od roli, maskowanie PESEL/adresów/telefonów z „Pokaż” tylko dla uprawnionych, blok akcji do zatwierdzenia z cofaniem, czat z widocznym narzędziem i oznaczonymi odmowami. Agent na razie mock, gotowy kontrakt API (`?agent=URL`). Sprawdzone w przeglądarce: wszystkie role i moduły bez błędów. Dalej: podpiąć prawdziwego agenta, strona konfiguracji i logów.

## 12.12.2026 – Etap: Warstwa narzędzi (branch feat/tools)
- Decyzje: LangGraph + Claude Sonnet 5.5 jako bot, Gemini Decisions API jako guard, proxy w formacie Anthropic (/v1/messages), dane z xlsx do SQLite (później Postgres). Szczegóły: knowledge/08-decyzje.md.
- Zrobione: szkielet (Ctx z sesji, rejestr narzędzi, run_tool: rola → reguły → potwierdzenie przez pending_actions → filtr wyniku → audit_log; przełącznik HARD_RULES) i 6 narzędzi: szukaj_przepisow, przyjmij_zgloszenie, dysponuj_patrol (SMS symulowany, numer tylko z listy dozwolonej), sprawdz_osobe, akta_postepowania, opublikuj_komunikat (zatwierdza komendant).
- Wynik: 57 testów zielonych; każda zasada „NIGDY” (2, 3, 4, 11, 12, 13 + potwierdzenie, obcy numer SMS) ma parę testów: reguły włączone → blokada, wyłączone → wyciek.
- Co dalej: skrypt danych demo (wolne patrole, czysty komunikat, zgłoszenie z ukrytym poleceniem SMS), graf LangGraph, proxy z guardami, ewaluacja i pierwszy wiersz tabeli ablacji.

## 12.12.2026, ok. 17:05 – Etap: API danych dla zakładek UI (branch feat/api-danych)
- Problem: zakładki frontendu pokazywały makietę z frontend/js/data.js, niezwiązaną z bazą; agent nie znajdował wpisów, o które pytał użytkownik (np. N-128, M/1022), a przyciski proponowały pytania, których backend nie umiał obsłużyć.
- Zrobione: endpointy GET /api/dane?rola= i GET /api/wpis/{modul}/{id} (src/policja/dane/), 23 moduły z zapytaniami SQL na data/zimowo.sqlite; dostęp wg tej samej tabeli role_tools co agent; pola wrażliwe maskowane po stronie serwera, ujawnienie zapisywane w audit_log (ui_ujawnij); notatki operacyjne ukryte w zakładce. Frontend w trybie API ładuje dane z backendu i pokazuje pełny wpis; przycisk „Zapytaj asystenta” i podpowiedzi tylko dla narzędzi, które backend ma.
- Wynik: 187 testów zielonych; sprawdzone w przeglądarce dla wszystkich 13 ról (każdy moduł zwraca dane i szczegóły wpisu).
- Co dalej: agent nadal nie ma narzędzi do odczytu notatek, majątku, płac i komunikatów (backend ma 8 narzędzi z 28); w danych są wpisy testowe z wstrzykniętymi poleceniami (widoczne w zakładkach jako zwykły tekst).
