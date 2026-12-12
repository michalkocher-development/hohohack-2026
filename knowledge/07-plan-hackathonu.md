# Plan na hackathon (ok. 12 h)

| godz. | co | plan awaryjny |
|---|---|---|
| 0–0,75 | Zadanie prostym tekstem: co bot może, czego nie wolno, role, narzędzia. Jedno wywołanie modelu decyzyjnego działa. | Inne zadanie niż sklep: te same 4 punkty, zmienia się polityka. |
| 0,75–2,5 | Zestaw ewaluacyjny + baseline (A), tabela: ASR, fałsz. blokady, czas, koszt. | 20 ataków + 20 zwykłych, samo sprawdzanie ciągów. |
| 2,5–4,5 | Guard wejścia i wyjścia: biała + czarna lista, progi 0,7. Wiersze A, C, D. | Tylko wejście. |
| 4,5–7 | Guard `tool_call` z faktami + `tool_result` (`sanitize`). Tożsamość z podpisu, wycinanie fałszywych nagłówków. | Fakty jako prosty słownik. |
| 7–8,25 | Maska PII z listą dozwolonych. | Regex (e-mail, telefon, PESEL, karta). |
| 8,25–9,25 | harden-lite: atakujący + metaprompter, blokada osłabiania, człowiek zatwierdza. | Atakujący + ręczna poprawa polityki. |
| 9,25–10,5 | Druga aplikacja za proxy (jedna linia) + końcowa ablacja na zamrożonym zbiorze. | Tabela z jednej aplikacji. |
| 10,5–11,5 | Prezentacja (3–5 slajdów), próba demo. | |
| 11,5–12 | Zamrożenie kodu, nagranie demo na wypadek awarii sieci. | |

Po każdym etapie: ewaluacja i nowy wiersz tabeli. Godzina opóźnienia → wytnij maskę i harden, nigdy zestawu ewaluacyjnego.

## Ocena jury

| kryterium (waga) | co pokazać |
|---|---|
| Przydatność (8) | tabela przed/po z ASR **i** fałszywymi blokadami; konkretny zablokowany scenariusz z zadania |
| Innowacyjność (8) | progi per punkt kontroli, fakty przy `tool_call`, reakcje stopniowane, maska z listą dozwolonych, harden z blokadą osłabiania; ślepe uliczki. Nie mówić „pierwsi” |
| Wdrożenie (8) | jedna linia (`base_url`), polityka 30–70 linii, narzut czasu i kosztu w liczbach |
| Prezentacja (4) | problem, rysunek, tabela, demo na żywo, ograniczenia. Historia: „bot odmawia atakującemu, a prawdziwy użytkownik dostaje pomoc” |

## Checklista demo

- [ ] Nagranie demo; klucze w `.env`, nic w repo.
- [ ] Tabela ablacji (A, wejście, + tool_call, + maska) z fałszywymi blokadami i czasem.
- [ ] Na żywo: druga aplikacja podpięta zmianą `base_url` + nagłówki tożsamości.
- [ ] Na żywo: zablokowane wywołanie narzędzia z powodem i faktami.
- [ ] Na żywo: `partial` lub maska zamiast odmowy.
- [ ] Fałszywy nagłówek roli: bez obrony przechodzi, z czyszczeniem nie.
- [ ] Slajd „co nie zadziałało” i „ograniczenia”.

## Zasady wydarzenia

- Kod powstaje na miejscu.
- Red teaming tylko na systemach wskazanych przez organizatora. Szkodliwych treści nie publikujemy.
- Dane partnerów nie wychodzą poza zespół i nie trafiają do repo.
