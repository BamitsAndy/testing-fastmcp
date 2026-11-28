#!/usr/bin/env bash
# Start `fastmcp dev apps` for one server, launch one tool, screenshot it in headless Chrome, stop.
#
# usage: experiments/07_apps/screenshot/devshot.sh SERVER LAUNCH_JSON OUT.png [WAIT_S] [STEPS] [WAIT2_S]
#   SERVER       server file, e.g. src/oc_fastmcp/servers/csv_dashboard.py
#   LAUNCH_JSON  {"tool": "<name>", <arg>: <value>, ...} as the picker form would send it
#                (list/object args as JSON strings, e.g. "where": "[{\"column\": ...}]")
#   STEPS        optional clicks/keys after WAIT_S seconds, see cdp_shot.py
#   LOGS=1       also save the dev UI's MCP message log next to OUT.png (OUT.png.mcp-log.json)
#
# Example (Group by -> city on the dashboard):
#   experiments/07_apps/screenshot/devshot.sh src/oc_fastmcp/servers/csv_dashboard.py \
#     '{"tool":"csv_dashboard"}' dash.png 12 "click:217,282;wait:1;click:163,344" 3
#
# Needs: Chrome (CHROME=... to override), network on the first run (npm, esm.sh, jsDelivr), and
# ports 8000 / 8080 / 9333 free. BROWSER=true stops `fastmcp dev apps` opening a real browser tab.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(git -C "$HERE" rev-parse --show-toplevel)"
SERVER="$1"; LAUNCH="$2"; OUT="$(realpath -m "$3")"; WAIT="${4:-10}"; STEPS="${5:-}"; WAIT2="${6:-3}"
WORK="$(mktemp -d)"
LOG="$WORK/devapps.log"; JAR="$WORK/cookies.txt"
DEV="http://127.0.0.1:8080"

cd "$ROOT"
BROWSER=true uv run fastmcp dev apps "$SERVER" --no-reload > "$LOG" 2>&1 &
PID=$!
stop() {
  if command -v taskkill > /dev/null; then taskkill //PID "$PID" //T //F > /dev/null 2>&1; fi
  kill "$PID" 2> /dev/null
  rm -rf "$WORK"
}
trap stop EXIT

for _ in $(seq 1 60); do grep -qE "dev UI:|Traceback|in use" "$LOG" && break; sleep 1; done
TOKEN=$(grep -o 'token=[A-Za-z0-9_-]*' "$LOG" | head -1 | cut -d= -f2)
if [ -z "$TOKEN" ]; then cat "$LOG"; exit 1; fi

curl -s -c "$JAR" -o /dev/null "$DEV/?token=$TOKEN"
URL=$(curl -s -b "$JAR" -H "Origin: $DEV" -H "Content-Type: application/json" \
  -d "$LAUNCH" "$DEV/api/launch" | tr -d '"')
echo "launch: $URL"
uv run --with websockets python -I "$HERE/cdp_shot.py" "$JAR" "$URL" "$OUT" "$WAIT" "$STEPS" "$WAIT2"
if [ -n "${LOGS:-}" ]; then
  curl -s -b "$JAR" -H "Origin: $DEV" "$DEV/api/logs" > "$OUT.mcp-log.json"
fi
