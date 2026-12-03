"""Card A31 D5 — one stdlib-only storage-path resolver.

The resolver is the single place that applies A17's order:

    platforms.reticulum.storage_path in config.yaml
    > RETICULUM_STORAGE_PATH in .env
    > RETICULUM_STORAGE (legacy)
    > <home>/.reticulum-gateway/storage

It must import and run on a bare interpreter (``python3 -S``), because the
installer calls it before any venv exists. Row 10 of the card (resolver vs the
adapter's own chain) is BLOCKED on A17; these tests pin the resolver's own
contract and the installer's ability to call it.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from hermes_reticulum.core import paths

REPO = Path(__file__).resolve().parents[1]
SRC_DIR = REPO / "src"


def _home(tmp_path: Path) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    return home


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_config_key_wins_over_both_env_keys(tmp_path):
    home = _home(tmp_path)
    _write(
        home / "config.yaml",
        "platforms:\n  reticulum:\n    storage_path: /from/config\n",
    )
    _write(
        home / ".env",
        "RETICULUM_STORAGE_PATH=/from/env\nRETICULUM_STORAGE=/from/legacy\n",
    )
    assert paths.resolve_storage_path(home) == "/from/config"


def test_env_path_wins_over_legacy(tmp_path):
    home = _home(tmp_path)
    _write(
        home / ".env",
        "RETICULUM_STORAGE=/from/legacy\nRETICULUM_STORAGE_PATH=/from/env\n",
    )
    assert paths.resolve_storage_path(home) == "/from/env"


def test_legacy_key_is_the_third_step(tmp_path):
    home = _home(tmp_path)
    _write(home / ".env", "RETICULUM_STORAGE=/from/legacy\n")
    assert paths.resolve_storage_path(home) == "/from/legacy"


def test_default_is_the_home_scoped_directory(tmp_path):
    home = _home(tmp_path)
    assert paths.resolve_storage_path(home) == str(
        home / ".reticulum-gateway" / "storage"
    )


def test_empty_values_fall_through(tmp_path):
    home = _home(tmp_path)
    _write(
        home / "config.yaml",
        'platforms:\n  reticulum:\n    storage_path: ""\n',
    )
    _write(
        home / ".env",
        "RETICULUM_STORAGE_PATH=\nRETICULUM_STORAGE=''\n",
    )
    assert paths.resolve_storage_path(home) == str(
        home / ".reticulum-gateway" / "storage"
    )


def test_quotes_and_home_expansion(tmp_path, monkeypatch):
    home = _home(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    _write(home / ".env", 'RETICULUM_STORAGE_PATH="~/mesh storage"\n')
    assert paths.resolve_storage_path(home) == str(tmp_path / "mesh storage")


def test_export_spelling_and_last_assignment_wins(tmp_path):
    home = _home(tmp_path)
    _write(
        home / ".env",
        "export RETICULUM_STORAGE_PATH=/first\nRETICULUM_STORAGE_PATH=/second\n",
    )
    assert paths.resolve_storage_path(home) == "/second"


def test_cli_prints_the_path(tmp_path):
    home = _home(tmp_path)
    proc = subprocess.run(
        [sys.executable, "-m", "hermes_reticulum.core.paths", "--home", str(home)],
        env={**os.environ, "PYTHONPATH": str(SRC_DIR)},
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == str(home / ".reticulum-gateway" / "storage")


def test_cli_requires_home(tmp_path):
    proc = subprocess.run(
        [sys.executable, "-m", "hermes_reticulum.core.paths"],
        env={**os.environ, "PYTHONPATH": str(SRC_DIR)},
        text=True,
        capture_output=True,
    )
    assert proc.returncode != 0
    assert "--home" in (proc.stdout + proc.stderr)


def test_bare_interpreter_runs_the_resolver(tmp_path):
    """PYTHONPATH=src python3 -S: no site-packages, no venv, no gateway deps."""
    home = _home(tmp_path)
    python = shutil.which("python3") or sys.executable
    env = {
        "HOME": str(tmp_path),
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONPATH": str(SRC_DIR),
    }
    code = (
        "import hermes_reticulum.core.paths as p;"
        f"print(p.resolve_storage_path({str(home)!r}))"
    )
    proc = subprocess.run(
        [python, "-S", "-c", code], env=env, text=True, capture_output=True
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == str(home / ".reticulum-gateway" / "storage")


def test_load_config_reads_both_list_spellings(tmp_path):
    """The installer classifies plugins.enabled/disabled; both the hand-written
    indented form and PyYAML's same-indent safe_dump form must parse."""
    home = _home(tmp_path)
    _write(
        home / "config.yaml",
        "plugins:\n"
        "  enabled:\n"
        "    - reticulum\n"
        "  disabled:\n"
        "  - mesh-tool-gate\n"
        "platforms:\n"
        "  reticulum:\n"
        "    display_name: 'Mesh Agent: two'\n"
        "    storage_path: /x/y\n",
    )
    cfg = paths.load_config(home)
    assert cfg["plugins"]["enabled"] == ["reticulum"]
    assert cfg["plugins"]["disabled"] == ["mesh-tool-gate"]
    assert cfg["platforms"]["reticulum"]["display_name"] == "Mesh Agent: two"
    assert cfg["platforms"]["reticulum"]["storage_path"] == "/x/y"


def test_load_config_flow_lists_and_comments(tmp_path):
    home = _home(tmp_path)
    _write(
        home / "config.yaml",
        "# comment\n"
        "plugins:\n"
        "  enabled: [reticulum, mesh-tool-gate]  # both\n"
        "  disabled: []\n",
    )
    cfg = paths.load_config(home)
    assert cfg["plugins"]["enabled"] == ["reticulum", "mesh-tool-gate"]
    assert cfg["plugins"]["disabled"] == []


def test_load_config_missing_file_is_empty(tmp_path):
    assert paths.load_config(_home(tmp_path)) == {}


def test_top_level_reticulum_block_is_not_the_documented_key(tmp_path):
    """D5 names platforms.reticulum.storage_path; a top-level reticulum: block
    is not consulted (the card names the platforms key; the adapter's YAML
    bridge does not carry it yet)."""
    home = _home(tmp_path)
    _write(home / "config.yaml", "reticulum:\n  storage_path: /top-level\n")
    assert paths.resolve_storage_path(home) == str(
        home / ".reticulum-gateway" / "storage"
    )
