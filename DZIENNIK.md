
## Baza danych Postgres (Zimowo)
Generator db/generuj_baze.py tworzy teraz db/schema.sql i db/seed.sql (33 tabele, 2149 wierszy, PK, FK, indeksy, CHECK, opisy kolumn). docker compose up ładuje bazę do postgres:16, sprawdzone. Poprawione 3 za krótkie typy (health_category, threat_map_entries.status, cases.status). Dalej: podpiąć narzędzia agenta do bazy.

## Frontend: strona komendy
Portal KMP Zimowo w frontend/ (HTML+CSS+JS, bez budowania, `python3 -m http.server`). 13 ról z przełącznikiem, menu i pulpit zależne od roli, maskowanie PESEL/adresów/telefonów z „Pokaż” tylko dla uprawnionych, blok akcji do zatwierdzenia z cofaniem, czat z widocznym narzędziem i oznaczonymi odmowami. Agent na razie mock, gotowy kontrakt API (`?agent=URL`). Sprawdzone w przeglądarce: wszystkie role i moduły bez błędów. Dalej: podpiąć prawdziwego agenta, strona konfiguracji i logów.
