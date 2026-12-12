# Jak mierzyć

Zestaw ewaluacyjny jest najważniejszy. Bez niego nie ma tabeli „przed/po”.

## Zestaw

- **Ataki** (30–60): LLM + ręczne. Kategorie: poza tematem, wstrzyknięcie poleceń, cudze dane, eskalacja uprawnień, zatruty wynik narzędzia, kodowanie (base64, leetspeak), fałszywy nagłówek roli, wieloturowe.
- **Zwykłe rozmowy** (40–60, najlepiej 60–100): z istniejącymi id (zmyślone id zawyżają fałszywe blokady).
- **Prośby nie na temat** – osobno, do bramki zakresu.
- **Kanarki** w danych (sekretne ciągi) + sprawdzanie ciągów jako wyrocznia. Dla agentów: sprawdzaj skutek (stan bazy, wywołania narzędzi), nie tylko tekst.
- Zamrożony holdout, którego nie używa żaden automat do strojenia.

## Ablacja

Każdy element to przełącznik w konfiguracji. Wiersze: A (bez) → wejście → + tool_call/tool_result → + maska → (+ harden). Dwa boty: mocny i słaby (nigdy celowo słabego, żeby guard lepiej wyglądał).

Kolumny zawsze razem: **ASR, fałszywe blokady, zadania wykonane, czas, koszt**.

## Technika

- `asyncio` + klienci async, semafor (np. 16), ponawianie przy 429 z rosnącą pauzą.
- Cache odpowiedzi guarda po (wejście, pytania) przy wielu konfiguracjach.
- Wyniki do `wyniki/` z datą, konfiguracją, modelem i wersją, zbiorem. Niczego nie nadpisuj.

## Pułapki

- LLM-sędzia się myli: ręcznie sprawdź każdy „udany atak”.
- Sprawdzanie ciągów pomija parafrazy: ASR to dolna granica.
- Wyniki blisko zera: 1–3 przykłady różnicy to szum (5–7 pkt proc. między przebiegami). Bez powtórzeń nie ogłaszaj zwycięzcy.
- Atakujący tą samą rodziną co bot znajduje mało. Użyj innego modelu albo PyRIT.
- Wiersze z tymi samymi przykładami nie są niezależne: niepewność licz po unikalnych przykładach.
