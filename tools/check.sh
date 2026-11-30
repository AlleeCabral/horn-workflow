#!/usr/bin/env bash
# The one command to run before a push (owner ruling, 2026-11-30).
#
#   tools/check.sh
#
# Runs the theory checks, then the whole pytest suite, and exits non-zero if
# either fails. pytest-xdist is used when it is installed; it is deliberately
# NOT in requirements-dev.txt, so a machine without it runs the suite serially.
set -u
cd "$(dirname "$0")/.." || exit 2

if [ ! -x .venv/bin/python3 ]; then
    echo "check: .venv/bin/python3 is missing; create the venv first" >&2
    exit 2
fi

status=0

theory="$(.venv/bin/python3 tests/test_theory.py 2>&1 | tail -1)"
echo "theory: $theory"
case "$theory" in
    *"checks passed") ;;
    *) status=1 ;;
esac

args=(-q -p no:cacheprovider)
if .venv/bin/python3 -c 'import xdist' >/dev/null 2>&1; then
    args+=(-n auto)
fi
.venv/bin/python3 -m pytest tests "${args[@]}" 2>&1 | tail -3
[ "${PIPESTATUS[0]}" -eq 0 ] || status=1

if [ "$status" -ne 0 ]; then
    echo "check: FAILED" >&2
else
    echo "check: green"
fi
exit "$status"
