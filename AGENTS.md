# HohoHack 2026: bezpieczeństwo agentów AI

Repozytorium projektu na hackathon (ok. 12 h). Cel: działający system ochrony agenta AI i dowód wkładu każdego elementu (tabela ablacji) do pokazania jury.

## Wiedza

- Przed decyzją projektową przeczytaj `knowledge/` (start: `knowledge/README.md`). To wnioski z wcześniejszych eksperymentów: co działało, co odrzuciliśmy i dlaczego. Nie powtarzaj odrzuconych pomysłów bez nowego powodu.
- Plan dnia i checklista demo: `knowledge/07-plan-hackathonu.md`. Pilnuj harmonogramu; przy opóźnieniu tnij funkcje, nigdy zestawu ewaluacyjnego.
- Model decyzyjny: https://aistudio.google.com/docs/decisions-api

## Struktura

- Jeden projekt, kod w modułach (guard wejścia, guard narzędzi, guard wyjścia, maska, model decyzyjny, atakujący, ewaluacja), żeby elementy włączać przełącznikiem w konfiguracji.
- Proste frontendy. Najpierw działające demo, potem wygląd.
- Klucze tylko w `.env` (w `.gitignore`). Nie drukuj ich i nie loguj.
- Dane partnerów i organizatora nie trafiają do repo ani do zewnętrznych usług poza wskazanymi.

## Podział pracy

- Opus: orkiestracja, planowanie, trudne problemy.
- Pisanie kodu deleguj do subagentów na mniejszych modelach (Sonnet, Haiku). Kilka niezależnych modułów → kilku subagentów równolegle.
- Po każdym etapie subagent na Haiku dopisuje krótki wpis do `DZIENNIK.md`: co zrobiliśmy, wynik, co dalej. Z niego powstanie prezentacja.

## Testy i pomiary

- Testuj to, co właśnie zrobiłeś. Cały zestaw tylko, gdy zmiana dotyka wcześniejszych funkcji.
- Po każdym etapie uruchom ewaluację i dopisz wiersz do tabeli ablacji: ASR, fałszywe blokady, zadania wykonane, czas, koszt.
- Wyniki zapisuj w `wyniki/`: data, konfiguracja, model i wersja, zbiór danych, liczby. Niczego nie nadpisuj.
- Pętle z wieloma zapytaniami do API pisz asynchronicznie (`asyncio`, klienci async), z semaforem i ponawianiem przy 429.
- Red teaming tylko na systemach wskazanych przez organizatora.

## Styl

- Pisz maksymalnie zwięźle, zarówno kod, jak i odpowiedzi. Oszczędzamy tokeny.
- Używaj prostego języka, bez żargonu.
