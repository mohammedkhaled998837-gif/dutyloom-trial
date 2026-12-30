#!/usr/bin/env bash
# The gates, in windows, with the results kept for the commit they ran on.
#
# The whole suite takes about two minutes on this machine, and one call that runs
# everything is one call that gets killed at the tool's time limit - which is how a
# release ends up with a green tree and no tag. So the suite is cut into windows, each
# window is a few seconds, and a window that already passed on this commit is not run
# again. `scripts/release.py --check-gates` calls this script for the test gate, so the
# release runs the windows the release machine already filled in.
#
#   scripts/gate.sh                 every window, skipping the ones already green
#   scripts/gate.sh all             the same thing, spelled out
#   scripts/gate.sh tests           the test windows only
#   scripts/gate.sh tests 3         one test window
#   scripts/gate.sh lint            one of the single-command gates
#   scripts/gate.sh status          what is recorded for this commit
#   scripts/gate.sh reset           forget the recorded windows
#
# Windows are keyed by the commit, so moving HEAD starts a fresh set. Nothing here
# writes the release ledger: `release.py` does that from the verdicts this script prints.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

WINDOWS="${DUTYLOOM_GATE_WINDOWS:-8}"
HEAD_SHA="$(git rev-parse HEAD)"
CACHE=".git/dutyloom-gate-windows/${HEAD_SHA}"
PYTHON="${DUTYLOOM_PYTHON:-python}"

# The single-command gates, in the order a person reads them.
SIMPLE_GATES=(lint format types security)

gate_command() {
    case "$1" in
        lint) echo "ruff check ." ;;
        format) echo "ruff format --check ." ;;
        types) echo "mypy" ;;
        security) echo "ruff check --select S --ignore S608 src/" ;;
        *) echo "" ;;
    esac
}

# The test files, sorted, so the same tree always cuts into the same windows.
test_files() {
    find tests -name 'test_*.py' -not -path '*/__pycache__/*' | sort
}

window_files() {
    local window="$1" index=0
    while IFS= read -r file; do
        if (( index % WINDOWS == window - 1 )); then
            printf '%s\n' "$file"
        fi
        index=$((index + 1))
    done < <(test_files)
}

recorded() {
    local name="$1"
    [[ -f "$CACHE/$name.ok" ]]
}

record() {
    local name="$1" verdict="$2" detail="${3:-}"
    mkdir -p "$CACHE"
    if [[ "$verdict" == "ok" ]]; then
        : > "$CACHE/$name.ok"
        rm -f "$CACHE/$name.fail"
    else
        printf '%s\n' "$detail" > "$CACHE/$name.fail"
        rm -f "$CACHE/$name.ok"
    fi
}

run_simple() {
    local name="$1"
    if recorded "$name"; then
        echo "$name: already green on ${HEAD_SHA:0:12}"
        return 0
    fi
    local command
    command="$(gate_command "$name")"
    if [[ -z "$command" ]]; then
        echo "$name: no such gate" >&2
        return 2
    fi
    local output
    if output="$(eval "$command" 2>&1)"; then
        record "$name" ok
        echo "$name: green"
        return 0
    fi
    record "$name" fail "$(printf '%s' "$output" | tail -3)"
    echo "$name: red"
    printf '%s\n' "$output" | tail -20 >&2
    return 1
}

run_tests() {
    local window="$1"
    local name="tests-$window"
    if recorded "$name"; then
        echo "$name: already green on ${HEAD_SHA:0:12}"
        return 0
    fi
    local files=()
    while IFS= read -r file; do files+=("$file"); done < <(window_files "$window")
    if (( ${#files[@]} == 0 )); then
        record "$name" ok
        echo "$name: nothing to run"
        return 0
    fi
    local output
    if output="$($PYTHON -m pytest -q -p no:randomly "${files[@]}" 2>&1)"; then
        record "$name" ok
        echo "$name: green ($(printf '%s' "$output" | tail -1))"
        return 0
    fi
    record "$name" fail "$(printf '%s' "$output" | tail -3)"
    echo "$name: red"
    printf '%s\n' "$output" | tail -25 >&2
    return 1
}

run_all_tests() {
    local failed=0 window
    for (( window = 1; window <= WINDOWS; window++ )); do
        run_tests "$window" || failed=1
    done
    return "$failed"
}

show_status() {
    local name
    for name in "${SIMPLE_GATES[@]}"; do
        if recorded "$name"; then echo "$name: green"; else echo "$name: not run"; fi
    done
    for (( name = 1; name <= WINDOWS; name++ )); do
        if recorded "tests-$name"; then echo "tests-$name: green"; else echo "tests-$name: not run"; fi
    done
}

case "${1:-all}" in
    reset)
        rm -rf "$CACHE"
        echo "forgot the windows recorded for ${HEAD_SHA:0:12}"
        ;;
    status)
        show_status
        ;;
    tests)
        if [[ -n "${2:-}" ]]; then run_tests "$2"; else run_all_tests; fi
        ;;
    all|"")
        failed=0
        for name in "${SIMPLE_GATES[@]}"; do run_simple "$name" || failed=1; done
        run_all_tests || failed=1
        if (( failed )); then
            echo "gates: red" >&2
            exit 1
        fi
        echo "gates: green on ${HEAD_SHA:0:12}"
        ;;
    *)
        if [[ -n "$(gate_command "$1")" ]]; then
            run_simple "$1"
        else
            echo "usage: scripts/gate.sh [all|tests [N]|${SIMPLE_GATES[*]}|status|reset]" >&2
            exit 2
        fi
        ;;
esac
