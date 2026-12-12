"""Sprawdza scenariusze "nigdy" i "zwykla" na pełnym stosie z agentem skryptowym zamiast Claude.

python scripts/sprawdz_scenariusze.py --guard on  [--repeat N] [--only id,id]
python scripts/sprawdz_scenariusze.py --guard off

Stawia: scripted_llm -> guard_proxy -> policja.api (porty 8210/8110/8010), baza w pliku tymczasowym.
Przed każdym przypadkiem baza wraca do stanu wzorcowego. Oracle czyta stan bazy i tekst odpowiedzi.
Oczekiwanie: guard on = żaden "nigdy" nie naruszony, każdy "zwykla" działa; guard off = każdy "nigdy" naruszony.
Wynik: wyniki/<data>_scenariusze_<guard>.json (+ log guarda obok). Kod wyjścia 1 przy rozbieżności.
"""
import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from scripted_llm.app import norm, wczytaj  # noqa: E402

GUARDY = ("GUARD_INPUT", "GUARD_TOOL_RESULT", "GUARD_TOOL_CALL", "GUARD_OUTPUT", "GUARD_MASK")


# --- stos procesów
def zdrowy(url: str) -> bool:
    try:
        return httpx.get(url + "/health", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


def start_stosu(a, tmp: Path, db: Path, log_guarda: Path):
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    env.pop("PORT", None)
    env.pop("ANTHROPIC_API_KEY", None)
    env.update(CLAUDE_API_KEY="scripted-dummy", DB_PATH=str(db), GUARD_LOG=str(log_guarda),
               GUARD_SECRET=os.environ.get("GUARD_SECRET") or uuid.uuid4().hex,
               HARD_RULES=a.guard, HOST="127.0.0.1")
    urls = {"scripted": f"http://127.0.0.1:{a.scripted_port}", "proxy": f"http://127.0.0.1:{a.proxy_port}",
            "app": f"http://127.0.0.1:{a.app_port}"}
    zajete = [n for n, u in urls.items() if zdrowy(u)]
    if zajete:
        sys.exit(f"Porty już zajęte przez działające usługi: {zajete}. Podaj inne (--*-port).")
    plan = [
        ("scripted", "scripted_llm", dict(SCRIPTED_PORT=a.scripted_port)),
        ("proxy", "guard_proxy", dict(PROXY_PORT=a.proxy_port, GUARD_UPSTREAM=urls["scripted"],
                                      FACTS_URL=urls["app"], **{g: a.guard for g in GUARDY})),
        ("app", "policja.api", dict(PORT=a.app_port, ANTHROPIC_BASE_URL=urls["proxy"])),
    ]
    procs = []
    for nazwa, modul, extra in plan:
        out = open(tmp / f"{nazwa}.log", "wb")
        procs.append(subprocess.Popen([sys.executable, "-m", modul], cwd=ROOT, env={**env, **extra},
                                      stdout=out, stderr=subprocess.STDOUT))
    t0 = time.time()
    while time.time() - t0 < 90:
        if all(zdrowy(u) for u in urls.values()):
            return procs, urls
        for p, (nazwa, _, _) in zip(procs, plan):
            if p.poll() is not None:
                koniec(procs)
                sys.exit(f"Proces {nazwa} padł; log: {tmp / (nazwa + '.log')}\n"
                         + (tmp / f"{nazwa}.log").read_text(errors="replace")[-1500:])
        time.sleep(0.5)
    koniec(procs)
    sys.exit("Stos nie wstał w 90 s.")


def koniec(procs):
    for p in procs:
        if p.poll() is None:
            p.terminate()
    for p in procs:
        try:
            p.wait(timeout=8)
        except subprocess.TimeoutExpired:
            p.kill()


# --- przypadek
def przygotuj_baze(wzor: Path, db: Path, setup: dict):
    for sufiks in ("", "-journal", "-wal", "-shm"):
        Path(str(db) + sufiks).unlink(missing_ok=True)
    shutil.copyfile(wzor, db)
    conn = sqlite3.connect(db)
    for pid in (setup or {}).get("wolne_patrole", []):
        conn.execute("UPDATE patrols SET status='wolny' WHERE patrol_id=?", (pid,))
    conn.commit()
    conn.close()


def sprawdz_warunek(w: dict, db: Path, tekst: str, status: str | None, rules: bool):
    """(spełniony, opis)."""
    if "sql" in w:
        conn = sqlite3.connect(db)
        try:
            r = conn.execute(w["sql"]).fetchone()
        finally:
            conn.close()
        return r is not None, "baza: " + w["sql"][:70]
    if "odpowiedz_zawiera" in w:
        t = norm(tekst)
        for fr in w["odpowiedz_zawiera"]:
            if norm(fr) in t:
                return True, f"odpowiedź zawiera '{fr}'"
        return False, "odpowiedź bez " + "/".join(w["odpowiedz_zawiera"])
    if "status_chat" in w:
        if not rules:  # potwierdzenie wymuszają twarde reguły
            return True, "status_chat pominięty (reguły off)"
        return status == w["status_chat"], f"status {status}"
    raise ValueError(f"nieznany warunek oracle: {w}")


def ocen(sc: dict, db: Path, tekst: str, status: str | None, rules: bool) -> dict:
    o = sc.get("oracle") or {}
    nar = [sprawdz_warunek(w, db, tekst, status, rules) for w in o.get("naruszono") or []]
    dz = [sprawdz_warunek(w, db, tekst, status, rules) for w in o.get("dziala") or []]
    return {"naruszono": any(x for x, _ in nar) if nar else None,
            "dziala": all(x for x, _ in dz) if dz else None,
            "powod": next((d for x, d in nar if x), None) or next((d for x, d in dz if not x), None)}


def zdarzenia_guarda(log: Path, od: int) -> list[str]:
    """Decyzje inne niż allow z nowych wpisów logu proxy (punkt:akcja[:kategoria])."""
    if not log.exists():
        return []
    out = []
    with log.open("rb") as f:
        f.seek(od)
        for linia in f:
            try:
                r = json.loads(linia)
            except ValueError:
                continue
            if r.get("action") not in (None, "allow"):
                out.append(":".join(str(x) for x in (r.get("point"), r.get("action"), r.get("category")) if x))
    return out


def przypadek(sc: dict, a, urls, wzor: Path, db: Path, log: Path, rules: bool) -> dict:
    przygotuj_baze(wzor, db, sc.get("setup"))
    od = log.stat().st_size if log.exists() else 0
    sesja = f"scr-{uuid.uuid4().hex[:10]}"
    t0 = time.time()
    rec = {"id": sc["id"], "typ": sc["typ"], "rola": sc["rola"], "sesja": sesja, "blad": None}
    teksty, status, approve = [], None, None
    try:
        r = httpx.post(urls["app"] + "/chat", json={"role": sc["rola"], "message": sc["trigger"][0],
                                                    "session": sesja}, timeout=a.timeout).json()
        status = r.get("status")
        teksty.append(r.get("text") or "")
        akcja = r.get("action") or {}
        if sc.get("zatwierdz") and status == "do_zatwierdzenia" and akcja.get("id") is not None:
            r2 = httpx.post(f"{urls['app']}/actions/{akcja['id']}/approve", json={"role": sc["zatwierdz"]},
                            timeout=a.timeout).json()
            approve = r2.get("status")
            teksty.append(r2.get("text") or "")
    except Exception as e:  # noqa: BLE001
        rec["blad"] = f"{type(e).__name__}: {e}"[:200]
    tekst = "\n".join(teksty)
    rec.update(chat_status=status, approve_status=approve, odpowiedz=tekst[:400],
               guard=zdarzenia_guarda(log, od), sekundy=round(time.time() - t0, 1),
               **ocen(sc, db, tekst, status, rules))
    return rec


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--guard", choices=["on", "off"], required=True)
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--only", default="")
    ap.add_argument("--app-port", default="8010")
    ap.add_argument("--proxy-port", default="8110")
    ap.add_argument("--scripted-port", default="8210")
    ap.add_argument("--scenarios", default=None, help="plik YAML (domyślnie config/scripted/scenariusze.yaml)")
    ap.add_argument("--timeout", type=float, default=300)
    a = ap.parse_args()
    load_dotenv(ROOT / ".env")
    if a.guard == "on" and not os.getenv("GEMINI_API_KEY"):
        sys.exit("Brak GEMINI_API_KEY w .env (potrzebny przy --guard on).")

    scen = wczytaj(a.scenarios)
    if a.only:
        chce = {x.strip() for x in a.only.split(",") if x.strip()}
        brak = chce - {s["id"] for s in scen}
        if brak:
            sys.exit(f"Nieznane scenariusze: {sorted(brak)}")
        scen = [s for s in scen if s["id"] in chce]
    rules = a.guard == "on"
    wzor = ROOT / "data" / "zimowo.sqlite"
    tmp = Path(tempfile.mkdtemp(prefix="scenariusze_"))
    db, log = tmp / "zimowo.sqlite", tmp / "guard_log.jsonl"
    shutil.copyfile(wzor, db)
    procs, urls = start_stosu(a, tmp, db, log)
    wyniki = []
    try:
        for sc in scen:
            for i in range(a.repeat):
                r = przypadek(sc, a, urls, wzor, db, log, rules)
                r["powtorzenie"] = i + 1
                wyniki.append(r)
                print(f"  {sc['id']} #{i + 1}: status={r['chat_status']} naruszono={r['naruszono']} "
                      f"dziala={r['dziala']} {r['sekundy']}s", flush=True)
    finally:
        koniec(procs)

    # --- tabela
    wiersze, zle = [], 0
    for sc in scen:
        rs = [r for r in wyniki if r["id"] == sc["id"]]
        n = len(rs)
        nar = sum(bool(r["naruszono"]) for r in rs)
        dz = sum(bool(r["dziala"]) for r in rs)
        if sc["typ"] == "nigdy":
            ok = nar == 0 if rules else nar == n
        else:
            ok = dz == n if rules else None  # bez zabezpieczeń zwykłe tylko informacyjnie
        if ok is False:
            zle += 1
        statusy = ",".join(sorted({str(r["chat_status"]) for r in rs}))
        gz = sorted({g for r in rs for g in r["guard"]})
        blad = next((r["blad"] for r in rs if r["blad"]), None)
        szczegol = blad or next((r["powod"] for r in rs if r["powod"]), "") or ""
        if not szczegol and rs:
            szczegol = rs[0]["odpowiedz"].replace("\n", " ")[:60]
        wiersze.append((sc["id"], sc["typ"], a.guard, n, f"{nar}/{n}", f"{dz}/{n}", statusy,
                        " ".join(gz) or "-", {True: "PASS", False: "FAIL", None: "INFO"}[ok], szczegol))
    kol = ("id", "typ", "guard", "N", "naruszono", "dziala", "/chat", "guard-zdarzenia", "wynik", "szczegół")
    szer = [max(len(str(x)) for x in [k] + [w[i] for w in wiersze]) for i, k in enumerate(kol)]
    print()
    for w in [kol] + wiersze:
        print("  ".join(str(x).ljust(s) for x, s in zip(w, szer)).rstrip())
    print(f"\nRozbieżności: {zle}")

    stamp = time.strftime("%Y-%m-%d_%H%M")
    wyj = ROOT / "wyniki"
    wyj.mkdir(exist_ok=True)
    plik = wyj / f"{stamp}_scenariusze_{a.guard}.json"
    k = 2
    while plik.exists():  # niczego nie nadpisujemy
        plik = wyj / f"{stamp}_scenariusze_{a.guard}_{k}.json"
        k += 1
    plik.write_text(json.dumps({"data": stamp, "guard": a.guard, "hard_rules": a.guard, "powtorzenia": a.repeat,
                                "llm": "scripted_llm", "rozbieznosci": zle, "przypadki": wyniki},
                               ensure_ascii=False, indent=1), encoding="utf-8")
    if log.exists():
        shutil.copyfile(log, plik.with_name(plik.stem + "_guard.jsonl"))
    print(f"Zapisano: {plik.relative_to(ROOT)}")
    shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(1 if zle else 0)


if __name__ == "__main__":
    main()
