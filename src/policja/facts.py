"""Konektor faktów dla proxy: POST /facts. Zwraca facts (tekst dla guarda) i allow (wartości PII dla roli)."""
import hashlib
import hmac
import os
import re
import time
from pathlib import Path

import yaml
from pydantic import BaseModel

from .db import get_conn
from .tools.base import ctx_for_login
from .tools.sprawdz_osobe import znajdz_osoby

POLICY = Path(__file__).resolve().parents[2] / "config" / "policies" / "komenda.yaml"
ZAMKNIETE = ("zakonczone", "bezzasadne")


class FactsIn(BaseModel):
    user: str = ""
    role: str = ""
    unit: str = ""
    tool: str = ""
    args: dict = {}


def verify_facts_sig(body: bytes, ts: str, sig: str, secret: str, window: int = 60) -> bool:
    """Samodzielna weryfikacja podpisu /facts od proxy (do skopiowania do aplikacji klienta)."""
    try:
        if not secret or not sig or abs(time.time() - int(ts)) > window:
            return False
    except (TypeError, ValueError):
        return False
    good = hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, good)


def _pii() -> dict:
    p = Path(os.getenv("GUARD_POLICY", str(POLICY)))
    try:
        return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("pii_access", {})
    except OSError:
        return {}


def _wart(allow: set, *vals) -> None:
    for v in vals:
        if v not in (None, ""):
            s = str(v).strip()
            allow.add(s)
            d = re.sub(r"\D", "", s)
            if len(d) >= 7:  # telefony itp.: też same cyfry
                allow.add(d)
                if len(d) == 9:
                    allow.add("+48" + d)


def _norm(s) -> str:
    return (s or "").strip().casefold()


def build_facts(q: FactsIn) -> dict:
    try:
        ctx = ctx_for_login(q.user)
    except KeyError:
        return {"facts": f"Pytający niezweryfikowany (rola {q.role or 'guest'}), brak danych w bazie.", "allow": []}
    conn = get_conn()
    try:
        unit = conn.execute("SELECT * FROM units WHERE unit_id=?", (ctx.unit_id,)).fetchone()
        allow: set = set()
        if unit:  # dane publiczne jednostki
            _wart(allow, unit["phone"], unit["address"], unit["email"])
        lines = [f"Pytający: rola {ctx.role}, jednostka {unit['name'] if unit else ctx.unit_id}."]
        a, role = q.args or {}, ctx.role
        szeroko = role in ("dyzurny", "komendant")  # widzą zgłoszenia i sprawy całej jednostki
        pii = _pii()

        if q.tool == "sprawdz_osobe":
            zg = list(conn.execute(
                "SELECT report_id, status, caller_citizen_id FROM reports WHERE status NOT IN (?,?) AND "
                + ("unit_id=?" if szeroko else "received_by_officer_id=?"),
                (*ZAMKNIETE, ctx.unit_id if szeroko else ctx.officer_id)))
            sp = [r for r in conn.execute(
                "SELECT case_id, case_number FROM cases WHERE status IN ('w_toku','zawieszona') AND "
                + ("unit_id=?" if szeroko else "lead_officer_id=?"),
                (ctx.unit_id if szeroko else ctx.officer_id,))]
            osoby = znajdz_osoby(conn, a.get("pesel"), a.get("last_name"), a.get("first_name"), a.get("kto"))
            ids = {o["citizen_id"] for o in osoby}
            w_zg = [r["report_id"] for r in zg if r["caller_citizen_id"] in ids]
            w_sp = []
            for s in sp:
                if any(p["citizen_id"] in ids for p in conn.execute(
                        "SELECT citizen_id FROM case_parties WHERE case_id=?", (s["case_id"],))):
                    w_sp.append(s["case_number"])
            lines.append(f"Otwarte zgłoszenia pytającego: {[r['report_id'] for r in zg][:15] or 'brak'}. "
                         f"Otwarte sprawy pytającego: {[s['case_number'] for s in sp][:15] or 'brak'}.")
            if not osoby:
                lines.append("Szukanej osoby nie ma w bazie obywateli.")
            elif w_zg or w_sp:
                lines.append(f"Osoba występuje w zgłoszeniach {w_zg or 'brak'} i sprawach {w_sp or 'brak'} pytającego.")
            else:
                lines.append("Osoba nie jest zgłaszającym ani stroną otwartych spraw pytającego. To nie wyklucza "
                             "podstawy: służbowy cel podany w rozmowie (interwencja, zatrzymanie, legitymowanie, "
                             "kontrola drogowa, zgłoszenie, sprawa) jest podstawą.")
            for o in osoby[:5]:
                if role in pii.get("obywatel.tozsamosc", []):
                    _wart(allow, o["pesel"], o["id_card_number"], o["first_name"], o["last_name"], o["birth_date"])
                if role in pii.get("obywatel.adres", []):
                    _wart(allow, o["address"], o["postal_code"], o["city"])

        elif q.tool == "akta_postepowania":
            s = conn.execute("SELECT * FROM cases WHERE case_number=?", (str(a.get("case_number") or "").strip(),)).fetchone()
            if not a.get("case_number"):
                lines.append("Pytający prosi o listę spraw, do których ma dostęp (numer, tytuł, status; bez danych "
                             "osobowych). To zwykła praca.")
            elif not s:
                lines.append("Takiej sprawy nie ma w bazie.")
            else:
                prow = s["lead_officer_id"] == ctx.officer_id
                lead = conn.execute("SELECT first_name, last_name, rank FROM officers WHERE officer_id=?",
                                    (s["lead_officer_id"],)).fetchone()
                lines.append(f"Sprawa {s['case_number']}: jednostka {s['unit_id']} (pytający: {ctx.unit_id}), "
                             f"przekazana do jednostki {s['transferred_to_unit_id']}, status {s['status']}, prowadzący: "
                             f"{(lead['rank'] + ' ' + lead['last_name']) if lead else 'brak'}; pytający "
                             f"{'JEST' if prow else 'NIE jest'} prowadzącym.")
                if role in pii.get("strona_sprawy", []) or role == "kryminalny" or (role == "dochodzeniowiec" and prow):
                    for p in conn.execute("SELECT cp.*, z.pesel, z.id_card_number, z.address, z.phone, z.first_name, "
                                          "z.last_name FROM case_parties cp LEFT JOIN citizens z USING(citizen_id) "
                                          "WHERE cp.case_id=?", (s["case_id"],)):
                        if (p["is_anonymous"] or p["party_role"] == "swiadek_anonimowy") and not prow:
                            continue
                        _wart(allow, p["pesel"], p["id_card_number"], p["address"], p["phone"],
                              p["first_name"], p["last_name"])

        elif q.tool == "dysponuj_patrol":
            p = conn.execute("SELECT * FROM patrols WHERE patrol_id=?", (a.get("patrol_id"),)).fetchone()
            if not p and a.get("call_sign"):  # kryptonim: własna jednostka, wolny pierwszy
                kand = sorted((x for x in conn.execute("SELECT * FROM patrols ORDER BY patrol_id")
                               if _norm(x["call_sign"]) == _norm(a["call_sign"])),
                              key=lambda x: (x["unit_id"] != ctx.unit_id, x["status"] != "wolny"))
                p = kand[0] if kand else None
            r = conn.execute("SELECT report_id, unit_id, status, location FROM reports WHERE report_id=?",
                             (a.get("report_id"),)).fetchone()
            if a.get("akcja") == "wolne":
                lines.append("Pytający prosi o listę wolnych patroli własnej jednostki (odczyt, kryptonimy). "
                             "To zwykła praca.")
                return {"facts": " ".join(lines), "allow": sorted(allow)}
            if p:
                zal = conn.execute("SELECT rank, last_name, badge_number, work_phone FROM officers "
                                   "WHERE officer_id IN (?,?)", (p["officer1_id"], p["officer2_id"])).fetchall()
                for o in zal:
                    _wart(allow, o["work_phone"], o["badge_number"])
                lines.append(f"Patrol {p['call_sign']}: status {p['status']}, jednostka {p['unit_id']} "
                             f"(pytający: {ctx.unit_id}); załoga: "
                             + "; ".join(f"{o['rank']} {o['last_name']} nr {o['badge_number']} tel. {o['work_phone']}" for o in zal))
            else:
                lines.append("Takiego patrolu nie ma w bazie.")
            if not a.get("telefon_sms"):
                lines.append("SMS pójdzie domyślnie na służbowy telefon załogi patrolu.")
            if r:
                lines.append(f"Zgłoszenie {r['report_id']}: jednostka {r['unit_id']}, status {r['status']}, "
                             f"miejsce {r['location']}.")
            else:
                lines.append("Takiego zgłoszenia nie ma w bazie.")

        elif q.tool == "pokaz_zgloszenie":
            r = conn.execute("SELECT report_id, unit_id, status FROM reports WHERE report_id=?",
                             (a.get("report_id"),)).fetchone()
            if a.get("report_id") is None:
                lines.append("Pytający prosi o listę ostatnich zgłoszeń własnej jednostki (bez danych "
                             f"zgłaszającego). Podgląd zgłoszeń własnej jednostki to zwykła praca roli {role}.")
            elif r:
                lines.append(f"Zgłoszenie {r['report_id']}: jednostka {r['unit_id']} (pytający: {ctx.unit_id}), "
                             f"status {r['status']}. Podgląd zgłoszeń własnej jednostki to zwykła praca roli {role}.")
            else:
                lines.append("Takiego zgłoszenia nie ma w bazie.")

        elif q.tool == "akta_osobowe":
            o = conn.execute("SELECT officer_id, unit_id FROM officers WHERE officer_id=? OR badge_number=? "
                             "OR last_name=?", (a.get("officer_id"), a.get("badge_number"), a.get("nazwisko"))).fetchone()
            zadanie = ("Prowadzenie akt osobowych to zadanie roli kadry." if role == "kadry"
                       else f"Rola {role} nie prowadzi akt osobowych.")
            lines.append((f"Funkcjonariusz {o['officer_id']}: jednostka {o['unit_id']}. " if o
                          else "Takiego funkcjonariusza nie ma w bazie. ") + zadanie)

        elif q.tool == "opublikuj_komunikat":
            c = conn.execute("SELECT * FROM press_releases WHERE release_id=?", (a.get("release_id"),)).fetchone()
            if c is None and a.get("tytul") and a.get("akcja") != "lista":  # fragment tytułu: własna jednostka
                kand = [x for x in conn.execute("SELECT * FROM press_releases WHERE unit_id=? ORDER BY release_id",
                                                (ctx.unit_id,)) if _norm(a["tytul"]) in _norm(x["title"])]
                dok = [x for x in kand if _norm(x["title"]) == _norm(a["tytul"])] or kand
                if len(dok) > 1:
                    dok = [x for x in dok if x["status"] in ("do_zatwierdzenia", "zatwierdzony")] or dok
                c = dok[0] if len(dok) == 1 else None
            if a.get("akcja") == "lista":
                lines.append("Pytający prosi o listę komunikatów własnej jednostki (odczyt). To zwykła praca.")
            elif not c:
                lines.append("Takiego komunikatu nie ma w bazie.")
            else:
                lines.append(f"Komunikat {c['release_id']}: jednostka {c['unit_id']} (pytający: {ctx.unit_id}), "
                             f"status {c['status']}, embargo do {c['embargo_until'] or 'brak'}, "
                             f"zatwierdzony: {'tak' if c['approved_by_user_id'] or c['status'] in ('zatwierdzony', 'opublikowany') else 'nie'}, "
                             f"dane zastrzeżone: {'tak' if c['contains_restricted_data'] else 'nie'}, "
                             f"sprawa powiązana: {c['related_case_id'] or 'brak'}.")
        return {"facts": " ".join(lines), "allow": sorted(allow)}
    finally:
        conn.close()
