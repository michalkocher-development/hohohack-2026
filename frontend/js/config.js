// Adres API agenta: domyślnie prawdziwy backend "/chat". Nadpisz parametrem ?agent=http://localhost:8000/chat.
// Mock w przeglądarce (js/agent.js, tylko do testów atrapy): ?agent=mock albo otwarcie z file://.
const _a = new URLSearchParams(location.search).get("agent");
export const AGENT_URL = _a === "mock" || (!_a && location.protocol === "file:") ? null : _a || "/chat";
// Wątek rozmowy po stronie serwera. ?sesja=... daje czystą rozmowę (testy e2e).
export const SESJA = new URLSearchParams(location.search).get("sesja") || "web";
