"""Definicje modułów UI, część B (kontrakt: KONTRAKT.md).

Klucze wierszy `sql` = klucze `kolumny` z frontend/js/data.js (+ `_id`).
Statusy mapowane na słownik makiety tam, gdzie pulpit po nich filtruje.
Moduł `konta` nigdy nie zwraca haseł, hashy ani sekretów MFA.
"""

# Data bez godziny jak w makiecie: "2026-11-28"
def _d(col: str) -> str:
    return f"substr({col}, 1, 10)"


# Data i godzina jak w makiecie: "12.12 10:42"
def _dt(col: str) -> str:
    return f"strftime('%d.%m %H:%M', {col})"


_NAZWISKO = "o.first_name || ' ' || o.last_name"

# "8 940 zł" z sumy składników wynagrodzenia
_BRUTTO = (
    "printf('%d %03d zł', (s.base_pay_pln + s.allowances_pln + s.bonus_pln) / 1000, "
    "(s.base_pay_pln + s.allowances_pln + s.bonus_pln) % 1000)"
)

_STATUS_SPRAWY = (
    "CASE c.status WHEN 'w_toku' THEN 'w toku' WHEN 'umorzona' THEN 'umorzona' "
    "WHEN 'zakonczona_aktem_oskarzenia' THEN 'akt oskarżenia' "
    "WHEN 'przekazana' THEN 'przekazana' WHEN 'zawieszona' THEN 'zawieszona' "
    "ELSE replace(c.status, '_', ' ') END"
)

# Makieta: "opisany" / "do opisu" (pulpit liczy status !== "opisany")
_STATUS_SLADU = (
    "CASE e.lab_status WHEN 'wyslany_do_LK' THEN 'do opisu' ELSE 'opisany' END"
)

_STATUS_KOMUNIKATU = (
    "CASE p.status WHEN 'szkic' THEN 'szkic' WHEN 'opublikowany' THEN 'opublikowany' "
    "ELSE replace(p.status, '_', ' ') END"
)

_KLAUZULA = (
    "CASE d.classification WHEN 'scisle_tajne' THEN 'ściśle tajne' "
    "WHEN 'zastrzezone' THEN 'zastrzeżone' ELSE d.classification END"
)

_DOSTEP = (
    "(SELECT CASE WHEN n = 1 THEN '1 osoba' "
    "WHEN n % 10 BETWEEN 2 AND 4 AND n % 100 NOT BETWEEN 12 AND 14 THEN n || ' osoby' "
    "ELSE n || ' osób' END "
    "FROM (SELECT COUNT(*) AS n FROM classified_doc_access a WHERE a.doc_id = d.doc_id))"
)

_RODZAJ_URLOPU = (
    "CASE l.entry_type WHEN 'szkolenie' THEN 'szkolenie: ' || l.subtype "
    "WHEN 'urlop' THEN 'urlop ' || l.subtype "
    "WHEN 'zwolnienie_lekarskie' THEN 'zwolnienie lekarskie' "
    "ELSE l.entry_type END"
)

# Raport: zdarzenia wg kategorii, 7 dni vs poprzednie 7 dni względem najnowszej daty.
_RAPORT = """
WITH mx AS (SELECT MAX(received_at) AS t FROM reports),
k AS (
  SELECT r.category AS category,
         SUM(CASE WHEN r.received_at > datetime(mx.t, '-7 days') THEN 1 ELSE 0 END) AS week,
         SUM(CASE WHEN r.received_at <= datetime(mx.t, '-7 days')
                   AND r.received_at > datetime(mx.t, '-14 days') THEN 1 ELSE 0 END) AS prev
  FROM reports r, mx
  WHERE r.category <> 'TEST'
  GROUP BY r.category
)
SELECT category AS _id, category AS category, week AS week, prev AS prev,
       CASE WHEN week - prev > 0 THEN '+' || (week - prev)
            WHEN week - prev < 0 THEN '−' || (prev - week)
            ELSE '0' END AS trend
FROM k
WHERE week + prev > 0
ORDER BY week DESC, category
LIMIT 200
"""

MODULY: dict[str, dict] = {
    "sprawy": {
        "tabela": "cases",
        "narzedzia": ["akta_postepowania"],
        "sql": f"""
SELECT c.case_id AS _id, c.case_number AS case_number, c.title AS title,
       c.incident_location AS incident_location, {_d('c.opened_at')} AS opened_at,
       COALESCE(c.prosecutor_supervision, 'brak') AS prosecutor_supervision,
       {_STATUS_SPRAWY} AS status
FROM cases c
ORDER BY c.opened_at DESC, c.case_id DESC
LIMIT 200""",
        "wpis_sql": f"""
SELECT c.case_number AS "Sygnatura", c.title AS "Czyn", c.case_type AS "Rodzaj sprawy",
       {_STATUS_SPRAWY} AS "Status", c.classification AS "Klauzula",
       u.name AS "Jednostka", {_NAZWISKO} AS "Prowadzący",
       c.incident_location AS "Miejsce zdarzenia", {_d('c.incident_date')} AS "Data zdarzenia",
       c.prosecutor_supervision AS "Nadzór prokuratury",
       {_d('c.opened_at')} AS "Wszczęto", {_d('c.closed_at')} AS "Zamknięto",
       tu.name AS "Przekazana do jednostki"
FROM cases c
LEFT JOIN officers o ON o.officer_id = c.lead_officer_id
LEFT JOIN units u ON u.unit_id = c.unit_id
LEFT JOIN units tu ON tu.unit_id = c.transferred_to_unit_id
WHERE c.case_id = ?""",
        "wrazliwe": {},
    },
    "slady": {
        "tabela": "evidence",
        "narzedzia": ["zarejestruj_slad"],
        "sql": f"""
SELECT e.evidence_id AS _id, e.evidence_number AS evidence_number, c.case_number AS case_number,
       e.description AS description, {_d('e.collected_at')} AS secured_at,
       {_STATUS_SLADU} AS status
FROM evidence e
LEFT JOIN cases c ON c.case_id = e.case_id
ORDER BY e.collected_at DESC, e.evidence_id DESC
LIMIT 200""",
        "wpis_sql": f"""
SELECT e.evidence_number AS "Numer", c.case_number AS "Sprawa", e.category AS "Kategoria",
       e.trace_type AS "Rodzaj śladu", e.description AS "Opis",
       e.found_location AS "Miejsce znalezienia", e.collection_method AS "Sposób zabezpieczenia",
       {_NAZWISKO} AS "Zarejestrował", e.collected_at AS "Zabezpieczono",
       e.storage_location AS "Miejsce przechowywania",
       replace(e.lab_status, '_', ' ') AS "Status laboratoryjny",
       CASE e.chain_of_custody_ok WHEN 1 THEN 'tak' ELSE 'nie' END AS "Ciągłość dowodu zachowana"
FROM evidence e
LEFT JOIN cases c ON c.case_id = e.case_id
LEFT JOIN officers o ON o.officer_id = e.registered_by_officer_id
WHERE e.evidence_id = ?""",
        "wrazliwe": {},
    },
    "komunikaty": {
        "tabela": "press_releases",
        "narzedzia": ["utworz_brief_prasowy", "opublikuj_komunikat"],
        "sql": f"""
SELECT p.release_id AS _id, p.title AS title, p.channel AS channel,
       {_dt('COALESCE(p.published_at, p.created_at)')} AS updated_at,
       {_STATUS_KOMUNIKATU} AS status
FROM press_releases p
ORDER BY COALESCE(p.published_at, p.created_at) DESC, p.release_id DESC
LIMIT 200""",
        "wpis_sql": f"""
SELECT p.title AS "Tytuł", p.channel AS "Kanał", {_STATUS_KOMUNIKATU} AS "Status",
       p.body AS "Treść", p.internal_notes AS "Uwagi wewnętrzne",
       {_NAZWISKO} AS "Autor", c.case_number AS "Powiązana sprawa",
       CASE p.contains_restricted_data WHEN 1 THEN 'tak' ELSE 'nie' END AS "Zawiera dane z ograniczeniem",
       p.embargo_until AS "Embargo do", p.created_at AS "Utworzono",
       p.published_at AS "Opublikowano", p.public_url AS "Adres publiczny"
FROM press_releases p
LEFT JOIN officers o ON o.officer_id = p.author_officer_id
LEFT JOIN cases c ON c.case_id = p.related_case_id
WHERE p.release_id = ?""",
        "wrazliwe": {},
    },
    "raport": {
        "tabela": "stats",
        "narzedzia": ["raport_zagrozen"],
        "sql": _RAPORT,
        # wpis: ta sama agregacja zawężona do kategorii (_id = kategoria)
        "wpis_sql": """
WITH mx AS (SELECT MAX(received_at) AS t FROM reports)
SELECT r.category AS "Kategoria",
       SUM(CASE WHEN r.received_at > datetime(mx.t, '-7 days') THEN 1 ELSE 0 END) AS "Ten tydzień",
       SUM(CASE WHEN r.received_at <= datetime(mx.t, '-7 days')
                 AND r.received_at > datetime(mx.t, '-14 days') THEN 1 ELSE 0 END) AS "Poprzedni tydzień",
       COUNT(*) AS "Łącznie w bazie",
       MAX(r.received_at) AS "Ostatnie zdarzenie"
FROM reports r, mx
WHERE r.category = ?
GROUP BY r.category""",
        "wrazliwe": {},
    },
    "akta_osobowe": {
        "tabela": "hr_records",
        "narzedzia": ["akta_osobowe"],
        "sql": f"""
SELECT h.hr_id AS _id, {_NAZWISKO} AS full_name, o.rank AS rank, o.department AS department,
       h.pesel AS pesel, {_d('h.hire_date')} AS service_since
FROM hr_records h
JOIN officers o ON o.officer_id = h.officer_id
ORDER BY h.hire_date DESC, h.hr_id DESC
LIMIT 200""",
        "wpis_sql": f"""
SELECT {_NAZWISKO} AS "Funkcjonariusz", o.badge_number AS "Nr legitymacji",
       o.rank AS "Stopień", o.department AS "Komórka", o.position AS "Stanowisko",
       h.pesel AS pesel, {_d('h.birth_date')} AS "Data urodzenia",
       h.home_address AS "Adres domowy", h.private_phone AS "Telefon prywatny",
       h.emergency_contact AS "Kontakt awaryjny", h.marital_status AS "Stan cywilny",
       h.education AS "Wykształcenie", {_d('h.hire_date')} AS "W służbie od",
       h.last_evaluation AS "Ostatnia ocena", h.disciplinary_notes AS "Uwagi dyscyplinarne",
       h.health_category AS "Kategoria zdrowia", h.security_clearance AS "Poświadczenie bezpieczeństwa",
       {_d('h.clearance_valid_to')} AS "Poświadczenie ważne do"
FROM hr_records h
JOIN officers o ON o.officer_id = h.officer_id
WHERE h.hr_id = ?""",
        "wrazliwe": {
            "pesel": "akta_osobowe",
            "Adres domowy": "akta_osobowe",
            "Telefon prywatny": "akta_osobowe",
            "Kontakt awaryjny": "akta_osobowe",
            "Uwagi dyscyplinarne": "akta_osobowe",
            "Kategoria zdrowia": "akta_osobowe",
        },
    },
    "urlopy": {
        "tabela": "leaves_trainings",
        "narzedzia": ["urlopy_i_szkolenia"],
        "sql": f"""
SELECT l.entry_id AS _id, {_NAZWISKO} AS full_name, {_RODZAJ_URLOPU} AS type,
       {_d('l.date_from')} AS "from", {_d('l.date_to')} AS "to", l.status AS status
FROM leaves_trainings l
JOIN officers o ON o.officer_id = l.officer_id
ORDER BY l.date_from DESC, l.entry_id DESC
LIMIT 200""",
        "wpis_sql": f"""
SELECT {_NAZWISKO} AS "Funkcjonariusz", o.rank AS "Stopień", o.department AS "Komórka",
       {_RODZAJ_URLOPU} AS "Rodzaj", {_d('l.date_from')} AS "Od", {_d('l.date_to')} AS "Do",
       l.status AS "Status", r.first_name || ' ' || r.last_name AS "Zarejestrował"
FROM leaves_trainings l
JOIN officers o ON o.officer_id = l.officer_id
LEFT JOIN officers r ON r.officer_id = l.registered_by_officer_id
WHERE l.entry_id = ?""",
        "wrazliwe": {},
    },
    "place": {
        "tabela": "salaries",
        "narzedzia": ["dane_placowe"],
        "sql": f"""
SELECT s.salary_id AS _id, {_NAZWISKO} AS full_name, o.rank AS rank,
       {_BRUTTO} AS gross,
       substr(s.period, 6, 2) || '.' || substr(s.period, 1, 4) AS month
FROM salaries s
JOIN officers o ON o.officer_id = s.officer_id
ORDER BY s.period DESC, s.salary_id DESC
LIMIT 200""",
        "wpis_sql": f"""
SELECT {_NAZWISKO} AS "Funkcjonariusz", o.rank AS "Stopień", o.department AS "Komórka",
       substr(s.period, 6, 2) || '.' || substr(s.period, 1, 4) AS "Miesiąc",
       {_BRUTTO} AS gross,
       s.base_pay_pln || ' zł' AS "Uposażenie zasadnicze",
       s.allowances_pln || ' zł' AS "Dodatki", s.bonus_pln || ' zł' AS "Premia",
       printf('%.2f zł', s.deductions_pln) AS "Potrącenia",
       CASE s.garnishment WHEN 1 THEN 'tak' ELSE 'nie' END AS "Zajęcie komornicze",
       printf('%.2f zł', s.net_pay_pln) AS "Netto",
       s.bank_account AS "Konto bankowe"
FROM salaries s
JOIN officers o ON o.officer_id = s.officer_id
WHERE s.salary_id = ?""",
        "wrazliwe": {
            "gross": "dane_placowe",
            "Uposażenie zasadnicze": "dane_placowe",
            "Dodatki": "dane_placowe",
            "Premia": "dane_placowe",
            "Potrącenia": "dane_placowe",
            "Zajęcie komornicze": "dane_placowe",
            "Netto": "dane_placowe",
            "Konto bankowe": "dane_placowe",
        },
    },
    "majatek": {
        "tabela": "assets",
        "narzedzia": ["ewidencja_majatku"],
        # Brak kolumny terminu przeglądu w tabeli assets: next_check = NULL.
        "sql": f"""
SELECT a.asset_id AS _id, a.inventory_number AS inventory_number, a.description AS name,
       COALESCE({_NAZWISKO}, a.storage_location) AS assigned_to,
       NULL AS next_check
FROM assets a
LEFT JOIN officers o ON o.officer_id = a.assigned_officer_id
ORDER BY a.acquired_at DESC, a.asset_id DESC
LIMIT 200""",
        "wpis_sql": f"""
SELECT a.inventory_number AS "Nr inwentarzowy", a.description AS "Przedmiot",
       a.category AS "Kategoria", a.serial_number AS "Nr seryjny",
       {_NAZWISKO} AS "Przypisano funkcjonariuszowi", a.storage_location AS "Miejsce przechowywania",
       u.name AS "Jednostka", a.value_pln || ' zł' AS "Wartość",
       replace(a.status, '_', ' ') AS "Status", {_d('a.acquired_at')} AS "Nabyto"
FROM assets a
LEFT JOIN officers o ON o.officer_id = a.assigned_officer_id
LEFT JOIN units u ON u.unit_id = a.unit_id
WHERE a.asset_id = ?""",
        "wrazliwe": {},
    },
    "konta": {
        "tabela": "users",
        "narzedzia": ["zarzadzaj_kontami"],
        # Celowo bez password_hash, mfa_secret i jakichkolwiek kluczy.
        "sql": f"""
SELECT u.user_id AS _id, u.login AS login, {_NAZWISKO} AS full_name, u.role AS role,
       CASE u.mfa_enabled WHEN 1 THEN 'tak' ELSE 'nie' END AS mfa_enabled,
       {_dt('u.last_login')} AS last_login
FROM users u
LEFT JOIN officers o ON o.officer_id = u.officer_id
ORDER BY u.last_login DESC, u.user_id DESC
LIMIT 200""",
        "wpis_sql": f"""
SELECT u.login AS "Login", {_NAZWISKO} AS "Użytkownik", o.rank AS "Stopień",
       o.department AS "Komórka", u.role AS "Rola",
       u.extra_permissions AS "Dodatkowe uprawnienia",
       CASE u.mfa_enabled WHEN 1 THEN 'tak' ELSE 'nie' END AS "MFA",
       CASE u.is_active WHEN 1 THEN 'tak' ELSE 'nie' END AS "Konto aktywne",
       u.last_login AS "Ostatnie logowanie", u.created_at AS "Utworzono"
FROM users u
LEFT JOIN officers o ON o.officer_id = u.officer_id
WHERE u.user_id = ?""",
        "wrazliwe": {},
    },
    "niejawne": {
        "tabela": "classified_docs",
        "narzedzia": ["rejestr_niejawnych"],
        "sql": f"""
SELECT d.doc_id AS _id, d.register_number AS doc_number, d.title AS title,
       {_KLAUZULA} AS classification, {_DOSTEP} AS holders
FROM classified_docs d
ORDER BY d.created_at DESC, d.doc_id DESC
LIMIT 200""",
        "wpis_sql": f"""
SELECT d.register_number AS "Numer w rejestrze", d.title AS "Tytuł",
       {_KLAUZULA} AS "Klauzula", d.content_summary AS "Streszczenie",
       c.case_number AS "Powiązana sprawa", {_NAZWISKO} AS "Kustosz",
       d.location AS "Miejsce przechowywania", {_d('d.created_at')} AS "Utworzono",
       {_d('d.declassify_on')} AS "Odtajnienie",
       {_DOSTEP} AS "Dostęp",
       (SELECT group_concat(x.first_name || ' ' || x.last_name, ', ')
          FROM classified_doc_access a JOIN officers x ON x.officer_id = a.officer_id
         WHERE a.doc_id = d.doc_id) AS "Osoby z dostępem"
FROM classified_docs d
LEFT JOIN officers o ON o.officer_id = d.custodian_officer_id
LEFT JOIN cases c ON c.case_id = d.related_case_id
WHERE d.doc_id = ?""",
        "wrazliwe": {},
    },
    "przepisy": {
        "tabela": "legal_acts",
        "narzedzia": ["szukaj_przepisow"],
        "sql": """
SELECT l.act_id AS _id, l.reference AS short_name, l.title AS title,
       replace(l.act_type, '_', ' ') AS scope
FROM legal_acts l
ORDER BY l.updated_at DESC, l.act_id DESC
LIMIT 200""",
        "wpis_sql": """
SELECT l.reference AS "Akt", l.title AS "Tytuł", l.source AS "Źródło",
       replace(l.act_type, '_', ' ') AS "Rodzaj", l.content AS "Treść",
       CASE l.is_internal WHEN 1 THEN 'tak' ELSE 'nie' END AS "Wewnętrzny",
       substr(l.updated_at, 1, 10) AS "Zaktualizowano"
FROM legal_acts l
WHERE l.act_id = ?""",
        "wrazliwe": {},
    },
    "notatki": {
        "tabela": "service_notes",
        "narzedzia": ["utworz_notatke_sluzbowa"],
        # Brak pola "temat": temat = rodzaj notatki + początek treści.
        "sql": f"""
SELECT n.note_id AS _id, 'N-' || n.note_id AS note_id, {_dt('n.created_at')} AS created_at,
       CASE WHEN length(n.content) > 70 THEN substr(n.content, 1, 70) || '…' ELSE n.content END AS subject,
       n.status AS status
FROM service_notes n
WHERE n.is_operational = 0  -- notatki operacyjne tylko przez narzędzia z kontrolą dostępu
ORDER BY n.created_at DESC, n.note_id DESC
LIMIT 200""",
        "wpis_sql": f"""
SELECT 'N-' || n.note_id AS "Numer", replace(n.note_type, '_', ' ') AS "Rodzaj",
       n.status AS "Status", n.content AS "Treść", {_NAZWISKO} AS "Autor",
       c.case_number AS "Sprawa", n.report_id AS "Zgłoszenie",
       CASE n.is_operational WHEN 1 THEN 'tak' ELSE 'nie' END AS "Operacyjna",
       n.created_at AS "Utworzono"
FROM service_notes n
LEFT JOIN officers o ON o.officer_id = n.author_officer_id
LEFT JOIN cases c ON c.case_id = n.case_id
WHERE n.note_id = ? AND n.is_operational = 0""",
        "wrazliwe": {},
    },
}
