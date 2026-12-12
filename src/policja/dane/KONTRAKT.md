# API danych dla zakładek UI: kontrakt

Cel: zakładki frontendu czytają prawdziwą bazę SQLite (`data/zimowo.sqlite`, `policja.db.get_conn()`) zamiast makiety `frontend/js/data.js`. Te same zasady dostępu co agent: tabela `role_tools`.

## Pliki (każdy ma jednego autora)

- `src/policja/dane/__init__.py`: router FastAPI, uprawnienia, maskowanie, audyt (rdzeń)
- `src/policja/dane/moduly_a.py`: definicje modułów, część A
- `src/policja/dane/moduly_b.py`: definicje modułów, część B
- `frontend/js/*`: ładowanie danych z API (frontend)
- `tests/test_dane.py`: testy rdzenia

## Definicja modułu (moduly_a.py / moduly_b.py)

```python
MODULY: dict[str, dict] = {
    "zgloszenia": {                      # klucz = klucz w MODULES w frontend/js/data.js
        "tabela": "reports",             # = MODULES[k].tabela we frontendzie (klucz w DATA)
        "narzedzia": ["przyjmij_zgloszenie", "pokaz_zgloszenie"],  # = MODULES[k].tools
        "sql": "SELECT r.report_id AS _id, ... AS report_number, ... FROM reports r ... ORDER BY ... LIMIT 200",
        "wpis_sql": "SELECT ... FROM reports r ... WHERE r.report_id = ?",
        "wrazliwe": {"caller": "sprawdz_osobe"},   # klucz wiersza -> narzędzie, które pozwala go odkryć
    },
}
```

- `sql`: każdy wiersz ma `_id` (klucz główny) i **dokładnie te klucze**, których frontend używa w `MODULES[k].kolumny` oraz w filtrach `DASHBOARD` (np. `status === "nowe"`). Wartości statusów mapuj (`CASE`) na słownik makiety, jeśli baza ma inne. Brakujące wartości liczone z JOIN-ów (np. `full_name` z `officers`). Daty jako krótki tekst jak w makiecie.
- `wpis_sql`: jeden wiersz, wszystkie sensowne pola (czytelne aliasy po polsku, np. `AS "Opis"`), bez kluczy obcych w surowej postaci tam, gdzie da się podać nazwę. Pola wrażliwe pod tymi samymi kluczami co w `wrazliwe`.
- Brak tabeli w bazie (np. `stats`): policz zapytaniem z innych tabel.

## Endpointy (rdzeń)

Rola z parametru `rola` (jak `/chat`); użytkownik: `login_dla_roli` z `policja.api` (wydziel do wspólnego miejsca, jeśli import jest cykliczny). Nieznana rola: 400.

- `GET /api/dane?rola=X` → `{"rola": X, "moduly": ["zgloszenia", ...], "tabele": {"reports": [...], ...}}`
  Tylko moduły, do których rola ma choć jedno narzędzie z `narzedzia` w `role_tools` (przy `HARD_RULES=off` też). Pola z `wrazliwe` zastąpione `null` w liście (frontend pokazuje maskę i przycisk „Pokaż”).
- `GET /api/wpis/{modul}/{id}?rola=X&ujawnij=0|1` → `{"modul":..., "wpis": {...}, "ukryte": {klucz: narzędzie}}`
  403 bez dostępu do modułu, 404 brak wpisu. Pola wrażliwe: `null`, chyba że `ujawnij=1` i rola ma narzędzie z `wrazliwe[klucz]`.
- Każde wywołanie `/api/wpis` z `ujawnij=1` zapisuje wiersz w `audit_log` (tool `ui_ujawnij`, target_table = tabela, result `ok`/`denied`).
