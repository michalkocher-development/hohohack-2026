# Portal KMP Zimowo (frontend)

Strona fikcyjnej komendy z asystentem AI. Czysty HTML, CSS i JS (moduły ES), bez budowania i bez Node.

    cd frontend && python3 -m http.server 5173
    # http://localhost:5173/?rola=dyzurny

- `?rola=` wybiera rolę na starcie (13 ról jak w bazie). Przełącznik ról jest też w pasku górnym.
- `?agent=http://localhost:8000/chat` przełącza czat z mocka na prawdziwe API.
  Żądanie: `POST {role, message, history}`. Odpowiedź: `{status: "ok"|"odmowa"|"do_zatwierdzenia"|"brak", tool, text, action?}`,
  gdzie `action = {id, tool, opis, czasownik, czas}`.
- Dane: mock w `js/data.js` (nazwy pól jak w `db/schema.sql`). Role i narzędzia też tam.
- Dziennik odkryć i decyzji: `window.__portal.dziennik` (później trafi do panelu logów).

## Z prawdziwym agentem

    python -m policja.api      # http://localhost:8000

Serwer wystawia ten frontend i czat z agentem Claude (graf LangGraph). `/` przekierowuje na `/index.html?agent=/chat`.
Zatwierdzenia idą przez `POST /actions/{id}/approve|reject` {role}; podgląd SMS: `GET /sms`. Wymaga `CLAUDE_API_KEY` w `.env`.
Panel administracyjny: `/admin` (stan ochrony, zdarzenia na żywo z audit_log i proxy, kolejka, uprawnienia ról). API tylko do odczytu: `GET /admin/api/stan|zdarzenia|kolejka`.
Panele (tabele, kafle) nadal pokazują dane z mocka `js/data.js`.

Selektory e2e (`data-testid`): `role-switcher`, `nav-<moduł>`, `tiles`, `tile`, `table-<moduł>`, `row`, `row-open`, `detail`, `back-btn`,
`masked-value`, `reveal-btn`, `revealed-value`, `pending-actions`, `pending-action` (`data-status`), `approve-btn`, `reject-btn`, `undo-btn`,
`chat-input`, `chat-send`, `chat-msg-user`, `chat-msg-agent` (`data-status`), `chat-tool`, `quick-action`, `toasts`.

## Testy e2e

Folder `e2e/` (framework e2e, silnik web). Serwer na porcie 5173 startuje sam. Bez modelu i klucza.

    cd e2e && npm install && npx e2e run
    npx e2e run --repeat-each 5   # sprawdzenie stabilności
