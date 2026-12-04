#!/usr/bin/env bash
# The one command before a push, and a faster loop while working.
#
#   tools/check.sh --fast   preflight, then only the tests that name your modules
#   tools/check.sh          theory, preflight, then the whole pytest suite
#
# Measured on 2026-11-30, this machine: the whole suite is 538 tests and 304 s
# serial. Parallel with pytest-xdist on 8 cores it was 67 s, 126 s and 247 s over
# three runs, because the 47 rendered-DOM tests launch a browser each. Either way it
# belongs at the push, not in the red/green loop. The full run also feeds the real
# theory count to tools/preflight.py, which is why --fast does not check the counts
# in the docs.
#
# pytest-xdist is in requirements-dev.txt and CI runs the suite with -n 4. The
# session run is shared between workers (tests/conftest.py: one folder, one file
# lock), so parallel workers do not each pay for the pipeline.
set -u
cd "$(dirname "$0")/.." || exit 2

# The 47 rendered-DOM tests need a browser, and WSL puts Chrome and Node outside the
# PATH a shell inherits. A green check has to mean they ran, not that they skipped
# (Phase 1 ledger, ruling 5: the shell lost ~/.local/bin and every DOM test skipped).
add_to_path() {
    [ -d "$1" ] || return 0
    case ":$PATH:" in
        *":$1:"*) ;;
        *) PATH="$1:$PATH" ;;
    esac
}
add_to_path "$HOME/.local/bin"
if [ -d "$HOME/.nvm/versions/node" ]; then
    add_to_path "$(ls -d "$HOME"/.nvm/versions/node/*/bin 2>/dev/null | sort -V | tail -1)"
fi
export PATH

has_browser() {
    # The rendered-DOM tests drive Playwright's chromium (T13a).  Ask Playwright
    # itself: the browser it launches is the one the tests get, wherever it lives.
    "$PY" - <<'PY' >/dev/null 2>&1
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    p.chromium.launch().close()
PY
}

if [ ! -x .venv/bin/python3 ] && [ -z "${HORNFLOW_PYTHON:-}" ]; then
    echo "check: .venv/bin/python3 is missing; create the venv first" >&2
    exit 2
fi
# The Docker check service has no .venv of its own: it points this at the
# image's interpreter and runs on a bind-mounted repository.
PY="${HORNFLOW_PYTHON:-.venv/bin/python3}"
if [ ! -x "$PY" ]; then
    echo "check: $PY is not executable" >&2
    exit 2
fi

mode=full
case "${1:-}" in
    "") ;;
    --fast) mode=fast ;;
    *) echo "usage: tools/check.sh [--fast]" >&2; exit 2 ;;
esac

if [ "$mode" = full ] && ! has_browser; then
    if [ "${HORNFLOW_ALLOW_NO_BROWSER:-}" = "1" ]; then
        echo "check: playwright's chromium does not launch; the DOM tests will skip " \
             "(HORNFLOW_ALLOW_NO_BROWSER=1)" >&2
    else
        echo "check: playwright's chromium does not launch, so the rendered-DOM" >&2
        echo "check: tests would skip and a green run would not be green. Install it:" >&2
        echo "check:     .venv/bin/python3 -m playwright install chromium" >&2
        echo "check: or accept the skip with:" >&2
        echo "check:     HORNFLOW_ALLOW_NO_BROWSER=1 tools/check.sh" >&2
        exit 1
    fi
fi

# bempp-cl is optional (ADR-0010), but a skipped BEM test is not a pass: the
# phase's headless solver has to have run, unless the caller says otherwise.
if ! $PY -c 'import bempp_cl' >/dev/null 2>&1; then
    if [ "${HORNFLOW_ALLOW_NO_BEM:-}" = "1" ]; then
        echo "check: bempp-cl is missing; the BEM tests will skip " \
             "(HORNFLOW_ALLOW_NO_BEM=1)" >&2
    else
        echo "check: bempp-cl is missing, so the BEM tests would skip and a green" >&2
        echo "check: run would not be green. Install it with:" >&2
        echo "check:     $PY -m pip install -r requirements-optional.txt" >&2
        echo "check: or accept the skip with:" >&2
        echo "check:     HORNFLOW_ALLOW_NO_BEM=1 tools/check.sh" >&2
        exit 1
    fi
fi

status=0

# The open pull requests are the landing queue: a full check with more than six
# waiting means "land before writing new code" was skipped.  gh needs a login, so
# without it the count is unknown and the check continues (the Docker image has no gh).
if [ "$mode" = full ]; then
    pr_count=$(gh pr list --state open --json number -q length 2>/dev/null || true)
    case "$pr_count" in
        ''|*[!0-9]*) ;;
        *)
            echo "prs: $pr_count open"
            if [ "$pr_count" -gt 6 ] && [ "${HORNFLOW_ALLOW_PR_PILE:-}" != "1" ]; then
                echo "check: $pr_count open pull requests (limit 6); land them, or set" >&2
                echo "check: HORNFLOW_ALLOW_PR_PILE=1 to check anyway" >&2
                status=1
            fi
            ;;
    esac
fi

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

