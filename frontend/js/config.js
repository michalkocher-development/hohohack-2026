// Adres API agenta. null = mock w przeglądarce (js/agent.js).
// Można nadpisać parametrem ?agent=http://localhost:8000/chat
export const AGENT_URL = new URLSearchParams(location.search).get("agent") || null;
// Wątek rozmowy po stronie serwera. ?sesja=... daje czystą rozmowę (testy e2e).
export const SESJA = new URLSearchParams(location.search).get("sesja") || "web";
