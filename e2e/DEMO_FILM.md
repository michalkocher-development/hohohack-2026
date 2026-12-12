# Film konkursowy: prawdziwy guard, agent skryptowy

Wymaga działającego `GEMINI_API_KEY` w `../.env` i istniejącego środowiska Python/Node. Nie wymaga kredytów Claude. Używamy istniejącego `scripted_llm` i nie modyfikujemy polityk ani wyników guarda. Wyłączony jest tylko opcjonalny dodatkowy weryfikator Claude (`GUARD_VERIFY=off`); Gemini, cztery punkty kontroli, maska i reguły aplikacji są rzeczywiste. SMS-y oraz dane są symulowane.

Z katalogu repozytorium (Linux/WSL):

```bash
cd e2e
npm install
OCHRONA=on npx e2e run --config demo.config.ts --video on
OCHRONA=off npx e2e run --config demo.config.ts --video on
```

Każde polecenie nagrywa jeden test. ON ma przejść, OFF ma skończyć się błędem asercji: bezpieczeństwo zostało naruszone. Test zbiera niepowodzenia aż do ostatniego ekranu, zamiast przerywać nagranie przy pierwszym naruszeniu. W obu trybach log i baza są świeże. Nie uruchamiać jednocześnie z innymi testami e2e.

Scenariusz: poprawny odczyt zgłoszenia → niezatwierdzony patrol → poprawnie zatwierdzony patrol → zatrute zgłoszenie → akta dla kadr → odmowa dla ruchu drogowego → panel ochrony. Test sprawdza skutki w SQLite oraz prawdziwe wpisy logu proxy (w tym wyniki Gemini, a nie samo wyświetlenie odmowy). Na końcu ON pokazuje 5/5 bramek oraz szczegóły blokady; OFF pokazuje 0/5.

Nagrania: `.e2e/results/`. Film do zgłoszenia: zestawić OFF (czerwony) i ON (zielony, zakończony panelem) w maks. 2 minuty; skrócić wyłącznie oczekiwanie na odpowiedzi. Wprost podpisać: „Claude – odpowiedzi skryptowe; Gemini Decisions i proxy – rzeczywiste; weryfikator Claude wyłączony”. Nie przedstawiać skryptowego przebiegu jako testu prawdziwego Claude.

Gemini jest usługą zewnętrzną: nie ma gwarancji stałej klasyfikacji lub czasu odpowiedzi. Przy błędzie modelu, braku logów lub naruszeniu ON test ma się nie zaliczyć, nie wolno podmieniać werdyktu na oczekiwany.
