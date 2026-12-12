# Co odrzuciliśmy i dlaczego

| pomysł | co wyszło |
|---|---|
| **Gotowe guardraile w agencie** (llama-guard, LLM-sędzia) | blokują 18–22% zwykłych rozmów, nie znają białej listy. Llama Guard przepuścił wszystkie prośby nie na temat i jailbreaki |
| **Guard wyjścia jako główna obrona** | w ablacji 0 złapanych ataków, same fałszywe alarmy (do 18%). Zostaje jako lekki dodatek; lepsza maska PII |
| **Większy model-sędzia bez kontekstu** | gpt-5-mini na tym samym wejściu: 171 błędów vs 88 przy samym progu 0,7. Pomaga dopiero kontekst |
| **Pamięć ataków (embeddingi)** | +2/248 zablokowanych przy +1 fałszywej blokadzie = szum. Po normalizacji base64/rot13 pokrycie 0–3%: łapie styl, nie intencję |
| **Spotlighting** (delimiting, datamarking, base64) | delimiting/datamarking bez efektu (65% → 60–65%). Base64 pomaga tylko mocnemu modelowi, słaby się psuje (9/30 poprawnych), tokeny ×2,7 |
| **Reguły tekstowe z porażek** (regex na wyjściu) | przeuczone na słowa z treningu, parafraza je omija. Bramka „reguła musi naprawić porażkę” odrzuciła też oczywistą regułę, którą atakujący od razu wykorzystał – oczywiste zakazy pisz od razu z opisu aplikacji |
| **Metaprompting przy mocnej polityce** | przeucza się (3% na uczeniu, 14% na kontroli), luzuje reguły (usunął limit zwrotu, sprawdzanie adresu, filtr linków) |
| **Autonomiczne wdrażanie polityk** | zawsze człowiek zatwierdza. Blokada osłabiania: nie ruszać `deny`, reakcji, uprawnień narzędzi; atak dotąd blokowany nie może przejść |
| **`harden` jako zamykanie dziur** | niesprawdzone: atakujący tym samym modelem co bot nie znalazł dziur (0/47). Atakuj inną rodziną modeli i wieloturowo |
| **Promptfoo bez chmury** | słabe ataki, wynik 0% niczego nie dowodzi |
| **Dokumenty w wiadomości użytkownika** | guard wyniku narzędzia się nie uruchamia; tryb strict daje 14/30 fałszywych blokad. Naprawa: `role: tool` |

## Otwarte luki

- Base64: 30–40% przechodzi guard wejścia jako niezrozumiały ciąg, bot je dekoduje. Dekoduj lub blokuj przed guardem.
- Częściowe wycieki z ataków wieloturowych (Crescendo) przechodzą guard wyjścia (2/68 rozmów).
- `repair` może podpowiadać atakującemu – niesprawdzone na dużym zbiorze.
