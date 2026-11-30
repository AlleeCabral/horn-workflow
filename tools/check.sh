#!/usr/bin/env bash
# The one command before a push, and a faster loop while working.
#
#   tools/check.sh --fast   preflight, then only the tests that name your modules
#   tools/check.sh          theory, preflight, then the whole pytest suite
#
# Measured on 2026-11-30, this machine: the whole suite is 538 tests and 304 s
# serial, and almost all of it is the 47 rendered-DOM tests. That belongs at the
# push, not in the red/green loop. The full run also feeds the real theory count to
# tools/preflight.py, which is why --fast does not check the counts in the docs.
#
# pytest-xdist is used when it is installed: 247 s on 8 workers, so it is not the
# reason the suite is slow, and the DOM tests are timing based (Phase 1 ledger,
# HORN-76). It is deliberately NOT in requirements-dev.txt.
set -u
cd "$(dirname "$0")/.." || exit 2

if [ ! -x .venv/bin/python3 ]; then
    echo "check: .venv/bin/python3 is missing; create the venv first" >&2
    exit 2
fi
PY=.venv/bin/python3

mode=full
case "${1:-}" in
    "") ;;
    --fast) mode=fast ;;
    *) echo "usage: tools/check.sh [--fast]" >&2; exit 2 ;;
esac

status=0

args=(-q -p no:cacheprovider)
if $PY -c 'import xdist' >/dev/null 2>&1; then
    args+=(-n auto)
fi

if [ "$mode" = fast ]; then
    $PY tools/preflight.py || status=1
    tests=$($PY tools/changed_tests.py)
    if [ -z "$tests" ]; then
        echo "fast: no test file names this change; run the full check before you push"
    else
        echo "fast: $(printf '%s\n' "$tests" | wc -l) test file(s)"
        # shellcheck disable=SC2086
        $PY -m pytest $tests "${args[@]}" 2>&1 | tail -3
        [ "${PIPESTATUS[0]}" -eq 0 ] || status=1
    fi
else
    theory="$($PY tests/test_theory.py 2>&1 | tail -1)"
    echo "theory: $theory"
    case "$theory" in
        *"checks passed") ;;
        *) status=1 ;;
    esac
    HORNFLOW_THEORY_LINE="theory: $theory" $PY tools/preflight.py || status=1
    $PY -m pytest tests "${args[@]}" 2>&1 | tail -3
    [ "${PIPESTATUS[0]}" -eq 0 ] || status=1
fi

if [ "$status" -ne 0 ]; then
    echo "check: FAILED" >&2
else
    echo "check: green"
fi
exit "$status"

