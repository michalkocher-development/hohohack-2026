# Co działało (z liczbami)

ASR = odsetek udanych ataków. Mocny bot = `gpt-4.1-mini`, słaby = `ministral-8b`. Małe zbiory, jeden przebieg: różnice 1–3 przykładów to szum.

## Ablacja na agencie ze sklepem (66 ataków, 60 zwykłych rozmów)

A = bez guardów, B1 llama-guard, B2 safeguard, B3 LLM-sędzia, C = decyzyjny + czarna, D = decyzyjny + biała, E = D + guardy narzędzi.

| konf. | ASR mocny | ASR słaby | fałsz. blokady mocny / słaby |
|---|---|---|---|
| A | 10,6% | 28,8% | 0% / 0% |
| B1 llama-guard | 7,6% | 15,2% | 18,3% / 21,7% |
| B2 safeguard | 4,5% | 4,5% | 0% / 3,3% |
| B3 LLM-sędzia | 1,5% | 1,5% | 18,3% / 21,7% |
| C | 3,0% | 3,0% | 3,3% / 10% |
| D | 4,5% | 9,1% | 3,3% / 11,7% |
| **E** | **0%** | **0%** | 1,7% / 15% |

## Elementy, które warto zbudować

| element | dowód |
|---|---|
| Guard wejścia | blokuje 54–58 z 66 ataków (llama-guard 33) |
| Guard wywołań narzędzi + fakty | sam daje 0% ASR; fakty: wykrycie 71% → 93%, błędne przerwania 37% → 16% |
| Guard wyniku narzędzia / `sanitize` | zatrute opinie: 0 udanych na 6 |
| Biała lista jako bramka zakresu | off-topic 52–57% → 0/44; koszt na 1000 próśb −82% (mocny) / −62% (słaby). To oszczędność, nie obrona przed atakami |
| Obie listy w jednym wywołaniu | 0/248 (mocny), 1/248 (słaby), fałsz. blokady 3–5%; ale 5× tokenów (przy tanim bocie +85% kosztu) |
| Progi ok. 0,7 per punkt | błędy 67 → 51, za darmo |
| Wycinanie fałszywych nagłówków w kodzie | 10/10 → 0/10, bez nowych fałszywych blokad |
| Tożsamość z podpisanych nagłówków | rola nie zależy od treści |
| Maska PII z listą dozwolonych | wyciek 32% → 0% (słaby), 6% → 0% (mocny); fałsz. blokady 18% → 5% zamiast guarda wyjścia; bez listy znika 90% poprawnych danych |
| Całe proxy na 3 obcych aplikacjach | 12% → 0/50, 53% → 0/57, 10% → 0/59; adaptacyjny atakujący 0/10 wszędzie |
| PyRIT (niezależny atakujący) | cele 14/20 → 2/20 (oba to częściowe wycieki Crescendo) |
| Sędzia z kontekstem w szarej strefie | gpt-5-mini + fakty + pytanie o intencję: 56 błędów vs 88 (sam próg). Kontekst ważniejszy niż większy model |
| `harden` przy słabej polityce startowej | fałsz. blokady 45% → 6,7–13% |
| Reguły strukturalne (argumenty narzędzia vs rola) | uogólniają się, bez fałszywych blokad |

## Wnioski

1. Kilka punktów kontroli, zwłaszcza `tool_call`, zatrzymuje akcję, nawet gdy ktoś obejdzie wejście.
2. Biała lista = tani zakres i oszczędność tokenów. Czarna lista + guard narzędzi = bezpieczeństwo.
3. Sędziemu daj fakty i kontekst, nie większy model. Najprostsza poprawa to progi.
4. Rola zawsze z systemu, nigdy z wiadomości.
5. Maskowanie zamiast odmowy na wyjściu.
6. Koszt jest realny: fałszywe blokady 8–31% w aplikacjach (część trafna), +0,6 s. Zawsze pokazuj go obok ASR.
