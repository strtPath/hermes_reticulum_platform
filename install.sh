#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════
# install.sh — Install Hermes for Reticulum
# ═══════════════════════════════════════════════════════════════
#
# Usage:
#   bash install.sh              # Install with default settings
#   bash install.sh --venv PATH  # Install into specific venv
#   bash install.sh --python VALUE  # Build the venv with this interpreter
#                               #   (a path containing '/' or a command name on
#                               #   PATH; also HERMES_RETICULUM_PYTHON; refused
#                               #   with --global)
#   bash install.sh --global     # Install globally (needs pip --break-system-packages)
#   bash install.sh --service    # Accepted, no-op: the bridge unit is archived
#   bash install.sh --no-service # Skip the (retired) service step
#   bash install.sh --hermes-home PATH  # Install plugin/config into this Hermes
#                               #   home (default: ~/.hermes; a profile home is
#                               #   <root>/profiles/<name>)
#   bash install.sh --check [ROOT]      # Read-only drift report of adapter
#                               #   installs under ROOT (default ROOT:
#                               #   $HERMES_HOME or ~/.hermes; writes nothing)
#   bash install.sh --hermes-home HOME --enable-mesh --announce-name NAME
#                               # Bring one home onto the mesh: its own
#                               #   resolved storage path, the name you type,
#                               #   and the reticulum plugin entry (A31)
#   bash install.sh --enable-tool-gate
#                               # Also enable the mesh-tool-gate plugin; it is
#                               #   installed but left off by default
#
# There is no systemd unit to install: the one this script used to render
# started the standalone bridge, which is archived (branch
# archive/hermes-reticulum-bridge, tag bridge-archive-v0.3.1). The supported
# adapter runs inside the Hermes gateway. --service/--no-service are accepted
# for compatibility and change nothing.
#
# ═══════════════════════════════════════════════════════════════

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${SCRIPT_DIR}/venv"
INSTALL_MODE="venv"
INSTALL_SERVICE="auto"
HERMES_HOME_FLAG=""
CHECK_MODE=""
CHECK_ROOT=""
ENABLE_MESH=""
ANNOUNCE_NAME=""
ENABLE_TOOL_GATE=""
PYTHON_FLAG=""

# Mirror of the Hermes profile-root semantics (hermes_constants): a directory
# is the Hermes root that holds homes when it is named .hermes, is the default
# home, carries a Hermes-home marker file (config.yaml/.env/state.db), or has
# a profiles/.deleted tombstone.
_is_hermes_root() {
    local root="${1%/}"
    [[ "$root" == "${HOME}/.hermes" || "$(basename "$root")" == ".hermes" ]] && return 0
    [[ -f "$root/config.yaml" || -f "$root/.env" || -f "$root/state.db" ]] && return 0
    [[ -d "$root/profiles/.deleted" ]] && return 0
    _tombstoned_home "$root" && return 0
    return 1
}

# Mirror of Hermes' profile liveness (hermes_constants.py:400-405, :446-451):
# a named home is tombstoned when its parent directory is named `profiles`
# and `<parent>/.deleted/<basename>` exists (Hermes tests presence, file or
# directory). Hermes records the delete's state in that file
# (hermes_constants.py:454-467); the bytes are its bookkeeping and are not
# parsed here. A tombstoned home is dead: the gateway never serves it,
# whatever its config listing says.
_tombstoned_home() {
    local home="${1%/}" parent
    parent="$(dirname "$home")"
    [[ "$(basename "$parent")" == "profiles" ]] || return 1
    [[ -e "$parent/.deleted/$(basename "$home")" ]]
}

# Parse args
while [[ $# -gt 0 ]]; do
    case $1 in
        --venv)
            VENV_DIR="$2"
            INSTALL_MODE="venv"
            shift 2
            ;;
        --global)
            INSTALL_MODE="global"
            shift
            ;;
        --python)
            if [[ $# -lt 2 ]]; then
                echo "✗ --python requires a value: an interpreter path or command name"
                exit 1
            fi
            if [[ -z "$2" ]]; then
                echo "✗ --python requires a non-empty value: an interpreter path or command name"
                exit 1
            fi
            PYTHON_FLAG="$2"
            shift 2
            ;;
        --service)
            INSTALL_SERVICE="yes"
            shift
            ;;
        --no-service)
            INSTALL_SERVICE="no"
            shift
            ;;
        --hermes-home)
            if [[ $# -lt 2 ]]; then
                echo "--hermes-home requires a path"
                exit 1
            fi
            HERMES_HOME_FLAG="$2"
            shift 2
            ;;
        --enable-mesh)
            ENABLE_MESH="yes"
            shift
            ;;
        --enable-tool-gate)
            ENABLE_TOOL_GATE="yes"
            shift
            ;;
        --announce-name)
            if [[ $# -lt 2 ]]; then
                echo "--announce-name requires a value"
                exit 1
            fi
            ANNOUNCE_NAME="$2"
            shift 2
            ;;
        --check)
            CHECK_MODE="yes"
            # Optional positional ROOT: taken only if the next arg is not
            # another flag.
            if [[ $# -ge 2 && "${2:0:1}" != "-" ]]; then
                CHECK_ROOT="$2"
                shift 2
            else
                shift
            fi
            ;;
        --help|-h)
            echo "Usage: bash install.sh [--venv DIR] [--python VALUE] [--global] [--service] [--no-service] [--hermes-home HOME] [--enable-mesh --announce-name NAME] [--enable-tool-gate] [--check [ROOT]]"
            echo "  --venv DIR    Install into a virtual environment (default: \$SCRIPT_DIR/venv; a relative DIR is resolved against the current directory)"
            echo "  --python VALUE  Build the venv with this Python interpreter: a path containing '/' or a command name on PATH (default: the interpreter named on hermes's #! line, else python3.13/3.12/3.11/3 on PATH); also HERMES_RETICULUM_PYTHON; refused with --global"
            echo "  --global      Install globally (needs --break-system-packages or pipx)"
            echo "  --service     Accepted, no-op: the standalone bridge unit is archived"
            echo "  --no-service  Accepted, no-op: there is no service step to skip"
            echo "  --hermes-home HOME  Install plugin/config into this Hermes home (default: \$HOME/.hermes; the HERMES_HOME env var is also honoured; a profile home is <root>/profiles/<name>)"
            echo "  --enable-mesh       With --announce-name: give one home its own Reticulum storage path, name and the reticulum plugin entry"
            echo "  --announce-name NAME  The name that home announces on the mesh; required by --enable-mesh, never defaulted"
            echo "  --enable-tool-gate  Also enable the mesh-tool-gate plugin (installed but off by default)"
            echo "  --check [ROOT]      Read-only drift report of adapter installs under ROOT (default: \$HERMES_HOME or \$HOME/.hermes); writes nothing"
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            exit 1
            ;;
    esac
done

# ─── Mode conflicts (A31/D10, D11) ───
# Refuse by name before any work, so a conflicting command writes nothing.
if [[ -n "$ENABLE_MESH" ]]; then
    if [[ -n "$CHECK_MODE" ]]; then
        echo "✗ --enable-mesh cannot be combined with --check: --check is the read-only auditor."
        exit 1
    fi
    if [[ "$INSTALL_MODE" == "global" ]]; then
        echo "✗ --enable-mesh is a per-home mode and cannot be combined with --global."
        exit 1
    fi
    if [[ -z "$ANNOUNCE_NAME" ]]; then
        echo "✗ --enable-mesh requires --announce-name <name>: no announce name is ever assumed."
        exit 1
    fi
elif [[ -n "$ANNOUNCE_NAME" ]]; then
    echo "✗ --announce-name only applies with --enable-mesh."
    exit 1
fi

# ─── --check: read-only drift report (A21/D-4) ───
# Branches out here — before the banner, the license notice and any install
# step — because a check must not print a 20-line licensing wall and must
# never touch an interpreter.
if [[ -n "$CHECK_MODE" ]]; then
    if [[ -n "$HERMES_HOME_FLAG" ]]; then
        echo "✗ --check does not accept --hermes-home: --check scans a Hermes root for installed homes (it names none); --hermes-home selects one home to install into. Combine them by running: install.sh --check <home-as-root>"
        exit 1
    fi
    CHECK_ROOT="${CHECK_ROOT:-${HERMES_HOME:-$HOME/.hermes}}"
    if [[ ! -d "$CHECK_ROOT" ]]; then
        echo "✗ --check: ROOT does not exist: $CHECK_ROOT"
        exit 1
    fi
    if ! _is_hermes_root "$CHECK_ROOT"; then
        echo "✗ --check: not a Hermes root: $CHECK_ROOT (no .hermes name, no config.yaml/.env/state.db, no profiles/.deleted tombstone)"
        exit 1
    fi
    echo "Checking Hermes adapter installs under root: $CHECK_ROOT"
    echo ""
    echo "This check is read-only and has three limits:"
    echo "  - Homes installed outside this ROOT (a --hermes-home PATH elsewhere, or a separate checkout's home) are not visible from here; run --check with that home as ROOT."
    echo "  - A runtime HERMES_RETICULUM_VENV override replaces the marker at run time; this check reads markers, not the environment."
    echo "  - Markers attest to paths, not freshness: a fresh marker next to a stale copied mesh-tool-gate reads green."
    echo ""
    # D6/D10: the resolved path per home, and the one command that fixes a
    # shared or not-yet-created path. The resolver is stdlib-only; a box
    # without python3 degrades to the A21 marker report alone.
    CHECK_PYTHON=""
    for candidate in python3 python; do
        if command -v "$candidate" >/dev/null 2>&1; then
            CHECK_PYTHON="$candidate"
            break
        fi
    done
    CHECK_FACTS="$(mktemp "${TMPDIR:-/tmp}/install-check.XXXXXX")"
    trap 'rm -f "$CHECK_FACTS"' EXIT
    _check_resolve() {
        [[ -n "$CHECK_PYTHON" ]] || return 0
        PYTHONPATH="${SCRIPT_DIR}/src${PYTHONPATH:+:$PYTHONPATH}" \
            "$CHECK_PYTHON" -m hermes_reticulum.core.paths --home "$1" 2>/dev/null || true
    }
    _check_listing() {
        [[ -n "$CHECK_PYTHON" ]] || { echo "absent"; return 0; }
        PYTHONPATH="${SCRIPT_DIR}/src" "$CHECK_PYTHON" - "$1" <<'PY'
import sys

from hermes_reticulum.core.paths import load_config

cfg = load_config(sys.argv[1])
plugins = cfg.get("plugins") if isinstance(cfg, dict) else None
plugins = plugins if isinstance(plugins, dict) else {}
enabled = plugins.get("enabled") if isinstance(plugins.get("enabled"), list) else []
disabled = plugins.get("disabled") if isinstance(plugins.get("disabled"), list) else []
if "reticulum" in disabled:
    print("disabled")
elif "reticulum" in enabled:
    print("enabled")
else:
    print("absent")
PY
    }
    _check_home() {
        local h="$1"
        local resolved listing label
        resolved=""
        listing="absent"
        if [[ -f "$h/config.yaml" ]]; then
            listing="$(_check_listing "$h")"
        fi
        if _tombstoned_home "$h"; then
            # A35: liveness first — before the path line and the marker loop,
            # so a tombstoned home with a relative root prints this line only.
            # An enabled tombstone is an error (a green report over a dead
            # profile is the trap); a non-enabled one is informational, so an
            # exit-0 run shows no error glyph.
            local glyph="○"
            if [[ "$listing" == "enabled" ]]; then
                glyph="✗"
            fi
            echo "  $glyph deleted profile (tombstoned): $h"
            echo "    finish it with 'hermes profile delete $(basename "$h")', or keep it with 'hermes profile rename $(basename "$h") <new-name>'"
            if [[ "$listing" == "enabled" ]]; then
                return 1
            fi
            return 0
        fi
        _print_check_path() {
            local home="$1"
            resolved="$(_check_resolve "$home")"
            listing="$(_check_listing "$home")"
            [[ -n "$resolved" ]] || return 0
            if [[ "$listing" == "enabled" ]]; then label="enabled"; else label="not enabled"; fi
            printf '  %s: %s [%s]\n' "$home" "$resolved" "$label"
            printf '%s\t%s\n' "$resolved" "$home" >> "$CHECK_FACTS"
            if [[ ! -d "$resolved" ]]; then
                printf '    → storage path not created yet (it is created at first start); to give this home its own path and name now: install.sh --hermes-home %s --enable-mesh --announce-name <name>\n' "$home"
            fi
        }
        if [[ ! -d "$h/plugins/reticulum" ]]; then
            # No guard on plugins/ itself: a home that has no plugins/ at
            # all is the same informational fact for the operator, and
            # silence there read as "nothing to see" on a never-installed
            # profile.
            echo "  ○ adapter not installed: $h (no plugins/reticulum/ under it)"
            if [[ "$listing" == "enabled" ]]; then
                # D6: enabled but not installed is informational, exit 0.
                _print_check_path "$h"
            fi
            return 0
        fi
        _print_check_path "$h"
        if [[ ! -f "$h/plugins/reticulum/venv_path.txt" ]]; then
            echo "  ✗ broken install: $h has plugins/reticulum/ but no venv_path.txt — re-run: install.sh --hermes-home $h"
            return 1
        fi
        if [[ ! -s "$h/plugins/reticulum/venv_path.txt" ]]; then
            # A zero-byte marker passes a line-by-line staleness read as
            # green while the shim finds no roots and registers nothing:
            # green check, dead adapter.
            echo "  ✗ empty venv_path.txt in $h — the shim reads no roots and registers nothing; re-run: install.sh --hermes-home $h"
            return 1
        fi
        local bad=0 line
        while IFS= read -r line || [[ -n "$line" ]]; do
            [[ -z "$line" ]] && continue
            if [[ "$line" != /* ]]; then
                # A34/D2: the gateway resolves a marker root against its own
                # working directory, so a relative line is drift even when it
                # happens to exist under the checker's CWD.
                echo "  ✗ relative marker root in $h/plugins/reticulum/venv_path.txt: $line"
                bad=1
            elif [[ ! -e "$line" ]]; then
                echo "  ✗ stale marker root in $h/plugins/reticulum/venv_path.txt: $line"
                bad=1
            fi
        done < "$h/plugins/reticulum/venv_path.txt"
        if [[ "$bad" -ne 0 ]]; then
            echo "    → remediation: a separate install run naming that home: install.sh --hermes-home $h"
            return 1
        fi
        return 0
    }
    drift=0
    _check_home "$CHECK_ROOT" || drift=$((drift+1))
    if [[ -d "$CHECK_ROOT/profiles" ]]; then
        for prof in "$CHECK_ROOT"/profiles/*/; do
            [[ -d "$prof" ]] || continue
            _check_home "${prof%/}" || drift=$((drift+1))
        done
    fi
    # D6: say so where two homes resolve one path (same path, different home).
    if [[ -s "$CHECK_FACTS" ]]; then
        while IFS=$'\t' read -r shared shared_home; do
            # One warning per path, not per home: both halves of a shared
            # pair resolve the same path, and the operator needs the pair
            # once. Print from the first home recorded for it.
            first="$(awk -F'\t' -v p="$shared" '$1 == p { print $2; exit }' "$CHECK_FACTS")"
            [[ "$shared_home" == "$first" ]] || continue
            others="$(awk -F'\t' -v p="$shared" -v h="$shared_home" '$1 == p && $2 != h { print $2 }' "$CHECK_FACTS")"
            if [[ -n "$others" ]]; then
                echo "  ⚠ shared storage path: $shared_home and $(printf '%s' "$others" | tr '\n' ' ' | sed 's/ $//') both resolve $shared"
                echo "    → the second home needs a fresh identity, not a copy of the shared directory: give it a new RETICULUM_STORAGE_PATH, then run install.sh --hermes-home <home> --enable-mesh --announce-name <new name>; tell peers the old address is dead."
            fi
        done < "$CHECK_FACTS"
    fi
    if [[ "$drift" -gt 0 ]]; then
        echo ""
        echo "✗ $drift home(s) drifted or broken under $CHECK_ROOT."
        exit 1
    fi
    echo "✓ No drift: every installed home under $CHECK_ROOT has marker roots that exist."
    exit 0
fi

# ─── A38: --python has no meaning with --global ───
# Global mode installs into the host environment and creates no venv, so
# --python is refused by name before any write. --check exited above and
# ignores --python, as it ignores --venv.
if [[ -n "$PYTHON_FLAG" && "$INSTALL_MODE" == "global" ]]; then
    echo "✗ --python cannot be combined with --global: --global creates no venv to build"
    exit 1
fi

# ─── Resolve the target Hermes home (A21/D-1) ───
# Precedence: --hermes-home flag > $HERMES_HOME env > ${HOME}/.hermes. A named
# (flag/env) home must already exist — a typo must not fabricate a home no
# gateway reads; the default home may be created by the install as before.
# Tab completion appends a trailing slash and "X/." is one directory spelled
# two ways; comparing the raw spellings made --hermes-home "$HOME/.hermes/"
# look like a non-default home, so the service-skip and the next-steps .env
# pointer resolved wrong (D-1/D-6 resolved-value rule). Normalise once at
# resolution: every comparison, marker and echo below sees one spelling.
_normalize_home() {
    local p="$1"
    while [[ "$p" == */ || "$p" == */. ]]; do
        if [[ "$p" == */ ]]; then p="${p%/}"; else p="${p%/.}"; fi
    done
    [[ -n "$p" ]] || p="/"
    printf '%s\n' "$p"
}
HERMES_HOME_DEFAULT="$(_normalize_home "${HOME}/.hermes")"
if [[ -n "$HERMES_HOME_FLAG" ]]; then
    HERMES_HOME_TARGET="$(_normalize_home "$HERMES_HOME_FLAG")"
    HERMES_HOME_NAMED="yes"
elif [[ -n "${HERMES_HOME:-}" ]]; then
    HERMES_HOME_TARGET="$(_normalize_home "$HERMES_HOME")"
    HERMES_HOME_NAMED="yes"
else
    HERMES_HOME_TARGET="$HERMES_HOME_DEFAULT"
    HERMES_HOME_NAMED="no"
fi
# A35/D2: a tombstoned home is dead even when the operator names it. Refuse
# here, in shared resolution, so the single-target install and --enable-mesh
# both stop before any write (D3: no remove/recreate offer).
if _tombstoned_home "$HERMES_HOME_TARGET"; then
    TOMBSTONE_NAME="$(basename "$HERMES_HOME_TARGET")"
    echo "✗ Refusing: Hermes home \"$HERMES_HOME_TARGET\" is a deleted profile (tombstoned): Hermes will not serve it. finish it with 'hermes profile delete $TOMBSTONE_NAME', or keep it with 'hermes profile rename $TOMBSTONE_NAME <new-name>'."
    exit 1
fi
if [[ "$HERMES_HOME_TARGET" != "$HERMES_HOME_DEFAULT" ]]; then
    if [[ "$(basename "${HERMES_HOME_TARGET%/}")" == "profiles" ]] && _is_hermes_root "$(dirname "${HERMES_HOME_TARGET%/}")"; then
        echo "✗ Refusing --hermes-home: \"$HERMES_HOME_TARGET\" is a Hermes profiles container, not a profile home. Name the profile home itself (<root>/profiles/<name>)."
        exit 1
    fi
    if [[ ! -d "$HERMES_HOME_TARGET" ]]; then
        echo "✗ Refusing: Hermes home \"$HERMES_HOME_TARGET\" does not exist. A named home must exist first — refusing to fabricate one (check --hermes-home / HERMES_HOME for a typo)."
        exit 1
    fi
fi
if [[ "$HERMES_HOME_NAMED" == "yes" ]]; then
    echo "Hermes home (named): $HERMES_HOME_TARGET"
fi

echo "═══ Hermes for Reticulum — Installer ═══"
echo ""

# ─── A38: choose the interpreter that builds the venv ───
# Precedence: --python > HERMES_RETICULUM_PYTHON > host attempt > PATH probe.
# A value containing '/' is a path; anything else is a command name resolved
# with command -v. Either way it must resolve to a regular executable file
# whose path contains '/', canonicalized the A34 way (cd + pwd -P; the final
# symlink component may stay unresolved). --global ignores the env override,
# and --python was refused above for that mode.
_resolve_python_path() {
    local value="$1" resolved dir base
    if [[ "$value" == */* ]]; then
        resolved="$value"
    else
        resolved="$(command -v "$value" 2>/dev/null || true)"
    fi
    [[ -n "$resolved" && "$resolved" == */* && -f "$resolved" && -x "$resolved" ]] || return 1
    dir="$(dirname "$resolved")"
    base="$(basename "$resolved")"
    dir="$(cd "$dir" && pwd -P)" || return 1
    printf '%s\n' "${dir%/}/$base"
}

# Raw resolution (before the executable checks) for failure text.
_python_resolution_text() {
    local value="$1" resolved
    if [[ "$value" == */* ]]; then
        printf '%s\n' "$value"
        return 0
    fi
    resolved="$(command -v "$value" 2>/dev/null || true)"
    if [[ -n "$resolved" ]]; then
        printf '%s\n' "$resolved"
    else
        printf '<not found on PATH>\n'
    fi
}

# Run --version and parse `Python <major>.<minor>` once; sets _PY_VERSION
# (today's display string: major.minor only — ruling 2026-12-18) plus
# _PY_MAJOR/_PY_MINOR for the >= 3.11 comparison.
_probe_python_version() {
    local path="$1" out line
    out="$("$path" --version 2>&1)" || return 1
    line="${out%%$'\n'*}"
    if [[ "$line" =~ Python[[:space:]]+([0-9]+)\.([0-9]+) ]]; then
        _PY_MAJOR="${BASH_REMATCH[1]}"
        _PY_MINOR="${BASH_REMATCH[2]}"
        _PY_VERSION="${_PY_MAJOR}.${_PY_MINOR}"
        return 0
    fi
    return 1
}

# One numeric comparison of the pair, so 4.0 passes (major > 3).
_python_version_ok() {
    local major="$1" minor="$2"
    (( 10#$major > 3 || (10#$major == 3 && 10#$minor >= 11) ))
}

# Strict selection for --python / HERMES_RETICULUM_PYTHON: every failure exits
# 1 naming the option (or env var), the value and what it resolved to, before
# the relative--venv anchor can create a parent directory.
_select_explicit_python() {
    local source="$1" value="$2" resolved raw
    if ! resolved="$(_resolve_python_path "$value")"; then
        raw="$(_python_resolution_text "$value")"
        echo "✗ $source '$value': resolved to '$raw', which is not a regular executable file (pass a path containing '/' or a command name on PATH)"
        exit 1
    fi
    if ! _probe_python_version "$resolved"; then
        echo "✗ $source '$value': resolved to '$resolved', but its --version did not report Python <major>.<minor>"
        exit 1
    fi
    if ! _python_version_ok "$_PY_MAJOR" "$_PY_MINOR"; then
        echo "✗ $source '$value': resolved to '$resolved' (Python $_PY_VERSION); Python 3.11+ is required"
        exit 1
    fi
    PYTHON="$resolved"
    echo "✓ Found Python $_PY_VERSION ($PYTHON)"
}

# D1: when `hermes` resolves to a file whose #! line names a Python
# interpreter, attempt that interpreter. A shell wrapper, an unreadable file
# or any failed attempt returns 1 so the caller falls back to the PATH probe;
# it never exits 1 itself.
_attempt_host_python() {
    local hermes first line candidate base resolved i
    local -a tokens=()
    hermes="$(command -v hermes 2>/dev/null || true)"
    [[ -n "$hermes" && "$hermes" == */* && -f "$hermes" && -r "$hermes" ]] || return 1
    first=""
    IFS= read -r first < "$hermes" || true
    [[ "$first" == "#!"* ]] || return 1
    line="${first#\#!}"
    line="${line#"${line%%[![:space:]]*}"}"
    [[ -n "$line" ]] || return 1
    read -r -a tokens <<< "$line"
    [[ "${#tokens[@]}" -ge 1 ]] || return 1
    if [[ "$(basename "${tokens[0]}")" == "env" ]]; then
        i=1
        while [[ "$i" -lt "${#tokens[@]}" && "${tokens[$i]}" == -* ]]; do
            i=$((i + 1))
        done
        [[ "$i" -lt "${#tokens[@]}" ]] || return 1
        candidate="${tokens[$i]}"
    else
        candidate="${tokens[0]}"
    fi
    base="$(basename "$candidate")"
    [[ "$base" =~ ^python([0-9]+(\.[0-9]+)?[a-z]?)?$ ]] || return 1
    resolved="$(_resolve_python_path "$candidate")" || return 1
    _probe_python_version "$resolved" || return 1
    _python_version_ok "$_PY_MAJOR" "$_PY_MINOR" || return 1
    PYTHON="$resolved"
    return 0
}

# Today's PATH probe kept as the fallback: first candidate reporting >= 3.11.
_probe_path_python() {
    local candidate resolved
    for candidate in python3.13 python3.12 python3.11 python3; do
        resolved="$(_resolve_python_path "$candidate")" || continue
        _probe_python_version "$resolved" || continue
        _python_version_ok "$_PY_MAJOR" "$_PY_MINOR" || continue
        PYTHON="$resolved"
        return 0
    done
    return 1
}

PYTHON=""
if [[ "$INSTALL_MODE" == "venv" && -n "$PYTHON_FLAG" ]]; then
    _select_explicit_python "--python" "$PYTHON_FLAG"
elif [[ "$INSTALL_MODE" == "venv" && -n "${HERMES_RETICULUM_PYTHON:-}" ]]; then
    _select_explicit_python "HERMES_RETICULUM_PYTHON" "$HERMES_RETICULUM_PYTHON"
elif _attempt_host_python; then
    echo "✓ Found Python $_PY_VERSION ($PYTHON)"
elif _probe_path_python; then
    echo "✓ Found Python $_PY_VERSION ($PYTHON)"
else
    echo "✗ Python 3.11+ required but not found"
    exit 1
fi

# ─── Anchor a relative --venv (A34/D1) ───
# The parse arm stores --venv verbatim, so a relative argument would reach the
# marker as a relative root; the gateway resolves those against its own CWD
# (never the directory this run started in). Resolve it once here, on the
# install path: --check exits above and is read-only, and --global writes no
# venv line into the marker, so neither may create a parent directory. The
# `cd` sits under `set -euo pipefail`, hence the explicit guard.
if [[ "$INSTALL_MODE" == "venv" && "$VENV_DIR" != /* ]]; then
    VENV_PARENT="$(dirname "$VENV_DIR")"
    mkdir -p "$VENV_PARENT"
    VENV_PARENT="$(cd "$VENV_PARENT" && pwd -P)" || {
        echo "✗ Cannot resolve the parent directory for --venv: $VENV_DIR"
        exit 1
    }
    VENV_DIR="${VENV_PARENT}/$(basename "$VENV_DIR")"
fi

# ═══════════════════════════════════════════════════════════════
# A31 — per-profile mesh bring-up
# ═══════════════════════════════════════════════════════════════
# One home's facts, one home's writes, and the interactive sweep. Every
# classification is made from three orthogonal facts (D8) and printed as one
# outcome in the card's order: disabled, collision, broken, absent,
# installed-but-not-enabled, name-only, already set up. A35 puts liveness
# ahead of all of them: a tombstoned home is reported, never offered.

_resolve_path() {
    PYTHONPATH="${SCRIPT_DIR}/src${PYTHONPATH:+:$PYTHONPATH}" \
        "$PYTHON" -m hermes_reticulum.core.paths --home "$1"
}

# One TSV row per home:
#   kind  home  resolved  listing  display  config-key  keeper  collides  reason
_home_facts() {
    local default_home="$1"
    shift
    PYTHONPATH="${SCRIPT_DIR}/src${PYTHONPATH:+:$PYTHONPATH}" \
        "$PYTHON" - "$default_home" "$@" <<'PY'
import os
import sys

from hermes_reticulum.core.paths import (
    default_storage_path,
    load_config,
    read_env_value,
    resolve_storage_path,
)


def _plugins(cfg):
    plugins = cfg.get("plugins") if isinstance(cfg, dict) else None
    return plugins if isinstance(plugins, dict) else {}


def _listing(cfg):
    # reticulum is the only listing fact on purpose: the base install writes
    # the reticulum entry, and neither the sweep nor --enable-mesh audits
    # mesh-tool-gate (Card A31, D10 note). The gate is opt-in and may be in
    # plugins.enabled or not; either state is not a sweep outcome, so it must
    # not read as an oversight.
    plugins = _plugins(cfg)
    enabled = plugins.get("enabled") if isinstance(plugins.get("enabled"), list) else []
    disabled = plugins.get("disabled") if isinstance(plugins.get("disabled"), list) else []
    if "reticulum" in disabled:
        return "disabled"
    if "reticulum" in enabled:
        return "enabled"
    return "absent"


def _reticulum(cfg):
    node = cfg.get("platforms") if isinstance(cfg, dict) else None
    node = node.get("reticulum") if isinstance(node, dict) else None
    return node if isinstance(node, dict) else {}


def _config_path(cfg):
    value = _reticulum(cfg).get("storage_path")
    return str(value) if value else ""


def _display_name(home, cfg):
    value = _reticulum(cfg).get("display_name")
    if not value:
        value = read_env_value(home, "RETICULUM_DISPLAY_NAME")
    return (str(value) if value else "").replace("\t", " ").replace("\n", " ")


def _has_explicit_key(home, cfg):
    """A key the adapter can read today, not A17's future default.

    The running adapter falls back to the default home's literal when a home
    has no key (transport.py:311), so a keyless home must be offered the block
    even though the resolver can name the path it would like to use.
    """
    if _config_path(cfg):
        return True
    return bool(
        read_env_value(home, "RETICULUM_STORAGE_PATH")
        or read_env_value(home, "RETICULUM_STORAGE")
    )


def _tombstoned(home):
    """Hermes' liveness tombstone (hermes_constants.py:400-405, :446-451).

    A named home is dead when its parent is `profiles` and the sibling
    `.deleted/<name>` exists (Hermes tests presence, file or directory).
    The record's bytes are Hermes' bookkeeping (hermes_constants.py:454-467);
    presence is the whole fact.
    """
    parent = os.path.dirname(home)
    return (
        os.path.basename(parent) == "profiles"
        and os.path.exists(os.path.join(parent, ".deleted", os.path.basename(home)))
    )


default_home = sys.argv[1]
homes = sys.argv[2:]
configs = {home: load_config(home) for home in homes}
paths = {home: resolve_storage_path(home) for home in homes}
# The default home is always a collision keeper, even when it lives outside
# the root being swept or the target's neighbor set. It is resolved here but
# never printed as a row: it is the identity every other home is checked
# against, not a home this run may offer or write.
group_paths = {home: path for home, path in paths.items() if not _tombstoned(home)}
if default_home and default_home not in group_paths and not _tombstoned(default_home):
    group_paths[default_home] = resolve_storage_path(default_home)
groups = {}
for home, path in group_paths.items():
    groups.setdefault(path, []).append(home)

for home in homes:
    cfg = configs[home]
    path = paths[home]
    if _tombstoned(home):
        # A35: a dead home does not vote in the storage-path graph; otherwise
        # it could demote a live sibling to `identity collision` and hand it
        # the dead home's remediation. It is never offered or written.
        keeper = ""
        collides = "no"
    else:
        group = groups.get(path, [home])
        keeper = ""
        if len(group) > 1:
            for other in group:
                if default_storage_path(other) == path:
                    keeper = other
                    break
            if not keeper and default_home in group:
                keeper = default_home
            if not keeper:
                keeper = group[0]
        collides = "yes" if len(group) > 1 and home != keeper else "no"
    state = _listing(cfg)
    marker = os.path.join(home, "plugins", "reticulum", "venv_path.txt")
    reason = ""
    if _tombstoned(home):
        # A35: liveness outranks the shape facts. A tombstoned home is never
        # offered and never reported "already set up", whatever its listing.
        kind = "tombstoned"
    elif state == "disabled":
        kind = "disabled"
    elif collides == "yes":
        kind = "collision"
    elif not os.path.isdir(os.path.join(home, "plugins", "reticulum")):
        kind = "absent"
    elif not os.path.isfile(marker):
        kind = "broken"
        reason = "missing venv_path.txt"
    elif os.path.getsize(marker) == 0:
        kind = "broken-empty"
        reason = "empty venv_path.txt"
    elif state != "enabled":
        kind = "notenabled"
    elif not _display_name(home, cfg):
        kind = "name"
    elif home != default_home and not _has_explicit_key(home, cfg):
        kind = "path"
    else:
        kind = "skip"
    print(
        "\x1f".join(
            [
                kind,
                home,
                path,
                state,
                _display_name(home, cfg),
                _config_path(cfg),
                keeper,
                collides,
                "yes" if _has_explicit_key(home, cfg) else "no",
                reason,
            ]
        )
    )
PY
}

# Add the reticulum plugin to plugins.enabled, remove it from
# plugins.disabled (the loader's deny-list wins when a name is in both), and
# ship approvals.timeout. The mesh-tool-gate is opt-in: it joins the target
# list only when --enable-tool-gate was passed. The fast path keeps a config
# with no plugins:/approvals: keys byte-clean.
_edit_home_config() {
    local home="$1"
    local config="$home/config.yaml"
    mkdir -p "$home"
    local targets="reticulum"
    if [[ -n "$ENABLE_TOOL_GATE" ]]; then
        targets="mesh-tool-gate $targets"
    fi
    if [[ -z "${PY_FOR_YAML:-}" ]]; then
        echo "  ⚠ No Python found to update config.yaml."
        echo "    Add this to plugins.enabled manually: $targets"
        if [[ -z "$ENABLE_TOOL_GATE" ]]; then
            echo "    (mesh-tool-gate is opt-in; pass --enable-tool-gate to include it)"
        fi
        return 0
    fi
    "$PY_FOR_YAML" - "$config" "$targets" <<'PYEOF'
import os
import shutil
import sys
import time

path = sys.argv[1]
targets = sys.argv[2].split()

text = ""
if os.path.isfile(path):
    with open(path) as f:
        text = f.read()

has_plugins_key = any(
    line.lstrip().startswith("plugins:") for line in text.splitlines()
)
has_approvals_key = any(
    line.lstrip().startswith("approvals:") for line in text.splitlines()
)

if not has_plugins_key and not has_approvals_key:
    # approvals.timeout: 900 — the gateway's default is 300s, too short for a
    # multi-hop LoRa path plus an AFK operator (spec 17.6).
    block = (
        "\nplugins:\n  enabled:\n"
        + "".join(f"    - {t}\n" for t in targets)
        + "\n# Mesh approvals need 900s: LoRa hop latency plus an away operator.\n"
        + "# The gateway default of 300s fails closed before the answer arrives.\n"
        + "approvals:\n  timeout: 900\n"
    )
    with open(path, "a") as f:
        f.write(block)
    print(f"  ✓ Added plugins.enabled + approvals.timeout=900 to {path}: {', '.join(targets)}")
    raise SystemExit(0)

if not has_plugins_key:
    block = "\nplugins:\n  enabled:\n" + "".join(f"    - {t}\n" for t in targets)
    with open(path, "a") as f:
        f.write(block)
    print(f"  ✓ Added plugins.enabled to {path}: {', '.join(targets)}")
    print("    (existing approvals block left untouched)")
    raise SystemExit(0)

# Slow path: a `plugins:` key exists — round-trip through YAML (comments in
# that file will not survive, hence the backup).
try:
    import yaml
except Exception:
    print("  ⚠ PyYAML unavailable — add these to plugins.enabled manually: "
          + ", ".join(targets))
    raise SystemExit(0)

try:
    with open(path) as f:
        cfg = yaml.safe_load(f) or {}
except Exception as e:
    print(f"  ⚠ Could not parse {path} ({e}) — enable plugins manually: "
          + ", ".join(targets))
    raise SystemExit(0)

if not isinstance(cfg, dict):
    cfg = {}
plugins = cfg.get("plugins")
if not isinstance(plugins, dict):
    plugins = {}
enabled = plugins.get("enabled")
if not isinstance(enabled, list):
    enabled = []
disabled = plugins.get("disabled")
if not isinstance(disabled, list):
    disabled = []

added = [t for t in targets if t not in enabled]
removed = [t for t in targets if t in disabled]
approvals = cfg.get("approvals")
if not isinstance(approvals, dict):
    approvals = {}
needs_timeout = "timeout" not in approvals

if not added and not removed and not needs_timeout:
    print(f"  ✓ Plugins already enabled and approvals.timeout already set in {path}")
    raise SystemExit(0)

if added:
    enabled.extend(added)
    plugins["enabled"] = enabled
if removed:
    remaining = [t for t in disabled if t not in targets]
    if remaining:
        plugins["disabled"] = remaining
    else:
        plugins.pop("disabled", None)
cfg["plugins"] = plugins

if needs_timeout:
    approvals["timeout"] = 900
    cfg["approvals"] = approvals

shutil.copy2(path, f"{path}.bak.{time.strftime('%Y%m%d_%H%M%S')}")
with open(path, "w") as f:
    yaml.safe_dump(cfg, f, sort_keys=False, default_flow_style=False)
changes = []
if added:
    changes.append(f"plugins: {', '.join(added)}")
if removed:
    changes.append(f"plugins.disabled: removed {', '.join(removed)}")
if needs_timeout:
    changes.append("approvals.timeout=900")
print(f"  ✓ Updated {path}: {'; '.join(changes)} (backup written)")
PYEOF
}

# Append or amend the home's # Reticulum block. Writes nothing when every
# requested line is already right: idempotence is byte-level, not cosmetic.
_write_env_block() {
    local home="$1"
    local path="$2"
    local name="$3"
    local config_path="$4"
    local force_name="${5:-no}"
    "$PYTHON" - "$home/.env" "$path" "$name" "$config_path" "$force_name" <<'PY'
import sys

env_path, path, name, config_path, force_name = sys.argv[1:6]
try:
    with open(env_path) as handle:
        text = handle.read()
except FileNotFoundError:
    text = ""

lines = text.splitlines()
keys = {}
for index, line in enumerate(lines):
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        continue
    if stripped.startswith("export "):
        stripped = stripped[len("export "):].lstrip()
    key, sep, _ = stripped.partition("=")
    if sep:
        keys[key.strip()] = index


def strip_comment(raw):
    out = []
    quote = None
    i = 0
    while i < len(raw):
        ch = raw[i]
        if quote is not None:
            out.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < len(raw):
                out.append(raw[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
        elif ch == "#" and (i == 0 or raw[i - 1].isspace()):
            break
        else:
            out.append(ch)
        i += 1
    return "".join(out).rstrip()


def value_of(key):
    """The resolver's view of a value: quotes and inline comments stripped.

    _has_explicit_key (the classifier) reads through read_env_value, so an
    empty assignment in any spelling means no key. This function must agree,
    or the sweep offers a home that the writer then refuses to repair.
    """
    index = keys.get(key)
    if index is None:
        return None
    stripped = lines[index].strip()
    if stripped.startswith("export "):
        stripped = stripped[len("export "):].lstrip()
    rest = stripped.partition("=")[2].strip()
    if rest[:1] in ("'", '"'):
        quote = rest[0]
        end = rest.find(quote, 1)
        return rest[1:end] if end != -1 else rest[1:]
    return strip_comment(rest).strip()


added = []
path_key = None
for candidate in ("RETICULUM_STORAGE_PATH", "RETICULUM_STORAGE"):
    if candidate in keys:
        path_key = candidate
        break
if not config_path:
    if path_key is None:
        added.append(f"RETICULUM_STORAGE_PATH={path}")
    elif not value_of(path_key):
        # An empty assignment is "unset" to the resolver and the adapter.
        # Replace that line instead of appending a second key, or the sweep
        # offers a home it can never repair. Keep an export prefix.
        original = lines[keys[path_key]]
        prefix = "export " if original.strip().startswith("export ") else ""
        lines[keys[path_key]] = f"{prefix}RETICULUM_STORAGE_PATH={path}"
if name:
    if "RETICULUM_DISPLAY_NAME" not in keys:
        added.append(f"RETICULUM_DISPLAY_NAME={name}")
    elif force_name == "yes" and value_of("RETICULUM_DISPLAY_NAME") != name:
        lines[keys["RETICULUM_DISPLAY_NAME"]] = f"RETICULUM_DISPLAY_NAME={name}"
if "HERMES_RETICULUM_ALLOWED_USERS" not in keys and not any(
    line.strip().startswith("# HERMES_RETICULUM_ALLOWED_USERS=") for line in lines
):
    added.append("# HERMES_RETICULUM_ALLOWED_USERS=")

if not added and lines == text.splitlines():
    raise SystemExit(0)

if added:
    if lines and lines[-1].strip():
        lines.append("")
    lines.append("# Reticulum")
    lines.extend(added)

with open(env_path, "w") as handle:
    handle.write("\n".join(lines) + "\n")
PY
}

_print_collision() {
    local home="$1"
    local path="$2"
    local keeper="$3"
    local cfgkey="$4"
    echo "  ⚠ identity collision: $home resolves $path, the same path $keeper resolves."
    if [[ -n "$cfgkey" ]]; then
        echo "    That path comes from platforms.reticulum.storage_path in $home/config.yaml."
        echo "    Edit that key to a fresh path: writing .env cannot change it (the config key wins)."
    fi
    echo "    Take a FRESH identity: do not copy the shared storage directory."
    echo "    Set a new storage path for $home, then run:"
    echo "      bash install.sh --hermes-home $home --enable-mesh --announce-name <new name>"
    echo "    announce the new name, and tell peers the old address is dead."
    echo "    The shared identity stays with $keeper."
}

# A keyless home was resolving the default home's identity until this run gave
# it a path of its own. Same rotate-fresh instruction as a collision, worded so
# a home that never ran does not think it has an address to bury.
_print_keyless_notice() {
    local home="$1"
    local default_home="$2"
    echo "  ⚠ $home had no storage path of its own; until now it resolved the default home's storage path."
    echo "    If it has been running, its old address is dead: announce the new name and tell peers to use it."
    echo "    A home that has never run has no old address to bury; for it this is informational."
    echo "    The shared identity stays with $default_home."
}

_sweep_root() {
    local home="$1"
    local parent grand
    parent="$(dirname "$home")"
    if [[ "$(basename "$parent")" == "profiles" ]]; then
        grand="$(dirname "$parent")"
        if _is_hermes_root "$grand"; then
            printf '%s\n' "$grand"
            return 0
        fi
    fi
    printf '%s\n' "$home"
}

_sweep_homes() {
    local root="$1"
    local home
    printf '%s\n' "$root"
    if [[ -d "$root/profiles" ]]; then
        for home in "$root"/profiles/*/; do
            [[ -d "$home" ]] || continue
            printf '%s\n' "${home%/}"
        done
    fi
}

_enable_mesh_neighbors() {
    local home="$1"
    local parent grand other
    parent="$(dirname "$home")"
    if [[ "$(basename "$parent")" == "profiles" ]]; then
        grand="$(dirname "$parent")"
        if _is_hermes_root "$grand"; then
            printf '%s\n' "$grand"
            for other in "$grand"/profiles/*/; do
                [[ -d "$other" ]] || continue
                printf '%s\n' "${other%/}"
            done
            return 0
        fi
    fi
    if [[ -d "$home/profiles" ]]; then
        printf '%s\n' "$home"
        for other in "$home"/profiles/*/; do
            [[ -d "$other" ]] || continue
            printf '%s\n' "${other%/}"
        done
        return 0
    fi
    printf '%s\n' "$home"
}

_announce_name_for() {
    local home="$1"
    local display="$2"
    local hint name
    if [[ -n "$display" ]]; then
        printf '%s\n' "$display"
        return 0
    fi
    hint="Hermes ($(basename "$home"))"
    while true; do
        printf 'Announce name for %s (hint: %s; Enter alone does not accept): ' "$home" "$hint" >&2
        if ! IFS= read -r name; then
            printf '\n' >&2
            return 1
        fi
        name="${name#"${name%%[![:space:]]*}"}"
        name="${name%"${name##*[![:space:]]}"}"
        if [[ -n "$name" ]]; then
            printf '%s\n' "$name"
            return 0
        fi
        echo "  A name is required; the hint is not a default." >&2
    done
}

_run_sweep() {
    local root="$1"
    local default_home="$2"
    local facts_file
    local -a homes=()
    local home
    while IFS= read -r home; do
        homes+=("$home")
    done < <(_sweep_homes "$root")

    facts_file="$(mktemp "${TMPDIR:-/tmp}/install-sweep.XXXXXX")"
    _home_facts "$default_home" "${homes[@]}" > "$facts_file"

    local -a kinds=() hs=() paths=() listings=() displays=() cfgpaths=()
    local -a keepers=() collides=() haskeys=() reasons=()
    local kind path listing display cfgpath keeper coll haskey reason
    while IFS=$'\x1f' read -r kind home path listing display cfgpath keeper coll haskey reason; do
        kinds+=("$kind")
        hs+=("$home")
        paths+=("$path")
        listings+=("$listing")
        displays+=("$display")
        cfgpaths+=("$cfgpath")
        keepers+=("$keeper")
        collides+=("$coll")
        haskeys+=("$haskey")
        reasons+=("$reason")
    done < "$facts_file"
    rm -f "$facts_file"

    echo ""
    echo "Mesh identity check under $root:"
    local -a offered=() offered_kind=() already=() parked=() tombstoned=()
    local -a collision_homes=()
    local i=0
    while [[ "$i" -lt "${#hs[@]}" ]]; do
        kind="${kinds[$i]}"
        home="${hs[$i]}"
        case "$kind" in
            tombstoned)
                echo "  $home: deleted profile (not offered)"
                tombstoned+=("$home")
                ;;
            disabled)
                echo "  $home: ${paths[$i]} [not enabled]"
                echo "    disabled in plugins.disabled; nothing to do in a sweep. Route back: install.sh --hermes-home $home --enable-mesh --announce-name <name>"
                parked+=("$home")
                ;;
            collision)
                _print_collision "$home" "${paths[$i]}" "${keepers[$i]}" "${cfgpaths[$i]}"
                collision_homes+=("$home")
                ;;
            skip)
                already+=("$home")
                ;;
            absent)
                echo "  $home: ${paths[$i]} [not installed]"
                offered+=("$home")
                offered_kind+=("$kind")
                ;;
            broken|broken-empty)
                echo "  $home: ${paths[$i]} [broken: ${reasons[$i]}]"
                offered+=("$home")
                offered_kind+=("$kind")
                ;;
            notenabled)
                echo "  $home: ${paths[$i]} [installed, not enabled]"
                offered+=("$home")
                offered_kind+=("$kind")
                ;;
            name)
                echo "  $home: ${paths[$i]} [enabled, no announce name]"
                offered+=("$home")
                offered_kind+=("$kind")
                ;;
            path)
                echo "  $home: ${paths[$i]} [enabled, no own storage path]"
                offered+=("$home")
                offered_kind+=("$kind")
                ;;
        esac
        i=$((i + 1))
    done

    if [[ "${#offered[@]}" -eq 0 ]]; then
        echo "  No home needs an offer."
        _sweep_summary "${already[*]}" "${parked[*]}" "" "${collision_homes[*]}" "${tombstoned[*]}"
        return 0
    fi

    echo ""
    echo "The following Hermes homes need Reticulum setup:"
    i=0
    while [[ "$i" -lt "${#offered[@]}" ]]; do
        case "${offered_kind[$i]}" in
            absent) echo "  ${offered[$i]} - not installed" ;;
            broken|broken-empty) echo "  ${offered[$i]} - broken install" ;;
            notenabled) echo "  ${offered[$i]} - installed, not enabled" ;;
            name) echo "  ${offered[$i]} - enabled, no announce name" ;;
            path) echo "  ${offered[$i]} - enabled, no own storage path" ;;
        esac
        i=$((i + 1))
    done

    local answer=""
    while true; do
        printf 'Set up all of them, choose each one, or none? [all/choose each/no]: '
        if ! IFS= read -r answer; then
            answer=""
        fi
        case "$answer" in
            all|ALL|a) SWEEP_MODE="all"; break ;;
            "choose each"|choose|each|c) SWEEP_MODE="each"; break ;;
            no|NO|n|none|"") SWEEP_MODE="no"; break ;;
            *) echo "  Please answer all, choose each, or no." ;;
        esac
    done

    local -a accepted=() declined=() enabled_now=()
    i=0
    while [[ "$i" -lt "${#offered[@]}" ]]; do
        home="${offered[$i]}"
        local take="no"
        if [[ "$SWEEP_MODE" == "all" ]]; then
            take="yes"
        elif [[ "$SWEEP_MODE" == "each" ]]; then
            printf 'Set up %s? [y/N]: ' "$home"
            local reply=""
            if ! IFS= read -r reply; then reply=""; fi
            case "$reply" in y|Y|yes|YES) take="yes" ;; esac
        fi
        if [[ "$take" == "yes" ]]; then
            accepted+=("$home")
        else
            declined+=("$home")
        fi
        i=$((i + 1))
    done

    i=0
    while [[ "$i" -lt "${#accepted[@]}" ]]; do
        home="${accepted[$i]}"
        # Find this home's facts to get its display and config key.
        local idx=0 display="" cfgpath="" this_path=""
        while [[ "$idx" -lt "${#hs[@]}" ]]; do
            if [[ "${hs[$idx]}" == "$home" ]]; then
                display="${displays[$idx]}"
                cfgpath="${cfgpaths[$idx]}"
                this_path="${paths[$idx]}"
                break
            fi
            idx=$((idx + 1))
        done
        # A declined home is never touched. For an accepted home, the
        # directory and entries land before the name is asked: acceptance is
        # the decision, the name only gates the .env block.
        local this_kind="" this_haskey=""
        idx=0
        while [[ "$idx" -lt "${#hs[@]}" ]]; do
            if [[ "${hs[$idx]}" == "$home" ]]; then
                this_kind="${kinds[$idx]}"
                this_haskey="${haskeys[$idx]}"
                break
            fi
            idx=$((idx + 1))
        done
        if [[ "$this_kind" != "name" ]]; then
            case "$this_kind" in
                absent|broken|broken-empty) _install_plugin_dirs "$home" ;;
            esac
            _edit_home_config "$home"
        fi
        local name=""
        if ! name="$(_announce_name_for "$home" "$display")"; then
            echo "  ⚠ $home: no announce name entered; its .env block was not written."
            i=$((i + 1))
            continue
        fi
        if [[ -n "$display" ]]; then
            echo "  Announce name for $home: $display (existing, kept)"
        fi
        _write_env_block "$home" "$this_path" "$name" "$cfgpath" no
        echo "  ✓ $home: $this_path [enabled] - announce name: $name"
        if [[ "$this_haskey" == "no" ]]; then
            _print_keyless_notice "$home" "$default_home"
        fi
        enabled_now+=("$home")
        i=$((i + 1))
    done

    _sweep_summary "${already[*]}" "${parked[*]}" "${declined[*]}" "${collision_homes[*]}" "${tombstoned[*]}"
    if [[ "${#enabled_now[@]}" -gt 0 ]]; then
        echo "  enabled: ${enabled_now[*]}"
    fi
    return 0
}

_sweep_summary() {
    local already="$1"
    local parked="$2"
    local declined="$3"
    local collisions="$4"
    local tombstoned="$5"
    echo ""
    echo "Mesh setup summary:"
    if [[ -n "$tombstoned" ]]; then
        echo "  deleted profile (not offered): $tombstoned"
    fi
    if [[ -n "$already" ]]; then
        echo "  already set up: $already"
    fi
    if [[ -n "$parked" ]]; then
        echo "  disabled (not enabled): $parked"
    fi
    if [[ -n "$declined" ]]; then
        echo "  declined: $declined"
    fi
    if [[ -n "$collisions" ]]; then
        echo "  identity collisions (nothing written): $collisions"
    fi
}

_enable_mesh_run() {
    local home="$HERMES_HOME_TARGET"
    local default_home="$HERMES_HOME_DEFAULT"
    local -a neighbors=()
    local other
    while IFS= read -r other; do
        neighbors+=("$other")
    done < <(_enable_mesh_neighbors "$home")

    local facts kind h path listing display cfgpath keeper collides haskey reason
    facts="$(_home_facts "$default_home" "${neighbors[@]}")"
    local target=""
    while IFS=$'\x1f' read -r kind h path listing display cfgpath keeper collides haskey reason; do
        if [[ "$h" == "$home" ]]; then
            target="${kind}"$'\x1f'"${path}"$'\x1f'"${listing}"$'\x1f'"${display}"$'\x1f'"${cfgpath}"$'\x1f'"${keeper}"$'\x1f'"${collides}"$'\x1f'"${haskey}"
        fi
    done <<< "$facts"
    IFS=$'\x1f' read -r kind path listing display cfgpath keeper collides haskey <<< "$target"

    if [[ "$collides" == "yes" ]]; then
        _print_collision "$home" "$path" "$keeper" "$cfgpath"
        echo "✗ Refusing --enable-mesh: this home shares another home's storage path; nothing was written."
        return 1
    fi
    if [[ "$kind" == "skip" ]]; then
        if [[ -z "$ENABLE_TOOL_GATE" ]]; then
            echo "  $home: $path [enabled] — already set up (nothing written)"
            return 0
        fi
        # The home needs no mesh work, but the gate opt-in is a config edit;
        # do it without creating a venv or rewriting the mesh block.
        PY_FOR_YAML=""
        if [[ -x "${VENV_DIR}/bin/python" ]]; then
            PY_FOR_YAML="${VENV_DIR}/bin/python"
        elif command -v python3 &>/dev/null; then
            PY_FOR_YAML="$(command -v python3)"
        fi
        _edit_home_config "$home"
        return 0
    fi

    _ensure_package_venv
    PY_FOR_YAML=""
    if [[ -x "${VENV_DIR}/bin/python" ]]; then
        PY_FOR_YAML="${VENV_DIR}/bin/python"
    elif command -v python3 &>/dev/null; then
        PY_FOR_YAML="$(command -v python3)"
    fi

    if [[ "$kind" != "name" ]]; then
        # The marker is what makes the shim real: a disabled or not-yet-listed
        # home still needs the directory before --enable-mesh can enable it.
        if [[ ! -s "$home/plugins/reticulum/venv_path.txt" ]]; then
            _install_plugin_dirs "$home"
        fi
        _edit_home_config "$home"
    fi
    _write_env_block "$home" "$path" "$ANNOUNCE_NAME" "$cfgpath" yes
    echo "  $home: $path [enabled]"
    echo "  ✓ announce name: $ANNOUNCE_NAME"
    if [[ "$haskey" == "no" ]]; then
        _print_keyless_notice "$home" "$default_home"
    fi
    return 0
}

_print_block_lines() {
    local facts kind home path listing display cfgpath keeper collides haskey reason
    local other
    local -a neighbors=()
    while IFS= read -r other; do
        neighbors+=("$other")
    done < <(_enable_mesh_neighbors "$HERMES_HOME_TARGET")
    # The target's siblings are part of the comparison: a piped install on a
    # copied home must see the source's key as a collision, not print it as
    # the value to write.
    facts="$(_home_facts "$HERMES_HOME_DEFAULT" "${neighbors[@]}")"
    local target_facts=""
    while IFS=$'\x1f' read -r kind home path listing display cfgpath keeper collides haskey reason; do
        if [[ "$home" == "$HERMES_HOME_TARGET" ]]; then
            target_facts="$kind"$'\x1f'"$home"$'\x1f'"$path"$'\x1f'"$listing"$'\x1f'"$display"$'\x1f'"$cfgpath"$'\x1f'"$keeper"$'\x1f'"$collides"$'\x1f'"$haskey"
            break
        fi
    done <<< "$facts"
    IFS=$'\x1f' read -r kind home path listing display cfgpath keeper collides haskey <<< "$target_facts"
    echo ""
    if [[ "$collides" == "yes" ]]; then
        # A piped run must not hand the operator a block that writes another
        # home's identity. Say what the path is and what to do instead.
        _print_collision "$HERMES_HOME_TARGET" "$path" "$keeper" "$cfgpath"
        return 0
    fi
    echo "Mesh settings to put in $HERMES_HOME_TARGET/.env:"
    printf '  RETICULUM_STORAGE_PATH=%s\n' "$path"
    printf '  RETICULUM_DISPLAY_NAME=%s\n' "$display"
    echo "  # HERMES_RETICULUM_ALLOWED_USERS="
    if [[ "$HERMES_HOME_TARGET" != "$HERMES_HOME_DEFAULT" ]]; then
        echo ""
        echo "  Until that command runs, this home resolves the shared default storage"
        echo "  path and runs silent: it registers, but does not announce until named."
        echo "  Finish the job with:"
        echo "    bash install.sh --hermes-home $HERMES_HOME_TARGET --enable-mesh --announce-name <name>"
    fi
}

# ─── Third-party license notice ───
# This package depends on rns and lxmf, both under the Reticulum License
# (MIT-shaped, with two extra field-of-use conditions), copyright 2016-2026
# Mark Qvist. Neither is MIT. pip prints nothing license-shaped, so the terms
# are shown here, before the install step, on every path (default $SCRIPT_DIR/venv,
# --venv PATH, and --global).
echo ""
echo "── Third-party notice: RNS and LXMF ──"
echo "This project's own code is MIT. Its dependencies rns and lxmf are under the"
echo "Reticulum License, Copyright (c) 2016-2026 Mark Qvist, with two extra conditions:"
echo ""
echo "  The Software shall not be used in any kind of system which includes amongst its functions the ability to purposefully do harm to human beings."
echo "  The Software shall not be used, directly or indirectly, in the creation of an artificial intelligence, machine learning or language model training dataset, including but not limited to any use that contributes to the training or development of such a model or algorithm."
echo "  The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software."
echo ""
echo "  Full text: https://reticulum.network/manual/license.html"
echo ""

# Home-scoped plugin copies, shared by the single-target install, the sweep
# and --enable-mesh. Defined after the license notice so the terms precede the
# script's first venv/pip text on every path (A19's ordering test).
_install_plugin_dirs() {
    local home="$1"
    local plugins_dir="$home/plugins"
    mkdir -p "$plugins_dir"

    local ret_src="$SCRIPT_DIR/plugins/reticulum"
    local ret_dst="$plugins_dir/reticulum"
    if [[ -d "$ret_src" ]]; then
        rm -rf "$ret_dst"
        cp -r "$ret_src" "$ret_dst"
        # Two roots in venv mode: the package venv (normal installs) and the
        # repo src/ (editable installs). The conditioning is on the mode this
        # run used, never on path existence (A21).
        {
            if [[ "$INSTALL_MODE" == "venv" ]]; then
                printf '%s\n' "$VENV_DIR"
            fi
            printf '%s\n' "$SCRIPT_DIR/src"
        } > "$ret_dst/venv_path.txt"
        echo "  ✓ Installed reticulum plugin to $ret_dst/"
        if [[ "$INSTALL_MODE" == "venv" ]]; then
            echo "    → package venv for the shim: $VENV_DIR"
        fi
    fi

    local gate_src="$SCRIPT_DIR/src/hermes_reticulum/mesh-tool-gate"
    if [[ -d "$gate_src" ]]; then
        rm -rf "$plugins_dir/mesh-tool-gate"
        cp -r "$gate_src" "$plugins_dir/mesh-tool-gate"
        if [[ -n "$ENABLE_TOOL_GATE" ]]; then
            echo "  ✓ Installed mesh-tool-gate plugin to $plugins_dir/mesh-tool-gate/ (enabled)"
        else
            echo "  ✓ Installed mesh-tool-gate plugin to $plugins_dir/mesh-tool-gate/ (not enabled; pass --enable-tool-gate)"
        fi
    fi
}

# The package venv is created only when this mode needs one and it is missing.
# Defined after the license notice on purpose: the terms must be shown before
# the first pip step on every path (A19's ordering test reads the script).
_ensure_package_venv() {
    if [[ "$INSTALL_MODE" != "venv" ]]; then
        return 0
    fi
    if [[ -x "$VENV_DIR/bin/python" ]]; then
        return 0
    fi
    echo ""
    echo "Installing into virtual environment: $VENV_DIR"
    "$PYTHON" -m venv "$VENV_DIR"
    echo "  Created venv"
    # shellcheck disable=SC1091
    source "$VENV_DIR/bin/activate"
    pip install --upgrade pip setuptools wheel
    pip install -e "$SCRIPT_DIR"
    echo "✓ Installed into $VENV_DIR"
}

# ─── --enable-mesh: one named home, no sweep (A31/D10) ───
# The operator named exactly one home and one name. No venv/pip work runs
# when the home is already set up; a home outside the sweep root is benign
# because there is no second home in scope.
if [[ -n "$ENABLE_MESH" ]]; then
    _enable_mesh_run
    exit $?
fi

# ─── Install ───
if [[ "$INSTALL_MODE" == "venv" ]]; then
    echo ""
    echo "Installing into virtual environment: $VENV_DIR"

    if [[ ! -d "$VENV_DIR" ]]; then
        "$PYTHON" -m venv "$VENV_DIR"
        echo "  Created venv"
    fi

    source "$VENV_DIR/bin/activate"
    pip install --upgrade pip setuptools wheel
    pip install -e "$SCRIPT_DIR"

    echo ""
    echo "✓ Installed into $VENV_DIR"
    echo ""
    echo "  To use:"
    echo "    restart the Hermes gateway. Its reticulum plugin imports the"
    echo "    adapter from this checkout; there is no standalone command."

else
    echo ""
    echo "Installing globally..."
    pip install --break-system-packages -e "$SCRIPT_DIR"
    echo ""
    echo "✓ Installed globally"
    echo "  To use: restart the Hermes gateway (the adapter runs inside it)."
fi

# ─── Create config directories ───
echo ""
echo "Setting up configuration..."

RETICULUM_DIR="${HOME}/.reticulum"
LXMF_DIR="${HOME}/.lxmf/storage"

if [[ ! -d "$RETICULUM_DIR" ]]; then
    mkdir -p "$RETICULUM_DIR"
    # Copy example config if not present
    if [[ ! -f "$RETICULUM_DIR/config" && -f "$SCRIPT_DIR/config/reticulum.conf" ]]; then
        cp "$SCRIPT_DIR/config/reticulum.conf" "$RETICULUM_DIR/config"
        echo "  ✓ Created Reticulum config at $RETICULUM_DIR/config"
    fi
else
    echo "  ✓ Reticulum config directory exists"
fi

mkdir -p "$LXMF_DIR"
echo "  ✓ LXMF storage directory ready"

# ─── Copy env file if not present ───
ENV_FILE="${SCRIPT_DIR}/.env"
if [[ ! -f "$ENV_FILE" && -f "$SCRIPT_DIR/config/env.example" ]]; then
    cp "$SCRIPT_DIR/config/env.example" "$ENV_FILE"
    echo "  ✓ Created .env from template"
    echo "    → Edit $ENV_FILE to customize"
fi

# ─── A31: sweep on a TTY, single-target install on a pipe ───
# D9: an unattended run never enables a profile nobody asked about. D7: an
# interactive run installs the target only if the sweep accepts it, so nothing
# per-home happens before the question. Global setup above (venv, ~/.reticulum,
# ~/.lxmf, the env template) runs on both paths either way.
#
# (A21) HERMES_HOME_TARGET resolved earlier — the default home unless
# --hermes-home / HERMES_HOME named another. The sweep installs every accepted
# home, including that target.
PY_FOR_YAML=""
if [[ -x "${VENV_DIR}/bin/python" ]]; then
    PY_FOR_YAML="${VENV_DIR}/bin/python"
elif command -v python3 &>/dev/null; then
    PY_FOR_YAML="$(command -v python3)"
fi

if [[ -t 0 ]]; then
    _run_sweep "$(_sweep_root "$HERMES_HOME_TARGET")" "$HERMES_HOME_DEFAULT"
else
    echo ""
    echo "Setting up Hermes plugins..."
    _install_plugin_dirs "$HERMES_HOME_TARGET"

    # Hermes directory plugins are OPT-IN: a plugin only loads when its name is
    # listed under `plugins.enabled` in config.yaml. Copying the directories is
    # NOT enough — without this step the reticulum plugin installs silently and
    # never runs. The mesh-tool-gate is copied but only enabled on request.
    echo ""
    echo "Enabling Hermes plugins..."
    _edit_home_config "$HERMES_HOME_TARGET"

    _print_block_lines
fi

# ─── Systemd user service (retired with the standalone bridge) ───
# The unit this step used to render ran `hermes-reticulum run`: the standalone
# bridge, archived on branch archive/hermes-reticulum-bridge (tag
# bridge-archive-v0.3.1). The supported adapter runs in-process inside the
# Hermes gateway, so there is no service to install and nothing to enable —
# which also means nothing can be enabled against a profile's mesh identity.
# --service/--no-service stay accepted so an old command line keeps working.
if [[ "$INSTALL_SERVICE" == "no" ]]; then
    echo "Skipping systemd service (requested via --no-service)"
    echo ""
elif [[ "$INSTALL_SERVICE" == "yes" ]]; then
    echo "No systemd unit to install: the standalone bridge service is archived"
    echo "with the package (branch archive/hermes-reticulum-bridge, tag"
    echo "bridge-archive-v0.3.1). The adapter runs inside the Hermes gateway."
    echo ""
fi

# ─── Done ───
echo ""
echo "═══ Installation complete! ═══"
echo ""
echo "Next steps:"
# (A21/D-7) Next-steps names the selected home; the no-flag default text is
# unchanged, byte for byte.
if [[ "$HERMES_HOME_TARGET" == "$HERMES_HOME_DEFAULT" ]]; then
    NEXT_STEP_ENV="~/.hermes/.env (the Hermes profile .env)"
else
    NEXT_STEP_ENV="$HERMES_HOME_TARGET/.env (the selected Hermes home's .env)"
fi
echo "  1. Gateway plugin (supported path): put RETICULUM_* and HERMES_RETICULUM_*"
echo "     in $NEXT_STEP_ENV, then restart the gateway."
echo "     The plugin is DENY-BY-DEFAULT: set HERMES_RETICULUM_ALLOWED_USERS to the"
echo "     LXMF hashes allowed to talk to the agent (or set"
echo "     HERMES_RETICULUM_ALLOW_ALL=true to open it to any mesh peer)."
echo "  2. Restart the Hermes gateway so the newly enabled plugins load."
echo "  3. Add the node's LXMF address as a contact in Sideband (Android); read it"
echo "     from the node in Sideband or off the RNode display."
echo ""
echo "Note: the pre-execution gate waits MESH_GATE_TIMEOUT seconds (default 900)"
echo "for your /approve verdict and fails closed on timeout. See README.md."
echo ""
