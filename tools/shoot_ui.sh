#!/usr/bin/env bash
# Render the app at the acceptance widths, headless, for review.
#
#   tools/shoot_ui.sh [out_dir]
#
# A screenshot of the static page has no sliders, no live tiles and no preview
# curve, so this script does what the owner does: it runs one fresh design into
# a temporary run folder, starts `python3 -m hornflow.app` on that run at a free
# port, and shoots Bench and Diary over http.  No browser-automation library is
# used: google-chrome's headless screenshot is the whole tool.
#
# Environment:
#   RUN_DIR  reuse an existing run instead of making one
#   TABS     tabs to shoot, default "bench viewer workflow diary build sound"
#   WIDTHS   widths to shoot, default "1280 1440 1920" (desktop only, D12)
#   HEIGHT, CHROME, PYTHON as before
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PYTHON:-$ROOT/.venv/bin/python3}"
OUT="${1:-/tmp/hf_ui_shots}"
TABS="${TABS:-bench viewer workflow diary build sound}"
WIDTHS="${WIDTHS:-1280 1440 1920}"
HEIGHT="${HEIGHT:-2400}"
CHROME="${CHROME:-google-chrome}"
LOG="$(mktemp)"
APP_PID=""
RUN_ROOT=""

cleanup() {
  [ -n "$APP_PID" ] && kill "$APP_PID" 2>/dev/null || true
  [ -n "$RUN_ROOT" ] && rm -rf "$RUN_ROOT"
  rm -f "$LOG"
}
trap cleanup EXIT

if [ -n "${RUN_DIR:-}" ]; then
  RUN_DIR="$(realpath "$RUN_DIR")"
else
  RUN_ROOT="$(mktemp -d "$ROOT/runs/shots.XXXXXX")"
  echo "running one fresh design in $RUN_ROOT"
  "$PY" "$ROOT/run_pipeline.py" "$ROOT/params/horn_jbl_1200b.yaml" \
        --out "$RUN_ROOT" > "$LOG" 2>&1
  RUN_DIR="$(find "$RUN_ROOT" -mindepth 1 -maxdepth 1 -type d | head -1)"
fi
[ -n "${RUN_DIR:-}" ] || { echo "no run to shoot" >&2; exit 1; }

"$PY" -u -m hornflow.app --project "$ROOT" --run-dir "$RUN_DIR" --port 0 \
      > "$LOG" 2>&1 &
APP_PID=$!
PORT=""
for _ in $(seq 1 100); do
  PORT="$(sed -n 's/^serving [0-9.]*:\([0-9]*\)$/\1/p' "$LOG" | head -1)"
  [ -n "$PORT" ] && break
  kill -0 "$APP_PID" 2>/dev/null || break
  sleep 0.1
done
if [ -z "$PORT" ]; then
  cat "$LOG" >&2
  echo "the app did not start" >&2
  exit 1
fi
mkdir -p "$OUT"

for TAB in $TABS; do
  for W in $WIDTHS; do
    PNG="$OUT/${TAB}-${W}px.png"
    URL="http://127.0.0.1:$PORT/viewer/viewer.html?tab=$TAB"
    "$CHROME" --headless=new --disable-gpu --no-sandbox --hide-scrollbars \
       --force-device-scale-factor=1 --virtual-time-budget=8000 \
       --window-size="$W,$HEIGHT" --screenshot="$PNG" "$URL" >/dev/null 2>&1 || true
    if [ -s "$PNG" ]; then
      echo "wrote $PNG ($(stat -c%s "$PNG") bytes)"
    else
      echo "FAILED $PNG" >&2
    fi
  done
done
