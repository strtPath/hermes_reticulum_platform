"""The console script is a one-sentence retirement shim (card A30, row 3).

The standalone bridge is archived, so ``hermes-reticulum`` must never look
like it works: no arguments and each removed subcommand print the archive
sentence and exit 2, ``--version`` prints the version plus that sentence and
exits 0, and ``--help`` prints the sentence with the exit-code note and exits
2. The entry point mapping is asserted in the same test — a shim nobody points
at is not reachable.

Run with: venv/bin/python -m pytest tests/test_cli_shim.py -q
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from hermes_reticulum import __version__

REPO = Path(__file__).resolve().parents[1]

# Exactly what the console script does: import main and exit with its return.
_RUN = "import sys; from hermes_reticulum.cli import main; sys.exit(main())"

BRANCH = "archive/hermes-reticulum-bridge"
TAG = "bridge-archive-v0.3.1"


def _run(*args):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(REPO / "src"), env.get("PYTHONPATH", "")]
    ).rstrip(os.pathsep)
    return subprocess.run(
        [sys.executable, "-c", _RUN, *args],
        cwd=str(REPO),
        env=env,
        capture_output=True,
        text=True,
    )


def test_console_script_prints_the_retirement_sentence():
    # No arguments: one line on stderr naming the branch and tag, exit 2.
    proc = _run()
    assert proc.returncode == 2, proc.stderr
    assert proc.stdout == ""
    lines = proc.stderr.strip().splitlines()
    assert len(lines) == 1, f"expected one line on stderr, got {lines!r}"
    assert BRANCH in lines[0] and TAG in lines[0], lines[0]

    # --version: the version AND the sentence, exit 0.
    proc = _run("--version")
    assert proc.returncode == 0, proc.stderr
    assert proc.stderr == ""
    first = proc.stdout.splitlines()[0]
    assert __version__ in first, first
    assert BRANCH in proc.stdout and TAG in proc.stdout, proc.stdout

    # address / run / status: the sentence, exit 2, on stderr.
    for sub in ("address", "run", "status"):
        proc = _run(sub)
        assert proc.returncode == 2, (sub, proc.stderr)
        assert proc.stdout == "", sub
        assert BRANCH in proc.stderr and TAG in proc.stderr, (sub, proc.stderr)

    # --help: the sentence plus the exit-code note, exit 2.
    proc = _run("--help")
    assert proc.returncode == 2
    assert BRANCH in proc.stdout and TAG in proc.stdout, proc.stdout
    assert "Exit code: 2" in proc.stdout, proc.stdout

    # The entry point is the shim module, not the archived bridge CLI.
    pyproject = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    assert 'hermes-reticulum = "hermes_reticulum.cli:main"' in pyproject
