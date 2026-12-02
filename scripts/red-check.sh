#!/usr/bin/env bash
# red-check.sh - prove that a committed fix's test is red without the fix.
#
#   scripts/red-check.sh <test node id> --base <commit>
#   scripts/red-check.sh --self-test
#
# The run happens in a throwaway worktree cut at HEAD, so the tree you are
# working in is never touched: an untracked or edited file there cannot turn a
# red into a green, and bytecode written by the HEAD run is never reused
# (PYTHONDONTWRITEBYTECODE plus a cache sweep after the revert). `src/` is the
# only path this check can revert, so a diff that reaches outside `src/` and
# `tests/` reports NOT COVERED. Tests are the instrument rather than the fix:
# `tests/` rides along at HEAD and is never reverted, which is why the test has
# to be committed before the check runs — and why a tests/-side change that
# makes the test pass by itself is indistinguishable from a src/ fix.
#
# --base is required and never inferred. This repo stacks branches, so every
# inferred default (merge-base, nearest ancestor branch, origin/dev's tip) is
# wrong in at least one state the repo actually produces. Pass a commit: the
# merge base of your PR, or the parent commit a stacked fix sits on.
#
# Exit codes:
#   0  RED                  the test fails once src/ is reverted to --base
#   1  GREEN WITHOUT THE FIX the test passes without the fix; not evidence
#   2  usage or refusal      nothing was run
#   3  NOT APPLICABLE        the diff carries no src/ change
#   4  DID NOT RUN           no such node, broken at HEAD, unclassifiable run
#   5  NOT COVERED           the diff changes paths this check never reverts
#
# A SIGINT/SIGTERM prints the leaked worktree path; SIGKILL cannot and leaves
# it behind (git worktree list shows it, `git worktree remove --force` clears).

set -u

EXIT_RED=0
EXIT_GREEN=1
EXIT_USAGE=2
EXIT_NA=3
EXIT_NORUN=4
EXIT_NOTCOVERED=5

NODE=""
BASE=""
SELF_TEST=0

err() { printf '%s\n' "$*" >&2; }

usage() {
    cat >&2 <<'EOF'
usage: scripts/red-check.sh <test node id> --base <commit>
       scripts/red-check.sh --self-test

  <test node id>  pytest node id, relative to the repository root,
                  e.g. tests/test_core.py::TestACL::test_open_mode
  --base <commit> commit to revert src/ to. Required; never inferred. Use the
                  merge base of your PR, or the parent commit of a stacked fix.
  --self-test     build a three-commit fixture and a same-size pair in a temp
                  dir: --base <parent> is RED, --base <fork point> is GREEN
                  WITHOUT THE FIX, and the same-size pair must be RED (a stale
                  bytecode cache would report it GREEN)
EOF
    exit "$EXIT_USAGE"
}

while [ $# -gt 0 ]; do
    case "$1" in
        --self-test) SELF_TEST=1; shift ;;
        --base)
            [ $# -ge 2 ] || usage
            BASE=$2
            shift 2
            ;;
        --base=*) BASE=${1#--base=}; shift ;;
        -h|--help) usage ;;
        -*) err "unknown option: $1"; usage ;;
        *)
            [ -z "$NODE" ] || { err "exactly one node id is expected"; usage; }
            NODE=$1
            shift
            ;;
    esac
done

pick_python() {
    local candidate
    for candidate in "${PYTHON:-}" "$ROOT/.venv/bin/python" "$ROOT/venv/bin/python" \
        "${MAIN_ROOT:-}/.venv/bin/python" "${MAIN_ROOT:-}/venv/bin/python" python3 python; do
        [ -n "$candidate" ] || continue
        if command -v "$candidate" >/dev/null 2>&1 &&
            "$candidate" -c 'import pytest' >/dev/null 2>&1; then
            printf '%s\n' "$candidate"
            return 0
        fi
    done
    return 1
}

# The venv in this repo is not part of the tree, so a linked worktree finds it
# in the checkout that owns the shared .git directory.
main_root() {
    local common
    common=$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || return 0
    dirname "$common"
}

run_node() {
    local dir=$1 log=$2
    # PYTHONDONTWRITEBYTECODE: a cached .pyc from the HEAD run would survive
    # the revert of tracked files, and CPython validates a cache on (mtime
    # second, size) — a size-neutral fix would then run HEAD's bytecode over
    # the base source and report GREEN WITHOUT THE FIX.
    ( cd "$dir" && PYTHONDONTWRITEBYTECODE=1 "$PY" -m pytest "$NODE" -q -o addopts= -p no:cacheprovider ) >"$log" 2>&1
}

# A skip or xfail at HEAD also exits 0, which would let a base-side failure be
# reported as RED; the summary has to show a real pass.
is_real_pass() {
    local summary
    summary=$(grep -E '[0-9]+ (passed|failed|skipped|deselected)' "$1" | tail -1)
    printf '%s' "$summary" | grep -qE '[0-9]+ passed' || return 1
    printf '%s' "$summary" | grep -qE 'skipped|xfailed|deselected|failed|error' && return 1
    return 0
}

is_collection_error() {
    grep -Eq 'ERROR collecting|errors? during collection|found no collectors' "$1"
}

self_test() {
    local tmp repo fork parent fix rc_parent rc_fix verdict_ok=1
    tmp=$(mktemp -d "${TMPDIR:-/tmp}/red-check-self.XXXXXX") || exit "$EXIT_USAGE"
    repo="$tmp/repo"
    mkdir -p "$repo/src" "$repo/tests"

    git -C "$repo" init -q
    git -C "$repo" config user.email "sweep@example.invalid"
    git -C "$repo" config user.name "Red Check Self Test"

    # fork point: the value the test wants
    printf 'def value():\n    return 1\n' >"$repo/src/mod.py"
    printf 'import sys\nfrom pathlib import Path\n\nsys.path.insert(0, str(Path(__file__).resolve().parents[1]))\n\nfrom src.mod import value\n\n\ndef test_value():\n    assert value() == 1\n' >"$repo/tests/test_mod.py"
    git -C "$repo" add -A
    git -C "$repo" commit -qm "fork point"
    fork=$(git -C "$repo" rev-parse HEAD)

    # parent: a later commit that changes the behaviour the test pins
    printf 'def value():\n    return 2\n' >"$repo/src/mod.py"
    git -C "$repo" commit -qam "parent changes the value"
    parent=$(git -C "$repo" rev-parse HEAD)

    # fix: restores the pinned behaviour and carries a second, net change so the
    # diff fork..fix is not empty for src/ (a pure revert nets to no change)
    printf 'def value():\n    return 1\n\n\ndef extra():\n    return 0\n' >"$repo/src/mod.py"
    git -C "$repo" commit -qam "fix restores the value"
    fix=$(git -C "$repo" rev-parse HEAD)

    printf 'self-test fixture: fork=%s parent=%s fix=%s\n' "$fork" "$parent" "$fix"

    ( cd "$repo" && PYTHON="$PY" "$SELF" tests/test_mod.py::test_value --base "$parent" ) >"$tmp/parent.out" 2>&1
    rc_parent=$?
    ( cd "$repo" && PYTHON="$PY" "$SELF" tests/test_mod.py::test_value --base "$fork" ) >"$tmp/fork.out" 2>&1
    rc_fix=$?

    printf '%s\n' "--base <parent> -> exit $rc_parent (want 0, RED)"
    printf '%s\n' "--base <fork point> -> exit $rc_fix (want 1, GREEN WITHOUT THE FIX)"
    [ "$rc_parent" -eq "$EXIT_RED" ] || verdict_ok=0
    [ "$rc_fix" -eq "$EXIT_GREEN" ] || verdict_ok=0

    # Same-size pair: the fix differs from its parent by one character, so a
    # bytecode cache left by the HEAD run would make the base run import HEAD's
    # bytecode and report GREEN WITHOUT THE FIX (A24 review round 1, B-1).
    local srepo="$tmp/size" size_base size_fix rc_size
    mkdir -p "$srepo/src" "$srepo/tests"
    git -C "$srepo" init -q
    git -C "$srepo" config user.email "sweep@example.invalid"
    git -C "$srepo" config user.name "Red Check Self Test"
    printf 'def value():\n    return 2\n' >"$srepo/src/mod.py"
    printf 'import sys\nfrom pathlib import Path\n\nsys.path.insert(0, str(Path(__file__).resolve().parents[1]))\n\nfrom src.mod import value\n\n\ndef test_value():\n    assert value() == 1\n' >"$srepo/tests/test_mod.py"
    git -C "$srepo" add -A
    git -C "$srepo" commit -qm "size pair base"
    size_base=$(git -C "$srepo" rev-parse HEAD)
    printf 'def value():\n    return 1\n' >"$srepo/src/mod.py"
    git -C "$srepo" commit -qam "size pair fix"
    size_fix=$(git -C "$srepo" rev-parse HEAD)
    ( cd "$srepo" && PYTHON="$PY" "$SELF" tests/test_mod.py::test_value --base "$size_base" ) >"$tmp/size.out" 2>&1
    rc_size=$?
    printf '%s\n' "size pair: base=$size_base fix=$size_fix"
    printf '%s\n' "--base <same-size parent> -> exit $rc_size (want 0, RED)"
    [ "$rc_size" -eq "$EXIT_RED" ] || verdict_ok=0

    if [ "$verdict_ok" -eq 0 ]; then
        err "self-test FAILED; output kept under $tmp"
        sed -n '1,20p' "$tmp/parent.out" >&2
        sed -n '1,20p' "$tmp/fork.out" >&2
        return 1
    fi
    rm -rf "$tmp"
    return 0
}

if [ "$SELF_TEST" -eq 1 ]; then
    [ -z "$NODE" ] && [ -z "$BASE" ] || usage
    ROOT=$(cd "$(dirname "$0")/.." && pwd)
    MAIN_ROOT=$(main_root)
    SELF=$(cd "$(dirname "$0")" && pwd)/$(basename "$0")
    PY=$(pick_python) || { err "no interpreter with pytest was found (set PYTHON=...)"; exit "$EXIT_USAGE"; }
    self_test
    exit $?
fi

[ -n "$NODE" ] || usage
[ -n "$BASE" ] || { err "--base <commit> is required; this helper never infers a base"; usage; }

ROOT=$(git rev-parse --show-toplevel 2>/dev/null) || {
    err "not inside a git work tree"
    exit "$EXIT_USAGE"
}

MAIN_ROOT=$(main_root)

PY=$(pick_python) || {
    err "no interpreter with pytest was found (set PYTHON=... to one that has it)"
    exit "$EXIT_USAGE"
}

BASE_SHA=$(git rev-parse --verify --quiet "${BASE}^{commit}") || {
    err "--base '$BASE' does not resolve to a commit"
    exit "$EXIT_USAGE"
}
HEAD_SHA=$(git rev-parse HEAD)

if [ "$BASE_SHA" = "$HEAD_SHA" ]; then
    err "--base is HEAD; reverting to HEAD would prove nothing"
    exit "$EXIT_USAGE"
fi
if ! git merge-base --is-ancestor "$BASE_SHA" "$HEAD_SHA"; then
    err "--base $BASE_SHA is not an ancestor of HEAD $HEAD_SHA"
    exit "$EXIT_USAGE"
fi

CHANGED=$(git diff --name-only "$BASE_SHA..$HEAD_SHA")
printf '%s\n' "$CHANGED" | grep -q '^src/' || {
    printf 'NOT APPLICABLE: %s..%s changes no path under src/\n' "${BASE_SHA:0:7}" "${HEAD_SHA:0:7}"
    exit "$EXIT_NA"
}
UNCOVERED=$(printf '%s\n' "$CHANGED" | grep -v '^src/' | grep -v '^tests/' || true)
if [ -n "$UNCOVERED" ]; then
    printf 'NOT COVERED: this diff changes paths red-check never reverts:\n'
    printf '%s\n' "$UNCOVERED" | sed 's/^/  /'
    exit "$EXIT_NOTCOVERED"
fi

NODE_FILE=${NODE%%::*}

WT_PARENT=$(mktemp -d "${TMPDIR:-/tmp}/red-check.XXXXXX") || exit "$EXIT_USAGE"
WT="$WT_PARENT/wt"
if ! git worktree add --detach "$WT" "$HEAD_SHA" >/dev/null 2>&1; then
    rm -rf "$WT_PARENT"
    err "could not create a worktree at $HEAD_SHA"
    exit "$EXIT_NORUN"
fi

cleanup() {
    git worktree remove --force "$WT" >/dev/null 2>&1
    rm -rf "$WT_PARENT"
}
on_signal() {
    trap - EXIT INT TERM
    err "interrupted - worktree left behind: $WT"
    err "remove it with: git worktree remove --force $WT"
    exit 130
}
trap cleanup EXIT
trap on_signal INT TERM

printf 'red-check: %s\n' "$NODE"
printf 'head:      %s\n' "$HEAD_SHA"
printf 'base:      %s%s\n' "$BASE_SHA" "$([ "$BASE" = "$BASE_SHA" ] || printf ' (from %s)' "$BASE")"
printf 'command:   %s -m pytest %s -q -o addopts=\n' "$PY" "$NODE"

run_node "$WT" "$WT_PARENT/head.log"
head_rc=$?
if [ "$head_rc" -ne 0 ]; then
    if grep -q 'not found:' "$WT_PARENT/head.log"; then
        printf 'DID NOT RUN (no such node): %s\n' "$NODE"
        exit "$EXIT_NORUN"
    fi
    printf 'DID NOT RUN (broken at HEAD): the node exited %s at HEAD\n' "$head_rc"
    sed -n '1,20p' "$WT_PARENT/head.log" >&2
    exit "$EXIT_NORUN"
fi
if ! is_real_pass "$WT_PARENT/head.log"; then
    printf 'DID NOT RUN (not a pass at HEAD): the node did not report a clean pass at HEAD\n'
    tail -3 "$WT_PARENT/head.log" >&2
    exit "$EXIT_NORUN"
fi

if ! ( cd "$WT" && git rm -rq --ignore-unmatch -- src && git checkout "$BASE_SHA" -- src &&
    find src -name __pycache__ -type d -prune -exec rm -rf {} + ) >/dev/null 2>&1; then
    err "could not restore src/ from $BASE_SHA"
    exit "$EXIT_NORUN"
fi

run_node "$WT" "$WT_PARENT/base.log"
base_rc=$?
case "$base_rc" in
    0)
        printf 'GREEN WITHOUT THE FIX: the test passes with src/ at %s\n' "${BASE_SHA:0:7}"
        exit "$EXIT_GREEN"
        ;;
    1)
        printf 'RED: the test fails with src/ at %s\n' "${BASE_SHA:0:7}"
        exit "$EXIT_RED"
        ;;
    *)
        if is_collection_error "$WT_PARENT/base.log" && grep -qF "$NODE_FILE" "$WT_PARENT/base.log"; then
            printf 'RED: collection error names %s with src/ at %s\n' "$NODE_FILE" "${BASE_SHA:0:7}"
            exit "$EXIT_RED"
        fi
        printf 'DID NOT RUN: the base run exited %s without naming %s\n' "$base_rc" "$NODE_FILE"
        sed -n '1,20p' "$WT_PARENT/base.log" >&2
        exit "$EXIT_NORUN"
        ;;
esac
