"""Card A21 — install.sh profile-awareness (13 acceptance rows, one test per row).

This file starts as Card A21's 13 rows; the final section adds Card A34's
relative-``--venv`` rows and their help/CHANGELOG/read-only guards, then Card
A35's tombstoned-home check/install/docs rows.

Per the acceptance preamble: every installer run goes against a temp ``HOME``
and passes ``--venv <tmp>/venv --no-service``. Exactly three exceptions, each
stated in its own test:

- row 10 passes ``--service`` (plus a stubbed ``systemctl`` on PATH, because
  ``systemctl --user`` would otherwise reach the operator's real user manager;
  since A30 retired the bridge's unit the stub is asserted *never* invoked)
  and still passes ``--venv <tmp>/venv``;
- row 12 runs ``--global`` with NO ``--venv`` flag and a stubbed ``pip`` on
  PATH (``--venv`` would set INSTALL_MODE=venv and test the wrong mode);
- A34's global-mode guard (A36) passes both ``--venv rel/venv`` and
  ``--global``, with ``--global`` last: the flag order is the mode under
  test (``--venv`` last would be a venv install and the anchor would
  correctly run), and the ``pip`` stub keeps the install off the operator's
  site-packages.

Anything about the default checkout venv (``${SCRIPT_DIR}/venv``) is a static
read of the script text, never an execution: that venv is a live gateway's
import root on real boxes (A19's fence). All tmp paths are computed at
runtime; no absolute home path is ever a literal in this file.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
INSTALL = REPO / "install.sh"
SWEEP = REPO / "scripts" / "security-sweep.py"
PLUGIN_SRC = REPO / "plugins" / "reticulum"
SRC_DIR = REPO / "src"

LICENSE_URL = "https://reticulum.network/manual/license.html"

# A deterministic, minimal PATH for installer runs: the script's interpreter
# scan (python3.13 → python3 → python3) must not pick up whatever pythons
# the invoking shell happens to export.
BASE_PATH = os.pathsep.join(
    str(Path(p)) for p in ("/usr/local/bin", "/usr/bin", "/bin") if Path(p).is_dir()
)

# Variables this box exports that would change what the installer (or the
# subprocess python doing the config edit) reads.
POISON_PREFIXES = ("RETICULUM_", "HERMES_RETICULUM_", "MESH_GATE", "PIP_")
POISON_KEYS = (
    "HERMES_HOME",
    "HERMES_GATEWAY_ROOT",
    "HERMES_VENV_PATH",
    "PYTHONPATH",
    "VIRTUAL_ENV",
    "PYTHONHOME",
    "XDG_CACHE_HOME",
)


def installer_env(home: Path, path_prefix=(), env_extra=None):
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in POISON_KEYS and not k.startswith(POISON_PREFIXES)
    }
    env["HOME"] = str(home)
    env["PATH"] = os.pathsep.join([*(str(p) for p in path_prefix), BASE_PATH])
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    # Keep pip's HTTP cache out of the temp HOME so the row-7 write guard
    # sees only installer writes.
    env["PIP_CACHE_DIR"] = str(_SESSION_TMP / "pipcache")
    if env_extra:
        env.update(env_extra)
    return env


def run_installer(home: Path, *args, path_prefix=(), env_extra=None, timeout=420, cwd=None):
    env = installer_env(home, path_prefix=path_prefix, env_extra=env_extra)
    return subprocess.run(
        ["bash", str(INSTALL), *[str(a) for a in args]],
        cwd=str(cwd if cwd is not None else REPO),
        env=env,
        text=True,
        capture_output=True,
        timeout=timeout,
    )


def out_of(proc) -> str:
    return proc.stdout + proc.stderr


def _tree_snapshot(root: Path):
    snap = {}
    if not root.is_dir():
        return snap
    for dirpath, dirnames, filenames in os.walk(root):
        for name in dirnames + filenames:
            p = Path(dirpath) / name
            try:
                st = p.lstat()
                snap[str(p.relative_to(root))] = (st.st_mtime_ns, st.st_size)
            except OSError:
                pass
    return snap


def _changed_outside_allow(before, after, allow_prefixes):
    """Paths created/modified/deleted outside the allow-set of row 7."""
    offenders = []
    for rel, val in after.items():
        if before.get(rel) == val:
            continue
        allowed = any(
            rel == p or rel.startswith(p + "/") or p.startswith(rel + "/")
            for p in allow_prefixes
        )
        if not allowed:
            offenders.append(rel)
    for rel in before:
        if rel not in after:
            allowed = any(
                rel == p or rel.startswith(p + "/") or p.startswith(rel + "/")
                for p in allow_prefixes
            )
            if not allowed:
                offenders.append(rel + " (deleted)")
    return sorted(offenders)


def _make_stub(bin_dir: Path, name: str, log: Path):
    """A PATH stub that records its args and succeeds (exit 0)."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    stub = bin_dir / name
    stub.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\nexit 0\n', encoding="utf-8")
    stub.chmod(0o755)
    return stub


def _stub_log(log: Path) -> list[str]:
    if not log.exists():
        return []
    return [ln for ln in log.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _fixture_profile_config() -> str:
    # Empty plugins.enabled: the slow-path config editor (yaml round-trip).
    return "plugins:\n  enabled: []\n"


def _fixture_user_config() -> str:
    return (
        "approvals:\n"
        "  timeout: 300\n"
        "plugins:\n"
        "  enabled:\n"
        "    - unrelated-plugin\n"
    )


# ``installer_env`` needs a session tmp for pip's cache before the fixture
# graph starts. An autouse session fixture binds it from tmp_path_factory on
# every run — the old module-global fallback silently used the system temp
# dir whenever a single test ran alone.
_SESSION_TMP = Path(tempfile.gettempdir())  # always rebound below


@pytest.fixture(scope="session", autouse=True)
def _bind_session_tmp(tmp_path_factory):
    global _SESSION_TMP
    _SESSION_TMP = Path(tmp_path_factory.getbasetemp())


# ─── Shared install fixtures (real runs against temp HOMEs only) ───


@pytest.fixture(scope="module")
def profile_install(tmp_path_factory):
    """Rows 1, 2, 7, 8: one profile-home install with a pre-existing default
    home whose plugins/ dir existed beforehand (the untouched-directory
    assertion then proves something about a directory that existed)."""
    home = tmp_path_factory.mktemp("row1-home")
    default_plugins = home / ".hermes" / "plugins"
    (default_plugins / "reticulum").mkdir(parents=True)
    (default_plugins / "sentinel.txt").write_text("pre-existing\n", encoding="utf-8")
    (default_plugins / "reticulum" / "venv_path.txt").write_text(
        "/stale/pre-existing/root\n", encoding="utf-8"
    )
    target = home / ".hermes" / "profiles" / "p2"
    target.mkdir(parents=True)
    (target / "config.yaml").write_text(_fixture_profile_config(), encoding="utf-8")
    venv = home / "venv"
    before = _tree_snapshot(home)
    ref = home / "find-ref"
    ref.write_text("", encoding="utf-8")
    proc = run_installer(
        home, "--no-service", "--hermes-home", target, "--venv", venv
    )
    after = _tree_snapshot(home)
    return {
        "home": home,
        "target": target,
        "venv": venv,
        "proc": proc,
        "ref": ref,
        "before": before,
        "after": after,
    }


@pytest.fixture(scope="module")
def default_install(tmp_path_factory):
    """Row 4: no flag, no env — the D-2 back-compat run. Also records the
    checkout venv's stat before/after (must not be executed or created)."""
    home = tmp_path_factory.mktemp("row4-home")
    venv = home / "venv"

    def venv_stat():
        try:
            st = (REPO / "venv").lstat()
            return (st.st_mtime_ns, st.st_size)
        except FileNotFoundError:
            return None

    stat_before = venv_stat()
    proc = run_installer(home, "--no-service", "--venv", venv)
    stat_after = venv_stat()
    return {
        "home": home,
        "venv": venv,
        "proc": proc,
        # None on a fresh checkout: the pin then proves the run never
        # CREATED ${SCRIPT_DIR}/venv rather than comparing two Nones.
        "venv_before": stat_before,
        "venv_after": stat_after,
    }


@pytest.fixture(scope="module")
def root_tree(tmp_path_factory):
    """Rows 5/6: a multiplex root built by real install runs, then mutated
    per --check case. Root home + p2 (marker mutated stale) + p3 (plugin dir
    removed) + p4 (marker removed) + a profiles/.deleted tombstone holding a
    deliberately stale marker that --check must never read."""
    home = tmp_path_factory.mktemp("row6-home")
    root = home / ".hermes"
    root.mkdir()
    (root / "profiles").mkdir()
    root_proc = run_installer(
        home, "--no-service", "--hermes-home", root, "--venv", home / "venv"
    )
    installs = {}
    for name in ("p2", "p3", "p4"):
        prof = root / "profiles" / name
        prof.mkdir()
        installs[name] = run_installer(
            home, "--no-service", "--hermes-home", prof, "--venv", home / "venv"
        )
    # Mutate per case.
    gone = home / "gone-venv"  # never created -> stale root
    (root / "profiles" / "p2" / "plugins" / "reticulum" / "venv_path.txt").write_text(
        f"{gone}\n{SRC_DIR}\n", encoding="utf-8"
    )
    (root / "profiles" / "p3" / "plugins" / "reticulum").rename(
        root / "profiles" / "p3-removed-reticulum"
    )
    (root / "profiles" / "p4" / "plugins" / "reticulum" / "venv_path.txt").unlink()
    p5 = root / "profiles" / "p5"
    p5.mkdir()
    installs["p5"] = run_installer(
        home, "--no-service", "--hermes-home", p5, "--venv", home / "venv"
    )
    # A zero-byte marker is a real drift state: the shim reads zero roots and
    # registers nothing, yet every line of it is vacuously "current".
    (p5 / "plugins" / "reticulum" / "venv_path.txt").write_text("", encoding="utf-8")
    tomb = root / "profiles" / ".deleted"
    (tomb / "plugins" / "reticulum").mkdir(parents=True)
    (tomb / "plugins" / "reticulum" / "venv_path.txt").write_text(
        f"{gone}\n{gone}\n", encoding="utf-8"
    )
    plain = home / "plain-dir"
    plain.mkdir()
    return {
        "home": home,
        "root": root,
        "gone": gone,
        "plain": plain,
        "root_proc": root_proc,
        "installs": installs,
    }


# ─── Row tests ───


def test_row01_named_home_gets_plugin_copies_default_home_untouched(profile_install):
    """Row 1: plugin copies land in the named home; the default home's
    pre-existing plugins/ dir is untouched."""
    d = profile_install
    assert d["proc"].returncode == 0, out_of(d["proc"])
    target = d["target"]
    diff = subprocess.run(
        [
            "diff", "-r",
            "--exclude=venv_path.txt",
            "--exclude=__pycache__",
            str(PLUGIN_SRC),
            str(target / "plugins" / "reticulum"),
        ],
        text=True,
        capture_output=True,
    )
    assert diff.returncode == 0, diff.stdout + diff.stderr
    assert (target / "plugins" / "mesh-tool-gate").is_dir()
    marker = (target / "plugins" / "reticulum" / "venv_path.txt").read_text()
    assert marker.splitlines() == [str(d["venv"]), str(SRC_DIR)]
    # Default home untouched: nothing under its plugins/ dir newer than the
    # reference file written just before the run, and the pre-existing
    # sentinel/marker still read their original content.
    found = subprocess.run(
        ["find", str(d["home"] / ".hermes" / "plugins"), "-newer", str(d["ref"])],
        text=True,
        capture_output=True,
    )
    # profiles/ lives under .hermes but NOT under .hermes/plugins — the find
    # root above is the plugins dir itself.
    assert found.stdout.strip() == "", found.stdout
    assert (
        d["home"] / ".hermes" / "plugins" / "sentinel.txt"
    ).read_text() == "pre-existing\n"
    assert (
        d["home"] / ".hermes" / "plugins" / "reticulum" / "venv_path.txt"
    ).read_text() == "/stale/pre-existing/root\n"


def test_row02_named_home_config_yaml_enabled_and_timeout(profile_install):
    """Row 2: the named home's config.yaml parses as YAML with exactly one
    top-level plugins: key, the reticulum plugin enabled, approvals.timeout 900."""
    d = profile_install
    assert d["proc"].returncode == 0, out_of(d["proc"])
    text = (d["target"] / "config.yaml").read_text(encoding="utf-8")
    top = [ln for ln in text.splitlines() if ln.startswith("plugins:")]
    assert len(top) == 1, text
    import yaml

    cfg = yaml.safe_load(text)
    assert sorted(cfg["plugins"]["enabled"]) == ["reticulum"]
    assert cfg["approvals"]["timeout"] == 900


def test_row03_user_config_values_survive_at_value_level(tmp_path_factory):
    """Row 3: an existing approvals.timeout and an unrelated plugin survive
    (value level); no duplicate top-level key; exit 0. Asserted with a system
    python3 that carries PyYAML, falling back to the fixture venv the
    installer just built on hosts that have neither."""
    home = tmp_path_factory.mktemp("row3-home")
    target = home / ".hermes" / "profiles" / "p9"
    target.mkdir(parents=True)
    (target / "config.yaml").write_text(_fixture_user_config(), encoding="utf-8")
    proc = run_installer(
        home, "--no-service", "--hermes-home", target, "--venv", home / "venv"
    )
    assert proc.returncode == 0, out_of(proc)
    cfg_path = target / "config.yaml"
    parse_code = "import json,sys,yaml; print(json.dumps(yaml.safe_load(open(sys.argv[1]))))"
    parsed = None
    for cand in ("/usr/bin/python3", "/usr/local/bin/python3"):
        if not Path(cand).exists():
            continue
        r = subprocess.run(
            [cand, "-c", parse_code, str(cfg_path)], text=True, capture_output=True
        )
        if r.returncode == 0:
            parsed = json.loads(r.stdout)
            break
    if parsed is None:
        # A minimal host (bare Arch) can have system python3 without PyYAML
        # and no /usr/local/bin/python3 at all. Fall back to the fixture
        # venv the installer just built; the value-level assertions stand.
        r = subprocess.run(
            [home / "venv" / "bin" / "python", "-c", parse_code, str(cfg_path)],
            text=True,
            capture_output=True,
        )
        assert r.returncode == 0, f"no interpreter with PyYAML to assert against: {r.stderr}"
        parsed = json.loads(r.stdout)
    assert parsed["approvals"]["timeout"] == 300
    assert set(parsed["plugins"]["enabled"]) == {
        "unrelated-plugin",
        "reticulum",
    }
    text = cfg_path.read_text(encoding="utf-8")
    assert sum(1 for ln in text.splitlines() if ln.startswith("plugins:")) == 1
    assert sum(1 for ln in text.splitlines() if ln.startswith("approvals:")) == 1


def test_row04_no_flag_default_run_back_compat(default_install):
    """Row 4 (D-2): no flag, no env — the same home-scoped file set lands
    under <tmp>/.hermes. The default checkout venv is a static read only."""
    d = default_install
    assert d["proc"].returncode == 0, out_of(d["proc"])
    hermes = d["home"] / ".hermes"
    diff = subprocess.run(
        [
            "diff", "-r",
            "--exclude=venv_path.txt",
            "--exclude=__pycache__",
            str(PLUGIN_SRC),
            str(hermes / "plugins" / "reticulum"),
        ],
        text=True,
        capture_output=True,
    )
    assert diff.returncode == 0, diff.stdout + diff.stderr
    marker = (hermes / "plugins" / "reticulum" / "venv_path.txt").read_text()
    assert marker.splitlines() == [str(d["venv"]), str(SRC_DIR)]
    assert (hermes / "plugins" / "mesh-tool-gate").is_dir()
    text = (hermes / "config.yaml").read_text(encoding="utf-8")
    assert "reticulum" in text and "timeout: 900" in text
    assert "mesh-tool-gate" not in text, "the gate must stay opt-in"
    # Static reads of the VENV_DIR assignment and creation lines — the
    # default venv location stays checkout-scoped. The run pin is two-sided:
    # with a ${SCRIPT_DIR}/venv present it must be byte-identical after;
    # on a fresh checkout (None before) the run must never CREATE it.
    script = INSTALL.read_text(encoding="utf-8")
    assert 'VENV_DIR="${SCRIPT_DIR}/venv"' in script
    assert '"$PYTHON" -m venv "$VENV_DIR"' in script
    if d["venv_before"] is None:
        assert d["venv_after"] is None, (
            "the run created the checkout's default venv on a fresh checkout"
        )
    else:
        assert d["venv_after"] == d["venv_before"], (
            "the run touched the checkout's default venv"
        )


def test_row05_resolution_matrix(root_tree, tmp_path_factory):
    """Row 5: env target wins over default; nonexistent named home refused;
    env-named default created on a fresh box; profiles-container refused;
    a home merely containing profiles/ accepted; flag beats env; trailing
    slash spellings resolve to the same home everywhere."""
    # (a) HERMES_HOME=<tmp>/alt (existing) -> target is alt; no .hermes made.
    home = tmp_path_factory.mktemp("row5-alt-home")
    alt = home / "alt"
    alt.mkdir()
    proc = run_installer(
        home, "--no-service", "--venv", home / "venv",
        env_extra={"HERMES_HOME": str(alt)},
    )
    assert proc.returncode == 0, out_of(proc)
    assert (alt / "plugins" / "reticulum").is_dir()
    assert not (home / ".hermes").exists(), "the default-home mkdir must follow the selected home"

    # (b) HERMES_HOME=${HOME}/.hermes on a fresh box -> created, not refused.
    home2 = tmp_path_factory.mktemp("row5-fresh-home")
    proc2 = run_installer(
        home2, "--no-service", "--venv", home2 / "venv",
        env_extra={"HERMES_HOME": str(home2 / ".hermes")},
    )
    assert proc2.returncode == 0, out_of(proc2)
    assert (home2 / ".hermes" / "plugins" / "reticulum").is_dir()

    # (c) nonexistent named home refused by name, creates nothing.
    home3 = tmp_path_factory.mktemp("row5-refuse-home")
    missing = home3 / "no-such-dir"
    proc3 = run_installer(
        home3, "--no-service", "--hermes-home", missing, "--venv", home3 / "venv"
    )
    assert proc3.returncode != 0
    assert str(missing) in out_of(proc3)
    assert not missing.exists()
    assert not (home3 / "venv").exists(), "refusal must precede any venv/pip work"
    assert not (home3 / ".hermes").exists()

    # (d) a home that merely CONTAINS a profiles/ subdirectory is accepted:
    # the root install of the row6 fixture named <tmp>/.hermes with a
    # pre-existing profiles/ dir.
    assert root_tree["root_proc"].returncode == 0, out_of(root_tree["root_proc"])
    assert (root_tree["root"] / "plugins" / "reticulum").is_dir()

    # (e) --hermes-home <root>/profiles under a Hermes root is refused by name.
    proc4 = run_installer(
        home3, "--no-service", "--hermes-home", root_tree["root"] / "profiles",
        "--venv", home3 / "venv2",
    )
    assert proc4.returncode != 0
    # Pin the refusal by its reason, not by the substring "profiles" — that
    # word appears in ordinary install chatter and would survive a wrong
    # refusal (or a plain nonexistent-path error).
    assert "profiles container" in out_of(proc4)

    # (f) flag beats env: both named, both existing -> the flag home installed.
    home5 = tmp_path_factory.mktemp("row5-precedence-home")
    flag_home = home5 / "flag-home"
    env_home = home5 / "env-home"
    flag_home.mkdir(parents=True)
    env_home.mkdir(parents=True)
    proc5 = run_installer(
        home5, "--no-service", "--hermes-home", flag_home, "--venv", home5 / "venv",
        env_extra={"HERMES_HOME": str(env_home)},
    )
    assert proc5.returncode == 0, out_of(proc5)
    assert (flag_home / "plugins" / "reticulum").is_dir()
    assert (flag_home / "config.yaml").is_file()
    assert not (env_home / "plugins").exists()

    # (g) spelling normalization: HERMES_HOME=<alt>/ (what tab completion
    # appends) is the same home; it must resolve, install, and ECHO as one
    # normalized spelling.
    home6 = tmp_path_factory.mktemp("row5-slash-home")
    alt6 = home6 / "alt6"
    alt6.mkdir()
    proc6 = run_installer(
        home6, "--no-service", "--venv", home6 / "venv",
        env_extra={"HERMES_HOME": f"{alt6}/"},
    )
    assert proc6.returncode == 0, out_of(proc6)
    assert (alt6 / "plugins" / "reticulum").is_dir()
    assert not (home6 / ".hermes").exists()
    assert f"Hermes home (named): {alt6}\n" in proc6.stdout, (
        "the echo must name the resolved (normalized) home"
    )
    assert f"{alt6}/\n" not in proc6.stdout


def test_row06_check_drift_report(root_tree):
    """Row 6 (D-4): read-only drift report — stale roots nonzero, broken
    install nonzero, not-installed informational, HERMES_HOME as ROOT default,
    bad ROOTs nonzero, --hermes-home combination refused, three limitations
    printed, tombstone silent."""
    d = root_tree
    assert all(p.returncode == 0 for p in d["installs"].values())
    before = _tree_snapshot(d["home"])

    check = run_installer(d["home"], "--check", d["root"])
    out = out_of(check)
    assert check.returncode != 0
    p2 = d["root"] / "profiles" / "p2"
    assert str(p2) in out and str(d["gone"]) in out
    p3 = d["root"] / "profiles" / "p3"
    assert str(p3) in out and "not installed" in out
    p4 = d["root"] / "profiles" / "p4"
    assert str(p4) in out and "broken install" in out
    p5 = d["root"] / "profiles" / "p5"
    assert str(p5) in out and "empty venv_path.txt" in out
    assert ".deleted" not in out, "tombstone must produce no output line"
    # All three stated limitations.
    assert "outside this ROOT" in out
    assert "HERMES_RETICULUM_VENV" in out
    assert "mesh-tool-gate" in out and "reads green" in out
    # --check branches out before the A19 license notice.
    assert LICENSE_URL not in out
    # Read-only: nothing written anywhere in the tree.
    after = _tree_snapshot(d["home"])
    assert before == after

    # HERMES_HOME set, no ROOT argument -> scans that root.
    check2 = run_installer(d["home"], "--check", env_extra={"HERMES_HOME": str(d["root"])})
    assert check2.returncode != 0
    assert str(p2) in out_of(check2)

    # Nonexistent ROOT exits nonzero naming it.
    check3 = run_installer(d["home"], "--check", d["home"] / "no-such-root")
    assert check3.returncode != 0
    assert "no-such-root" in out_of(check3)

    # Existing ROOT failing the root predicate -> "not a Hermes root", nonzero.
    check4 = run_installer(d["home"], "--check", d["plain"])
    assert check4.returncode != 0
    assert "not a Hermes root" in out_of(check4)

    # --check --hermes-home <anything> refused by name.
    check5 = run_installer(d["home"], "--check", "--hermes-home", d["root"])
    assert check5.returncode != 0
    combo = out_of(check5)
    assert "--check" in combo and "--hermes-home" in combo

    # Remediation for a drifted home is a separate install run naming it,
    # and then the home reads green again (mutation first, then re-check).
    fix = run_installer(
        d["home"], "--no-service", "--hermes-home", p2, "--venv", d["home"] / "venv"
    )
    assert fix.returncode == 0, out_of(fix)
    recheck = run_installer(d["home"], "--check", d["root"])
    # p2 is green now; the exit stays nonzero on p4's missing marker and
    # p5's empty one — the code is part of the contract, not a suggestion.
    assert recheck.returncode != 0
    recheck_out = out_of(recheck)
    # A31/D6: --check now prints a path line for every installed home, so
    # "p2 absent from the output" is no longer the green signal. The stale
    # marker line is: p2 reads [enabled] and carries no stale-root report.
    assert f"{p2}: " in recheck_out
    assert f"stale marker root in {p2}" not in recheck_out


def test_row06b_never_installed_profile_reported_on_green_tree(tmp_path_factory):
    """Row 6(b), isolated: on an otherwise-green tree a profile home that was
    never installed must print the informational line (silence read as
    'nothing to see') without failing the exit code."""
    home = tmp_path_factory.mktemp("row6b-home")
    stubs = home / "stubs"
    log = home / "pip.log"
    _make_stub(stubs, "pip", log)
    proc = run_installer(home, "--global", "--no-service", path_prefix=(stubs,))
    assert proc.returncode == 0, out_of(proc)
    (home / ".hermes" / "profiles" / "never").mkdir(parents=True)
    check = run_installer(home, "--check", home / ".hermes")
    assert check.returncode == 0, out_of(check)
    assert "adapter not installed" in out_of(check)
    assert "profiles/never" in out_of(check)


def test_row07_write_allow_set_guard(profile_install):
    """Row 7: every write lands inside selected home ∪ $SCRIPT_DIR ∪ the
    explicit --venv ∪ ${HOME}/.reticulum ∪ ${HOME}/.lxmf/storage. A stray
    write into the default home during a profile install must fail here."""
    d = profile_install
    assert d["proc"].returncode == 0, out_of(d["proc"])
    allow = [
        ".hermes/profiles/p2",  # selected home
        "venv",                 # explicit --venv target
        ".reticulum",
        ".lxmf",
        "find-ref",             # this test's own reference file
    ]
    offenders = _changed_outside_allow(d["before"], d["after"], allow)
    assert not offenders, f"installer wrote outside the allow-set: {offenders}"


def test_row08_next_steps_names_selected_home(profile_install):
    """Row 8: next-steps names the selected home's .env, not ~/.hermes/.env."""
    d = profile_install
    out = d["proc"].stdout
    assert f"{d['target']}/.env" in out, out
    assert "~/.hermes/.env" not in out


def test_row09_pii_sweep_and_no_literal_home_paths():
    """Row 9: the sweep is clean over the changed files, and the script adds
    no literal absolute home path."""
    r = subprocess.run(
        [sys.executable, str(SWEEP), "install.sh", "tests/test_install_sh.py"],
        cwd=str(REPO),
        text=True,
        capture_output=True,
    )
    assert r.returncode == 0, out_of(r)
    script = INSTALL.read_text(encoding="utf-8")
    assert "/home/" not in script
    assert "/Users/" not in script


def test_row10_service_writes_no_unit_and_the_shim_is_the_entry_point(tmp_path_factory):
    """Row 10 (D-6 when A21 landed; retired by A30).

    A30 archived the standalone bridge together with the systemd unit this
    row used to pin: there is no unit left to render and no service step to
    skip, so ``--service`` is accepted, writes nothing under
    ``.config/systemd`` and never calls ``systemctl`` for any home (the
    resolved-default-vs-profile rule has no subject now). What replaced the
    unit is the one-sentence shim, so this row asserts that instead: the
    console script's entry point is the shim module, not the archived
    bridge's CLI.
    """
    home = tmp_path_factory.mktemp("row10-home")
    stubs = home / "stubs"
    log = home / "systemctl.log"
    _make_stub(stubs, "systemctl", log)
    target = home / ".hermes" / "profiles" / "p2"
    target.mkdir(parents=True)

    for label, hermes_home, venv in (
        ("profile home", target, home / "venv"),
        ("resolved default", home / ".hermes", home / "venv2"),
    ):
        proc = run_installer(
            home, "--service", "--hermes-home", hermes_home, "--venv", venv,
            path_prefix=(stubs,),
        )
        assert proc.returncode == 0, (label, out_of(proc))
        assert _stub_log(log) == [], f"{label}: systemctl invoked with no unit to install"
        assert not (home / ".config" / "systemd").exists(), label
        assert "bridge service is archived" in out_of(proc), (label, out_of(proc))

    # The command that used to start the bridge is now the shim's entry point.
    pyproject = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    assert 'hermes-reticulum = "hermes_reticulum.cli:main"' in pyproject


def test_row11_docs_generalised_to_the_selected_home():
    """Row 11 (D-7): profile section, generalised default-home references,
    README:118 disambiguated, caution leads with the venv mutation and the
    restart second, no stronger peer-visible claims."""
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    quick = (REPO / "QUICKSTART.md").read_text(encoding="utf-8")
    skill = (REPO / "docs" / "skills" / "updating-the-adapter.md").read_text(
        encoding="utf-8"
    )
    # Profile sections exist and show the flag.
    assert "--hermes-home" in readme and "--check" in readme
    assert "--hermes-home" in quick and "--check" in quick
    assert "installing into a profile" in readme.lower()
    assert "installing into a profile" in quick.lower()
    # The skill no longer names only the default home's plugin dir, and
    # points at --check for finding installed homes.
    assert "~/.hermes/plugins" not in skill
    assert "--check" in skill
    assert "home you installed into" in skill
    # QUICKSTART's remedy names the home; :42 generalised.
    assert "naming the home" in quick or "--hermes-home" in quick.split("Common issues")[1]
    assert "default home" in quick
    # README:118 disambiguated (root vs one profile's home).
    assert "one profile's home" in readme
    # Caution: mutation first, restart second, outside live turns.
    assert "rewrites the venv" in readme and "outside live turns" in readme
    assert readme.index("rewrites the venv") < readme.index("ends the live session")


def test_row12_global_marker_lists_only_used_roots(tmp_path_factory):
    """Row 12: --global (no --venv, stub pip) writes a marker with no venv
    line; --check on that home reads green; no mode other than venv can put
    a venv root in the marker."""
    home = tmp_path_factory.mktemp("row12-home")
    stubs = home / "stubs"
    log = home / "pip.log"
    _make_stub(stubs, "pip", log)
    proc = run_installer(home, "--global", "--no-service", path_prefix=(stubs,))
    assert proc.returncode == 0, out_of(proc)
    calls = _stub_log(log)
    assert any("--break-system-packages" in c for c in calls), calls
    marker = (home / ".hermes" / "plugins" / "reticulum" / "venv_path.txt")
    lines = marker.read_text(encoding="utf-8").splitlines()
    assert lines == [str(SRC_DIR)], lines
    check = run_installer(home, "--check", home / ".hermes")
    assert check.returncode == 0, out_of(check)
    # Static: the marker write is INSTALL_MODE-conditioned, not path-existence
    # conditioned (the default ${SCRIPT_DIR}/venv exists on boxes that ever
    # took a default install).
    script = INSTALL.read_text(encoding="utf-8")
    block = script.split("# Two roots", 1)[1].split("venv_path.txt", 1)[0]
    assert 'INSTALL_MODE" == "venv"' in block
    assert " -d " not in block and " -e " not in block, (
        "marker roots must not be conditioned on path existence"
    )


def test_row13_help_and_usage_list_new_flags():
    """Row 13: --help and the usage banner both list --hermes-home --check."""
    # HOME=/tmp is deliberate and exempt: --help exits before the resolution
    # block, writes nothing under HOME, and names no real home from a test.
    proc = run_installer(Path("/tmp"), "--help")
    assert proc.returncode == 0, out_of(proc)
    out = out_of(proc)
    assert "--hermes-home" in out and "--check" in out
    head = "\n".join(INSTALL.read_text(encoding="utf-8").splitlines()[:25])
    assert "--hermes-home" in head and "--check" in head


# ─── Card A34: a relative --venv is anchored; relative marker roots are drift ───


def _real(path: Path) -> Path:
    return Path(os.path.realpath(path))


def _no_rns_interpreter() -> list[str]:
    """Argv prefix for an interpreter that does not already carry RNS.

    A34 row (b): the repo venv has rns 1.6.1 and an editable install, so
    ``sys.executable`` is green at the base and proves nothing. If the system
    python carries RNS too, ``-S`` keeps site-packages out of the start path
    so only the shim's marker roots can make it importable.
    """
    for cand in ("/usr/bin/python3", "/usr/local/bin/python3"):
        if not Path(cand).exists():
            continue
        bare = subprocess.run([cand, "-c", "import RNS"], capture_output=True)
        if bare.returncode != 0:
            return [cand]
        no_site = subprocess.run([cand, "-S", "-c", "import RNS"], capture_output=True)
        if no_site.returncode != 0:
            return [cand, "-S"]
    pytest.skip("no system python3 without RNS")
    raise AssertionError("unreachable")


def _repo_venv_stat():
    try:
        st = (REPO / "venv").lstat()
        return (st.st_mtime_ns, st.st_size)
    except FileNotFoundError:
        return None


@pytest.fixture(scope="module")
def relative_install(tmp_path_factory):
    """Rows (a)-(c): one install from a temp cwd with ``--venv venv``."""
    base = tmp_path_factory.mktemp("a34-relative")
    home = base / "home"
    home.mkdir()
    box = base / "box"
    box.mkdir()
    creator = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable
    create = subprocess.run(
        [creator, "-m", "venv", str(box / "venv")],
        text=True,
        capture_output=True,
    )
    assert create.returncode == 0, create.stdout + create.stderr
    before = _repo_venv_stat()
    proc = run_installer(
        home, "--no-service", "--hermes-home", home, "--venv", "venv", cwd=box
    )
    return {
        "base": base,
        "home": home,
        "box": box,
        "proc": proc,
        "venv_before": before,
        "venv_after": _repo_venv_stat(),
    }


_IMPORT_PROBE = """
import importlib.util
import os
import sys

shim, venv = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location("reticulum_plugin", shim)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

import hermes_reticulum  # noqa: E402
import RNS  # noqa: E402

rns_file = os.path.realpath(RNS.__file__)
venv_real = os.path.realpath(venv)
assert rns_file.startswith(venv_real + os.sep), (rns_file, venv_real)
print(os.path.realpath(hermes_reticulum.__file__))
"""


def test_a34_row_a_relative_venv_marker_is_absolute(relative_install):
    """Row (a): marker line 1 is the resolved temp venv, line 2 the checkout
    src; the checkout's own venv is never created or touched."""
    d = relative_install
    assert d["proc"].returncode == 0, out_of(d["proc"])
    marker = d["home"] / "plugins" / "reticulum" / "venv_path.txt"
    lines = marker.read_text(encoding="utf-8").splitlines()
    assert lines == [str(_real(d["box"] / "venv")), str(SRC_DIR)], lines
    assert Path(lines[0]).is_dir()
    if d["venv_before"] is None:
        assert d["venv_after"] is None, "the run created the checkout's venv"
    else:
        assert d["venv_after"] == d["venv_before"], "the run touched the checkout's venv"


def test_a34_row_b_shim_imports_adapter_and_rns_from_any_cwd(relative_install, tmp_path):
    """Row (b): from cwd ``/``, under an interpreter without RNS, the copied
    shim imports ``hermes_reticulum`` and RNS resolves inside the temp venv."""
    d = relative_install
    assert d["proc"].returncode == 0, out_of(d["proc"])
    script = tmp_path / "a34-import-probe.py"
    script.write_text(_IMPORT_PROBE, encoding="utf-8")
    shim = d["home"] / "plugins" / "reticulum" / "__init__.py"
    proc = subprocess.run(
        [*_no_rns_interpreter(), str(script), str(shim), str(d["box"] / "venv")],
        cwd="/",
        env=installer_env(d["home"]),
        text=True,
        capture_output=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.strip().startswith(str(REPO)), proc.stdout


def test_a34_row_c_check_is_cwd_independent(relative_install):
    """Row (c): --check prints the same home line and exits 0 from the
    checkout root and from /tmp."""
    d = relative_install
    assert d["proc"].returncode == 0, out_of(d["proc"])
    runs = [
        run_installer(d["home"], "--check", d["home"], cwd=REPO),
        run_installer(d["home"], "--check", d["home"], cwd="/tmp"),
    ]
    for proc in runs:
        assert proc.returncode == 0, out_of(proc)
    prefix = f"  {d['home']}: "
    lines = [[ln for ln in p.stdout.splitlines() if ln.startswith(prefix)] for p in runs]
    assert lines[0], runs[0].stdout
    assert lines[0] == lines[1], (lines[0], lines[1])


def test_a34_row_d_relative_marker_root_is_drift(tmp_path_factory):
    """Row (d): a marker line `venv` is drift even from a cwd that has one;
    the absolute twin is green."""
    base = tmp_path_factory.mktemp("a34-drift")
    root = base / ".hermes"
    plugin = root / "plugins" / "reticulum"
    plugin.mkdir(parents=True)
    (root / "config.yaml").write_text(
        "plugins:\n  enabled: [reticulum]\n", encoding="utf-8"
    )
    marker = plugin / "venv_path.txt"
    marker.write_text("venv\n", encoding="utf-8")
    # The checker's cwd holds a real `venv`: at the base the relative line
    # reads green here, which is the defect the row pins.
    box = base / "box"
    (box / "venv").mkdir(parents=True)
    rel = run_installer(base, "--check", root, cwd=box)
    assert rel.returncode != 0, out_of(rel)
    assert f"relative marker root in {marker}: venv" in out_of(rel)
    marker.write_text(f"{SRC_DIR}\n", encoding="utf-8")
    absolute = run_installer(base, "--check", root, cwd=box)
    assert absolute.returncode == 0, out_of(absolute)


def test_a34_row_e_missing_parent_directories_are_created(tmp_path_factory):
    """Row (e): `fresh-venv` and `nested/fresh/venv` with absent parents are
    created and the marker's first line is absolute and exists; a `../`
    parent resolves the same way."""
    base = tmp_path_factory.mktemp("a34-create")
    box = base / "box"
    box.mkdir()
    for i, target in enumerate(("fresh-venv", "nested/fresh/venv", "../sibling/venv")):
        home = base / f"home{i}"
        home.mkdir()
        assert not (box / target).exists(), target
        proc = run_installer(
            home, "--no-service", "--hermes-home", home, "--venv", target, cwd=box
        )
        assert proc.returncode == 0, out_of(proc)
        marker = home / "plugins" / "reticulum" / "venv_path.txt"
        first = marker.read_text(encoding="utf-8").splitlines()[0]
        assert Path(first).is_absolute(), first
        assert Path(first) == _real(box / target), first
        assert Path(first).is_dir()


def test_a34_row_f_help_and_changelog():
    """Row (f): --help drops the ./venv default and states the resolution;
    CHANGELOG carries the Unreleased entry."""
    proc = run_installer(Path("/tmp"), "--help")
    assert proc.returncode == 0, out_of(proc)
    out = out_of(proc)
    assert "./venv" not in out
    assert "$SCRIPT_DIR/venv" in out
    assert "relative" in out.lower() and "current directory" in out.lower()
    unreleased = (
        (REPO / "CHANGELOG.md")
        .read_text(encoding="utf-8")
        .split("## [Unreleased]", 1)[1]
        .split("## [", 1)[0]
    )
    assert "_Nothing yet._" not in unreleased
    assert "relative `--venv`" in unreleased


def test_a34_check_does_not_create_a_relative_venv_parent(tmp_path_factory):
    """The anchor is on the install path: a --check run with a relative
    --venv writes nothing (A21/D-4 read-only contract)."""
    base = tmp_path_factory.mktemp("a34-check-ro")
    root = base / ".hermes"
    plugin = root / "plugins" / "reticulum"
    plugin.mkdir(parents=True)
    (root / "config.yaml").write_text(
        "plugins:\n  enabled: [reticulum]\n", encoding="utf-8"
    )
    (plugin / "venv_path.txt").write_text(f"{SRC_DIR}\n", encoding="utf-8")
    box = base / "box"
    box.mkdir()
    proc = run_installer(base, "--check", root, "--venv", "nested/nope", cwd=box)
    assert proc.returncode == 0, out_of(proc)
    assert not (box / "nested").exists(), "a check created a venv parent"


def test_a34_guard_refused_install_leaves_no_relative_venv_parent(tmp_path_factory):
    """A36 row 1: an absent named home is refused before the relative
    ``--venv`` parent is created — the anchor sits after the refusals."""
    base = tmp_path_factory.mktemp("a34-refused")
    box = base / "box"
    box.mkdir()
    home = base / "home"
    home.mkdir()
    absent = base / "absent"
    proc = run_installer(
        home, "--no-service", "--hermes-home", absent, "--venv", "rel/sub/venv", cwd=box
    )
    out = out_of(proc)
    assert proc.returncode != 0, out
    assert f'✗ Refusing: Hermes home "{absent}" does not exist' in out, out
    assert not (box / "rel").exists(), "the anchor created a parent before the refusal"


def test_a34_guard_global_mode_leaves_no_relative_venv_parent(tmp_path_factory):
    """A36 row 2: ``--venv rel/venv --global`` (``--global`` last, so
    INSTALL_MODE=global) creates no parent for a path the marker never
    carries; the marker's only line is the checkout ``src``."""
    home = tmp_path_factory.mktemp("a34-global-home")
    stubs = home / "stubs"
    log = home / "pip.log"
    _make_stub(stubs, "pip", log)
    base = tmp_path_factory.mktemp("a34-global")
    box = base / "box"
    box.mkdir()
    proc = run_installer(
        home,
        "--no-service",
        "--venv",
        "rel/venv",
        "--global",
        path_prefix=(stubs,),
        cwd=box,
    )
    assert proc.returncode == 0, out_of(proc)
    assert not (box / "rel").exists(), "global mode created a --venv parent"
    marker = home / ".hermes" / "plugins" / "reticulum" / "venv_path.txt"
    lines = marker.read_text(encoding="utf-8").splitlines()
    assert lines == [str(SRC_DIR)], lines
    calls = _stub_log(log)
    assert any("--break-system-packages" in c for c in calls), calls


# ─── Card A35: tombstoned profile homes are dead ───────────────────────────


def _a35_configure(home: Path, name: str, storage: Path | None = None) -> Path:
    """A live, fully configured home: plugin dir, marker, listing, display."""
    (home / "plugins" / "reticulum").mkdir(parents=True, exist_ok=True)
    (home / "config.yaml").write_text(
        "plugins:\n  enabled:\n    - reticulum\n", encoding="utf-8"
    )
    (home / ".env").write_text(
        f"RETICULUM_STORAGE_PATH={storage or (home / 'own-storage')}\n"
        f"RETICULUM_DISPLAY_NAME={name} Agent\n",
        encoding="utf-8",
    )
    (home / "plugins" / "reticulum" / "venv_path.txt").write_text(
        f"{SRC_DIR}\n", encoding="utf-8"
    )
    return home


def _a35_tombstone(root: Path, name: str) -> Path:
    """Hermes' tombstone is a FILE at profiles/.deleted/<name>."""
    tomb = root / "profiles" / ".deleted"
    tomb.mkdir(parents=True, exist_ok=True)
    record = tomb / name
    record.write_text("incomplete\n", encoding="utf-8")
    return record


def _a35_fixture(home: Path):
    """p2 live/set up; p3 tombstoned and fully configured; p4 tombstoned and
    never configured (no config.yaml, no plugins/reticulum/)."""
    root = home / ".hermes"
    root.mkdir(parents=True)
    _a35_configure(root, "Root")
    p2 = _a35_configure(root / "profiles" / "p2", "p2")
    p3 = _a35_configure(root / "profiles" / "p3", "p3")
    p4 = root / "profiles" / "p4"
    p4.mkdir(parents=True)
    _a35_tombstone(root, "p3")
    _a35_tombstone(root, "p4")
    return root, p2, p3, p4


def _a35_bytes(root: Path) -> dict:
    snap = {}
    for path in sorted(root.rglob("*")):
        rel = str(path.relative_to(root))
        snap[rel] = b"<dir>" if path.is_dir() else path.read_bytes()
    return snap


def _a35_lines(out: str, home: Path) -> list[str]:
    return [ln for ln in out.splitlines() if ln.startswith(f"  {home}: ")]


def test_a35_row2_check_names_both_tombstones_and_exits_nonzero(tmp_path):
    """Acceptance 2: p3's enabled tombstone is ✗ and fails the run; p4's
    unconfigured tombstone is the ○ liveness line, not `adapter not
    installed`; a tombstone-free tree exits 0 with the same p2 line."""
    home = tmp_path / "home"
    home.mkdir()
    root, p2, p3, p4 = _a35_fixture(home)
    before = _a35_bytes(root)

    proc = run_installer(home, "--check", root)
    out = out_of(proc)
    assert proc.returncode != 0, out
    assert f"✗ deleted profile (tombstoned): {p3}" in out, out
    assert f"○ deleted profile (tombstoned): {p4}" in out, out
    assert "hermes profile delete p3" in out and "hermes profile rename p3 <new-name>" in out
    assert "hermes profile delete p4" in out and "hermes profile rename p4 <new-name>" in out
    # No storage path and no listing for either tombstoned home.
    assert not _a35_lines(out, p3), out
    assert not _a35_lines(out, p4), out
    # The live home is unchanged.
    p2_lines = _a35_lines(out, p2)
    assert p2_lines and "[enabled]" in p2_lines[0], out
    # The profiles/.deleted container itself is not an installed-home row.
    assert f"{root}/profiles/.deleted:" not in out, out
    assert _a35_bytes(root) == before, "--check wrote into the scanned tree"

    # Same tree, tombstones removed: exit 0 and the identical p2 line.
    (root / "profiles" / ".deleted" / "p3").unlink()
    (root / "profiles" / ".deleted" / "p4").unlink()
    clean = run_installer(home, "--check", root)
    clean_out = out_of(clean)
    assert clean.returncode == 0, clean_out
    assert "deleted profile" not in clean_out, clean_out
    assert _a35_lines(clean_out, p2) == p2_lines, clean_out


def test_a35_row3_informational_tombstone_exits_zero(tmp_path):
    """Acceptance 3: a root whose only tombstone is disabled/absent exits 0
    and shows ○, with no ✗ anywhere in the run."""
    home = tmp_path / "home"
    home.mkdir()
    root = home / ".hermes"
    root.mkdir(parents=True)
    _a35_configure(root, "Root")
    p2 = _a35_configure(root / "profiles" / "p2", "p2")
    p4 = root / "profiles" / "p4"
    p4.mkdir(parents=True)
    _a35_tombstone(root, "p4")

    proc = run_installer(home, "--check", root)
    out = out_of(proc)
    assert proc.returncode == 0, out
    assert f"○ deleted profile (tombstoned): {p4}" in out, out
    assert "✗ deleted profile (tombstoned)" not in out, out
    assert "✗" not in out, out
    assert _a35_lines(out, p2), out

    # Presence is the signal: a directory at .deleted/<name> counts too.
    p5 = root / "profiles" / "p5"
    p5.mkdir()
    (root / "profiles" / ".deleted" / "p5").mkdir()
    dir_run = run_installer(home, "--check", root)
    dir_out = out_of(dir_run)
    assert dir_run.returncode == 0, dir_out
    assert f"○ deleted profile (tombstoned): {p5}" in dir_out, dir_out
    assert not _a35_lines(dir_out, p5), dir_out


def test_a35_row4_check_home_as_root_takes_the_liveness_branch(tmp_path):
    """Acceptance 4: `--check <root>/profiles/p3` prints the same error and
    exits nonzero, with no storage path and no `adapter not installed`. A
    relative marker root stays unread: liveness returns before the loop."""
    home = tmp_path / "home"
    home.mkdir()
    root, _p2, p3, _p4 = _a35_fixture(home)
    (p3 / "plugins" / "reticulum" / "venv_path.txt").write_text(
        "venv\n", encoding="utf-8"
    )

    proc = run_installer(home, "--check", p3)
    out = out_of(proc)
    assert proc.returncode != 0, out
    assert f"✗ deleted profile (tombstoned): {p3}" in out, out
    assert "hermes profile delete p3" in out, out
    assert "hermes profile rename p3 <new-name>" in out, out
    assert not _a35_lines(out, p3), out
    assert "adapter not installed" not in out, out
    assert "relative marker root" not in out, out

    # An identity-less delete-incomplete shell (directory + tombstone, no
    # config/.env/state) is still a root for the liveness branch; `--check`
    # must not call it "not a Hermes root".
    shell = root / "profiles" / "p5"
    shell.mkdir()
    _a35_tombstone(root, "p5")
    shell_run = run_installer(home, "--check", shell)
    shell_out = out_of(shell_run)
    assert shell_run.returncode == 0, shell_out
    assert f"○ deleted profile (tombstoned): {shell}" in shell_out, shell_out
    assert "not a Hermes root" not in shell_out, shell_out


def test_a35_row5_explicit_install_refuses_both_write_paths(tmp_path):
    """Acceptance 5: --hermes-home and --enable-mesh both exit 1 before any
    write; the home tree is byte-identical and the message names the two
    recovery commands."""
    home = tmp_path / "home"
    home.mkdir()
    root, _p2, p3, _p4 = _a35_fixture(home)
    before = _a35_bytes(home)

    cases = (
        ("plain", ("--hermes-home", p3, "--venv", home / "venv")),
        (
            "enable-mesh",
            (
                "--hermes-home",
                p3,
                "--enable-mesh",
                "--announce-name",
                "P3 Node",
                "--venv",
                home / "venv2",
            ),
        ),
    )
    for label, args in cases:
        proc = run_installer(home, "--no-service", *args)
        out = out_of(proc)
        assert proc.returncode == 1, (label, out)
        assert "deleted profile (tombstoned)" in out, (label, out)
        assert "hermes profile delete p3" in out, (label, out)
        assert "hermes profile rename p3 <new-name>" in out, (label, out)
    assert not (home / "venv").exists() and not (home / "venv2").exists(), (
        "a refusal created the venv before it stopped"
    )
    assert _a35_bytes(home) == before, "a refusal wrote into the temp home"


def test_a35_row6_removed_tombstone_reads_live_and_create_still_refuses(tmp_path):
    """Acceptance 6 (no-regression guard, green at both ends): after the
    tombstone file is removed by hand the same --check run classifies p3 as
    live; the Hermes CLI still refuses `profile create p3` while the
    directory exists (skipped when the CLI is not on PATH)."""
    home = tmp_path / "home"
    home.mkdir()
    root, _p2, p3, _p4 = _a35_fixture(home)

    # A read before the change warms nothing: each run is a fresh process.
    run_installer(home, "--check", root)
    (root / "profiles" / ".deleted" / "p3").unlink()

    proc = run_installer(home, "--check", root)
    out = out_of(proc)
    assert proc.returncode == 0, out
    assert f"deleted profile (tombstoned): {p3}" not in out, out
    p3_lines = _a35_lines(out, p3)
    assert p3_lines and "[enabled]" in p3_lines[0], out

    hermes = shutil.which("hermes")
    if hermes:
        env = installer_env(home, env_extra={"HERMES_HOME": str(root)})
        created = subprocess.run(
            [hermes, "profile", "create", "p3"],
            env=env,
            text=True,
            capture_output=True,
            timeout=300,
        )
        created_out = out_of(created)
        assert created.returncode != 0, created_out
        assert "already exists" in created_out, created_out


def test_a35_row7_docs_name_create_and_the_finish_delete_recovery():
    """Acceptance 7: both operator docs name `hermes profile create` before
    the per-profile install, README lists liveness first among four facts,
    names the `deleted profile (not offered)` outcome and carries the
    finish-delete/rename sentence."""
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    quick = (REPO / "QUICKSTART.md").read_text(encoding="utf-8")

    profile_section = readme.split("### Installing into a profile", 1)[1].split(
        "### More than one profile on one machine", 1
    )[0]
    multi_section = readme.split("### More than one profile on one machine", 1)[1].split(
        "\n## ", 1
    )[0]
    quick_section = quick.split("### Installing into a profile", 1)[1].split(
        "### More than one profile", 1
    )[0]
    for section in (profile_section, multi_section, quick_section):
        assert "hermes profile create p2" in section, section[:400]
        assert section.index("hermes profile create p2") < section.index(
            "install.sh --hermes-home"
        ), "create must precede the per-profile install"

    assert "four separate facts" in readme
    assert readme.index("four separate facts") < readme.index(
        "the plugin directory (`plugins/reticulum/`"
    )
    assert "deleted profile (not offered)" in readme
    assert "hermes profile delete <name>" in readme
    assert "hermes profile rename <name> <new-name>" in readme


def test_a35_row8_changelog_unreleased_entry():
    """Acceptance 8: CHANGELOG's Unreleased section records the exit-code and
    install-refusal change."""
    unreleased = (
        (REPO / "CHANGELOG.md")
        .read_text(encoding="utf-8")
        .split("## [Unreleased]", 1)[1]
        .split("## [", 1)[0]
    )
    assert "deleted profile (tombstoned)" in unreleased, unreleased
    assert "deleted profile (not offered)" in unreleased, unreleased
    assert "finish-delete/rename" in unreleased, unreleased


# ─── Card A38: venv interpreter selection and shim mismatch guard ───


def _a38_canonical(path: Path) -> Path:
    return Path(os.path.realpath(os.path.dirname(str(path)))) / Path(path).name


def _a38_write_script(path: Path, text: str, mode: int = 0o755) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)
    return path


def _a38_interpreter(
    path: Path,
    *,
    version: str | None = None,
    without_pip_venv: bool = False,
    real: str | None = None,
) -> Path:
    """A tiny shell interpreter that delegates to a real Python.

    ``--version`` can report a chosen version; ``-m venv`` can ask the real
    Python for a no-pip venv so a pip stub on PATH keeps the row fast.
    """
    real_path = real or sys.executable
    lines = ["#!/bin/sh"]
    if version is not None:
        lines += [
            'if [ "$1" = "--version" ] || [ "$1" = "-V" ]; then',
            f"    echo 'Python {version}'",
            "    exit 0",
            "fi",
        ]
    if without_pip_venv:
        lines += [
            'if [ "$1" = "-m" ] && [ "$2" = "venv" ]; then',
            "    shift 2",
            f"    exec '{real_path}' -m venv --without-pip \"$@\"",
            "fi",
        ]
    lines.append(f"exec '{real_path}' \"$@\"")
    return _a38_write_script(path, "\n".join(lines) + "\n")


def test_a38_row1_python_absolute_bare_name_and_space_path(tmp_path):
    """Row 1: --python absolute path, bare PATH name and spaced path select
    that interpreter, print its resolved absolute path and version, and the
    marker is written as today."""
    real = sys.executable
    version_proc = subprocess.run([real, "--version"], text=True, capture_output=True)
    assert version_proc.returncode == 0
    match = re.search(r"Python (\d+)\.(\d+)", version_proc.stdout + version_proc.stderr)
    assert match
    major_minor = f"{match.group(1)}.{match.group(2)}"

    cases = []

    base_abs = tmp_path / "abs"
    home_abs = base_abs / "home"
    home_abs.mkdir(parents=True)
    box_abs = base_abs / "box"
    box_abs.mkdir()
    interp_abs = _a38_interpreter(
        base_abs / "custom" / "python-a38", without_pip_venv=True
    )
    cases.append(
        ("absolute", home_abs, box_abs, str(interp_abs), interp_abs, ())
    )

    base_bare = tmp_path / "bare"
    home_bare = base_bare / "home"
    home_bare.mkdir(parents=True)
    box_bare = base_bare / "box"
    box_bare.mkdir()
    bins = base_bare / "bin"
    interp_bare = _a38_interpreter(bins / "a38-bare-py", without_pip_venv=True)
    cases.append(("bare name", home_bare, box_bare, "a38-bare-py", interp_bare, (bins,)))

    base_space = tmp_path / "space"
    home_space = base_space / "home"
    home_space.mkdir(parents=True)
    box_space = base_space / "box"
    box_space.mkdir()
    interp_space = _a38_interpreter(
        base_space / "dir with spaces" / "my python", without_pip_venv=True
    )
    cases.append(
        ("spaces", home_space, box_space, str(interp_space), interp_space, ())
    )

    for label, home, box, value, interp, extra_prefix in cases:
        stubs = home.parent / f"{label.replace(' ', '-')}-stubs"
        log = home.parent / f"{label.replace(' ', '-')}-pip.log"
        _make_stub(stubs, "pip", log)
        proc = run_installer(
            home,
            "--venv",
            home / "venv",
            "--no-service",
            "--python",
            value,
            path_prefix=(*extra_prefix, stubs),
            cwd=box,
        )
        assert proc.returncode == 0, (label, out_of(proc))
        out = out_of(proc)
        expected = _a38_canonical(interp)
        assert str(expected) in out, (label, out)
        assert re.search(
            rf"✓ Found Python \d+\.\d+(?:\.\d+)? \({re.escape(str(expected))}\)",
            out,
        ), (label, out)
        assert major_minor in out, (label, out)
        venv = home / "venv"
        py_v = subprocess.run(
            [str(venv / "bin" / "python"), "-V"], text=True, capture_output=True
        )
        assert py_v.returncode == 0, (label, py_v.stderr)
        assert major_minor in (py_v.stdout + py_v.stderr), (label, py_v.stdout, py_v.stderr)
        marker = home / ".hermes" / "plugins" / "reticulum" / "venv_path.txt"
        assert marker.read_text(encoding="utf-8").splitlines() == [
            str(venv),
            str(SRC_DIR),
        ], label


def test_a38_row1_env_override_selects_interpreter(tmp_path):
    """HERMES_RETICULUM_PYTHON selects the interpreter when --python is absent."""
    home = tmp_path / "home"
    home.mkdir()
    box = tmp_path / "box"
    box.mkdir()
    interp = _a38_interpreter(tmp_path / "envpy" / "python-a38", without_pip_venv=True)
    stubs = tmp_path / "stubs"
    log = tmp_path / "pip.log"
    _make_stub(stubs, "pip", log)
    proc = run_installer(
        home,
        "--venv",
        home / "venv",
        "--no-service",
        path_prefix=(stubs,),
        cwd=box,
        env_extra={"HERMES_RETICULUM_PYTHON": str(interp)},
    )
    assert proc.returncode == 0, out_of(proc)
    out = out_of(proc)
    expected = _a38_canonical(interp)
    assert str(expected) in out, out
    marker = home / ".hermes" / "plugins" / "reticulum" / "venv_path.txt"
    assert marker.read_text(encoding="utf-8").splitlines() == [
        str(home / "venv"),
        str(SRC_DIR),
    ]


def test_a38_row1_help_lists_python_in_header_and_option_block():
    """Row 1: --help lists --python in the usage header and the option block."""
    proc = run_installer(Path("/tmp"), "--help")
    assert proc.returncode == 0, out_of(proc)
    out = out_of(proc)
    lines = out.splitlines()
    usage = [ln for ln in lines if ln.startswith("Usage:")]
    assert usage and "--python VALUE" in usage[0], out
    assert any(ln.startswith("  --python VALUE") for ln in lines), out
    assert "HERMES_RETICULUM_PYTHON" in out
    head = "\n".join(INSTALL.read_text(encoding="utf-8").splitlines()[:25])
    assert "--python" in head


def test_a38_row2_bad_python_values_fail_before_any_write(tmp_path):
    """Row 2: missing value, missing path, bare name not on PATH, mode-0644
    stub and a 3.10 stub all exit 1 with a named diagnosis before writing
    the venv, its nested parents, or a marker."""
    home0 = tmp_path / "missing-value-home"
    home0.mkdir()
    proc = run_installer(
        home0,
        "--no-service",
        "--venv",
        home0 / "nested" / "deep" / "venv",
        "--python",
    )
    assert proc.returncode == 1, out_of(proc)
    out = out_of(proc)
    assert "Unknown option: --python" not in out
    assert "--python" in out
    assert not (home0 / "nested").exists()
    assert not (home0 / ".hermes" / "plugins" / "reticulum" / "venv_path.txt").exists()
    assert not (home0 / ".hermes").exists()

    missing = tmp_path / "a38-no-such-py"
    bare_missing = "a38-not-a-command-on-path"
    nonexec = _a38_interpreter(tmp_path / "nonexec" / "python-a38", version="3.14.0")
    nonexec.chmod(0o644)
    old = _a38_interpreter(tmp_path / "old" / "python-a38", version="3.10.4")

    cases = [
        ("missing path", str(missing)),
        ("bare name not on PATH", bare_missing),
        ("mode 0644", str(nonexec)),
        ("3.10 stub", str(old)),
    ]
    for label, value in cases:
        home = tmp_path / f"home-{label.replace(' ', '-').replace('.', '')}"
        home.mkdir()
        proc = run_installer(
            home,
            "--no-service",
            "--venv",
            home / "nested" / "deep" / "venv",
            "--python",
            value,
        )
        assert proc.returncode == 1, (label, proc.returncode, out_of(proc))
        out = out_of(proc)
        assert "Unknown option: --python" not in out, (label, out)
        assert "--python" in out, (label, out)
        assert value in out, (label, out)
        assert "resolved to" in out, (label, out)
        if label == "bare name not on PATH":
            assert "not found" in out, (label, out)
        if label == "mode 0644":
            assert "not a regular executable file" in out, (label, out)
        if label == "3.10 stub":
            assert "3.10" in out and "3.11" in out, (label, out)
        assert not (home / "nested").exists(), label
        assert not (home / ".hermes").exists(), label


def test_a38_row2_python_with_global_refused_and_creates_nothing(tmp_path):
    """Row 2: --python with --global last is refused naming both flags."""
    home = tmp_path / "home"
    home.mkdir()
    box = tmp_path / "box"
    box.mkdir()
    proc = run_installer(
        home,
        "--no-service",
        "--venv",
        "rel/venv",
        "--python",
        sys.executable,
        "--global",
        cwd=box,
    )
    assert proc.returncode == 1, out_of(proc)
    out = out_of(proc)
    assert "--python" in out and "--global" in out, out
    assert not (box / "rel").exists()
    assert not (home / ".hermes").exists()
    assert not (home / ".reticulum").exists()


def test_a38_row2_empty_python_value_is_rejected(tmp_path):
    """Row 2: an explicit empty --python "" is refused with exit 1 before any
    write, in venv and --global modes alike, and a later empty value is not
    mistaken for an absent flag (never falling through to default selection,
    never a global install, and never erasing an earlier valid --python)."""
    home = tmp_path / "home"
    home.mkdir()
    box = tmp_path / "box"
    box.mkdir()
    cases = [
        (
            "venv mode",
            ["--no-service", "--venv", home / "nested" / "venv", "--python", ""],
        ),
        (
            "global mode",
            ["--no-service", "--venv", "rel/venv", "--global", "--python", ""],
        ),
        (
            "last wins empty",
            [
                "--no-service",
                "--venv",
                home / "venv2",
                "--python",
                sys.executable,
                "--python",
                "",
            ],
        ),
    ]
    for label, args in cases:
        proc = run_installer(home, *args, cwd=box)
        out = out_of(proc)
        assert proc.returncode == 1, (label, proc.returncode, out)
        assert "--python" in out and "empty" in out, (label, out)
        assert "Unknown option: --python" not in out, (label, out)
        assert not (home / "nested").exists(), label
        assert not (home / "venv2").exists(), label
        assert not (box / "rel").exists(), label
        assert not (home / ".hermes").exists(), label


def test_a38_row2_unreadable_version_is_rejected(tmp_path):
    """Row 2: an executable --python whose --version is garbage or exits
    nonzero exits 1 naming the option, the value and what it resolved to,
    before writing anything."""
    garbage = _a38_write_script(
        tmp_path / "garbage" / "python-a38",
        "#!/bin/sh\necho 'not a python version'\nexit 0\n",
    )
    failing = _a38_write_script(
        tmp_path / "failing" / "python-a38",
        "#!/bin/sh\nexit 1\n",
    )
    for label, interp in (("garbage", garbage), ("nonzero", failing)):
        home = tmp_path / f"home-{label}"
        home.mkdir()
        proc = run_installer(
            home,
            "--no-service",
            "--venv",
            home / "nested" / "venv",
            "--python",
            str(interp),
        )
        out = out_of(proc)
        assert proc.returncode == 1, (label, out)
        assert "--python" in out and str(interp) in out, (label, out)
        assert "resolved to" in out and "did not report Python" in out, (label, out)
        assert not (home / "nested").exists(), label
        assert not (home / ".hermes").exists(), label


def test_a38_check_ignores_python_option_and_env(tmp_path):
    """Piece 1: --check ignores --python and HERMES_RETICULUM_PYTHON as it
    ignores --venv — same report and exit code, no interpreter error, and no
    write even with a bogus value."""
    home = tmp_path / "home"
    home.mkdir()
    root = home / ".hermes"
    root.mkdir()
    (root / "config.yaml").write_text("platforms: {}\n", encoding="utf-8")
    plain = run_installer(home, "--check", root)
    with_flag = run_installer(home, "--check", root, "--python", "/no/such/a38-python")
    with_env = run_installer(
        home,
        "--check",
        root,
        env_extra={"HERMES_RETICULUM_PYTHON": "/no/such/a38-python"},
    )
    for label, proc in (("flag", with_flag), ("env", with_env)):
        assert proc.returncode == plain.returncode, (label, out_of(proc))
        assert out_of(proc) == out_of(plain), (label, out_of(proc))


def test_a38_env_validation_precedence_and_last_wins(tmp_path):
    """Env validation, --python > env precedence, repeated --python last-wins."""
    # Invalid env override is validated and fails before any write.
    home_env = tmp_path / "env-home"
    home_env.mkdir()
    bad_env = tmp_path / "env-missing-py"
    proc = run_installer(
        home_env,
        "--no-service",
        "--venv",
        home_env / "nested" / "deep" / "venv",
        env_extra={"HERMES_RETICULUM_PYTHON": str(bad_env)},
    )
    assert proc.returncode == 1, out_of(proc)
    out = out_of(proc)
    assert "HERMES_RETICULUM_PYTHON" in out, out
    assert str(bad_env) in out and "resolved to" in out, out
    assert not (home_env / "nested").exists()
    assert not (home_env / ".hermes").exists()

    # --python beats the env override: only the flag's bad value is named.
    home_flag = tmp_path / "flag-home"
    home_flag.mkdir()
    bad_flag = tmp_path / "flag-missing-py"
    proc = run_installer(
        home_flag,
        "--no-service",
        "--venv",
        home_flag / "nested" / "deep" / "venv",
        "--python",
        str(bad_flag),
        env_extra={"HERMES_RETICULUM_PYTHON": str(bad_env)},
    )
    assert proc.returncode == 1, out_of(proc)
    out = out_of(proc)
    assert "--python" in out and str(bad_flag) in out, out
    assert "HERMES_RETICULUM_PYTHON" not in out, out
    assert str(bad_env) not in out, out
    assert not (home_flag / "nested").exists()
    assert not (home_flag / ".hermes").exists()

    # Repeated --python: last one wins (the second bad value is diagnosed).
    home_last = tmp_path / "last-home"
    home_last.mkdir()
    bad_last = tmp_path / "second-missing-py"
    proc = run_installer(
        home_last,
        "--no-service",
        "--venv",
        home_last / "nested" / "deep" / "venv",
        "--python",
        sys.executable,
        "--python",
        str(bad_last),
    )
    assert proc.returncode == 1, out_of(proc)
    out = out_of(proc)
    assert str(bad_last) in out, out
    assert not (home_last / "nested").exists()
    assert not (home_last / ".hermes").exists()


def test_a38_env_override_ignored_in_global_mode(tmp_path):
    """Global mode ignores HERMES_RETICULUM_PYTHON (no venv to build)."""
    home = tmp_path / "home"
    home.mkdir()
    stubs = tmp_path / "stubs"
    log = tmp_path / "pip.log"
    _make_stub(stubs, "pip", log)
    bad_env = tmp_path / "global-env-missing-py"
    proc = run_installer(
        home,
        "--global",
        "--no-service",
        path_prefix=(stubs,),
        env_extra={"HERMES_RETICULUM_PYTHON": str(bad_env)},
    )
    assert proc.returncode == 0, out_of(proc)
    out = out_of(proc)
    assert "HERMES_RETICULUM_PYTHON" not in out
    assert str(bad_env) not in out
    calls = _stub_log(log)
    assert any("--break-system-packages" in c for c in calls), calls
    marker = home / ".hermes" / "plugins" / "reticulum" / "venv_path.txt"
    assert marker.read_text(encoding="utf-8").splitlines() == [str(SRC_DIR)]


def _a38_probe_expected(prefix_dirs):
    path = os.pathsep.join([*(str(p) for p in prefix_dirs), BASE_PATH])
    for cand in ("python3.13", "python3.12", "python3.11", "python3"):
        found = shutil.which(cand, path=path)
        if not found:
            continue
        probe = subprocess.run([found, "--version"], text=True, capture_output=True)
        match = re.search(r"Python (\d+)\.(\d+)", probe.stdout + probe.stderr)
        if not match:
            continue
        major, minor = int(match.group(1)), int(match.group(2))
        if major > 3 or (major == 3 and minor >= 11):
            return _a38_canonical(Path(found)), f"{major}.{minor}", cand
    raise AssertionError("no probe candidate on the test PATH")


def _a38_selection_run(base: Path, prefix_dirs):
    home = base / "home"
    home.mkdir(parents=True)
    box = base / "box"
    box.mkdir(parents=True)
    (box / "blocker").write_text("x", encoding="utf-8")
    proc = run_installer(
        home,
        "--no-service",
        "--venv",
        "blocker/venv",
        path_prefix=prefix_dirs,
        cwd=box,
    )
    assert proc.returncode != 0, out_of(proc)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("✓ Found Python ")]
    assert len(lines) == 1, out_of(proc)
    return lines[0]


def test_a38_row3_default_selection_probe_and_hermes_shebang(tmp_path):
    """Row 3: a 3.9 python3.13 stub earlier on PATH is skipped; a fake hermes
    with a 3.14 shebang is attempted; a shell-wrapper hermes and an old
    shebang fall back to the probe; the chosen absolute path and version are
    printed either way."""
    # 3.9 python3.13 stub earlier on PATH is skipped by the probe.
    fake_old = tmp_path / "skip" / "bin"
    _a38_interpreter(fake_old / "python3.13", version="3.9.18")
    expected, version, _cand = _a38_probe_expected((fake_old,))
    line = _a38_selection_run(tmp_path / "skip", (fake_old,))
    assert str(expected) in line and version in line, line
    assert str(_a38_canonical(fake_old / "python3.13")) not in line, line

    # A fake hermes with a Python 3.14 shebang is attempted first.
    hermes_bin = tmp_path / "host" / "bin"
    fake_py = _a38_interpreter(hermes_bin / "python3.14", version="3.14.2")
    _a38_write_script(
        hermes_bin / "hermes", "#!/usr/bin/env python3.14\nexit 0\n"
    )
    line = _a38_selection_run(tmp_path / "host", (hermes_bin,))
    expected_host = _a38_canonical(fake_py)
    assert line == f"✓ Found Python 3.14 ({expected_host})", line

    # A shell-wrapper hermes identifies nothing: probe fallback, no error.
    sh_bin = tmp_path / "shellwrap" / "bin"
    _a38_write_script(sh_bin / "hermes", "#!/bin/sh\nexit 0\n")
    expected_probe, version_probe, _cand = _a38_probe_expected((sh_bin,))
    line = _a38_selection_run(tmp_path / "shellwrap", (sh_bin,))
    assert str(expected_probe) in line and version_probe in line, line
    assert str(_a38_canonical(sh_bin / "hermes")) not in line, line

    # A hermes shebang naming a < 3.11 interpreter falls back, never exits 1
    # from the host attempt itself.
    old_bin = tmp_path / "oldhost" / "bin"
    _a38_interpreter(old_bin / "python3.14", version="3.10.1")
    _a38_write_script(
        old_bin / "hermes", "#!/usr/bin/env python3.14\nexit 0\n"
    )
    expected_probe2, version_probe2, _cand = _a38_probe_expected((old_bin,))
    line = _a38_selection_run(tmp_path / "oldhost", (old_bin,))
    assert str(expected_probe2) in line and version_probe2 in line, line
    assert str(_a38_canonical(old_bin / "python3.14")) not in line, line


def test_a38_row3_accepts_major_four_and_direct_shebang(tmp_path):
    """Row 3: a stub reporting Python 4.0 is accepted (pair comparison, not
    two independent >= tests), and a hermes whose shebang names the
    interpreter by direct path (no /usr/bin/env wrapper) is attempted."""
    four = _a38_interpreter(
        tmp_path / "four" / "python-four", version="4.0", without_pip_venv=True
    )
    home = tmp_path / "four-home"
    home.mkdir()
    box = tmp_path / "four-box"
    box.mkdir()
    stubs = tmp_path / "four-stubs"
    log = tmp_path / "four-pip.log"
    _make_stub(stubs, "pip", log)
    proc = run_installer(
        home,
        "--no-service",
        "--venv",
        home / "venv",
        "--python",
        str(four),
        path_prefix=(stubs,),
        cwd=box,
    )
    out = out_of(proc)
    assert proc.returncode == 0, out
    assert f"✓ Found Python 4.0 ({_a38_canonical(four)})" in out, out

    direct_bin = tmp_path / "direct" / "bin"
    fake_py = _a38_interpreter(direct_bin / "python3.14", version="3.14.2")
    _a38_write_script(direct_bin / "hermes", f"#!{fake_py}\nexit 0\n")
    line = _a38_selection_run(tmp_path / "direct", (direct_bin,))
    assert line == f"✓ Found Python 3.14 ({_a38_canonical(fake_py)})", line


def test_a38_row5_default_run_matches_today_and_empty_env_is_unset(tmp_path):
    """Row 5 (ruling 2026-12-18: today's display stands): a default run with
    no --python prints `✓ Found Python <major>.<minor> (<absolute path>)` —
    the only stdout change is the interpreter token — and leaves the marker
    and the venv's pyvenv.cfg as today's script would at one venv path; an
    empty HERMES_RETICULUM_PYTHON is unset."""
    home = tmp_path / "home"
    home.mkdir()
    box = tmp_path / "box"
    box.mkdir()
    venv = home / "venv"
    proc = run_installer(
        home,
        "--venv",
        venv,
        "--no-service",
        cwd=box,
        env_extra={"HERMES_RETICULUM_PYTHON": ""},
    )
    assert proc.returncode == 0, out_of(proc)
    out = out_of(proc)
    marker = home / ".hermes" / "plugins" / "reticulum" / "venv_path.txt"
    assert marker.read_text(encoding="utf-8").splitlines() == [
        str(venv),
        str(SRC_DIR),
    ]
    expected_path, version, candidate = _a38_probe_expected(())
    found_lines = [ln for ln in out.splitlines() if ln.startswith("✓ Found Python ")]
    assert len(found_lines) == 1, out
    # Today's script prints the bare probe candidate; this card's one stdout
    # change is the canonical absolute path in place of it (row 5).
    assert found_lines[0] in (
        f"✓ Found Python {version} ({candidate})",
        f"✓ Found Python {version} ({expected_path})",
    ), out

    # Today's script calls the bare probe candidate with `-m venv`; that
    # records the same interpreter command as the absolute path. Build
    # today's venv directly and compare pyvenv.cfg at one venv path.
    reference = tmp_path / "reference-venv"
    today = subprocess.run(
        [expected_path, "-m", "venv", str(reference)],
        env=installer_env(home),
        text=True,
        capture_output=True,
    )
    assert today.returncode == 0, today.stderr
    assert (venv / "bin" / "python").exists()
    assert (venv / "pyvenv.cfg").read_text(encoding="utf-8").replace(
        str(venv), "<VENV>"
    ) == (reference / "pyvenv.cfg").read_text(encoding="utf-8").replace(
        str(reference), "<VENV>"
    )


# ─── Card A38 row 4: shim mismatch guard ───


_A38_SHIM_PROBE = """
import importlib.util
import sys

shim = sys.argv[1]
spec = importlib.util.spec_from_file_location("reticulum_plugin_a38", shim)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.register(None)
print("registered-noop=%s" % (getattr(module.register, "__name__", "") == "_noop_register"))
"""

_A38_REMEDY = "re-run install.sh --python <gateway interpreter>"


def _a38_bare_interpreter() -> str:
    """A system python3 with no hermes_reticulum installed."""
    for cand in ("/usr/bin/python3", "/usr/local/bin/python3"):
        path = Path(cand)
        if not path.exists():
            continue
        probe = subprocess.run(
            [
                cand,
                "-c",
                "import importlib.util; "
                "raise SystemExit(0 if "
                "importlib.util.find_spec('hermes_reticulum') is None else 1)",
            ],
            text=True,
            capture_output=True,
        )
        if probe.returncode == 0:
            return cand
    pytest.skip("no system python3 without hermes_reticulum")
    raise AssertionError("unreachable")


def _a38_mismatch_lines(stderr: str) -> list[str]:
    return [
        ln
        for ln in stderr.splitlines()
        if "site-packages" in ln and _A38_REMEDY in ln
    ]


def _a38_shim_run(base: Path, marker_lines: list[str], bare: str):
    plugin = base / "plugins" / "reticulum"
    plugin.mkdir(parents=True)
    shutil.copy2(PLUGIN_SRC / "__init__.py", plugin / "__init__.py")
    (plugin / "venv_path.txt").write_text(
        "\n".join(marker_lines) + "\n", encoding="utf-8"
    )
    probe = base / "probe.py"
    probe.write_text(_A38_SHIM_PROBE, encoding="utf-8")
    home = base / "home"
    home.mkdir()
    proc = subprocess.run(
        [bare, "-B", str(probe), str(plugin / "__init__.py")],
        cwd=str(base),
        env=installer_env(home),
        text=True,
        capture_output=True,
        timeout=120,
    )
    return plugin, proc


def test_a38_row4_shim_mismatch_warning_and_matching_minor_silent(tmp_path):
    """Row 4: one mismatch WARNING names the marker, both minors and the
    remedy; registration degrades cleanly; -B leaves no __pycache__; a
    matching-minor root logs none."""
    bare = _a38_bare_interpreter()
    ver = subprocess.run(
        [
            bare,
            "-c",
            "import sys; print(sys.version_info[0], sys.version_info[1])",
        ],
        text=True,
        capture_output=True,
    )
    assert ver.returncode == 0, ver.stderr
    running_major, running_minor = (int(x) for x in ver.stdout.split())
    other_minor = running_minor - 1 if running_minor > 0 else running_minor + 1

    mismatch_root = tmp_path / "mismatch-root"
    site = (
        mismatch_root
        / "lib"
        / f"python{running_major}.{other_minor}"
        / "site-packages"
    )
    site.mkdir(parents=True)
    plugin, proc = _a38_shim_run(tmp_path / "mismatch", [str(mismatch_root)], bare)
    assert proc.returncode == 0, proc.stderr
    assert "registered-noop=True" in proc.stdout, proc.stdout
    lines = _a38_mismatch_lines(proc.stderr)
    assert len(lines) == 1, proc.stderr
    warning = lines[0]
    assert str(plugin / "venv_path.txt") in warning, warning
    assert f"{running_major}.{other_minor}" in warning, warning
    assert f"{running_major}.{running_minor}" in warning, warning
    assert _A38_REMEDY in warning, warning
    assert not list(plugin.rglob("__pycache__")), "probe wrote bytecode"

    match_root = tmp_path / "match-root"
    (
        match_root
        / "lib"
        / f"python{running_major}.{running_minor}"
        / "site-packages"
    ).mkdir(parents=True)
    plugin2, proc2 = _a38_shim_run(
        tmp_path / "match", [str(match_root)], bare
    )
    assert proc2.returncode == 0, proc2.stderr
    assert "registered-noop=True" in proc2.stdout, proc2.stdout
    assert _a38_mismatch_lines(proc2.stderr) == [], proc2.stderr
    assert not list(plugin2.rglob("__pycache__")), "probe wrote bytecode"


def test_a38_row4_shim_guard_layout_edges_and_one_warning_per_process(tmp_path):
    """Row 4 / piece 3 edges: pythonX.Yt yields X.Y, an unparsable name is
    skipped silently, a root whose own name contains pythonX.Y cannot win the
    search, and two mismatching roots still log one WARNING per process."""
    bare = _a38_bare_interpreter()
    ver = subprocess.run(
        [
            bare,
            "-c",
            "import sys; print(sys.version_info[0], sys.version_info[1])",
        ],
        text=True,
        capture_output=True,
    )
    running_major, running_minor = (int(x) for x in ver.stdout.split())
    other_minor = running_minor - 1 if running_minor > 0 else running_minor + 1

    # Free-threaded layout pythonX.Yt yields X.Y.
    t_root = tmp_path / "t-root"
    (
        t_root / "lib" / f"python{running_major}.{other_minor}t" / "site-packages"
    ).mkdir(parents=True)
    _plugin, proc = _a38_shim_run(tmp_path / "t", [str(t_root)], bare)
    lines = _a38_mismatch_lines(proc.stderr)
    assert len(lines) == 1, proc.stderr
    assert f"{running_major}.{other_minor}" in lines[0], lines[0]

    # Unparsable python* directory name is skipped silently.
    bad_root = tmp_path / "unparsable-root"
    (bad_root / "lib" / "pythonnotaversion" / "site-packages").mkdir(parents=True)
    _plugin, proc = _a38_shim_run(tmp_path / "unparsable", [str(bad_root)], bare)
    assert proc.returncode == 0, proc.stderr
    assert _a38_mismatch_lines(proc.stderr) == [], proc.stderr

    # A root whose own name contains pythonX.Y cannot win the search: the
    # layout is the running minor, so no mismatch is logged.
    named_root = tmp_path / f"python{running_major}.{other_minor}-root"
    (
        named_root
        / "lib"
        / f"python{running_major}.{running_minor}"
        / "site-packages"
    ).mkdir(parents=True)
    _plugin, proc = _a38_shim_run(tmp_path / "named", [str(named_root)], bare)
    assert proc.returncode == 0, proc.stderr
    assert _a38_mismatch_lines(proc.stderr) == [], proc.stderr

    # Two mismatching roots in one marker still log one WARNING per process.
    root_a = tmp_path / "two-a"
    other_b = running_minor - 2 if running_minor >= 2 else running_minor + 2
    (root_a / "lib" / f"python{running_major}.{other_minor}" / "site-packages").mkdir(
        parents=True
    )
    root_b = tmp_path / "two-b"
    (root_b / "lib" / f"python{running_major}.{other_b}" / "site-packages").mkdir(
        parents=True
    )
    _plugin, proc = _a38_shim_run(
        tmp_path / "two", [str(root_a), str(root_b)], bare
    )
    assert proc.returncode == 0, proc.stderr
    assert len(_a38_mismatch_lines(proc.stderr)) == 1, proc.stderr
