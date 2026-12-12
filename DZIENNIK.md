
## Baza danych Postgres (Zimowo)
Generator db/generuj_baze.py tworzy teraz db/schema.sql i db/seed.sql (33 tabele, 2149 wierszy, PK, FK, indeksy, CHECK, opisy kolumn). docker compose up ładuje bazę do postgres:16, sprawdzone. Poprawione 3 za krótkie typy (health_category, threat_map_entries.status, cases.status). Dalej: podpiąć narzędzia agenta do bazy.
