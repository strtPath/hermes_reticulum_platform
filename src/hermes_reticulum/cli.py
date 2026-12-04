"""The retired ``hermes-reticulum`` console script.

This entry point used to start the standalone bridge. That package is archived,
not gone: its last tree is on branch ``archive/hermes-reticulum-bridge``, tag
``bridge-archive-v0.3.1``. The supported mesh path is the Hermes gateway
plugin (:mod:`hermes_reticulum.plugin`), which runs inside the gateway process,
so there is no standalone process to start and no subcommand to run.

Every invocation prints one sentence naming the archive branch and tag and
exits 2 (``--version`` prints the version plus that sentence and exits 0, and
``--help`` adds the exit-code note). An enabled systemd unit under
``Restart=on-failure`` therefore fails five times and then hits its start limit
instead of stopping cleanly, which is what an operator upgrading across the
retirement needs to see. Nothing here reads configuration, opens a socket, or
touches storage.
"""

from __future__ import annotations

import sys

from hermes_reticulum import __version__

ARCHIVE_BRANCH = "archive/hermes-reticulum-bridge"
ARCHIVE_TAG = "bridge-archive-v0.3.1"

RETIRED = (
    "The standalone bridge is retired: its code is archived on branch "
    f"{ARCHIVE_BRANCH} (tag {ARCHIVE_TAG}), and the supported mesh path is the "
    "Hermes gateway plugin, which runs inside the gateway process."
)

EXIT_NOTE = (
    "Exit code: 2 for every invocation except --version, which exits 0. A "
    "systemd unit with Restart=on-failure therefore restarts five times and "
    "then hits its start limit instead of stopping cleanly."
)

REMOVED_SUBCOMMANDS = ("address", "run", "status")


def _help_text() -> str:
    return "\n".join(
        (
            f"hermes-reticulum {__version__}",
            "",
            RETIRED,
            "",
            "Subcommands removed with the bridge: " + ", ".join(REMOVED_SUBCOMMANDS) + ".",
            "To read the node's LXMF address, look at the node in Sideband or on",
            "the RNode display.",
            "",
            EXIT_NOTE,
        )
    )


def main(argv=None) -> int:
    """Print the retirement sentence and return the documented exit code."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "--version":
        print(f"hermes-reticulum {__version__}")
        print(RETIRED)
        return 0
    if args and args[0] in ("-h", "--help"):
        print(_help_text())
        return 2
    print(RETIRED, file=sys.stderr)
    return 2


if __name__ == "__main__":  # pragma: no cover - module-run convenience
    raise SystemExit(main())
