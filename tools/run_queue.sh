#!/usr/bin/env bash
# Run the queue: one cline run per open item, until the queue says stop.
#
#   tools/run_queue.sh              the loop, MAX_RUNS (default 30) runs at most
#
# Each run is `cline -c <repo root> --retries 3 --timeout 3600 "<prompt>"`: cline
# 3.0.76 runs a prompt argument in yolo mode and ends it with submit_and_exit.
# The loop reads the first "- [ ] " item of .superpowers/queue.md and stops when
# there is none, when that item starts with STOP or BLOCKED:, when three runs in
# a row named the same item, or when MAX_RUNS runs are done, so a run that changes
# nothing costs three runs and not the night. Every run's number, item, time and
# output are appended to .superpowers/run_queue.log.
#
# Start it detached with its output in the same log, so the stop line is in the
# file too:
#
#   setsid nohup tools/run_queue.sh >> .superpowers/run_queue.log 2>&1 < /dev/null &
#
# Exit 0 for a queue that ended itself, 1 for a stuck loop or MAX_RUNS.
set -u

ROOT=$(cd "$(dirname "$0")/.." && pwd) || exit 2
QUEUE="$ROOT/.superpowers/queue.md"
LOG="$ROOT/.superpowers/run_queue.log"
MAX_RUNS=${MAX_RUNS:-30}

say() {
    printf '%s\n' "$*"
}

first_item() {
    [ -f "$QUEUE" ] || return 0
    awk 'index($0, "- [ ] ") == 1 { print substr($0, 7); exit }' "$QUEUE"
}

runs=0
streak=0
last=""
while [ "$runs" -lt "$MAX_RUNS" ]; do
    item=$(first_item)
    if [ -z "$item" ]; then
        say "run_queue: stop, no open item in .superpowers/queue.md after $runs run(s)"
        exit 0
    fi
    case "$item" in
        STOP*|BLOCKED:*)
            say "run_queue: stop, the first open item is a stop: $item"
            exit 0
            ;;
    esac
    if [ "$item" = "$last" ]; then
        streak=$((streak + 1))
    else
        streak=1
        last=$item
    fi
    if [ "$streak" -gt 3 ]; then
        say "run_queue: stop, three runs in a row on the same item: $item"
        exit 1
    fi
    runs=$((runs + 1))
    prompt="Work .superpowers/queue.md. Next item: $item. Follow .clinerules. Tick it ([x]) only when landed, with the main commit hash. If a failure cannot be fixed, insert '- [ ] BLOCKED: <reason>' at the top of the open items."
    printf '=== run %s at %s\n=== item: %s\n' \
        "$runs" "$(date '+%Y-%m-%d %H:%M:%S')" "$item" >> "$LOG"
    # A failed run is not decided here: the item stays open, and three in a row
    # on it end the loop.
    (cd "$ROOT" && cline -c "$ROOT" --retries 3 --timeout 3600 "$prompt") >> "$LOG" 2>&1
done

say "run_queue: stop, MAX_RUNS ($MAX_RUNS) runs done"
exit 1
