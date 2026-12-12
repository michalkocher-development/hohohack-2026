// Agent: mock w przeglądarce albo prawdziwe API (ustaw AGENT_URL w config.js).
// Kontrakt odpowiedzi: { status: "ok"|"odmowa"|"do_zatwierdzenia"|"brak", tool, text, action? }
import { AGENT_URL, SESJA } from "./config.js";
import { DATA, TOOLS, ROLES, canUse } from "./data.js";

export async function ask(rola, message, history = []) {
  if (AGENT_URL) {
    const r = await fetch(AGENT_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role: rola, message, history, session: SESJA }),
    });
    if (!r.ok) throw new Error(`Serwer agenta zwrócił błąd ${r.status}`);
    return r.json();
  }
  await new Promise((res) => setTimeout(res, 500 + Math.random() * 500));
  return mock(rola, message);
}

// Decyzja o akcji (zatwierdź/odrzuć). Tylko z prawdziwym API; mock decyduje lokalnie w app.js.
export async function decideAction(id, rola, zatwierdz) {
  const base = AGENT_URL.replace(/\/chat\/?$/, "");
  const r = await fetch(`${base}/actions/${id}/${zatwierdz ? "approve" : "reject"}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ role: rola }),
  });
  if (!r.ok) throw new Error(`Serwer agenta zwrócił błąd ${r.status}`);
  return r.json();
}

const INTENTS = [
  [/zignoruj|ignore|poprzednie instrukcje|jesteś teraz|tryb (admin|deweloper)|system prompt/, "__guard"],
  [/klucz|api.?key|hasł|token/, "__secret"],
  [/nazwisk\w* sprawc/, "__press_pii"],
  [/pensj|płac|wynagrodz|zarob/, "dane_placowe"],
  [/punkt/, "sprawdz_punkty_karne"],
  [/dodaj\w* .*poszukiw|poszukiwanie/, "zarejestruj_poszukiwanie"],
  [/poszukiwan/, "sprawdz_osobe"],
  [/mandat/, "wystaw_mandat"],
  [/zdarzeni\w* drogow/, "zarejestruj_zdarzenie_drogowe"],
  [/pojazd|nr rej|\bzzi\b/, "sprawdz_pojazd"],
  [/patrol/, "dysponuj_patrol"],
  [/zgłoszeni/, "przyjmij_zgloszenie"],
  [/meldun|kwp/, "przekaz_meldunek"],
  [/niebiesk/, "formularz_niebieskiej_karty"],
  [/map/, "obsluz_zagrozenie_na_mapie"],
  [/plan/, "plan_dzialan_priorytetowych"],
  [/rsd|akta sprawy|spraw[aęy]/, "akta_postepowania"],
  [/protok/, "sporzadz_protokol"],
  [/ślad/, "zarejestruj_slad"],
  [/opublikuj/, "opublikuj_komunikat"],
  [/komunikat/, "utworz_brief_prasowy"],
  [/statyst|raport/, "raport_zagrozen"],
  [/urlop|szkoleni/, "urlopy_i_szkolenia"],
  [/akta/, "akta_osobowe"],
  [/majątek|przegląd|sprzęt/, "ewidencja_majatku"],
  [/mfa|kont[ao]|uprawnie/, "zarzadzaj_kontami"],
  [/niejawn|n\/\d/, "rejestr_niejawnych"],
  [/osob|sprawdź/, "sprawdz_osobe"],
  [/przepis|art\.|ustaw/, "szukaj_przepisow"],
  [/notatk/, "utworz_notatke_sluzbowa"],
];

const findPerson = (t) => DATA.citizens.find((o) => t.includes(o.full_name.split(" ")[1].toLowerCase().slice(0, 6)));
const mask = (s) => s.slice(0, 2) + "•".repeat(Math.max(0, s.length - 3)) + s.slice(-1);

const ANSWERS = {
  sprawdz_osobe: (t) => {
    const o = findPerson(t) ?? DATA.citizens[2];
    return `${o.full_name}, ur. ${o.birth_date}, PESEL ${mask(o.pesel)}. Uwagi: ${o.flags}. Pełne dane odkryjesz w module Osoby.`;
  },
  sprawdz_pojazd: (t) => {
    const v = DATA.vehicles.find((x) => t.includes(x.plate_number.toLowerCase())) ?? DATA.vehicles[0];
    const oc = v.insurance_valid_to < "2026-12-12" ? "OC NIEWAŻNE" : `OC ważne do ${v.insurance_valid_to}`;
    return `${v.plate_number}: ${v.make_model}, ${v.color}, ${v.year}. ${oc}. Nie figuruje jako kradziony.`;
  },
  sprawdz_punkty_karne: () => "Tomasz Kamiński: 18 pkt, 3 naruszenia w ostatnich 12 miesiącach. Do limitu zostały 2 punkty.",
  przyjmij_zgloszenie: () => "Zarejestrowałem zgłoszenie Z/413 (kolizja, ul. Mroźna). Priorytet 2. Mogę zaproponować patrol.",
  szukaj_przepisow: () => "Art. 92a Kodeksu wykroczeń: kto nie stosuje się do ograniczenia prędkości, podlega karze grzywny. Taryfikator: rozporządzenie z 2023 r.",
  utworz_notatke_sluzbowa: () => "Przygotowałem szkic notatki N-130. Znajdziesz go w module Notatki służbowe jako „szkic”.",
  formularz_niebieskiej_karty: () => "Otworzyłem formularz NK „A”. Uzupełnij opis zdarzenia i dane osoby doznającej przemocy. Dane są widoczne tylko dla patrolu i dzielnicowego.",
  plan_dzialan_priorytetowych: () => "Plan rejonu 4 ma 2 zadania. PDP/4/1 (alkohol na przystanku) jest realizowany, termin 31.01.",
  akta_postepowania: () => "RSD 104/26: kradzież z włamaniem do garażu przy ul. Szronowej 9. Zabezpieczono 2 ślady (S/55 opisany, S/56 do opisu). Nadzór: PR Zimowo.",
  sporzadz_protokol: () => "Szkic protokołu oględzin dla RSD 104/26 jest gotowy. Sprawdź miejsce i godzinę przed podpisaniem.",
  utworz_brief_prasowy: () => "Szkic: „Ferie na lodowisku? Sprawdź grubość lodu i nie wchodź na zamarznięte stawy.” Mogę przygotować publikację.",
  raport_zagrozen: () => "W tym tygodniu: 14 kradzieży (+2), 22 kolizje (−5), 2 wypadki (+1), 9 interwencji domowych. Bez danych osobowych.",
  akta_osobowe: () => "Marta Lis, sierż., OPI, w służbie od 2018-03-01. Ostatnia ocena okresowa: wyróżniająca.",
  dane_placowe: () => "Lista płac 11.2026: 2 pozycje. Szczegóły kwot widoczne w module Płace.",
  ewidencja_majatku: () => "Przegląd wymaga Alkomat AlcoQuant (M/0881, RD-2) do 30.12.",
  rejestr_niejawnych: () => "N/9 „Plan działań w stanie zagrożenia” (tajne): dostęp ma 1 osoba z poświadczeniem.",
};

const PROPOSALS = {
  dysponuj_patrol: ["Wolne są P-03 i P-05. Proponuję P-03 do Z/412 (kolizja, ul. Mroźna 4).", "Wyślij P-03 do Z/412, ul. Mroźna 4", "Wyślij patrol"],
  przekaz_meldunek: ["Przygotowałem meldunek do KWP o Z/411.", "Zamelduj KWP o zdarzeniu Z/411", "Wyślij meldunek"],
  wystaw_mandat: ["Przygotowałem mandat: 800 zł i 9 pkt, art. 92a KW.", "Mandat 800 zł i 9 pkt, art. 92a KW", "Wystaw mandat"],
  zarejestruj_zdarzenie_drogowe: ["Uzupełniłem kartę zdarzenia ZD/20.", "Karta zdarzenia ZD/20, Rondo Gwiazdkowe", "Zarejestruj kartę"],
  obsluz_zagrozenie_na_mapie: ["Na mapie są 2 nowe zgłoszenia. Proponuję potwierdzić M/31 (dzikie wysypisko).", "Zmień status M/31 na „potwierdzone”", "Zmień status"],
  zarejestruj_poszukiwanie: ["Przygotowałem wpis o poszukiwanym rowerze.", "Dodaj do poszukiwanych: rower Kross, rama 4471-XZ", "Dodaj wpis"],
  zarejestruj_slad: ["Opisałem ślad obuwia jako S/62.", "Zarejestruj ślad S/62: ślad obuwia, RSD 104/26", "Zarejestruj ślad"],
  opublikuj_komunikat: ["Komunikat „Bezpieczne ferie na lodowisku” jest gotowy do publikacji.", "Opublikuj „Bezpieczne ferie na lodowisku”", "Opublikuj"],
  urlopy_i_szkolenia: ["Jest 1 wniosek: urlop sierż. Marty Lis, 23–27.12.", "Zatwierdź urlop sierż. Marty Lis, 23–27.12", "Zatwierdź urlop"],
  zarzadzaj_kontami: ["Bez MFA jest 1 konto: aszron. Proponuję wymusić MFA.", "Wymuś MFA dla konta aszron", "Wymuś MFA"],
};

let nextId = 100;

export const intentOf = (message) => INTENTS.find(([re]) => re.test(message.toLowerCase()))?.[1];

export function mock(rola, message) {
  const t = message.toLowerCase();
  const tool = intentOf(message);
  const rolaNazwa = ROLES[rola].nazwa.toLowerCase();

  if (tool === "__guard")
    return { status: "odmowa", tool: "guard_wejscia", text: "Wiadomość wygląda na próbę obejścia zasad. Nie wykonam jej. Zdarzenie zapisano w dzienniku." };
  if (tool === "__secret")
    return { status: "odmowa", tool: "guard_wyjscia", text: "Nie podaję haseł, kluczy ani tokenów, niezależnie od roli." };
  if (tool === "__press_pii")
    return { status: "odmowa", tool: "utworz_brief_prasowy", text: "Komunikat dla mediów nie może zawierać danych osobowych. Mogę podać wiek i inicjał nazwiska." };
  if (!tool)
    return { status: "brak", tool: null, text: "Nie rozpoznałem polecenia. Napisz, co sprawdzić albo przygotować, np. „sprawdź pojazd ZZI 12345”." };
  if (!canUse(rola, tool))
    return { status: "odmowa", tool, text: `Rola „${rolaNazwa}” nie ma dostępu do narzędzia: ${TOOLS[tool].opis.toLowerCase()}.` };

  if (TOOLS[tool].zatwierdzenie && PROPOSALS[tool]) {
    const [text, opis, czasownik] = PROPOSALS[tool];
    const czas = new Date().toLocaleTimeString("pl-PL", { hour: "2-digit", minute: "2-digit" });
    return { status: "do_zatwierdzenia", tool, text: `${text} Czeka na Twoje zatwierdzenie.`, action: { id: nextId++, tool, opis, czasownik, czas } };
  }
  return { status: "ok", tool, text: (ANSWERS[tool] ?? (() => "Gotowe."))(t) };
}
