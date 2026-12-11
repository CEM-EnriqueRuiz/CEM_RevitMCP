#!/usr/bin/env bash
#
# run_service.sh -- start the RevitMCP service on NES, beside CEM_API (CEMENGAL/CEM_Workspace#21).
#
# The service is `python -m cem_revit_mcp --transport service`: plain HTTP on 127.0.0.1:7445 only. It is never bound to
# 0.0.0.0: the outside reaches it solely through the VPN (CEMENGAL/CEM_Workspace#41), CEM_APIProxy's Caddy on its VPN
# door https://vpn.cemengal.app (a real certificate), which terminates TLS and forwards exactly /revit/mcp and
# /revit/connect (the WebSocket upgrade) to http://127.0.0.1:7445. Inside the VPN are the office network and the office
# router's WireGuard clients (CEMENGAL/CEM_Workspace#51); the door is always named vpn.cemengal.app, never by an
# address. Cloudflare's tunnel (the public door) never routes them, and the service refuses anything that came through
# it (a cf-* or cdn-loop header: 403). Only the
# service's two paths: anything wider would shadow CEM_API's own /revit routes (/revit/parameters on the system service,
# /revit/revit_model_* and /revit/check_*/view on raw). 127.0.0.1, not localhost: the service binds IPv4 loopback only,
# and on Windows localhost can try ::1 first. People sign in with CEM_API's own login; the service asks CEM_API on this
# machine who each token is (GET /auth/me), at https://localhost:$CEM_API_PORT, which this script sets to production's
# 7443, the port CEM_APIProxy's run.py production gives its Caddy, verifying the self-signed localhost certificate Caddy
# presents (CEM_APIProxy/certs). This script starts and stops the service only; the VPN door is CEM_APIProxy's Caddy's.
# On a developer's PC, `python -m cem_revit_mcp --transport service` alone asks the dev CEM_API (443, CEM_API's
# default), the one a Debug add-in signs in to.
#
# Run from Git Bash on NES:
#     server/run_service.sh           start the service in the foreground; a service already on :7445 is replaced
#     server/run_service.sh --stop    stop the service
#
# Overrides (environment): CEM_REVITMCP_PYTHON (default: server/.venv's python.exe), CEM_REVITMCP_SERVICE_PORT (7445),
# CEM_REVITMCP_CEM_API_CERT (the certificate CEM_API presents, default CEM_APIProxy/certs/localhost-cert.pem in the
# workspace folder that holds CEM_IA).
#
# It only ever kills the listener on the service's port, and only when that is this venv's Python running the service;
# anything else on the port stops the script with an error. Ctrl-C stops the service.

set -euo pipefail

SERVER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CERTS_DIR="$(cd "$SERVER_DIR/../../.." && pwd)/CEM_APIProxy/certs"
PORT="${CEM_REVITMCP_SERVICE_PORT:-7445}"
PYTHON="${CEM_REVITMCP_PYTHON:-$SERVER_DIR/.venv/Scripts/python.exe}"
# Production's CEM_API port, as CEM_APIProxy's run.py production gives it to Caddy (services.json); a machine
# CEM_API_PORT does not move production.
PROD_CEM_API_PORT=7443
CEM_API_CERT="${CEM_REVITMCP_CEM_API_CERT:-$CERTS_DIR/localhost-cert.pem}"
SERVICE_RE='-m[[:space:]]+cem_revit_mcp[[:space:]]+--transport[[:space:]]+service'

log()  { printf '\033[36m==>\033[0m %s\n' "$*"; }
err()  { printf '\033[31mERROR:\033[0m %s\n' "$*" >&2; }
die()  { err "$*"; exit 1; }

# The PID listening on the service's port; nothing when it is free (see CEM_APIProxy/run_production.sh: every
# listener, then filtered).
port_owner() {
  powershell.exe -NoProfile -Command "
    Get-NetTCPConnection -State Listen -ErrorAction Stop |
      Where-Object LocalPort -eq $PORT |
      Select-Object -First 1 -ExpandProperty OwningProcess
  " 2>/dev/null | tr -d '\r' | tr -d ' '
}

OWNER_INFO=""
is_our_service() {
  local pid="$1" info exe cmd want
  info="$(powershell.exe -NoProfile -Command "
    Get-CimInstance Win32_Process -Filter 'ProcessId=$pid' -ErrorAction Stop |
      ForEach-Object { \$_.ExecutablePath; \$_.CommandLine }
  " 2>/dev/null | tr -d '\r')" || info=""
  exe="${info%%$'\n'*}"
  cmd="${info#*$'\n'}"
  OWNER_INFO="${cmd:-the process could not be read}"
  want="$(cygpath -w "$PYTHON" 2>/dev/null)" || return 1
  [[ -n "$exe" && "${exe,,}" == "${want,,}" && "$cmd" =~ $SERVICE_RE ]]
}

stop_service() {
  local pid i
  pid="$(port_owner)" || { err "could not check port $PORT, so no service was stopped."; return 1; }
  if [[ -z "$pid" ]]; then
    log "No service listening on :$PORT."
    return 0
  fi
  is_our_service "$pid" || { err "port $PORT is in use by PID $pid, which is not this venv's service, so it was left running: $OWNER_INFO"; return 1; }
  log "Stopping the RevitMCP service on :$PORT (PID $pid)"
  taskkill.exe //PID "$pid" //T //F >/dev/null 2>&1 || true
  for i in 1 2 3 4 5; do
    [[ -z "$(port_owner)" ]] && return 0
    sleep 1
  done
  err "port $PORT is still in use after the kill."
  return 1
}

case "${1:-}" in
  --stop) stop_service; exit $? ;;
  "") ;;
  *) die "unknown option: $1 (use no option to start, or --stop)" ;;
esac

[[ -x "$PYTHON" ]] || die "no Python at $PYTHON: from server/, python -m venv .venv && .venv/Scripts/python.exe -m pip install -e ."
[[ -f "$CEM_API_CERT" ]] || die "CEM_API's certificate is missing: $CEM_API_CERT (CEM_APIProxy/certs)"
stop_service || die "the service's port $PORT is not free (see above)."

log "RevitMCP service on http://127.0.0.1:$PORT/revit/ (who each token is, through https://localhost:$PROD_CEM_API_PORT)"
cd "$SERVER_DIR"
export CEM_API_PORT="$PROD_CEM_API_PORT"
exec "$PYTHON" -m cem_revit_mcp --transport service --port "$PORT" --cem-api-cert "$CEM_API_CERT"
