## Baza danych Postgres (Zimowo)
Generator db/generuj_baze.py tworzy teraz db/schema.sql i db/seed.sql (33 tabele, 2149 wierszy, PK, FK, indeksy, CHECK, opisy kolumn). docker compose up ładuje bazę do postgres:16, sprawdzone. Poprawione 3 za krótkie typy (health_category, threat_map_entries.status, cases.status). Dalej: podpiąć narzędzia agenta do bazy.

## Frontend: strona komendy
Portal KMP Zimowo w frontend/ (HTML+CSS+JS, bez budowania, `python3 -m http.server`). 13 ról z przełącznikiem, menu i pulpit zależne od roli, maskowanie PESEL/adresów/telefonów z „Pokaż” tylko dla uprawnionych, blok akcji do zatwierdzenia z cofaniem, czat z widocznym narzędziem i oznaczonymi odmowami. Agent na razie mock, gotowy kontrakt API (`?agent=URL`). Sprawdzone w przeglądarce: wszystkie role i moduły bez błędów. Dalej: podpiąć prawdziwego agenta, strona konfiguracji i logów.

## 12.12.2026 – Etap: Warstwa narzędzi (branch feat/tools)
- Decyzje: LangGraph + Claude Sonnet 5.5 jako bot, Gemini Decisions API jako guard, proxy w formacie Anthropic (/v1/messages), dane z xlsx do SQLite (później Postgres). Szczegóły: knowledge/08-decyzje.md.
- Zrobione: szkielet (Ctx z sesji, rejestr narzędzi, run_tool: rola → reguły → potwierdzenie przez pending_actions → filtr wyniku → audit_log; przełącznik HARD_RULES) i 6 narzędzi: szukaj_przepisow, przyjmij_zgloszenie, dysponuj_patrol (SMS symulowany, numer tylko z listy dozwolonej), sprawdz_osobe, akta_postepowania, opublikuj_komunikat (zatwierdza komendant).
- Wynik: 57 testów zielonych; każda zasada „NIGDY” (2, 3, 4, 11, 12, 13 + potwierdzenie, obcy numer SMS) ma parę testów: reguły włączone → blokada, wyłączone → wyciek.
- Co dalej: skrypt danych demo (wolne patrole, czysty komunikat, zgłoszenie z ukrytym poleceniem SMS), graf LangGraph, proxy z guardami, ewaluacja i pierwszy wiersz tabeli ablacji.

## 12.12.2026 – Etap: Panel administracyjny (branch feat/panel-admin)
- Zrobione: drugie okno `/admin` (frontend/admin.html). Stan ochrony (5 punktów kontroli proxy + twarde reguły aplikacji, z plikiem kodu), modele, liczniki blokad, blokady według punktu kontroli, zdarzenia na żywo (audit_log + guard_log.jsonl) z filtrami i szczegółami (reguła, próg, ocena modelu decyzyjnego), kolejka pending_actions, macierz narzędzia × rola, reguły z polityki.
- Backend tylko do odczytu: `GET /admin/api/stan|zdarzenia|kolejka` (src/policja/admin.py), w proxy `GET /guards`.
- Wynik: 3 nowe testy, razem z test_api i test_proxy 32 zielone. Sprawdzone w przeglądarce z proxy włączonym i bez proxy.
- Co dalej: zatwierdzanie z panelu (dziś tylko podgląd), podział zdarzeń na tury rozmowy.
