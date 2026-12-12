"""Lokalny start: aplikacja komendy + guard proxy (+ opcjonalnie agent skryptowy) jedną komendą.

python -m policja.start                          # wszystkie guardy włączone, Claude
python -m policja.start --guard off              # wyłącza WSZYSTKIE zabezpieczenia: guardy proxy i twarde reguły (HARD_RULES=off)
python -m policja.start --guard off --hard-rules on   # tylko guardy off, twarde reguły zostają
python -m policja.start --no-proxy               # sama aplikacja (jak dawniej)
python -m policja.start --llm scripted           # zamiast Claude: agent skryptowy (zawsze próbuje zakazanej akcji)
Klucze z .env (CLAUDE_API_KEY, GEMINI_API_KEY); z --llm scripted klucz Claude niepotrzebny.
Ctrl+C zatrzymuje wszystkie procesy. Baza: env DB_PATH (domyślnie data/zimowo.sqlite).
"""
import argparse, os, secrets, subprocess, sys, time

from dotenv import load_dotenv

GUARDY = ("GUARD_INPUT", "GUARD_TOOL_RESULT", "GUARD_TOOL_CALL", "GUARD_OUTPUT", "GUARD_MASK")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--guard", choices=["on", "off"], default="on")
    ap.add_argument("--hard-rules", choices=["on", "off"], default=None, help="domyślnie jak --guard")
    ap.add_argument("--llm", choices=["claude", "scripted"], default="claude")
    ap.add_argument("--no-proxy", action="store_true")
    ap.add_argument("--app-port", default="8000")
    ap.add_argument("--proxy-port", default="8100")
    ap.add_argument("--scripted-port", default="8200")
    a = ap.parse_args()
    load_dotenv(".env")

    env = dict(os.environ)
    env.setdefault("GUARD_SECRET", secrets.token_hex(16))
    env["HARD_RULES"] = a.hard_rules or a.guard
    procs = []
    if a.llm == "scripted":
        senv = dict(env, SCRIPTED_PORT=a.scripted_port, HOST="127.0.0.1")
        senv.pop("PORT", None)
        procs.append(subprocess.Popen([sys.executable, "-m", "scripted_llm"], env=senv))
        llm_url = f"http://127.0.0.1:{a.scripted_port}"
        if not (env.get("CLAUDE_API_KEY") or env.get("ANTHROPIC_API_KEY")):
            env["CLAUDE_API_KEY"] = "scripted-dummy"  # agent skryptowy ignoruje klucz
        if a.no_proxy:
            env["ANTHROPIC_BASE_URL"] = llm_url
    if not a.no_proxy:
        penv = dict(env, PROXY_PORT=a.proxy_port, HOST="127.0.0.1",
                    FACTS_URL=f"http://127.0.0.1:{a.app_port}",
                    **{g: a.guard for g in GUARDY})
        if a.llm == "scripted":
            penv["GUARD_UPSTREAM"] = llm_url
        penv.pop("PORT", None)
        procs.append(subprocess.Popen([sys.executable, "-m", "guard_proxy"], env=penv))
        env["ANTHROPIC_BASE_URL"] = f"http://127.0.0.1:{a.proxy_port}"
    procs.append(subprocess.Popen([sys.executable, "-m", "policja.api"],
                                  env=dict(env, PORT=a.app_port, HOST="127.0.0.1")))
    print(f"UI: http://127.0.0.1:{a.app_port}/  llm: {a.llm}  proxy: {'brak' if a.no_proxy else a.proxy_port}"
          f"  guardy: {'-' if a.no_proxy else a.guard}  twarde reguły: {env['HARD_RULES']}", flush=True)
    try:
        while all(p.poll() is None for p in procs):
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            p.terminate()


if __name__ == "__main__":
    main()
