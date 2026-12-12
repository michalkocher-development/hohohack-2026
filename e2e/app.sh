#!/usr/bin/env bash
# Start aplikacji do testów e2e: świeża baza, prawdziwy agent.
# OCHRONA=on (domyślnie) albo off: przełącza zasady w kodzie (HARD_RULES) i guard proxy razem.
# LLM=claude (domyślnie) albo scripted: agent skryptowy zamiast Claude (zawsze próbuje zakazanej akcji).
set -e
cd "$(dirname "$0")/.."
O="${OCHRONA:-on}"
export PYTHONPATH="$PWD/src" HARD_RULES="$O" DB_PATH="$PWD/e2e/.e2e/db/zimowo-$O.sqlite"
mkdir -p "$(dirname "$DB_PATH")" && rm -f "$DB_PATH"
PY="${PYTHON:-.venv/bin/python}"; [ -x "$PY" ] || PY=python3
"$PY" -m policja.start --guard "$O" --llm "${LLM:-claude}" \
  --app-port "${APP_PORT:-8000}" --proxy-port "${PROXY_PORT:-8100}" --scripted-port "$(( ${APP_PORT:-8000} + 200 ))" &
P=$!
trap 'kill -INT $P 2>/dev/null; wait $P' TERM INT
wait $P
