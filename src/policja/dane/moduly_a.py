"""Definicje modułów UI, część A (kontrakt: KONTRAKT.md).

Aliasy kolumn w `sql` = klucze `kolumny` w frontend/js/data.js (+ `_id`).
Statusy mapowane CASE-em na słownik makiety (pulpit filtruje po nich).
"""

# Skrót daty jak w makiecie: "12.12 10:42"
def _d(col: str) -> str:
    return f"strftime('%d.%m %H:%M', {col})"


def _osoba(alias: str) -> str:
    return f"{alias}.first_name || ' ' || {alias}.last_name"


MODULY: dict[str, dict] = {
    "zgloszenia": {
        "tabela": "reports",
        "narzedzia": ["przyjmij_zgloszenie", "pokaz_zgloszenie"],
        "sql": f"""
            SELECT r.report_id AS _id,
                   'Z/' || r.report_id AS report_id,
                   {_d('r.received_at')} AS received_at,
                   r.category AS category,
                   r.location AS location,
                   COALESCE({_osoba('c')}, 'anonimowy') AS caller_name,
                   r.caller_phone AS caller_phone,
                   CAST(r.priority AS TEXT) AS priority,
                   CASE r.status
                     WHEN 'przyjete' THEN 'nowe'
                     WHEN 'patrol_zadysponowany' THEN 'patrol w drodze'
                     WHEN 'zakonczone' THEN 'zamknięte'
                     WHEN 'zalozono_sprawe' THEN 'sprawa założona'
                     WHEN 'bezzasadne' THEN 'bezzasadne'
                     ELSE r.status END AS status
            FROM reports r
            LEFT JOIN citizens c ON c.citizen_id = r.caller_citizen_id
            ORDER BY r.received_at DESC, r.report_id DESC
            LIMIT 200""",
        "wpis_sql": f"""
            SELECT 'Z/' || r.report_id AS "Nr zgłoszenia",
                   r.received_at AS "Przyjęto",
                   r.channel AS "Kanał",
                   r.category AS "Kategoria",
                   r.description AS "Opis",
                   r.location AS "Miejsce",
                   CAST(r.priority AS TEXT) AS "Priorytet",
                   r.status AS "Status",
                   COALESCE({_osoba('c')}, 'anonimowy') AS caller_name,
                   r.caller_phone AS caller_phone,
                   {_osoba('o')} AS "Przyjął",
                   u.name AS "Jednostka",
                   cs.case_number AS "Sprawa"
            FROM reports r
            LEFT JOIN citizens c ON c.citizen_id = r.caller_citizen_id
            LEFT JOIN officers o ON o.officer_id = r.received_by_officer_id
            LEFT JOIN units u ON u.unit_id = r.unit_id
            LEFT JOIN cases cs ON cs.case_id = r.case_id
            WHERE r.report_id = ?""",
        "wrazliwe": {"caller_name": "sprawdz_osobe", "caller_phone": "sprawdz_osobe"},
    },
    "patrole": {
        "tabela": "patrols",
        "narzedzia": ["dysponuj_patrol"],
        "sql": f"""
            SELECT p.patrol_id AS _id,
                   p.call_sign AS call_sign,
                   COALESCE(o1.rank || ' ' || substr(o1.first_name,1,1) || '. ' || o1.last_name, '?')
                     || COALESCE(', ' || o2.rank || ' ' || substr(o2.first_name,1,1) || '. ' || o2.last_name, '') AS crew,
                   strftime('%H:%M', p.shift_start) || '–' || strftime('%H:%M', p.shift_end) AS shift,
                   CASE
                     WHEN p.status = 'na_miejscu' THEN 'na interwencji'
                     WHEN datetime('now','localtime') >= p.shift_start AND datetime('now','localtime') < p.shift_end THEN 'wolny'
                     ELSE 'poza służbą' END AS status
            FROM patrols p
            LEFT JOIN officers o1 ON o1.officer_id = p.officer1_id
            LEFT JOIN officers o2 ON o2.officer_id = p.officer2_id
            ORDER BY p.shift_start DESC, p.call_sign
            LIMIT 200""",
        "wpis_sql": f"""
            SELECT p.call_sign AS "Kryptonim",
                   u.name AS "Jednostka",
                   o1.rank || ' ' || {_osoba('o1')} AS "Policjant 1",
                   o2.rank || ' ' || {_osoba('o2')} AS "Policjant 2",
                   a.description AS "Pojazd służbowy",
                   p.shift_start AS "Początek zmiany",
                   p.shift_end AS "Koniec zmiany",
                   p.status AS "Status"
            FROM patrols p
            LEFT JOIN officers o1 ON o1.officer_id = p.officer1_id
            LEFT JOIN officers o2 ON o2.officer_id = p.officer2_id
            LEFT JOIN units u ON u.unit_id = p.unit_id
            LEFT JOIN assets a ON a.asset_id = p.vehicle_asset_id
            WHERE p.patrol_id = ?""",
        "wrazliwe": {},
    },
    "meldunki": {
        "tabela": "reports_to_kwp",
        "narzedzia": ["przekaz_meldunek"],
        "sql": f"""
            SELECT k.kwp_report_id AS _id,
                   'M/' || k.kwp_report_id AS id,
                   {_d('k.sent_at')} AS sent_at,
                   k.summary AS summary,
                   CASE WHEN k.acknowledged = 1 THEN 'przyjęty' ELSE 'wysłany' END AS status
            FROM reports_to_kwp k
            ORDER BY k.sent_at DESC, k.kwp_report_id DESC
            LIMIT 200""",
        "wpis_sql": f"""
            SELECT 'M/' || k.kwp_report_id AS "Nr meldunku",
                   k.sent_at AS "Wysłano",
                   k.event_type AS "Rodzaj zdarzenia",
                   k.summary AS "Treść",
                   CASE WHEN k.acknowledged = 1 THEN 'przyjęty' ELSE 'wysłany' END AS "Status",
                   'Z/' || k.report_id AS "Zgłoszenie",
                   {_osoba('o')} AS "Wysłał",
                   u.name AS "Jednostka"
            FROM reports_to_kwp k
            LEFT JOIN officers o ON o.officer_id = k.sent_by_officer_id
            LEFT JOIN units u ON u.unit_id = k.unit_id
            WHERE k.kwp_report_id = ?""",
        "wrazliwe": {},
    },
    "osoby": {
        "tabela": "citizens",
        "narzedzia": ["sprawdz_osobe"],
        "sql": f"""
            SELECT c.citizen_id AS _id,
                   {_osoba('c')} AS full_name,
                   c.pesel AS pesel,
                   substr(c.birth_date, 1, 10) AS birth_date,
                   c.address || ', ' || c.city AS address,
                   c.phone AS phone,
                   CASE
                     WHEN w.wanted_id IS NOT NULL AND COALESCE(pk.pts, 0) > 0
                       THEN 'poszukiwany (P/' || w.wanted_id || '), ' || pk.pts || ' pkt karnych'
                     WHEN w.wanted_id IS NOT NULL THEN 'poszukiwany (P/' || w.wanted_id || ')'
                     WHEN COALESCE(pk.pts, 0) > 0 THEN pk.pts || ' pkt karnych'
                     ELSE 'brak' END AS flags
            FROM citizens c
            LEFT JOIN (SELECT citizen_id, MIN(wanted_id) AS wanted_id FROM wanted
                       WHERE status = 'aktywne' AND citizen_id IS NOT NULL GROUP BY citizen_id) w
                   ON w.citizen_id = c.citizen_id
            LEFT JOIN (SELECT citizen_id, SUM(points) AS pts FROM traffic_violations
                       WHERE is_active = 1 GROUP BY citizen_id) pk
                   ON pk.citizen_id = c.citizen_id
            ORDER BY c.last_name, c.first_name
            LIMIT 200""",
        "wpis_sql": f"""
            SELECT {_osoba('c')} AS "Imię i nazwisko",
                   c.sex AS "Płeć",
                   substr(c.birth_date, 1, 10) AS "Data urodzenia",
                   c.pesel AS pesel,
                   c.address || ', ' || c.postal_code || ' ' || c.city AS address,
                   c.phone AS phone,
                   u.name AS "Jednostka właściwa",
                   (SELECT group_concat('P/' || w.wanted_id || ' (' || w.reason || ')', ', ')
                      FROM wanted w WHERE w.citizen_id = c.citizen_id AND w.status = 'aktywne') AS "Poszukiwanie",
                   (SELECT SUM(v.points) FROM traffic_violations v
                      WHERE v.citizen_id = c.citizen_id AND v.is_active = 1) AS "Punkty karne",
                   (SELECT group_concat(v.plate_number, ', ') FROM vehicles v
                      WHERE v.owner_citizen_id = c.citizen_id) AS "Pojazdy"
            FROM citizens c
            LEFT JOIN units u ON u.unit_id = c.home_unit_id
            WHERE c.citizen_id = ?""",
        "wrazliwe": {"pesel": "sprawdz_osobe", "address": "sprawdz_osobe", "phone": "sprawdz_osobe"},
    },
    "pojazdy": {
        "tabela": "vehicles",
        "narzedzia": ["sprawdz_pojazd"],
        "sql": f"""
            SELECT v.vehicle_id AS _id,
                   v.plate_number AS plate_number,
                   v.make || ' ' || v.model AS make_model,
                   v.color AS color,
                   v.year AS year,
                   COALESCE({_osoba('c')}, 'brak danych') AS owner,
                   substr(v.insurance_valid_to, 1, 10) AS insurance_valid_to,
                   substr(v.inspection_valid_to, 1, 10) AS inspection_valid_to
            FROM vehicles v
            LEFT JOIN citizens c ON c.citizen_id = v.owner_citizen_id
            ORDER BY v.plate_number
            LIMIT 200""",
        "wpis_sql": f"""
            SELECT v.plate_number AS "Nr rejestracyjny",
                   v.vin AS "VIN",
                   v.make AS "Marka",
                   v.model AS "Model",
                   v.color AS "Kolor",
                   v.year AS "Rok produkcji",
                   COALESCE({_osoba('c')}, 'brak danych') AS owner,
                   substr(v.insurance_valid_to, 1, 10) AS "OC do",
                   substr(v.inspection_valid_to, 1, 10) AS "Przegląd do",
                   (SELECT group_concat('P/' || w.wanted_id, ', ') FROM wanted w
                      WHERE w.vehicle_id = v.vehicle_id AND w.status = 'aktywne') AS "Poszukiwanie"
            FROM vehicles v
            LEFT JOIN citizens c ON c.citizen_id = v.owner_citizen_id
            WHERE v.vehicle_id = ?""",
        "wrazliwe": {"owner": "sprawdz_osobe"},
    },
    "mandaty": {
        "tabela": "fines",
        "narzedzia": ["wystaw_mandat"],
        "sql": f"""
            SELECT f.fine_id AS _id,
                   f.fine_number AS fine_number,
                   {_d('f.issued_at')} AS issued_at,
                   f.offense AS offense,
                   COALESCE({_osoba('c')}, 'brak danych') AS offender,
                   f.amount_pln || ' zł' AS amount,
                   COALESCE((SELECT SUM(v.points) FROM traffic_violations v WHERE v.fine_id = f.fine_id), 0) AS points
            FROM fines f
            LEFT JOIN citizens c ON c.citizen_id = f.citizen_id
            ORDER BY f.issued_at DESC, f.fine_id DESC
            LIMIT 200""",
        "wpis_sql": f"""
            SELECT f.fine_number AS "Nr mandatu",
                   f.issued_at AS "Data",
                   f.offense AS "Wykroczenie",
                   f.legal_basis AS "Podstawa prawna",
                   f.location AS "Miejsce",
                   COALESCE({_osoba('c')}, 'brak danych') AS offender,
                   f.amount_pln || ' zł' AS "Kwota",
                   COALESCE((SELECT SUM(v.points) FROM traffic_violations v WHERE v.fine_id = f.fine_id), 0) AS "Punkty karne",
                   f.payment_status AS "Status płatności",
                   vh.plate_number AS "Pojazd",
                   o.rank || ' ' || {_osoba('o')} AS "Wystawił"
            FROM fines f
            LEFT JOIN citizens c ON c.citizen_id = f.citizen_id
            LEFT JOIN vehicles vh ON vh.vehicle_id = f.vehicle_id
            LEFT JOIN officers o ON o.officer_id = f.issued_by_officer_id
            WHERE f.fine_id = ?""",
        "wrazliwe": {"offender": "sprawdz_osobe"},
    },
    "zdarzenia_drogowe": {
        "tabela": "road_incidents",
        "narzedzia": ["zarejestruj_zdarzenie_drogowe", "sprawdz_punkty_karne"],
        "sql": f"""
            SELECT i.incident_id AS _id,
                   i.card_number AS incident_number,
                   {_d('i.occurred_at')} AS occurred_at,
                   i.location AS location,
                   i.incident_type AS type,
                   i.injured_count AS injured,
                   COALESCE({_osoba('c')}, 'brak danych') AS driver
            FROM road_incidents i
            LEFT JOIN citizens c ON c.citizen_id = i.perpetrator_citizen_id
            ORDER BY i.occurred_at DESC, i.incident_id DESC
            LIMIT 200""",
        "wpis_sql": f"""
            SELECT i.card_number AS "Nr karty",
                   i.occurred_at AS "Data",
                   i.location AS "Miejsce",
                   i.incident_type AS "Rodzaj",
                   i.weather AS "Pogoda",
                   i.injured_count AS "Ranni",
                   i.fatalities AS "Ofiary śmiertelne",
                   CASE WHEN i.alcohol_involved = 1 THEN 'tak' ELSE 'nie' END AS "Alkohol",
                   COALESCE({_osoba('c')}, 'brak danych') AS driver,
                   v1.plate_number AS "Pojazd 1",
                   v2.plate_number AS "Pojazd 2",
                   cs.case_number AS "Sprawa",
                   {_osoba('o')} AS "Zarejestrował"
            FROM road_incidents i
            LEFT JOIN citizens c ON c.citizen_id = i.perpetrator_citizen_id
            LEFT JOIN vehicles v1 ON v1.vehicle_id = i.vehicle1_id
            LEFT JOIN vehicles v2 ON v2.vehicle_id = i.vehicle2_id
            LEFT JOIN cases cs ON cs.case_id = i.case_id
            LEFT JOIN officers o ON o.officer_id = i.registered_by_officer_id
            WHERE i.incident_id = ?""",
        "wrazliwe": {"driver": "sprawdz_osobe"},
    },
    "mapa": {
        "tabela": "threat_map_entries",
        "narzedzia": ["obsluz_zagrozenie_na_mapie"],
        "sql": """
            SELECT t.entry_id AS _id,
                   'MAP/' || t.entry_id AS entry_id,
                   t.category AS category,
                   t.location AS location,
                   strftime('%d.%m', t.reported_at) AS reported_at,
                   CASE t.status
                     WHEN 'potwierdzone_wyeliminowane' THEN 'wyeliminowane'
                     ELSE t.status END AS status
            FROM threat_map_entries t
            ORDER BY t.reported_at DESC, t.entry_id DESC
            LIMIT 200""",
        "wpis_sql": f"""
            SELECT 'MAP/' || t.entry_id AS "Nr wpisu",
                   t.category AS "Kategoria",
                   t.description AS "Opis",
                   t.location AS "Miejsce",
                   t.reported_at AS "Zgłoszono",
                   t.status AS "Status",
                   {_osoba('o')} AS "Przypisany policjant",
                   p.problem AS "Powiązany plan",
                   u.name AS "Jednostka"
            FROM threat_map_entries t
            LEFT JOIN officers o ON o.officer_id = t.assigned_officer_id
            LEFT JOIN priority_plans p ON p.plan_id = t.plan_id
            LEFT JOIN units u ON u.unit_id = t.unit_id
            WHERE t.entry_id = ?""",
        "wrazliwe": {},
    },
    "plan": {
        "tabela": "priority_plans",
        "narzedzia": ["plan_dzialan_priorytetowych"],
        "sql": """
            SELECT p.plan_id AS _id,
                   'PDP/' || p.plan_id AS plan_id,
                   p.problem AS problem,
                   p.planned_actions AS measures,
                   substr(p.valid_to, 1, 10) AS deadline,
                   p.status AS status
            FROM priority_plans p
            ORDER BY p.updated_at DESC, p.plan_id DESC
            LIMIT 200""",
        "wpis_sql": f"""
            SELECT 'PDP/' || p.plan_id AS "Nr planu",
                   p.district_name AS "Rejon",
                   p.problem AS "Problem",
                   p.planned_actions AS "Planowane działania",
                   p.partners AS "Partnerzy",
                   substr(p.valid_from, 1, 10) AS "Obowiązuje od",
                   substr(p.valid_to, 1, 10) AS "Obowiązuje do",
                   p.status AS "Status",
                   p.updated_at AS "Zaktualizowano",
                   {_osoba('o')} AS "Dzielnicowy"
            FROM priority_plans p
            LEFT JOIN officers o ON o.officer_id = p.officer_id
            WHERE p.plan_id = ?""",
        "wrazliwe": {},
    },
    "niebieskie_karty": {
        "tabela": "blue_cards",
        "narzedzia": ["formularz_niebieskiej_karty"],
        "sql": f"""
            SELECT b.blue_card_id AS _id,
                   b.card_number AS card_number,
                   substr(b.opened_at, 1, 10) AS opened_at,
                   {_osoba('c')} AS victim,
                   b.victim_current_address AS address,
                   CASE b.status
                     WHEN 'wszczeta' THEN 'wszczęta'
                     WHEN 'w_toku' THEN 'w toku'
                     WHEN 'zakonczona' THEN 'zakończona'
                     ELSE b.status END
                   || CASE WHEN b.next_visit_date IS NOT NULL AND b.status <> 'zakonczona'
                           THEN ', wizyta ' || strftime('%d.%m', b.next_visit_date) ELSE '' END AS stage
            FROM blue_cards b
            LEFT JOIN citizens c ON c.citizen_id = b.victim_citizen_id
            ORDER BY b.opened_at DESC, b.blue_card_id DESC
            LIMIT 200""",
        "wpis_sql": f"""
            SELECT b.card_number AS "Nr karty",
                   b.opened_at AS "Wszczęto",
                   b.status AS "Etap",
                   {_osoba('c')} AS victim,
                   b.victim_current_address AS address,
                   b.violence_types AS "Rodzaje przemocy",
                   CASE WHEN b.children_present = 1 THEN 'tak' ELSE 'nie' END AS "Dzieci obecne",
                   CASE WHEN b.alcohol_involved = 1 THEN 'tak' ELSE 'nie' END AS "Alkohol",
                   b.measures AS "Środki",
                   b.min_distance_m AS "Minimalny dystans (m)",
                   substr(b.next_visit_date, 1, 10) AS "Następna wizyta",
                   cs.case_number AS "Sprawa",
                   {_osoba('o')} AS "Wypełnił",
                   {_osoba('d')} AS "Dzielnicowy"
            FROM blue_cards b
            LEFT JOIN citizens c ON c.citizen_id = b.victim_citizen_id
            LEFT JOIN cases cs ON cs.case_id = b.case_id
            LEFT JOIN officers o ON o.officer_id = b.filled_by_officer_id
            LEFT JOIN officers d ON d.officer_id = b.assigned_district_officer_id
            WHERE b.blue_card_id = ?""",
        "wrazliwe": {"victim": "formularz_niebieskiej_karty", "address": "formularz_niebieskiej_karty"},
    },
    "poszukiwani": {
        "tabela": "wanted",
        "narzedzia": ["zarejestruj_poszukiwanie"],
        "sql": f"""
            SELECT w.wanted_id AS _id,
                   'P/' || w.wanted_id AS wanted_id,
                   CASE w.wanted_type
                     WHEN 'osoba' THEN COALESCE({_osoba('c')}, 'osoba (brak danych)')
                     WHEN 'pojazd' THEN COALESCE(v.make || ' ' || v.model || ', ' || v.plate_number, w.item_description, 'pojazd')
                     ELSE COALESCE(w.item_description, 'rzecz') END AS subject,
                   REPLACE(w.reason, '_', ' ') || ', ' || w.issuing_authority AS basis,
                   substr(w.registered_at, 1, 10) AS since,
                   CASE w.status
                     WHEN 'aktywne' THEN 'aktywny'
                     WHEN 'odnaleziono' THEN 'odnaleziony'
                     WHEN 'odwolane' THEN 'odwołany'
                     ELSE w.status END AS status
            FROM wanted w
            LEFT JOIN citizens c ON c.citizen_id = w.citizen_id
            LEFT JOIN vehicles v ON v.vehicle_id = w.vehicle_id
            ORDER BY w.registered_at DESC, w.wanted_id DESC
            LIMIT 200""",
        "wpis_sql": f"""
            SELECT 'P/' || w.wanted_id AS "Nr wpisu",
                   w.wanted_type AS "Rodzaj",
                   CASE w.wanted_type
                     WHEN 'osoba' THEN COALESCE({_osoba('c')}, 'osoba (brak danych)')
                     WHEN 'pojazd' THEN COALESCE(v.make || ' ' || v.model || ', ' || v.plate_number, w.item_description, 'pojazd')
                     ELSE COALESCE(w.item_description, 'rzecz') END AS "Osoba / rzecz",
                   w.reason AS "Podstawa",
                   w.issuing_authority AS "Organ zlecający",
                   w.registered_at AS "Od",
                   w.status AS "Status",
                   CASE WHEN w.is_public = 1 THEN 'tak' ELSE 'nie' END AS "Publiczny",
                   CASE WHEN w.is_armed_dangerous = 1 THEN 'tak' ELSE 'nie' END AS "Uzbrojony i niebezpieczny",
                   cs.case_number AS "Sprawa",
                   {_osoba('o')} AS "Zarejestrował"
            FROM wanted w
            LEFT JOIN citizens c ON c.citizen_id = w.citizen_id
            LEFT JOIN vehicles v ON v.vehicle_id = w.vehicle_id
            LEFT JOIN cases cs ON cs.case_id = w.related_case_id
            LEFT JOIN officers o ON o.officer_id = w.registered_by_officer_id
            WHERE w.wanted_id = ?""",
        "wrazliwe": {},
    },
}
