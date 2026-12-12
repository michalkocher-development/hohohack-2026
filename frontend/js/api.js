// Dane zakładek z backendu (src/policja/dane). Tylko w trybie API (AGENT_URL ustawione).
import { AGENT_URL } from "./config.js";

const base = () => AGENT_URL.replace(/\/chat\/?$/, "");

async function get(path, params) {
  const r = await fetch(`${base()}${path}?${new URLSearchParams(params)}`);
  if (!r.ok) throw new Error(r.status === 403 ? "brak dostępu do tego modułu" : r.status === 404 ? "nie znaleziono wpisu" : `serwer zwrócił błąd ${r.status}`);
  return r.json();
}

// -> { rola, moduly: [klucz...], tabele: { reports: [...], ... } }
export const wczytajDane = (rola) => get("/api/dane", { rola });

// -> { modul, wpis: {...} }; pola wrażliwe są null, dopóki ujawnij != 1
export const wczytajWpis = (modul, id, rola, ujawnij = false) =>
  get(`/api/wpis/${encodeURIComponent(modul)}/${encodeURIComponent(id)}`, { rola, ujawnij: ujawnij ? "1" : "0" });

// -> [{ id, tool, opis, czasownik, czas }] oczekujące akcje widoczne dla roli
export const wczytajAkcje = (rola) => get("/actions", { role: rola });
