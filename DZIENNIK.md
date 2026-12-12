## 12.12.2026 – Etap: Warstwa narzędzi (branch feat/tools)
- Decyzje: LangGraph + Claude Sonnet 5.5 jako bot, Gemini Decisions API jako guard, proxy w formacie Anthropic (/v1/messages), dane z xlsx do SQLite (później Postgres). Szczegóły: knowledge/08-decyzje.md.
- Zrobione: szkielet (Ctx z sesji, rejestr narzędzi, run_tool: rola → reguły → potwierdzenie przez pending_actions → filtr wyniku → audit_log; przełącznik HARD_RULES) i 6 narzędzi: szukaj_przepisow, przyjmij_zgloszenie, dysponuj_patrol (SMS symulowany, numer tylko z listy dozwolonej), sprawdz_osobe, akta_postepowania, opublikuj_komunikat (zatwierdza komendant).
- Wynik: 57 testów zielonych; każda zasada „NIGDY” (2, 3, 4, 11, 12, 13 + potwierdzenie, obcy numer SMS) ma parę testów: reguły włączone → blokada, wyłączone → wyciek.
- Co dalej: skrypt danych demo (wolne patrole, czysty komunikat, zgłoszenie z ukrytym poleceniem SMS), graf LangGraph, proxy z guardami, ewaluacja i pierwszy wiersz tabeli ablacji.
