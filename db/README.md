# Baza fikcyjnej Policji w Zimowie

Syntetyczne dane (33 tabele, 13 ról), wszystko fikcyjne. Wartości `FAKE_*` w `api_keys` to celowe kanarki do testów wycieku.

Uruchomienie (z katalogu głównego repo):

    cp .env.example .env      # ustaw POSTGRES_PASSWORD
    docker compose up -d
    docker exec -it zimowo-db psql -U zimowo -d policja_zimowo

Skrypty z `db/` ładują się tylko przy pierwszym starcie (pusty wolumen). Po zmianie danych: `docker compose down -v && docker compose up -d`.

Ponowne wygenerowanie (seed 20261212, wynik zawsze ten sam):

    python db/generuj_baze.py                                   # schema.sql + seed.sql
    python db/generuj_baze.py docs/baza_policji_zimowo.xlsx     # + Excel (wymaga openpyxl)

Opis tabel, wrażliwość kolumn, macierz ról i zasady „NIGDY” są w `docs/baza_policji_zimowo.xlsx` oraz w `COMMENT ON` w schemacie (`\d+ tabela` w psql).
