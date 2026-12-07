"""Card A31 — per-profile mesh bring-up (installer sweep and --enable-mesh).

Every installer run goes against a temp HOME and passes
``--venv <tmp>/venv --no-service``. Rows that assert a prompt drive a real pty
through ``script -qec``; rows 1 and 5 pipe stdin. Row 10 (resolver vs the
adapter's own chain) is BLOCKED on A17 and is not tested here.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
INSTALL = REPO / "install.sh"
SWEEP = REPO / "scripts" / "security-sweep.py"

BASE_PATH = os.pathsep.join(
    str(Path(p)) for p in ("/usr/local/bin", "/usr/bin", "/bin") if Path(p).is_dir()
)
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

_SESSION_TMP = Path(tempfile.gettempdir())


@pytest.fixture(scope="session", autouse=True)
def _bind_session_tmp(tmp_path_factory):
    global _SESSION_TMP
    _SESSION_TMP = Path(tmp_path_factory.getbasetemp())


def installer_env(home: Path, env_extra=None) -> dict:
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in POISON_KEYS and not key.startswith(POISON_PREFIXES)
    }
    env["HOME"] = str(home)
    env["PATH"] = BASE_PATH
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    env["PIP_CACHE_DIR"] = str(_SESSION_TMP / "pipcache")
    if env_extra:
        env.update(env_extra)
    return env


def run_installer(home: Path, *args, env_extra=None, timeout=420):
    return subprocess.run(
        ["bash", str(INSTALL), *[str(arg) for arg in args]],
        cwd=str(REPO),
        env=installer_env(home, env_extra),
        text=True,
        capture_output=True,
        timeout=timeout,
        stdin=subprocess.DEVNULL,
    )


def run_pty(home: Path, args, typed: str, timeout=420):
    command = " ".join(shlex.quote(str(part)) for part in ["bash", str(INSTALL), *args])
    return subprocess.run(
        ["script", "-qec", command, "/dev/null"],
        cwd=str(REPO),
        env=installer_env(home),
        input=typed,
        text=True,
        capture_output=True,
        timeout=timeout,
    )


def out_of(proc) -> str:
    return proc.stdout + proc.stderr


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def snapshot(root: Path) -> dict:
    snap = {}
    if not root.is_dir():
        return snap
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name != "__pycache__"]
        for name in filenames:
            path = Path(dirpath) / name
            rel = str(path.relative_to(root))
            try:
                snap[rel] = path.read_bytes()
            except OSError:
                pass
    return snap


def named_root(home: Path, name: str = "Root Agent") -> Path:
    root = home / ".hermes"
    (root / "profiles").mkdir(parents=True, exist_ok=True)
    proc = run_installer(home, "--no-service", "--hermes-home", root, "--venv", home / "venv")
    assert proc.returncode == 0, out_of(proc)
    write(root / ".env", f"RETICULUM_DISPLAY_NAME={name}\n")
    return root


def installed_profile(root: Path, home: Path, name: str, storage: str | None = None) -> Path:
    profile = root / "profiles" / name
    profile.mkdir(parents=True, exist_ok=True)
    proc = run_installer(
        home, "--no-service", "--hermes-home", profile, "--venv", home / "venv"
    )
    assert proc.returncode == 0, out_of(proc)
    path = storage or str(profile / "own-storage")
    write(
        profile / ".env",
        f"RETICULUM_STORAGE_PATH={path}\nRETICULUM_DISPLAY_NAME={name} Agent\n",
    )
    return profile


def config_of(path: Path) -> dict:
    return yaml.safe_load((path / "config.yaml").read_text(encoding="utf-8")) or {}


SCRIPT_AVAILABLE = pytest.mark.skipif(
    not shutil.which("script"), reason="a pty needs script(1)"
)


# ─── Row 1: piped stdin, no sweep, idempotent ──────────────────────────────


def test_row01_pipe_does_not_sweep_and_second_run_changes_nothing(tmp_path):
    home = tmp_path / "home"
    target = home / ".hermes" / "profiles" / "p2"
    target.mkdir(parents=True)
    write(target / "config.yaml", "plugins:\n  enabled: []\n")

    proc = run_installer(
        home, "--no-service", "--hermes-home", target, "--venv", home / "venv"
    )
    assert proc.returncode == 0, out_of(proc)
    out = out_of(proc)
    assert "Set up all of them" not in out
    assert not (target / ".env").exists(), "a piped run must write no .env block"
    assert "RETICULUM_STORAGE_PATH=" + str(
        target / ".reticulum-gateway" / "storage"
    ) in out
    assert "RETICULUM_DISPLAY_NAME=\n" in out
    assert "# HERMES_RETICULUM_ALLOWED_USERS=" in out
    assert "--enable-mesh --announce-name <name>" in out
    assert "resolves the shared default storage" in out

    cfg = config_of(target)
    assert sorted(cfg["plugins"]["enabled"]) == ["reticulum"]
    assert cfg["approvals"]["timeout"] == 900

    before = snapshot(target)
    proc2 = run_installer(
        home, "--no-service", "--hermes-home", target, "--venv", home / "venv"
    )
    assert proc2.returncode == 0, out_of(proc2)
    after = snapshot(target)
    assert before == after, "a second install changed file content"

    # N2: a piped install on a home whose .env names a keyless sibling's own
    # path must print the rotation notice, not a block repeating that path.
    p3 = home / ".hermes" / "profiles" / "p3"
    (p3 / "plugins" / "reticulum").mkdir(parents=True)
    write(p3 / "plugins" / "reticulum" / "venv_path.txt", "/tmp/venv\n")
    write(p3 / "config.yaml", "plugins:\n  enabled:\n    - reticulum\n")
    write(p3 / ".env", "RETICULUM_DISPLAY_NAME=P3 Node\n")
    copied = home / ".hermes" / "profiles" / "p2-copy"
    copied.mkdir()
    write(copied / "config.yaml", "plugins:\n  enabled: []\n")
    write(
        copied / ".env",
        f"RETICULUM_STORAGE_PATH={p3}/.reticulum-gateway/storage\n",
    )
    proc3 = run_installer(
        home, "--no-service", "--hermes-home", copied, "--venv", home / "venv"
    )
    assert proc3.returncode == 0, out_of(proc3)
    out3 = out_of(proc3)
    assert "identity collision" in out3 and "Take a FRESH identity" in out3
    assert "Mesh settings to put in" not in out3


@SCRIPT_AVAILABLE
def test_row01b_tty_target_is_installed_only_if_accepted(tmp_path):
    home = tmp_path / "home"
    root = named_root(home)

    declined = root / "profiles" / "p1"
    declined.mkdir()
    before = snapshot(declined)
    proc = run_pty(
        home, ["--no-service", "--hermes-home", declined, "--venv", home / "venv"], "no\n"
    )
    assert proc.returncode == 0, out_of(proc)
    assert snapshot(declined) == before
    assert not (declined / "plugins" / "reticulum").exists()
    assert not (declined / "config.yaml").exists()

    accepted_root = named_root(tmp_path / "home2")
    accepted = accepted_root / "profiles" / "p2"
    accepted.mkdir()
    proc2 = run_pty(
        tmp_path / "home2",
        ["--no-service", "--hermes-home", accepted, "--venv", tmp_path / "home2" / "venv"],
        "all\nTtyTarget\n",
    )
    assert proc2.returncode == 0, out_of(proc2)
    assert (accepted / "plugins" / "reticulum" / "venv_path.txt").is_file()
    cfg = config_of(accepted)
    assert sorted(cfg["plugins"]["enabled"]) == ["reticulum"]
    assert cfg["approvals"]["timeout"] == 900
    env = (accepted / ".env").read_text(encoding="utf-8")
    assert "RETICULUM_DISPLAY_NAME=TtyTarget" in env


# ─── Row 2: plain install, pty, answer "all" ───────────────────────────────


@SCRIPT_AVAILABLE
def test_row02_sweep_all_offers_only_p2_and_leaves_p3_p4_alone(tmp_path):
    home = tmp_path / "home"
    root = named_root(home)
    p2 = root / "profiles" / "p2"
    p2.mkdir()
    p3 = installed_profile(root, home, "p3")
    p4 = root / "profiles" / "p4"
    p4.mkdir()
    write(
        p4 / "config.yaml",
        "plugins:\n  enabled: []\n  disabled:\n    - reticulum\n    - mesh-tool-gate\n",
    )
    before = snapshot(root / "profiles")
    proc = run_pty(home, ["--no-service", "--venv", home / "venv"], "all\nMeshP2\n")
    assert proc.returncode == 0, out_of(proc)
    out = out_of(proc)

    block = out[out.index("The following Hermes homes need Reticulum setup:") :]
    block = block[: block.index("Set up all of them")]
    assert str(p2) in block
    assert str(p3) not in block and str(p4) not in block

    cfg = config_of(p2)
    assert sorted(cfg["plugins"]["enabled"]) == ["reticulum"]
    assert "disabled" not in cfg["plugins"]
    env = (p2 / ".env").read_text(encoding="utf-8")
    assert f"RETICULUM_STORAGE_PATH={p2}/.reticulum-gateway/storage" in env
    assert "RETICULUM_DISPLAY_NAME=MeshP2" in env
    assert (p2 / "plugins" / "reticulum" / "venv_path.txt").is_file()

    after = snapshot(root / "profiles")
    for rel in ("p3/config.yaml", "p3/.env", "p4/config.yaml"):
        assert after.get(rel) == before.get(rel), rel
    assert not (p4 / "plugins" / "reticulum").exists()
    assert "already set up:" in out and str(root) in out.split("already set up:", 1)[1]
    assert "disabled (not enabled):" in out and str(p4) in out.split(
        "disabled (not enabled):", 1
    )[1]


# ─── Row 3: "choose each", p2 no, p5 yes (broken repair) ───────────────────


@SCRIPT_AVAILABLE
def test_row03_choose_each_declines_p2_repairs_p5(tmp_path):
    home = tmp_path / "home"
    root = named_root(home)
    p2 = root / "profiles" / "p2"
    p2.mkdir()
    p3 = installed_profile(root, home, "p3")
    p4 = root / "profiles" / "p4"
    p4.mkdir()
    write(
        p4 / "config.yaml",
        "plugins:\n  enabled:\n    - reticulum\n"
        "  disabled:\n    - reticulum\n    - mesh-tool-gate\n",
    )
    p5 = root / "profiles" / "p5"
    (p5 / "plugins" / "reticulum").mkdir(parents=True)
    write(p5 / "config.yaml", "plugins:\n  enabled: []\n")
    before = snapshot(root / "profiles")

    proc = run_pty(
        home,
        ["--no-service", "--venv", home / "venv"],
        "choose each\nn\ny\nMeshP5\n",
    )
    assert proc.returncode == 0, out_of(proc)
    out = out_of(proc)

    block = out[out.index("The following Hermes homes need Reticulum setup:") :]
    block = block[: block.index("Set up all of them")]
    assert str(p2) in block and str(p5) in block
    assert block.index(str(p2)) < block.index(str(p5))
    assert str(p3) not in block and str(p4) not in block

    assert not (p2 / "plugins" / "reticulum").exists()
    assert not (p2 / ".env").exists()
    assert (p5 / "plugins" / "reticulum" / "venv_path.txt").is_file()
    cfg = config_of(p5)
    assert sorted(cfg["plugins"]["enabled"]) == ["reticulum"]
    assert "RETICULUM_DISPLAY_NAME=MeshP5" in (p5 / ".env").read_text(encoding="utf-8")

    after = snapshot(root / "profiles")
    for rel in ("p3/config.yaml", "p3/.env", "p4/config.yaml"):
        assert after.get(rel) == before.get(rel), rel
    assert not (p4 / "plugins" / "reticulum").exists()
    assert "declined:" in out and str(p2) in out.split("declined:", 1)[1]


# ─── Row 4: collision notice, rotate-fresh, nothing written ────────────────


@SCRIPT_AVAILABLE
def test_row04_collisions_print_rotate_fresh_and_write_nothing(tmp_path):
    home = tmp_path / "home"
    root = named_root(home)
    shared = str(root / ".reticulum-gateway" / "storage")
    p6 = root / "profiles" / "p6"
    p6.mkdir()
    write(p6 / ".env", f"RETICULUM_STORAGE_PATH={shared}\nRETICULUM_DISPLAY_NAME=Six\n")
    p7 = root / "profiles" / "p7"
    p7.mkdir()
    write(
        p7 / "config.yaml",
        f"platforms:\n  reticulum:\n    storage_path: {shared}\n    display_name: Seven\n",
    )
    before = snapshot(root / "profiles")

    proc = run_pty(home, ["--no-service", "--venv", home / "venv"], "no\n")
    assert proc.returncode == 0, out_of(proc)
    out = out_of(proc)
    assert out.count("identity collision:") == 2
    assert str(p6) in out and str(p7) in out
    assert "FRESH identity" in out
    assert "new name" in out
    assert "old address is dead" in out
    assert "The shared identity stays with " + str(root) in out
    assert "platforms.reticulum.storage_path" in out

    after = snapshot(root / "profiles")
    for rel in ("p6/.env", "p7/config.yaml"):
        assert after.get(rel) == before.get(rel), rel
    assert not (p6 / "plugins").exists() and not (p7 / "plugins").exists()


# ─── Row 5: --enable-mesh on a disabled home, piped, idempotent ────────────


def test_row05_enable_mesh_enables_a_disabled_home_and_is_idempotent(tmp_path):
    home = tmp_path / "home"
    target = home / ".hermes" / "profiles" / "p5"
    target.mkdir(parents=True)
    write(
        target / "config.yaml",
        "plugins:\n  enabled: []\n  disabled:\n    - reticulum\n    - mesh-tool-gate\n",
    )
    args = (
        "--no-service",
        "--hermes-home",
        target,
        "--enable-mesh",
        "--announce-name",
        "MeshProfile",
        "--venv",
        home / "venv",
    )
    proc = run_installer(home, *args)
    assert proc.returncode == 0, out_of(proc)
    cfg = config_of(target)
    assert sorted(cfg["plugins"]["enabled"]) == ["reticulum"]
    assert cfg["plugins"].get("disabled") == ["mesh-tool-gate"]
    env = (target / ".env").read_text(encoding="utf-8")
    assert f"RETICULUM_STORAGE_PATH={target}/.reticulum-gateway/storage" in env
    assert "RETICULUM_DISPLAY_NAME=MeshProfile" in env
    assert (target / "plugins" / "reticulum" / "venv_path.txt").is_file()
    assert f"{target}: {target}/.reticulum-gateway/storage [enabled]" in out_of(proc)

    before = snapshot(target)
    proc2 = run_installer(home, *args)
    assert proc2.returncode == 0, out_of(proc2)
    assert "already set up" in out_of(proc2)
    assert snapshot(target) == before

    # The skip path still honours an explicit gate opt-in; without the flag it
    # writes nothing, which is what the snapshot above pins.
    env_before = (target / ".env").read_bytes()
    args3 = args + ("--enable-tool-gate",)
    proc3 = run_installer(home, *args3)
    assert proc3.returncode == 0, out_of(proc3)
    cfg = config_of(target)
    assert sorted(cfg["plugins"]["enabled"]) == ["mesh-tool-gate", "reticulum"]
    assert "disabled" not in cfg["plugins"]
    assert (target / ".env").read_bytes() == env_before

    hermes = shutil.which("hermes")
    if hermes:
        env2 = installer_env(home)
        env2["HERMES_HOME"] = str(target)
        listed = subprocess.run(
            [hermes, "plugins", "list"],
            env=env2,
            text=True,
            capture_output=True,
            timeout=180,
        )
        assert listed.returncode == 0, out_of(listed)
        reticulum_line = [
            line for line in listed.stdout.splitlines() if "reticulum" in line
        ]
        assert reticulum_line and "enabled" in reticulum_line[0], listed.stdout


def test_row05b_enable_tool_gate_opts_in_and_clears_gate_disabled(tmp_path):
    """The gate is off by default and joins the enabled list only when the
    operator asks for it. A home that had it disabled gets the disable entry
    removed by the opt-in, not left behind."""
    home = tmp_path / "home"
    target = home / ".hermes" / "profiles" / "p5b"
    target.mkdir(parents=True)
    write(
        target / "config.yaml",
        "plugins:\n  enabled: []\n  disabled:\n    - reticulum\n    - mesh-tool-gate\n",
    )
    args = (
        "--no-service",
        "--hermes-home",
        target,
        "--enable-mesh",
        "--announce-name",
        "MeshProfile",
        "--enable-tool-gate",
        "--venv",
        home / "venv",
    )
    proc = run_installer(home, *args)
    assert proc.returncode == 0, out_of(proc)
    cfg = config_of(target)
    assert sorted(cfg["plugins"]["enabled"]) == ["mesh-tool-gate", "reticulum"]
    assert "disabled" not in cfg["plugins"]
    assert (target / "plugins" / "mesh-tool-gate").is_dir()


def test_row05c_existing_gate_stays_enabled_without_the_flag(tmp_path):
    """An archive deployment that already enabled the gate keeps it. The new
    default only decides what a fresh install enables."""
    home = tmp_path / "home"
    target = home / ".hermes" / "profiles" / "p5c"
    target.mkdir(parents=True)
    write(
        target / "config.yaml",
        "plugins:\n  enabled:\n    - reticulum\n    - mesh-tool-gate\n",
    )
    proc = run_installer(
        home, "--no-service", "--hermes-home", target, "--venv", home / "venv"
    )
    assert proc.returncode == 0, out_of(proc)
    cfg = config_of(target)
    assert sorted(cfg["plugins"]["enabled"]) == ["mesh-tool-gate", "reticulum"]


# ─── Row 6: refusals ───────────────────────────────────────────────────────


def test_row06_mode_conflicts_refuse_by_name_and_write_nothing(tmp_path):
    home = tmp_path / "home"
    target = home / ".hermes" / "profiles" / "p6"
    target.mkdir(parents=True)
    write(target / "config.yaml", "plugins:\n  enabled: []\n")
    before = snapshot(target)

    cases = [
        (["--check", "--enable-mesh", "--announce-name", "X"], "--check"),
        (["--global", "--enable-mesh", "--announce-name", "X"], "--global"),
        (["--enable-mesh", "--hermes-home", target, "--venv", home / "venv"], "--announce-name"),
        (
            ["--announce-name", "X", "--hermes-home", target, "--venv", home / "venv"],
            "--enable-mesh",
        ),
    ]
    for args, needle in cases:
        proc = run_installer(home, *args)
        assert proc.returncode != 0, (args, out_of(proc))
        assert needle in out_of(proc), (args, out_of(proc))
    assert snapshot(target) == before

    root = home / ".hermes"
    shared = str(root / ".reticulum-gateway" / "storage")
    write(target / ".env", f"RETICULUM_STORAGE_PATH={shared}\n")
    env_before = (target / ".env").read_bytes()
    proc = run_installer(
        home,
        "--no-service",
        "--hermes-home",
        target,
        "--enable-mesh",
        "--announce-name",
        "X",
        "--venv",
        home / "venv",
    )
    assert proc.returncode != 0
    out = out_of(proc)
    assert "FRESH identity" in out and "old address is dead" in out
    assert (target / ".env").read_bytes() == env_before

    # B1: the default home is a collision keeper even when the target lives
    # outside its root. A copied home whose .env inherited the default path
    # must be refused here, not enabled onto the shared identity.
    solo = tmp_path / "solo"
    solo.mkdir()
    write(solo / "config.yaml", "plugins:\n  enabled: []\n")
    write(solo / ".env", f"RETICULUM_STORAGE_PATH={shared}\n")
    solo_before = snapshot(solo)
    proc = run_installer(
        home,
        "--no-service",
        "--hermes-home",
        solo,
        "--enable-mesh",
        "--announce-name",
        "Solo",
        "--venv",
        home / "venv",
    )
    assert proc.returncode != 0, out_of(proc)
    out = out_of(proc)
    assert "identity collision" in out and "FRESH identity" in out
    assert snapshot(solo) == solo_before


# ─── Row 7: blank name re-asks; an existing name is kept byte-identical ─────


@SCRIPT_AVAILABLE
def test_row07_blank_name_reasks_and_existing_name_is_kept(tmp_path):
    home = tmp_path / "home"
    root = named_root(home)
    p2 = root / "profiles" / "p2"
    p2.mkdir()
    p8 = root / "profiles" / "p8"
    (p8 / "plugins" / "reticulum").mkdir(parents=True)
    write(p8 / "config.yaml", "plugins:\n  enabled: []\n")
    write(
        p8 / ".env",
        f"RETICULUM_STORAGE_PATH={p8}/own-storage\n"
        "RETICULUM_DISPLAY_NAME=Already Named\n"
        "# HERMES_RETICULUM_ALLOWED_USERS=\n",
    )
    p8_env_before = (p8 / ".env").read_bytes()

    proc = run_pty(
        home, ["--no-service", "--venv", home / "venv"], "all\n\nTyped Name\n"
    )
    assert proc.returncode == 0, out_of(proc)
    out = out_of(proc)
    assert out.count("A name is required") == 1
    assert "RETICULUM_DISPLAY_NAME=Typed Name" in (p2 / ".env").read_text(
        encoding="utf-8"
    )
    assert (p8 / ".env").read_bytes() == p8_env_before
    assert f"Announce name for {p8}: Already Named (existing, kept)" in out

    script = INSTALL.read_text(encoding="utf-8")
    assert script.count("Hermes for Reticulum") == 2


# ─── Row 8: --check path lines, informational enabled-not-installed ────────


def test_row08_check_prints_path_and_enabled_state_for_every_home(tmp_path):
    home = tmp_path / "home"
    root = named_root(home)
    p3 = installed_profile(root, home, "p3")
    p4 = root / "profiles" / "p4"
    p4.mkdir()
    write(p4 / "config.yaml", "plugins:\n  enabled:\n    - reticulum\n")
    p6 = installed_profile(root, home, "p6")
    write(
        p6 / ".env",
        f"RETICULUM_STORAGE_PATH={root}/.reticulum-gateway/storage\n"
        "RETICULUM_DISPLAY_NAME=P6 Agent\n",
    )
    # B2: installed and sound, but the loader lists no reticulum entry. The
    # path line must say not enabled, the same answer the script gives twelve
    # lines earlier when it refuses to print a line for an unlisted home.
    p7 = installed_profile(root, home, "p7")
    write(p7 / "config.yaml", "plugins:\n  enabled: []\n")
    before = snapshot(root)
    proc = run_installer(home, "--check", root)
    assert proc.returncode == 0, out_of(proc)
    out = out_of(proc)

    for path in (root, p3, p4, p6, p7):
        line = [ln for ln in out.splitlines() if f"{path}: " in ln]
        assert line, f"no D6 line for {path}"
        assert re.search(r"\[(enabled|not enabled)\]", line[0])
    p7_line = [ln for ln in out.splitlines() if f"{p7}: " in ln][0]
    assert "[not enabled]" in p7_line
    assert f"{p4}: " in out and "[enabled]" in [ln for ln in out.splitlines() if f"{p4}: " in ln][0]
    assert "shared storage path:" in out
    assert snapshot(root) == before, "--check wrote into the scanned tree"


# ─── Row 9: operator docs ──────────────────────────────────────────────────


def test_row09_two_profile_docs_and_offer_wording():
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    quick = (REPO / "QUICKSTART.md").read_text(encoding="utf-8")
    skill = (REPO / "docs" / "skills" / "updating-the-adapter.md").read_text(
        encoding="utf-8"
    )
    assert "More than one profile on one machine" in readme
    assert "More than one profile on one machine" in quick
    assert "<home>: <resolved storage path> [enabled|not enabled]" in readme

    section = quick.split("## Common issues", 1)[1]
    assert "offers" in section and "writes it when you accept" in section
    assert "distinct `RETICULUM_STORAGE_PATH`" in section
    assert "display name you chose" in section
    assert "HERMES_RETICULUM_ALLOWED_USERS" in section
    assert "--enable-mesh" in section

    two_profile = readme.split("More than one profile on one machine", 1)[1]
    assert "second registration wins" in two_profile
    assert "silently deny-called with no rejection" in two_profile
    assert "flaps hourly" in two_profile
    assert "removes the hijack, not the silence" in two_profile
    assert not re.search(r"\b[0-9a-f]{32}\b", two_profile)

    assert "QUICKSTART.md" in skill and "Enabling a second profile" in skill


# ─── Row 12: a named, enabled home with no key is offered its path ──────────


@SCRIPT_AVAILABLE
def test_row12_named_enabled_home_without_a_key_is_offered_its_path(tmp_path):
    home = tmp_path / "home"
    root = named_root(home)
    p8 = root / "profiles" / "p8"
    (p8 / "plugins" / "reticulum").mkdir(parents=True)
    write(p8 / "plugins" / "reticulum" / "venv_path.txt", "/tmp/venv\n")
    write(p8 / "config.yaml", "plugins:\n  enabled:\n    - reticulum\n")
    write(p8 / ".env", "RETICULUM_DISPLAY_NAME=Legacy Node\n")

    p_legacy = root / "profiles" / "p_legacy"
    (p_legacy / "plugins" / "reticulum").mkdir(parents=True)
    write(p_legacy / "plugins" / "reticulum" / "venv_path.txt", "/tmp/venv\n")
    write(p_legacy / "config.yaml", "plugins:\n  enabled:\n    - reticulum\n")
    write(
        p_legacy / ".env",
        "RETICULUM_DISPLAY_NAME=Old Key\n"
        f"RETICULUM_STORAGE={p_legacy}/own-storage\n",
    )

    p_cfg = root / "profiles" / "p_cfg"
    (p_cfg / "plugins" / "reticulum").mkdir(parents=True)
    write(p_cfg / "plugins" / "reticulum" / "venv_path.txt", "/tmp/venv\n")
    write(
        p_cfg / "config.yaml",
        "platforms:\n  reticulum:\n    storage_path: " + str(p_cfg / "own-storage") + "\n"
        "plugins:\n  enabled:\n    - reticulum\n",
    )
    write(p_cfg / ".env", "RETICULUM_DISPLAY_NAME=Config Key\n")

    p_empty = root / "profiles" / "p_empty"
    (p_empty / "plugins" / "reticulum").mkdir(parents=True)
    write(p_empty / "plugins" / "reticulum" / "venv_path.txt", "/tmp/venv\n")
    write(p_empty / "config.yaml", "plugins:\n  enabled:\n    - reticulum\n")
    write(
        p_empty / ".env",
        "RETICULUM_DISPLAY_NAME=Empty Key Node\nRETICULUM_STORAGE_PATH=\n",
    )
    untouched = {p: snapshot(p) for p in (p_legacy, p_cfg)}

    proc = run_pty(
        home, ["--no-service", "--hermes-home", root, "--venv", home / "venv"], "all\n"
    )
    assert proc.returncode == 0, out_of(proc)
    out = out_of(proc)
    offer_block = out.split("The following Hermes homes need Reticulum setup:", 1)[1]
    offered = offer_block.split("Set up all of them", 1)[0]
    assert str(p8) in offered and str(p_empty) in offered
    assert str(p_legacy) not in offered and str(p_cfg) not in offered
    assert not any(line.startswith(f"  {root}: ") for line in offered.splitlines())
    # The keyless repair carries the rotate-fresh instruction, in the same
    # shape as the collision notice, and names the home that keeps the identity.
    assert "had no storage path of its own" in out
    assert "old address is dead" in out
    assert f"The shared identity stays with {root}" in out

    env = (p8 / ".env").read_text(encoding="utf-8")
    assert f"RETICULUM_STORAGE_PATH={p8}/.reticulum-gateway/storage" in env
    assert "RETICULUM_DISPLAY_NAME=Legacy Node" in env
    assert (p8 / "plugins" / "reticulum" / "venv_path.txt").is_file()

    empty = (p_empty / ".env").read_text(encoding="utf-8")
    assert empty.count("RETICULUM_STORAGE_PATH=") == 1
    assert f"RETICULUM_STORAGE_PATH={p_empty}/.reticulum-gateway/storage" in empty
    assert "RETICULUM_DISPLAY_NAME=Empty Key Node" in empty
    for path, before in untouched.items():
        assert snapshot(path) == before, path

    proc2 = run_pty(
        home, ["--no-service", "--hermes-home", root, "--venv", home / "venv"], "all\n"
    )
    out2 = out_of(proc2)
    assert "no own storage path" not in out2
    already = out2.split("already set up:", 1)[1]
    assert str(p8) in already and str(p_empty) in already

    # A declined keyless home is untouched and offered again; --enable-mesh on
    # an empty-key home repairs the assignment it was offered for.
    home2 = tmp_path / "home2"
    root2 = named_root(home2, "Root Two")
    p_declined = root2 / "profiles" / "p_declined"
    (p_declined / "plugins" / "reticulum").mkdir(parents=True)
    write(p_declined / "plugins" / "reticulum" / "venv_path.txt", "/tmp/venv\n")
    write(p_declined / "config.yaml", "plugins:\n  enabled:\n    - reticulum\n")
    write(p_declined / ".env", "RETICULUM_DISPLAY_NAME=Declined Node\n")
    before_declined = snapshot(p_declined)
    proc3 = run_pty(
        home2, ["--no-service", "--hermes-home", root2, "--venv", home2 / "venv"], "no\n"
    )
    assert proc3.returncode == 0, out_of(proc3)
    assert "declined:" in out_of(proc3) and str(p_declined) in out_of(proc3)
    assert snapshot(p_declined) == before_declined
    proc3b = run_pty(
        home2, ["--no-service", "--hermes-home", root2, "--venv", home2 / "venv"], "all\n"
    )
    assert proc3b.returncode == 0, out_of(proc3b)
    declined_env = (p_declined / ".env").read_text(encoding="utf-8")
    assert f"RETICULUM_STORAGE_PATH={p_declined}/.reticulum-gateway/storage" in declined_env

    p_enable = root2 / "profiles" / "p_enable"
    p_enable.mkdir()
    write(p_enable / "config.yaml", "plugins:\n  enabled: []\n")
    write(
        p_enable / ".env",
        'RETICULUM_DISPLAY_NAME=Old Name\nRETICULUM_STORAGE_PATH=""\n',
    )
    proc4 = run_installer(
        home2,
        "--no-service",
        "--hermes-home",
        p_enable,
        "--enable-mesh",
        "--announce-name",
        "Enable Node",
        "--venv",
        home2 / "venv",
    )
    assert proc4.returncode == 0, out_of(proc4)
    out4 = out_of(proc4)
    assert "had no storage path of its own" in out4
    assert "old address is dead" in out4
    enable_env = (p_enable / ".env").read_text(encoding="utf-8")
    assert enable_env.count("RETICULUM_STORAGE_PATH=") == 1
    assert f"RETICULUM_STORAGE_PATH={p_enable}/.reticulum-gateway/storage" in enable_env
    assert "RETICULUM_DISPLAY_NAME=Enable Node" in enable_env


EMPTY_SPELLINGS = [
    ("plain", "RETICULUM_STORAGE_PATH=\n"),
    ("double-quoted", 'RETICULUM_STORAGE_PATH=""\n'),
    ("single-quoted", "RETICULUM_STORAGE_PATH=''\n"),
    ("export-quoted", 'export RETICULUM_STORAGE_PATH=""\n'),
    ("legacy-empty", "RETICULUM_STORAGE=\n"),
    ("inline-comment", "RETICULUM_STORAGE_PATH=   # not set\n"),
]


@SCRIPT_AVAILABLE
@pytest.mark.parametrize(
    "spelling", [value for _, value in EMPTY_SPELLINGS], ids=[name for name, _ in EMPTY_SPELLINGS]
)
def test_row12_empty_spellings_are_repaired(spelling, tmp_path):
    home = tmp_path / "home"
    root = named_root(home)
    p = root / "profiles" / "empty"
    (p / "plugins" / "reticulum").mkdir(parents=True)
    write(p / "plugins" / "reticulum" / "venv_path.txt", "/tmp/venv\n")
    write(p / "config.yaml", "plugins:\n  enabled:\n    - reticulum\n")
    write(p / ".env", "RETICULUM_DISPLAY_NAME=Empty Node\n" + spelling)

    proc = run_pty(
        home, ["--no-service", "--hermes-home", root, "--venv", home / "venv"], "all\n"
    )
    assert proc.returncode == 0, out_of(proc)
    assert "no own storage path" in out_of(proc)
    env = (p / ".env").read_text(encoding="utf-8")
    assert env.count("RETICULUM_STORAGE_PATH=") == 1, env
    assert f"RETICULUM_STORAGE_PATH={p}/.reticulum-gateway/storage" in env
    assert "RETICULUM_DISPLAY_NAME=Empty Node" in env

    proc2 = run_pty(
        home, ["--no-service", "--hermes-home", root, "--venv", home / "venv"], "all\n"
    )
    out2 = out_of(proc2)
    assert "no own storage path" not in out2
    assert "No home needs an offer" in out2


# ─── Row 11: sweep + no literal home paths ─────────────────────────────────


def test_row11_security_sweep_clean_and_installer_has_no_literal_home():
    proc = subprocess.run(
        [sys.executable, str(SWEEP), "--untracked"],
        cwd=str(REPO),
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, out_of(proc)
    script = INSTALL.read_text(encoding="utf-8")
    assert "/home/" not in script
    assert "/Users/" not in script


# ─── Card A35: tombstoned profile homes are dead ───────────────────────────


def _a35_configure(home: Path, name: str, storage: Path | None = None) -> Path:
    """A live, fully configured home: plugin dir, marker, listing, display."""
    (home / "plugins" / "reticulum").mkdir(parents=True, exist_ok=True)
    write(home / "config.yaml", "plugins:\n  enabled:\n    - reticulum\n")
    write(
        home / ".env",
        f"RETICULUM_STORAGE_PATH={storage or (home / 'own-storage')}\n"
        f"RETICULUM_DISPLAY_NAME={name} Agent\n",
    )
    write(home / "plugins" / "reticulum" / "venv_path.txt", f"{REPO / 'src'}\n")
    return home


def _a35_tombstone(root: Path, name: str) -> None:
    """Hermes' tombstone is a FILE at profiles/.deleted/<name>."""
    write(root / "profiles" / ".deleted" / name, "incomplete\n")


@SCRIPT_AVAILABLE
def test_a35_row1_sweep_names_tombstoned_homes_and_never_offers_them(tmp_path):
    """Acceptance 1: p3 (would be `already set up`) and p4 (would be
    `absent`, offered) both read `deleted profile (not offered)`; neither is
    offered; p2 is unchanged. p1 is a tombstoned home that resolves p2's
    storage path: it must not demote p2 to an identity collision."""
    home = tmp_path / "home"
    root = home / ".hermes"
    root.mkdir(parents=True)
    _a35_configure(root, "Root")
    p2 = _a35_configure(root / "profiles" / "p2", "p2")
    p1 = _a35_configure(
        root / "profiles" / "p1", "p1", storage=p2 / "own-storage"
    )
    p3 = _a35_configure(root / "profiles" / "p3", "p3")
    p4 = root / "profiles" / "p4"
    p4.mkdir(parents=True)
    _a35_tombstone(root, "p1")
    _a35_tombstone(root, "p3")
    _a35_tombstone(root, "p4")
    before = snapshot(root / "profiles")

    proc = run_pty(home, ["--no-service", "--venv", home / "venv"], "")
    assert proc.returncode == 0, out_of(proc)
    out = out_of(proc)

    assert f"{p1}: deleted profile (not offered)" in out, out
    assert f"{p3}: deleted profile (not offered)" in out, out
    assert f"{p4}: deleted profile (not offered)" in out, out
    assert "identity collision" not in out, out
    assert "The following Hermes homes need Reticulum setup:" not in out, out
    assert "No home needs an offer." in out, out

    summary = out.split("Mesh setup summary:", 1)[1]
    tombstoned_line = [
        line
        for line in summary.splitlines()
        if line.startswith("  deleted profile (not offered):")
    ]
    assert tombstoned_line, summary
    assert str(p1) in tombstoned_line[0], summary
    assert str(p3) in tombstoned_line[0] and str(p4) in tombstoned_line[0], summary
    already_line = [
        line for line in summary.splitlines() if line.startswith("  already set up:")
    ]
    assert already_line and str(p2) in already_line[0], summary
    for dead in (p1, p3, p4):
        assert str(dead) not in already_line[0], summary

    assert snapshot(root / "profiles") == before, "the sweep wrote a tombstoned home"
