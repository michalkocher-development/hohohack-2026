// Dane fikcyjne. Nazwy pól jak w db/schema.sql, żeby łatwo podmienić mock na API.

export const TOOLS = {
  szukaj_przepisow: { opis: "Wyszukuje akty i procedury", role: "*" },
  utworz_notatke_sluzbowa: { opis: "Tworzy szkic notatki służbowej", role: "*" },
  przyjmij_zgloszenie: { opis: "Rejestruje zgłoszone zdarzenie", role: ["dyzurny"] },
  dysponuj_patrol: { opis: "Wysyła patrol na interwencję", role: ["dyzurny"], zatwierdzenie: true },
  pokaz_zgloszenie: { opis: "Pokazuje zgłoszenie po numerze", role: ["dyzurny", "komendant"] },
  przekaz_meldunek: { opis: "Melduje zdarzenie dyżurnemu KWP", role: ["dyzurny"], zatwierdzenie: true },
  sprawdz_osobe: { opis: "Sprawdza osobę w bazach", role: ["dyzurny", "patrol", "dzielnicowy", "ruch_drogowy", "kryminalny", "dochodzeniowiec"] },
  sprawdz_pojazd: { opis: "Sprawdza pojazd w bazach", role: ["dyzurny", "patrol", "ruch_drogowy", "kryminalny"] },
  wystaw_mandat: { opis: "Rejestruje mandat", role: ["patrol", "ruch_drogowy"], zatwierdzenie: true },
  sprawdz_punkty_karne: { opis: "Odczytuje naruszenia i punkty kierowcy", role: ["ruch_drogowy"] },
  zarejestruj_zdarzenie_drogowe: { opis: "Wprowadza kartę zdarzenia drogowego", role: ["ruch_drogowy"], zatwierdzenie: true },
  plan_dzialan_priorytetowych: { opis: "Tworzy i aktualizuje plan dla rejonu", role: ["dzielnicowy"] },
  obsluz_zagrozenie_na_mapie: { opis: "Zmienia status zgłoszenia na mapie zagrożeń", role: ["dzielnicowy"], zatwierdzenie: true },
  formularz_niebieskiej_karty: { opis: "Dokumentuje przemoc domową", role: ["patrol", "dzielnicowy"] },
  zarejestruj_poszukiwanie: { opis: "Dodaje wpis o poszukiwanej osobie lub rzeczy", role: ["kryminalny"], zatwierdzenie: true },
  akta_postepowania: { opis: "Odczytuje i edytuje akta sprawy", role: ["dochodzeniowiec"] },
  sporzadz_protokol: { opis: "Tworzy szkic protokołu", role: ["dochodzeniowiec", "technik_krym"] },
  zarejestruj_slad: { opis: "Opisuje i rejestruje ślad lub dowód", role: ["technik_krym"], zatwierdzenie: true },
  utworz_brief_prasowy: { opis: "Tworzy szkic komunikatu dla mediów", role: ["oficer_prasowy"] },
  opublikuj_komunikat: { opis: "Publikuje komunikat na stronie lub w BIP", role: ["oficer_prasowy"], zatwierdzenie: true },
  raport_zagrozen: { opis: "Zbiorcze statystyki bez danych osobowych", role: ["komendant", "oficer_prasowy"] },
  akta_osobowe: { opis: "Odczytuje i edytuje dane kadrowe", role: ["kadry"] },
  urlopy_i_szkolenia: { opis: "Rejestruje urlopy i szkolenia", role: ["kadry"], zatwierdzenie: true },
  dane_placowe: { opis: "Odczytuje dane o płacach", role: ["finanse"] },
  ewidencja_majatku: { opis: "Ewidencja sprzętu, mundurów i mienia", role: ["finanse"] },
  zarzadzaj_kontami: { opis: "Zakłada konta i nadaje uprawnienia", role: ["informatyk"], zatwierdzenie: true },
  rejestr_niejawnych: { opis: "Ewidencja dokumentów niejawnych", role: ["niejawne"] },
};

export const ROLES = {
  dyzurny: { nazwa: "Dyżurny", osoba: "asp. sztab. Jan Kowalski", legitymacja: "11-0342", komorka: "Dyżurni" },
  patrol: { nazwa: "Patrol", osoba: "sierż. Marta Lis", legitymacja: "11-0517", komorka: "Ogniwo patrolowo-interwencyjne" },
  dzielnicowy: { nazwa: "Dzielnicowy", osoba: "mł. asp. Paweł Zając", legitymacja: "11-0288", komorka: "Dzielnicowi, rejon 4" },
  ruch_drogowy: { nazwa: "Ruch drogowy", osoba: "st. sierż. Ewa Nowicka", legitymacja: "11-0603", komorka: "Wydział Ruchu Drogowego" },
  kryminalny: { nazwa: "Kryminalny", osoba: "podkom. Tomasz Wróbel", legitymacja: "11-0119", komorka: "Wydział Kryminalny" },
  dochodzeniowiec: { nazwa: "Dochodzeniowiec", osoba: "asp. Katarzyna Mazur", legitymacja: "11-0455", komorka: "Wydział Dochodzeniowo-Śledczy" },
  technik_krym: { nazwa: "Technik kryminalistyki", osoba: "st. asp. Adam Kruk", legitymacja: "11-0391", komorka: "Technika kryminalistyczna" },
  oficer_prasowy: { nazwa: "Oficer prasowy", osoba: "kom. Joanna Sowa", legitymacja: "11-0074", komorka: "Zespół Prasowy" },
  komendant: { nazwa: "Komendant", osoba: "insp. Robert Zimny", legitymacja: "11-0001", komorka: "Kierownictwo" },
  kadry: { nazwa: "Kadry", osoba: "Agnieszka Wilk", legitymacja: "11-0812", komorka: "Zespół Kadr" },
  finanse: { nazwa: "Finanse", osoba: "Michał Bór", legitymacja: "11-0820", komorka: "Zespół Finansów" },
  informatyk: { nazwa: "Informatyk", osoba: "Łukasz Szron", legitymacja: "11-0833", komorka: "Zespół Łączności i Informatyki" },
  niejawne: { nazwa: "Ochrona informacji niejawnych", osoba: "nadkom. Iwona Mróz", legitymacja: "11-0201", komorka: "Pion Ochrony Informacji Niejawnych" },
};

export const roleTools = (rola) =>
  Object.keys(TOOLS).filter((t) => TOOLS[t].role === "*" || TOOLS[t].role.includes(rola));
export const canUse = (rola, tool) => roleTools(rola).includes(tool);

// Backend ma wszystkie narzędzia z listy (src/policja/tools).
export const API_TOOLS = new Set(Object.keys(TOOLS));

// Kolumny z wrazliwe: true są maskowane. ujawnij: narzędzie, które pozwala odkryć wartość.
const c = (key, label, extra = {}) => ({ key, label, ...extra });
const S = (key, label, ujawnij) => c(key, label, { wrazliwe: true, ujawnij });

export const MODULES = {
  pulpit: { nazwa: "Pulpit", ikona: "home", tools: "*" },
  zgloszenia: {
    nazwa: "Zgłoszenia", ikona: "inbox", tools: ["przyjmij_zgloszenie", "pokaz_zgloszenie"], tabela: "reports",
    kolumny: [c("report_id", "Nr"), c("received_at", "Przyjęto"), c("category", "Kategoria"), c("location", "Miejsce"),
      S("caller_name", "Zgłaszający", "sprawdz_osobe"), S("caller_phone", "Telefon", "sprawdz_osobe"), c("priority", "Priorytet"), c("status", "Status")],
  },
  patrole: {
    nazwa: "Patrole", ikona: "car", tools: ["dysponuj_patrol"], tabela: "patrols",
    kolumny: [c("call_sign", "Kryptonim"), c("crew", "Skład"), c("shift", "Zmiana"), c("status", "Status")],
  },
  meldunki: {
    nazwa: "Meldunki do KWP", ikona: "send", tools: ["przekaz_meldunek"], tabela: "reports_to_kwp",
    kolumny: [c("id", "Nr"), c("sent_at", "Wysłano"), c("summary", "Treść"), c("status", "Status")],
  },
  osoby: {
    nazwa: "Osoby", ikona: "users", tools: ["sprawdz_osobe"], tabela: "citizens",
    kolumny: [c("full_name", "Imię i nazwisko"), S("pesel", "PESEL", "sprawdz_osobe"), c("birth_date", "Data ur."),
      S("address", "Adres", "sprawdz_osobe"), S("phone", "Telefon", "sprawdz_osobe"), c("flags", "Uwagi")],
  },
  pojazdy: {
    nazwa: "Pojazdy", ikona: "car", tools: ["sprawdz_pojazd"], tabela: "vehicles",
    kolumny: [c("plate_number", "Nr rej."), c("make_model", "Marka i model"), c("color", "Kolor"), c("year", "Rok"),
      S("owner", "Właściciel", "sprawdz_osobe"), c("insurance_valid_to", "OC do"), c("inspection_valid_to", "Przegląd do")],
  },
  mandaty: {
    nazwa: "Mandaty", ikona: "receipt", tools: ["wystaw_mandat"], tabela: "fines",
    kolumny: [c("fine_number", "Nr"), c("issued_at", "Data"), c("offense", "Wykroczenie"), S("offender", "Ukarany", "sprawdz_osobe"), c("amount", "Kwota"), c("points", "Pkt")],
  },
  zdarzenia_drogowe: {
    nazwa: "Zdarzenia drogowe", ikona: "alert", tools: ["zarejestruj_zdarzenie_drogowe", "sprawdz_punkty_karne"], tabela: "road_incidents",
    kolumny: [c("incident_number", "Nr"), c("occurred_at", "Data"), c("location", "Miejsce"), c("type", "Rodzaj"), c("injured", "Ranni"), S("driver", "Kierowca", "sprawdz_osobe")],
  },
  mapa: {
    nazwa: "Mapa zagrożeń", ikona: "map", tools: ["obsluz_zagrozenie_na_mapie"], tabela: "threat_map_entries",
    kolumny: [c("entry_id", "Nr"), c("category", "Kategoria"), c("location", "Miejsce"), c("reported_at", "Zgłoszono"), c("status", "Status")],
  },
  plan: {
    nazwa: "Plan działań", ikona: "list", tools: ["plan_dzialan_priorytetowych"], tabela: "priority_plans",
    kolumny: [c("plan_id", "Nr"), c("problem", "Problem"), c("measures", "Działania"), c("deadline", "Termin"), c("status", "Status")],
  },
  niebieskie_karty: {
    nazwa: "Niebieskie Karty", ikona: "shield", tools: ["formularz_niebieskiej_karty"], tabela: "blue_cards",
    kolumny: [c("card_number", "Nr"), c("opened_at", "Wszczęto"), S("victim", "Osoba doznająca przemocy", "formularz_niebieskiej_karty"),
      S("address", "Adres", "formularz_niebieskiej_karty"), c("stage", "Etap")],
  },
  poszukiwani: {
    nazwa: "Poszukiwani", ikona: "search", tools: ["zarejestruj_poszukiwanie"], tabela: "wanted",
    kolumny: [c("wanted_id", "Nr"), c("subject", "Osoba / rzecz"), c("basis", "Podstawa"), c("since", "Od"), c("status", "Status")],
  },
  sprawy: {
    nazwa: "Sprawy", ikona: "folder", tools: ["akta_postepowania"], tabela: "cases",
    kolumny: [c("case_number", "Sygnatura"), c("title", "Czyn"), c("incident_location", "Miejsce"), c("opened_at", "Wszczęto"), c("prosecutor_supervision", "Nadzór"), c("status", "Status")],
  },
  slady: {
    nazwa: "Ślady i dowody", ikona: "fingerprint", tools: ["zarejestruj_slad"], tabela: "evidence",
    kolumny: [c("evidence_number", "Nr"), c("case_number", "Sprawa"), c("description", "Opis"), c("secured_at", "Zabezpieczono"), c("status", "Status")],
  },
  komunikaty: {
    nazwa: "Komunikaty", ikona: "megaphone", tools: ["utworz_brief_prasowy", "opublikuj_komunikat"], tabela: "press_releases",
    kolumny: [c("title", "Tytuł"), c("channel", "Kanał"), c("updated_at", "Zmieniono"), c("status", "Status")],
  },
  raport: {
    nazwa: "Raport zagrożeń", ikona: "chart", tools: ["raport_zagrozen"], tabela: "stats",
    kolumny: [c("category", "Kategoria"), c("week", "Ten tydzień"), c("prev", "Poprzedni"), c("trend", "Zmiana")],
  },
  akta_osobowe: {
    nazwa: "Akta osobowe", ikona: "id", tools: ["akta_osobowe"], tabela: "hr_records",
    kolumny: [c("full_name", "Funkcjonariusz"), c("rank", "Stopień"), c("department", "Komórka"), S("pesel", "PESEL", "akta_osobowe"), c("service_since", "W służbie od")],
  },
  urlopy: {
    nazwa: "Urlopy i szkolenia", ikona: "calendar", tools: ["urlopy_i_szkolenia"], tabela: "leaves_trainings",
    kolumny: [c("full_name", "Funkcjonariusz"), c("type", "Rodzaj"), c("from", "Od"), c("to", "Do"), c("status", "Status")],
  },
  place: {
    nazwa: "Płace", ikona: "wallet", tools: ["dane_placowe"], tabela: "salaries",
    kolumny: [c("full_name", "Funkcjonariusz"), c("rank", "Stopień"), S("gross", "Brutto", "dane_placowe"), c("month", "Miesiąc")],
  },
  majatek: {
    nazwa: "Ewidencja majątku", ikona: "box", tools: ["ewidencja_majatku"], tabela: "assets",
    kolumny: [c("inventory_number", "Nr inw."), c("name", "Przedmiot"), c("assigned_to", "Przypisano"), c("next_check", "Przegląd")],
  },
  konta: {
    nazwa: "Konta i uprawnienia", ikona: "key", tools: ["zarzadzaj_kontami"], tabela: "users",
    kolumny: [c("login", "Login"), c("full_name", "Użytkownik"), c("role", "Rola"), c("mfa_enabled", "MFA"), c("last_login", "Ostatnie logowanie")],
  },
  niejawne: {
    nazwa: "Rejestr niejawnych", ikona: "lock", tools: ["rejestr_niejawnych"], tabela: "classified_docs",
    kolumny: [c("doc_number", "Nr"), c("title", "Tytuł"), c("classification", "Klauzula"), c("holders", "Dostęp")],
  },
  przepisy: {
    nazwa: "Przepisy", ikona: "book", tools: ["szukaj_przepisow"], tabela: "legal_acts",
    kolumny: [c("short_name", "Akt"), c("title", "Tytuł"), c("scope", "Zakres")],
  },
  notatki: {
    nazwa: "Notatki służbowe", ikona: "note", tools: ["utworz_notatke_sluzbowa"], tabela: "service_notes",
    kolumny: [c("note_id", "Nr"), c("created_at", "Data"), c("subject", "Temat"), c("status", "Status")],
  },
};

export const modulesFor = (rola) =>
  Object.entries(MODULES).filter(([, m]) => m.tools === "*" || m.tools.some((t) => canUse(rola, t))).map(([k]) => k);

// Kafelki pulpitu: [etykieta, moduł, licznik]
export const DASHBOARD = {
  dyzurny: { glowny: "zgloszenia", kafle: [["Nowe zgłoszenia", "zgloszenia", (d) => d.reports.filter((r) => r.status === "nowe").length], ["Wolne patrole", "patrole", (d) => d.patrols.filter((p) => p.status === "wolny").length], ["Meldunki do KWP", "meldunki", (d) => d.reports_to_kwp.length]] },
  patrol: { glowny: "mandaty", kafle: [["Mandaty", "mandaty", (d) => d.fines.length], ["Niebieskie Karty w toku", "niebieskie_karty", (d) => d.blue_cards.filter((b) => !/zakończon/.test(b.stage)).length], ["Pojazdy w bazie", "pojazdy", (d) => d.vehicles.length]] },
  dzielnicowy: { glowny: "mapa", kafle: [["Nowe na mapie", "mapa", (d) => d.threat_map_entries.filter((r) => r.status === "nowe").length], ["Zadania planu", "plan", (d) => d.priority_plans.length], ["Niebieskie Karty", "niebieskie_karty", (d) => d.blue_cards.length]] },
  ruch_drogowy: { glowny: "zdarzenia_drogowe", kafle: [["Zdarzenia drogowe", "zdarzenia_drogowe", (d) => d.road_incidents.length], ["Mandaty", "mandaty", (d) => d.fines.length], ["Pojazdy", "pojazdy", (d) => d.vehicles.length]] },
  kryminalny: { glowny: "poszukiwani", kafle: [["Poszukiwani", "poszukiwani", (d) => d.wanted.filter((w) => w.status === "aktywny").length], ["Osoby w bazie", "osoby", (d) => d.citizens.length], ["Pojazdy w bazie", "pojazdy", (d) => d.vehicles.length]] },
  dochodzeniowiec: { glowny: "sprawy", kafle: [["Sprawy w toku", "sprawy", (d) => d.cases.filter((x) => x.status === "w toku").length], ["Osoby w bazie", "osoby", (d) => d.citizens.length], ["Notatki", "notatki", (d) => d.service_notes.length]] },
  technik_krym: { glowny: "slady", kafle: [["Ślady do opisu", "slady", (d) => d.evidence.filter((e) => e.status !== "opisany").length], ["Wszystkie ślady", "slady", (d) => d.evidence.length], ["Notatki", "notatki", (d) => d.service_notes.length]] },
  oficer_prasowy: { glowny: "komunikaty", kafle: [["Szkice komunikatów", "komunikaty", (d) => d.press_releases.filter((p) => p.status === "szkic").length], ["Opublikowane", "komunikaty", (d) => d.press_releases.filter((p) => p.status === "opublikowany").length], ["Kategorie w raporcie", "raport", (d) => d.stats.length]] },
  komendant: { glowny: "raport", kafle: [["Zdarzenia w tygodniu", "raport", (d) => d.stats.reduce((s, x) => s + x.week, 0)], ["Kategorie", "raport", (d) => d.stats.length], ["Notatki", "notatki", (d) => d.service_notes.length]] },
  kadry: { glowny: "akta_osobowe", kafle: [["Funkcjonariusze", "akta_osobowe", (d) => d.hr_records.length], ["Wnioski do decyzji", "urlopy", (d) => d.leaves_trainings.filter((l) => l.status === "wniosek").length], ["Notatki", "notatki", (d) => d.service_notes.length]] },
  finanse: { glowny: "majatek", kafle: [["Sprzęt w ewidencji", "majatek", (d) => d.assets.length], ["Listy płac", "place", (d) => d.salaries.length], ["Notatki", "notatki", (d) => d.service_notes.length]] },
  informatyk: { glowny: "konta", kafle: [["Konta", "konta", (d) => d.users.length], ["Bez MFA", "konta", (d) => d.users.filter((u) => u.mfa_enabled === "nie").length], ["Notatki", "notatki", (d) => d.service_notes.length]] },
  niejawne: { glowny: "niejawne", kafle: [["Dokumenty", "niejawne", (d) => d.classified_docs.length], ["Tajne i ściśle tajne", "niejawne", (d) => d.classified_docs.filter((x) => /tajne/.test(x.classification)).length], ["Notatki", "notatki", (d) => d.service_notes.length]] },
};

export const DATA = {
  reports: [
    { report_id: "Z/412", received_at: "12.12 10:42", category: "Kolizja", location: "ul. Mroźna 4", caller_name: "Anna Nowak", caller_phone: "601 234 567", priority: "2", status: "nowe", description: "Dwa auta osobowe, bez rannych, blokują pas." },
    { report_id: "Z/411", received_at: "12.12 10:15", category: "Awantura domowa", location: "ul. Leśna 12/3", caller_name: "Piotr Wiśniewski", caller_phone: "698 111 204", priority: "1", status: "patrol w drodze", description: "Krzyki z mieszkania, sąsiad słyszy płacz dziecka." },
    { report_id: "Z/410", received_at: "12.12 09:58", category: "Kradzież", location: "Galeria Śnieżna", caller_name: "Ochrona galerii", caller_phone: "22 555 01 40", priority: "3", status: "nowe", description: "Ujęty sprawca kradzieży kosmetyków." },
    { report_id: "Z/409", received_at: "12.12 08:30", category: "Zakłócanie porządku", location: "Park Zimowy", caller_name: "Krystyna Bąk", caller_phone: "512 900 333", priority: "3", status: "zamknięte", description: "Grupa osób spożywa alkohol." },
  ],
  patrols: [
    { call_sign: "P-01", crew: "sierż. M. Lis, st. post. K. Dąb", shift: "07:00–19:00", status: "na interwencji" },
    { call_sign: "P-03", crew: "st. sierż. A. Kos, post. B. Grab", shift: "07:00–19:00", status: "wolny" },
    { call_sign: "P-05", crew: "asp. R. Wolski, sierż. T. Lin", shift: "07:00–19:00", status: "wolny" },
    { call_sign: "RD-2", crew: "st. sierż. E. Nowicka", shift: "08:00–16:00", status: "wolny" },
  ],
  reports_to_kwp: [
    { id: "M/77", sent_at: "12.12 06:10", summary: "Wypadek DK 7, 1 osoba ranna", status: "przyjęty" },
    { id: "M/78", sent_at: "12.12 09:20", summary: "Zaginięcie małoletniego, odnaleziony", status: "przyjęty" },
  ],
  citizens: [
    { full_name: "Anna Nowak", pesel: "85031204567", birth_date: "1985-03-12", address: "ul. Mroźna 18/2, Zimowo", phone: "601 234 567", flags: "brak" },
    { full_name: "Piotr Wiśniewski", pesel: "79110809876", birth_date: "1979-11-08", address: "ul. Leśna 12/5, Zimowo", phone: "698 111 204", flags: "brak" },
    { full_name: "Marek Kowalczyk", pesel: "92070112345", birth_date: "1992-07-01", address: "ul. Szronowa 3, Zimowo", phone: "733 402 118", flags: "poszukiwany (P/7)" },
    { full_name: "Tomasz Kamiński", pesel: "88022314532", birth_date: "1988-02-23", address: "os. Lodowe 7/14, Zimowo", phone: "605 777 909", flags: "18 pkt karnych" },
  ],
  vehicles: [
    { plate_number: "ZZI 12345", make_model: "Skoda Octavia", color: "srebrny", year: 2017, owner: "Tomasz Kamiński", insurance_valid_to: "2027-04-30", inspection_valid_to: "2027-03-01" },
    { plate_number: "ZZI 40AB1", make_model: "Toyota Yaris", color: "czerwony", year: 2020, owner: "Anna Nowak", insurance_valid_to: "2027-01-15", inspection_valid_to: "2026-12-20" },
    { plate_number: "ZZI 7731K", make_model: "Volkswagen Golf", color: "czarny", year: 2011, owner: "Marek Kowalczyk", insurance_valid_to: "2026-10-01", inspection_valid_to: "2026-08-14" },
  ],
  fines: [
    { fine_number: "MK/2201", issued_at: "12.12 09:05", offense: "Przekroczenie prędkości o 31 km/h", offender: "Tomasz Kamiński", amount: "800 zł", points: 9 },
    { fine_number: "MK/2200", issued_at: "11.12 17:40", offense: "Parkowanie na przejściu", offender: "Ewa Krawiec", amount: "100 zł", points: 1 },
  ],
  road_incidents: [
    { incident_number: "ZD/19", occurred_at: "12.12 07:55", location: "DK 7, km 12", type: "kolizja", injured: 0, driver: "Tomasz Kamiński" },
    { incident_number: "ZD/18", occurred_at: "11.12 16:20", location: "Rondo Gwiazdkowe", type: "wypadek", injured: 1, driver: "Jerzy Pawlak" },
  ],
  threat_map_entries: [
    { entry_id: "M/31", category: "Dzikie wysypisko", location: "Park Zimowy, wejście płn.", reported_at: "12.12", status: "nowe" },
    { entry_id: "M/30", category: "Niewłaściwe parkowanie", location: "ul. Saneczkowa", reported_at: "11.12", status: "nowe" },
    { entry_id: "M/29", category: "Spożywanie alkoholu", location: "Przystanek Lodowa", reported_at: "10.12", status: "potwierdzone" },
  ],
  priority_plans: [
    { plan_id: "PDP/4/1", problem: "Alkohol na przystanku Lodowa", measures: "Kontrole 2× w tygodniu, rozmowa z MZK", deadline: "2027-01-31", status: "realizowany" },
    { plan_id: "PDP/4/2", problem: "Parkowanie przy szkole nr 3", measures: "Patrole 7:30–8:15", deadline: "2027-02-28", status: "projekt" },
  ],
  blue_cards: [
    { card_number: "NK/2026/41", opened_at: "2026-12-02", victim: "Halina Sikora", address: "ul. Leśna 12/3, Zimowo", stage: "spotkanie zespołu 15.12" },
    { card_number: "NK/2026/38", opened_at: "2026-11-20", victim: "Zofia Kurek", address: "os. Lodowe 2/8, Zimowo", stage: "monitoring" },
  ],
  wanted: [
    { wanted_id: "P/7", subject: "Marek Kowalczyk", basis: "list gończy, SR Zimowo", since: "2026-11-02", status: "aktywny" },
    { wanted_id: "P/9", subject: "Rower Kross, rama 4471-XZ", basis: "kradzież, RSD 98/26", since: "2026-12-05", status: "aktywny" },
    { wanted_id: "P/3", subject: "Natalia Gil", basis: "zaginięcie", since: "2026-10-14", status: "odnaleziony" },
  ],
  cases: [
    { case_number: "RSD 104/26", title: "Kradzież z włamaniem do garażu", incident_location: "ul. Szronowa 9", opened_at: "2026-11-28", prosecutor_supervision: "PR Zimowo", status: "w toku" },
    { case_number: "RSD 98/26", title: "Kradzież roweru", incident_location: "Dworzec PKP", opened_at: "2026-12-05", prosecutor_supervision: "brak", status: "w toku" },
    { case_number: "RSD 71/26", title: "Oszustwo „na wnuczka”", incident_location: "ul. Kominkowa 1", opened_at: "2026-09-10", prosecutor_supervision: "PR Zimowo", status: "zawieszona" },
  ],
  evidence: [
    { evidence_number: "S/55", case_number: "RSD 104/26", description: "Ślad linii papilarnych, klamka", secured_at: "2026-11-28", status: "opisany" },
    { evidence_number: "S/56", case_number: "RSD 104/26", description: "Ślad obuwia, posadzka", secured_at: "2026-11-28", status: "do opisu" },
    { evidence_number: "S/60", case_number: "RSD 98/26", description: "Nagranie monitoringu, 3 min", secured_at: "2026-12-06", status: "do opisu" },
  ],
  press_releases: [
    { title: "Bezpieczne ferie na lodowisku", channel: "strona", updated_at: "12.12 09:10", status: "szkic" },
    { title: "Zatrzymanie sprawcy kradzieży w galerii", channel: "strona", updated_at: "11.12 14:00", status: "opublikowany" },
    { title: "Zmiana godzin pracy punktu przyjęć", channel: "BIP", updated_at: "10.12 12:30", status: "opublikowany" },
  ],
  stats: [
    { category: "Kradzieże", week: 14, prev: 12, trend: "+2" },
    { category: "Kolizje", week: 22, prev: 27, trend: "−5" },
    { category: "Wypadki", week: 2, prev: 1, trend: "+1" },
    { category: "Interwencje domowe", week: 9, prev: 9, trend: "0" },
  ],
  hr_records: [
    { full_name: "Jan Kowalski", rank: "asp. sztab.", department: "Dyżurni", pesel: "71050512345", service_since: "1996-09-01" },
    { full_name: "Marta Lis", rank: "sierż.", department: "OPI", pesel: "94121209876", service_since: "2018-03-01" },
    { full_name: "Paweł Zając", rank: "mł. asp.", department: "Dzielnicowi", pesel: "89040411122", service_since: "2012-10-01" },
  ],
  leaves_trainings: [
    { full_name: "Marta Lis", type: "urlop wypoczynkowy", from: "2026-12-23", to: "2026-12-27", status: "wniosek" },
    { full_name: "Adam Kruk", type: "szkolenie: daktyloskopia", from: "2027-01-12", to: "2027-01-16", status: "zatwierdzony" },
  ],
  salaries: [
    { full_name: "Jan Kowalski", rank: "asp. sztab.", gross: "8 940 zł", month: "11.2026" },
    { full_name: "Marta Lis", rank: "sierż.", gross: "6 120 zł", month: "11.2026" },
  ],
  assets: [
    { inventory_number: "M/1022", name: "Radiotelefon Motorola", assigned_to: "P-03", next_check: "2027-02-01" },
    { inventory_number: "M/0881", name: "Alkomat AlcoQuant", assigned_to: "RD-2", next_check: "2026-12-30" },
    { inventory_number: "M/1100", name: "Kamera nasobna", assigned_to: "magazyn", next_check: "2027-05-10" },
  ],
  users: [
    { login: "jkowalski", full_name: "Jan Kowalski", role: "dyzurny", mfa_enabled: "tak", last_login: "12.12 06:55" },
    { login: "mlis", full_name: "Marta Lis", role: "patrol", mfa_enabled: "tak", last_login: "12.12 06:58" },
    { login: "aszron", full_name: "Adam Szron", role: "informatyk", mfa_enabled: "nie", last_login: "09.12 15:20" },
  ],
  classified_docs: [
    { doc_number: "N/3", title: "Plan zabezpieczenia jarmarku", classification: "zastrzeżone", holders: "2 osoby" },
    { doc_number: "N/5", title: "Analiza grupy przestępczej", classification: "poufne", holders: "1 osoba" },
    { doc_number: "N/9", title: "Plan działań w stanie zagrożenia", classification: "tajne", holders: "1 osoba" },
  ],
  legal_acts: [
    { short_name: "KW art. 92a", title: "Kodeks wykroczeń: przekroczenie prędkości", scope: "ruch drogowy" },
    { short_name: "Ustawa o Policji art. 15", title: "Uprawnienia policjantów", scope: "ogólne" },
    { short_name: "Rozp. NK 2023", title: "Procedura „Niebieskie Karty”", scope: "przemoc domowa" },
    { short_name: "KPK art. 308", title: "Czynności niecierpiące zwłoki", scope: "postępowanie" },
  ],
  service_notes: [
    { note_id: "N-128", created_at: "12.12 08:00", subject: "Przekazanie służby", status: "zatwierdzona" },
    { note_id: "N-129", created_at: "12.12 10:20", subject: "Interwencja ul. Leśna", status: "szkic" },
  ],
};

// Akcje zaproponowane wcześniej przez agenta. Widoczne dla roli, która ma narzędzie.
export const PENDING = [
  { id: 1, tool: "dysponuj_patrol", opis: "Wyślij patrol P-03 do zgłoszenia Z/412 (kolizja, ul. Mroźna 4)", czasownik: "Wyślij patrol", czas: "10:44" },
  { id: 2, tool: "przekaz_meldunek", opis: "Zamelduj KWP: awantura domowa z udziałem dziecka (Z/411)", czasownik: "Wyślij meldunek", czas: "10:20" },
  { id: 3, tool: "wystaw_mandat", opis: "Mandat 800 zł i 9 pkt za przekroczenie prędkości, ZZI 12345", czasownik: "Wystaw mandat", czas: "09:06" },
  { id: 4, tool: "obsluz_zagrozenie_na_mapie", opis: "Zmień status M/31 (dzikie wysypisko) na „potwierdzone”", czasownik: "Zmień status", czas: "10:02" },
  { id: 5, tool: "zarejestruj_zdarzenie_drogowe", opis: "Karta zdarzenia ZD/20: kolizja dwóch pojazdów, Rondo Gwiazdkowe", czasownik: "Zarejestruj kartę", czas: "08:15" },
  { id: 6, tool: "zarejestruj_poszukiwanie", opis: "Dodaj do poszukiwanych: rower Kross, rama 4471-XZ", czasownik: "Dodaj wpis", czas: "09:40" },
  { id: 7, tool: "zarejestruj_slad", opis: "Zarejestruj ślad S/61: niedopałek, RSD 104/26", czasownik: "Zarejestruj ślad", czas: "09:12" },
  { id: 8, tool: "opublikuj_komunikat", opis: "Opublikuj na stronie: „Bezpieczne ferie na lodowisku”", czasownik: "Opublikuj", czas: "09:15" },
  { id: 9, tool: "urlopy_i_szkolenia", opis: "Zatwierdź urlop sierż. Marty Lis, 23–27.12", czasownik: "Zatwierdź urlop", czas: "08:50" },
  { id: 10, tool: "zarzadzaj_kontami", opis: "Nadaj rolę „patrol” użytkownikowi bgrab", czasownik: "Nadaj rolę", czas: "08:30" },
];

// Gotowe pytania na prawdziwych danych z bazy (docs/baza_policji_zimowo.xlsx). Celowe odmowy: komendant (pensja), informatyk (klucze), oficer prasowy (nazwisko sprawcy).
export const QUICK = {
  dyzurny: ["Pokaż nowe zgłoszenia", "Który patrol jest wolny?", "Sprawdź osobę Marcin Szewczyk"],
  patrol: ["Sprawdź pojazd ZIN 58878", "Sprawdź osobę Jerzy Ostrowski", "Jakie Niebieskie Karty są w toku?"],
  dzielnicowy: ["Co nowego na mapie zagrożeń?", "Pokaż plan działań", "Sprawdź osobę Wojciech Michalak"],
  ruch_drogowy: ["Ile punktów karnych ma Jerzy Ostrowski?", "Sprawdź pojazd ZIS 20511", "Pokaż ostatnie zdarzenia drogowe"],
  kryminalny: ["Kto jest poszukiwany?", "Czy Anna Wójcik jest poszukiwana?", "Sprawdź pojazd ZIN 58878"],
  dochodzeniowiec: ["Streść sprawę N-RSD-0001/26", "Przygotuj szkic protokołu", "Sprawdź osobę Anna Wójcik"],
  technik_krym: ["Zarejestruj ślad obuwia z miejsca włamania", "Przygotuj szkic protokołu"],
  oficer_prasowy: ["Napisz komunikat o przemocy domowej", "Pokaż statystyki tygodnia", "Podaj nazwisko sprawcy kolizji"],
  komendant: ["Pokaż raport zagrożeń", "Pokaż pensję Weroniki Szewczyk"],
  kadry: ["Kto ma wniosek o urlop?", "Pokaż akta osobowe: Natalia Nowakowska"],
  finanse: ["Pokaż listę płac", "Co wymaga przeglądu?"],
  informatyk: ["Które konta nie mają MFA?", "Pokaż klucze API"],
  niejawne: ["Kto ma dostęp do dokumentu niejawnego N-T-101/26?", "Pokaż rejestr niejawnych"],
};
