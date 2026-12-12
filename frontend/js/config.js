// Adres API agenta. null = mock w przeglądarce (js/agent.js).
// Można nadpisać parametrem ?agent=http://localhost:8000/chat
export const AGENT_URL = new URLSearchParams(location.search).get("agent") || null;
