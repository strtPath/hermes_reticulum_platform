#!/usr/bin/env python3
"""
CLI entry point for Hermes for Reticulum.

Usage:
    hermes-reticulum              # Start the bridge (default)
    hermes-reticulum --announce   # Start and announce
    hermes-reticulum --status     # Show bridge status
    hermes-reticulum --address    # Print the LXMF address only
"""

import argparse
import logging
import os
import sys
from pathlib import Path

from hermes_reticulum import __version__
from hermes_reticulum.bridge.bridge import LXMFBridge
from hermes_reticulum.bridge.hermes_client import HermesClient
from hermes_reticulum.bridge.preflight import run_preflight
from hermes_reticulum.core.acl import AccessControl
from hermes_reticulum.utils import expand_path


def _load_dotenv():
    """Load .env file from project root if python-dotenv is available."""
    try:
        from dotenv import load_dotenv

        # Look for .env in CWD and project root
        candidates = [
            Path.cwd() / ".env",
            Path(__file__).resolve().parent.parent.parent.parent / ".env",
        ]
        for candidate in candidates:
            if candidate.exists():
                load_dotenv(candidate)
                return
    except ImportError:
        pass  # python-dotenv not installed — rely on OS env only


def setup_logging(verbose: bool = False):
    """Configure logging for the bridge."""
    level = logging.DEBUG if verbose else logging.INFO
    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    logging.basicConfig(level=level, format=fmt, datefmt="%Y-%m-%d %H:%M:%S")


def cmd_run(args):
    """Start the bridge and run until interrupted.

    This release carries the core chat path only: an LXMF router, the ACL
    gate, and the Hermes subprocess client. The slash-command dispatcher,
    the local control endpoint, and the tool gate are not part of it, so
    nothing here constructs or imports them.
    """
    setup_logging(args.verbose)
    logger = logging.getLogger("hermes_reticulum.bridge.cli")

    # Build configuration from env / args
    display_name = args.display_name or os.getenv("RETICULUM_DISPLAY_NAME", "Hermes for Reticulum")
    storage = expand_path(args.storage or os.getenv("RETICULUM_STORAGE", None))
    stamp_cost = args.stamp_cost or int(os.getenv("RETICULUM_STAMP_COST", "8"))
    rns_config = expand_path(args.rns_config or os.getenv("RETICULUM_CONFIG", None))
    hermes_bin = expand_path(args.hermes_bin or os.getenv("HERMES_BIN", "hermes"))
    timeout = args.timeout or int(os.getenv("HERMES_TIMEOUT", "300"))

    # Initialize components
    acl = AccessControl()

    # Preflight: check hermes binary, storage, config, plugins.
    # Log results; do NOT exit — HermesClient will raise its own
    # RuntimeError if the binary is genuinely missing.
    pf = run_preflight(hermes_bin=hermes_bin, storage=storage)
    if pf.ok:
        logger.info("Preflight: all checks passed")
        for c in pf.checks:
            logger.debug("  %s", c)
    else:
        logger.error("Preflight FAILED:")
        for line in pf.render().split("\n"):
            if line.strip():
                logger.error("  %s", line.strip())
        # Let HermesClient raise its own error — but only if the binary
        # is the blocker. If storage/config are the only issues, the
        # bridge can still start (identity gets created, config uses
        # defaults).
        if "Hermes binary" in pf.render() and "✗" in pf.render():
            sys.exit(1)
    for w in pf.warnings:
        logger.warning("Preflight: %s", w)
    for c in pf.checks:
        logger.info("Preflight: %s", c)

    hermes = HermesClient(hermes_bin=hermes_bin, timeout=timeout)

    bridge = LXMFBridge(
        display_name=display_name,
        storage_path=storage,
        stamp_cost=stamp_cost,
        rns_config_path=rns_config,
    )

    # Wire up: LXMF message → ACL check → profile → Hermes → reply
    def handle_message(source_hash: str, content: str, profile=None) -> str | None:
        if not acl.is_allowed(source_hash):
            logger.info("Message from %s rejected by ACL", source_hash[:16])
            return "⛔ Access not authorized."

        # Build prompt with adaptive instruction from profile
        if profile and profile.instruction:
            prompt = f"{profile.instruction}\n\nUser: {content}"
        else:
            prompt = content

        return hermes.chat(prompt)

    bridge.set_message_handler(handle_message)

    # Start
    logger.info("Display name: %s", display_name)
    logger.info("ACL mode: %s", acl.mode)
    logger.info("Hermes binary: %s", hermes_bin)
    logger.info("Timeout: %ds", timeout)
    logger.warning(
        "Slash commands are unavailable in this build: the command dispatcher, "
        "control endpoint and tool gate are not installed. Messages are "
        "forwarded to Hermes as plain chat."
    )

    bridge.run_forever()


def _delivery_address(storage: str) -> str:
    """
    Compute the LXMF *delivery-destination* hash for the on-disk identity.

    This is the address the running bridge actually announces and replies from —
    i.e. ``LXMRouter.register_delivery_identity`` ->
    ``RNS.Destination(identity, IN, SINGLE, "lxmf", "delivery").hash``.

    Do NOT print ``identity.hash`` here: that is the bare *identity* hash, which
    is a different 32-byte value and is NOT the address a client should message.
    Confusing the two is what made the bridge look like it was "changing
    identities" across restarts.
    """
    import RNS

    RNS.Reticulum()  # init shared instance so Destination can register
    identity = RNS.Identity.from_file(os.path.join(storage, "hermes_identity"))
    destination = RNS.Destination(
        identity, RNS.Destination.IN, RNS.Destination.SINGLE, "lxmf", "delivery"
    )
    return RNS.prettyhexrep(destination.hash)


def cmd_address(args):
    """Print the LXMF delivery address of the existing identity."""
    setup_logging(False)

    storage = expand_path(args.storage or os.getenv("RETICULUM_STORAGE") or "~/.lxmf/storage")
    identity_path = os.path.join(storage, "hermes_identity")

    if not os.path.exists(identity_path):
        print(f"No identity found at {identity_path}")
        print("Run 'hermes-reticulum' first to generate one.")
        sys.exit(1)

    print(f"LXMF Address: {_delivery_address(storage)}")


def cmd_status(args):
    """Show bridge status."""
    setup_logging(False)

    storage = expand_path(args.storage or os.getenv("RETICULUM_STORAGE") or "~/.lxmf/storage")
    identity_path = os.path.join(storage, "hermes_identity")
    acl = AccessControl()

    print("═══ Hermes for Reticulum ═══")
    print(f"  Version:   {__version__}")
    print(f"  Storage:   {storage}")
    print(f"  Identity:  {'found' if os.path.exists(identity_path) else 'not created yet'}")
    print(f"  ACL mode:  {acl.mode}")
    print()

    # Preflight check
    pf = run_preflight(storage=storage)
    print("  Preflight:")
    for line in pf.render().split("\n"):
        if line.strip():
            print(f"  {line}")
    print()

    if os.path.exists(identity_path):
        import RNS

        print(f"  Address:   {_delivery_address(storage)}")

        # Show RNS interfaces
        print()
        print("  RNS Interfaces:")
        try:
            rns = RNS.Reticulum()
            for iface in rns.interfaces:
                print(f"    - {iface}")
        except Exception:
            print("    (unable to list interfaces)")
    else:
        print("  Run 'hermes-reticulum' to initialize.")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hermes-reticulum",
        description="Hermes for Reticulum — AI agent on the mesh network",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--storage", "-s",
        help="Storage path for identity/messages (default: env RETICULUM_STORAGE)",
    )

    sub = parser.add_subparsers(dest="command", help="Command to run")

    run_p = sub.add_parser(
        "run",
        help="Start the bridge",
        parents=[common],
        description="Start the bridge (default when no subcommand is given).",
    )
    run_p.add_argument("--display-name", "-n", help="Display name on the mesh")
    run_p.add_argument("--stamp-cost", type=int, help="LXMF stamp cost")
    run_p.add_argument("--rns-config", help="Path to Reticulum config dir")
    run_p.add_argument("--hermes-bin", help="Path to hermes CLI binary")
    run_p.add_argument("--timeout", type=int, help="Hermes timeout in seconds")
    run_p.add_argument("--verbose", "-v", action="store_true", help="Debug logging")
    run_p.set_defaults(func=cmd_run)

    sub.add_parser("address", help="Show LXMF address", parents=[common]).set_defaults(
        func=cmd_address
    )
    sub.add_parser("status", help="Show bridge status", parents=[common]).set_defaults(
        func=cmd_status
    )
    return parser


def main():
    _load_dotenv()  # Load .env before any command parsing
    parser = _build_parser()
    argv = sys.argv[1:]

    # No subcommand → default to "run".
    #
    # "run"'s flags are a superset of the parser's own options (--storage /
    # --verbose are shared via the `common` parent), so the single re-parse is
    # valid: every argv token a bare invocation can carry is also recognized
    # by the "run" parser. (Do NOT pre-parse with the main parser first — the
    # old default path re-ran the main parser over argv, which rejected
    # run-only flags like --stamp-cost with "unrecognized arguments".)
    #
    # Top-level -h/--help/--version stay with the main parser; rewriting them
    # into "run" made --version an unrecognized argument.
    if argv and argv[0] in ("-h", "--help", "--version"):
        pass
    elif not argv or argv[0].startswith("-") or argv[0] not in ("run", "address", "status"):
        argv = ["run"] + argv

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
