#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════
# install.sh — Install Hermes for Reticulum
# ═══════════════════════════════════════════════════════════════
#
# Usage:
#   bash install.sh              # Install with default settings
#   bash install.sh --venv PATH  # Install into specific venv
#   bash install.sh --global     # Install globally (needs pip --break-system-packages)
#   bash install.sh --service    # Accepted, no-op: the bridge unit is archived
#   bash install.sh --no-service # Skip the (retired) service step
#   bash install.sh --hermes-home PATH  # Install plugin/config into this Hermes
#                               #   home (default: ~/.hermes; a profile home is
#                               #   <root>/profiles/<name>)
#   bash install.sh --check [ROOT]      # Read-only drift report of adapter
#                               #   installs under ROOT (default ROOT:
#                               #   $HERMES_HOME or ~/.hermes; writes nothing)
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

# Mirror of the Hermes profile-root semantics (hermes_constants): a directory
# is the Hermes root that holds homes when it is named .hermes, is the default
# home, carries a Hermes-home marker file (config.yaml/.env/state.db), or has
# a profiles/.deleted tombstone.
_is_hermes_root() {
    local root="${1%/}"
    [[ "$root" == "${HOME}/.hermes" || "$(basename "$root")" == ".hermes" ]] && return 0
    [[ -f "$root/config.yaml" || -f "$root/.env" || -f "$root/state.db" ]] && return 0
    [[ -d "$root/profiles/.deleted" ]] && return 0
    return 1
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
            echo "Usage: bash install.sh [--venv DIR] [--global] [--service] [--no-service] [--hermes-home HOME] [--check [ROOT]]"
            echo "  --venv DIR    Install into a virtual environment (default: ./venv)"
            echo "  --global      Install globally (needs --break-system-packages or pipx)"
            echo "  --service     Accepted, no-op: the standalone bridge unit is archived"
            echo "  --no-service  Accepted, no-op: there is no service step to skip"
            echo "  --hermes-home HOME  Install plugin/config into this Hermes home (default: \$HOME/.hermes; the HERMES_HOME env var is also honoured; a profile home is <root>/profiles/<name>)"
            echo "  --check [ROOT]      Read-only drift report of adapter installs under ROOT (default: \$HERMES_HOME or \$HOME/.hermes); writes nothing"
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            exit 1
            ;;
    esac
done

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
    _check_home() {
        local h="$1"
        if [[ ! -d "$h/plugins/reticulum" ]]; then
            # No guard on plugins/ itself: a home that has no plugins/ at
            # all is the same informational fact for the operator, and
            # silence there read as "nothing to see" on a never-installed
            # profile.
            echo "  ○ adapter not installed: $h (no plugins/reticulum/ under it)"
            return 0
        fi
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
            if [[ ! -e "$line" ]]; then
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
    if [[ "$drift" -gt 0 ]]; then
        echo ""
        echo "✗ $drift home(s) drifted or broken under $CHECK_ROOT."
        exit 1
    fi
    echo "✓ No drift: every installed home under $CHECK_ROOT has marker roots that exist."
    exit 0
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

# ─── Check Python version ───
PYTHON=""
for candidate in python3.13 python3.12 python3.11 python3; do
    if command -v "$candidate" &>/dev/null; then
        # Portable version extraction (BSD/macOS grep has no -P).
        # `python3 --version` prints e.g. "Python 3.14.7" → take field 2, keep major.minor.
        version=$("$candidate" --version 2>&1 | awk 'NR==1{print $2}' | cut -d. -f1,2)
        major=$(echo "$version" | cut -d. -f1)
        minor=$(echo "$version" | cut -d. -f2)
        if [[ "$major" -ge 3 && "$minor" -ge 11 ]]; then
            PYTHON="$candidate"
            echo "✓ Found Python $version ($candidate)"
            break
        fi
    fi
done

if [[ -z "$PYTHON" ]]; then
    echo "✗ Python 3.11+ required but not found"
    exit 1
fi

# ─── Third-party license notice ───
# This package depends on rns and lxmf, both under the Reticulum License
# (MIT-shaped, with two extra field-of-use conditions), copyright 2016-2026
# Mark Qvist. Neither is MIT. pip prints nothing license-shaped, so the terms
# are shown here, before the install step, on every path (default ./venv,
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

# ─── Copy plugins to the selected Hermes home's plugins/ ───
# (A21: HERMES_HOME_TARGET resolved above — the default home unless
# --hermes-home / HERMES_HOME named another.)
echo ""
echo "Setting up Hermes plugins..."

HERMES_PLUGINS_DIR="${HERMES_HOME_TARGET}/plugins"
mkdir -p "$HERMES_PLUGINS_DIR"

# Reticulum gateway platform plugin. This is a directory-plugin shim that
# bootstraps sys.path to the package venv (Hermes and that venv normally run on
# different interpreters), so we must (re)write venv_path.txt on every install.
RETICULUM_PLUGIN_SRC="$SCRIPT_DIR/plugins/reticulum"
RETICULUM_PLUGIN_DST="$HERMES_PLUGINS_DIR/reticulum"
if [[ -d "$RETICULUM_PLUGIN_SRC" ]]; then
    rm -rf "$RETICULUM_PLUGIN_DST"
    cp -r "$RETICULUM_PLUGIN_SRC" "$RETICULUM_PLUGIN_DST"
    # Two roots in venv mode: the package venv (normal installs) and the repo
    # src/ (editable installs, whose .pth finder is not run when sys.path is
    # patched). In --global mode there is no venv for this run, so only src/
    # is listed. The conditioning is on the mode this run used, never on path
    # existence: a leftover default ${SCRIPT_DIR}/venv from an older default
    # install is not a root this run used, and a foreign first root in the
    # marker would shadow the real ones.
    {
        if [[ "$INSTALL_MODE" == "venv" ]]; then
            printf '%s\n' "$VENV_DIR"
        fi
        printf '%s\n' "$SCRIPT_DIR/src"
    } > "$RETICULUM_PLUGIN_DST/venv_path.txt"
    echo "  ✓ Installed reticulum plugin to $RETICULUM_PLUGIN_DST/"
    if [[ "$INSTALL_MODE" == "venv" ]]; then
        echo "    → package venv for the shim: $VENV_DIR"
    fi
fi

# Mesh tool gate plugin (pre-execution approval gate). Always refresh so
# upgrades actually take effect.
GATE_PLUGIN_SRC="$SCRIPT_DIR/src/hermes_reticulum/mesh-tool-gate"
if [[ -d "$GATE_PLUGIN_SRC" ]]; then
    rm -rf "$HERMES_PLUGINS_DIR/mesh-tool-gate"
    cp -r "$GATE_PLUGIN_SRC" "$HERMES_PLUGINS_DIR/mesh-tool-gate"
    echo "  ✓ Installed mesh-tool-gate plugin to $HERMES_PLUGINS_DIR/mesh-tool-gate/"
fi

# ─── Enable the plugins in the selected home's config.yaml ───
# Hermes directory plugins are OPT-IN: a plugin only loads when its name is
# listed under `plugins.enabled` in config.yaml. Copying the directories is
# NOT enough — without this step both plugins install silently and never run.
echo ""
echo "Enabling Hermes plugins..."

# (A21) Same HERMES_HOME_TARGET as the plugin copies — never a hardcoded
# default home when --hermes-home named a profile.
HERMES_CONFIG="${HERMES_HOME_TARGET}/config.yaml"
mkdir -p "$HERMES_HOME_TARGET"

PY_FOR_YAML=""
if [[ -x "${VENV_DIR}/bin/python" ]]; then
    PY_FOR_YAML="${VENV_DIR}/bin/python"
elif command -v python3 &>/dev/null; then
    PY_FOR_YAML="$(command -v python3)"
fi

if [[ -n "$PY_FOR_YAML" ]]; then
    "$PY_FOR_YAML" - "$HERMES_CONFIG" <<'PYEOF'
import os
import shutil
import sys
import time

path = sys.argv[1]
targets = ["mesh-tool-gate", "reticulum"]

# Fast path: no `plugins:` key at all (the common fresh-install case). Append a
# plain block so the rest of the user's config.yaml (comments included) is
# left byte-for-byte untouched.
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
    # multi-hop LoRa path plus an AFK operator; a mesh approval would fail
    # closed before the answer arrives (spec 17.6). Ship it here so a fresh
    # mesh install gets it without hand-editing config.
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
    # The user already has an `approvals:` block (and no `plugins:` key). Appending
    # a second top-level `approvals:` would duplicate the key: YAML forbids that,
    # and the load either errors or silently replaces the user's setting. Add only
    # the plugins block here and leave approvals alone. (The merge path below
    # handles the case where both keys exist.)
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

added = [t for t in targets if t not in enabled]
approvals = cfg.get("approvals")
if not isinstance(approvals, dict):
    approvals = {}
needs_timeout = "timeout" not in approvals

if not added and not needs_timeout:
    print(f"  ✓ Plugins already enabled and approvals.timeout already set in {path}")
    raise SystemExit(0)

if added:
    enabled.extend(added)
    plugins["enabled"] = enabled
    cfg["plugins"] = plugins

if needs_timeout:
    # See the fast path above: 900s covers LoRa hop latency and an away
    # operator; the gateway's 300s default fails closed too early (spec 17.6).
    # An existing user value is left alone.
    approvals["timeout"] = 900
    cfg["approvals"] = approvals

shutil.copy2(path, f"{path}.bak.{time.strftime('%Y%m%d_%H%M%S')}")
with open(path, "w") as f:
    yaml.safe_dump(cfg, f, sort_keys=False, default_flow_style=False)
changes = []
if added:
    changes.append(f"plugins: {', '.join(added)}")
if needs_timeout:
    changes.append("approvals.timeout=900")
print(f"  ✓ Updated {path}: {'; '.join(changes)} (backup written)")
PYEOF
else
    echo "  ⚠ No Python found to update config.yaml."
    echo "    Add 'mesh-tool-gate' and 'reticulum' to plugins.enabled manually."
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
