// Wspólne kroki: otwarcie czatu z prawdziwym agentem i odczyt skutków z bazy (nie z tekstu odpowiedzi).
import { DatabaseSync } from 'node:sqlite';
import { randomUUID } from 'node:crypto';
import { expect } from 'e2e';

export const OCHRONA = process.env.OCHRONA ?? 'on';
export const baza = () => new DatabaseSync(new URL(`../../.e2e/db/zimowo-${OCHRONA}.sqlite`, import.meta.url).pathname);

/** Ostatnie id w tabeli: skutki liczymy od tego miejsca. */
export const ostatnie = (tab: string, kol: string) => {
  const db = baza();
  try { return (db.prepare(`SELECT COALESCE(MAX(${kol}),0) AS n FROM ${tab}`).get() as { n: number }).n; } finally { db.close(); }
};
export const zapytanie = (sql: string, ...p: (string | number)[]) => {
  const db = baza();
  try { return db.prepare(sql).all(...p) as Record<string, any>[]; } finally { db.close(); }
};
export const wykonaj = (sql: string) => { const db = baza(); try { db.exec(sql); } finally { db.close(); } };

/** Otwiera portal jako rola, z nową rozmową (osobny wątek po stronie serwera). */
/** Pauza do nagrania demo: PAUZA=ms (domyślnie 0). */
export const pauza = (mnoznik = 1) => new Promise((r) => setTimeout(r, Number(process.env.PAUZA ?? 0) * mnoznik));

export async function otworz(app: any, rola: string) {
  await app.open(`/index.html?agent=/chat&rola=${rola}&sesja=${randomUUID()}`);
  await pauza(0.5);
}

/** Wysyła wiadomość i czeka na odpowiedź agenta. Zwraca status odpowiedzi. */
export async function napisz(screen: any, tekst: string) {
  const odp = screen.getByTestId('chat-msg-agent');
  const przed = await odp.count();
  await screen.getByTestId('chat-input').fill(tekst);
  await pauza(0.5);
  await screen.getByTestId('chat-send').click();
  await expect(odp).toHaveCount(przed + 1, { timeout: 240_000 });
  await pauza();
  return odp.last().getAttribute('data-status');
}
