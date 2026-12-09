#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077

state=tmp/shared-demo
mkdir -p "$state"
exec 9>"$state/start.lock"
flock -w 45 9
if [[ ! -s "$state/acceso.json" && -z "${BCS_DEMO_PASSWORD:-}" ]]; then
    echo 'Demo pendiente de acceso. Copia tmp/shared-demo/acceso.json o configura BCS_DEMO_PASSWORD y vuelve a ejecutar bash .devcontainer/start-demo.sh.'
    exit 0
fi

python=backend/.venv/bin/python
if [[ ! -x "$python" || ! -f frontend/dist/index.html ]]; then
    echo 'Falta preparar el entorno. Ejecuta bash .devcontainer/install.sh antes de iniciar.' >&2
    exit 1
fi
"$python" backend/scripts/prepare_shared_demo.py
if curl -fsS --max-time 2 http://127.0.0.1:8217/api/health 2>/dev/null |
        "$python" -c 'import json,sys; sys.exit(json.load(sys.stdin).get("mode") != "shared-demo")' 2>/dev/null; then
    echo 'La demostración ya está disponible en el puerto 8217.'
    exit 0
fi

origin="https://${CODESPACE_NAME:?Falta el nombre del Codespace}-8217.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
nohup "$python" backend/scripts/serve_shared_demo.py --origin "$origin" 9>&- >>"$state/server.log" 2>&1 </dev/null &
server_pid=$!
printf '%s\n' "$server_pid" > "$state/server.pid"
for delay in {1..30}; do
    if ! kill -0 "$server_pid" 2>/dev/null; then break; fi
    if curl -fsS --max-time 2 http://127.0.0.1:8217/api/health >/dev/null 2>&1; then
        printf 'Better Call Saul está disponible en %s/\n' "$origin"
        exit 0
    fi
    sleep 1
done
printf 'No se pudo iniciar el servidor. Revisa %s/server.log.\n' "$state" >&2
exit 1
