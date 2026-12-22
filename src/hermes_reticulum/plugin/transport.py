"""
LXMF-backed transport for the Reticulum gateway platform adapter.

Implements the ``Transport`` protocol declared in ``adapter.py`` on top of
a real RNS/LXMF stack (RNS 1.5.x / LXMF 1.1.x):

- ``send_to`` builds an ``LXMessage`` and hands it to the router; a False
  return (no interface could carry the packet) is a normal result, never
  an exception (spec section 6: transient failure).
- Delivery / failure callbacks fire on the RNS thread; the adapter already
  hops threads with ``loop.call_soon_threadsafe``, so this module makes
  plain calls and owns no asyncio state (spec section 5).
- Announce cadence: the periodic re-announce is driven by this module's
  daemon thread; the interval rules are the ones the bridge earned — 0
  disables, below-floor is rejected, nan/inf are rejected — and invalid
  values fail loudly at startup rather than substituting a cadence (spec
  section 11).
- Shared-instance mode (spec section 13): RNS owns reconnect internally
  (LocalInterface auto-reconnects), so there is NO reattach/polling/
  supervision loop here — the transport is simply restartable and logs
  the final instance state (with the RNS version, which a shared
  instance couples by start order with no warning).

Configuration for the YAML-bridged keys (display_name, announce_interval)
is read from the scoped env reader FIRST, then ``PlatformConfig.extra``,
then the named constructor argument — never ``os.getenv`` (spec section
16: under multiplexing a raw env read silently returns the default
profile's value). Env-first is the gateway contract (spec section 17.5):
an operator's ``.env`` value beats a YAML key even when the YAML bridge
has also seeded that key into ``extra``. ``storage_path`` keeps its own
older chain (extra > named argument > env, card A20).
"""

import logging
import math
import os
import threading
import time
import unicodedata
from collections.abc import Callable
from typing import Any

import LXMF
import RNS
from gateway.platforms._shared import get_scoped_secret as _get_scoped_secret

from hermes_reticulum.core import paths as _core_paths
from hermes_reticulum.core.drop_log import DropLogger
from hermes_reticulum.plugin import delivery, identity_guard
from hermes_reticulum.plugin.identity_guard import (  # noqa: F401
    IdentityInUse,
    RnsInstanceConflict,
)
from hermes_reticulum.utils import expand_path

logger = logging.getLogger("hermes_reticulum.transport")


def current_hermes_home() -> str:
    """Resolve the profile home at call time: override -> HERMES_HOME -> default.

    ``hermes_constants`` ships with Hermes, not with this package; import it
    lazily so a bare checkout or CI-stub run does not fail at import.  Callers
    invoke this at adapter/transport construction, never at module import: a
    module-level constant would freeze the first profile's home for every later
    adapter in the process.
    """
    try:
        from hermes_constants import get_hermes_home
    except ImportError:
        env_home = os.environ.get("HERMES_HOME", "").strip()
        if env_home:
            return expand_path(env_home)
        return str(os.path.join(os.path.expanduser("~"), ".hermes"))
    return str(get_hermes_home())


def _norm_storage_path(path: str) -> str:
    return os.path.realpath(os.path.abspath(os.path.expanduser(str(path))))


def reset_process_guard_state_for_tests() -> None:
    """Clear the process-wide identity/instance guard state (tests only)."""
    identity_guard.reset_process_state_for_tests()


# One WARNING per source per minute for dropped inbound messages: the volume
# is attacker-controlled and these lines are written on the RNS thread.
_drop_log = DropLogger(logger)

# Floor for the periodic re-announce cadence (minutes), matching
# core/bridge.py: below this the re-announce broadcast becomes a spam
# loop that burns mesh bandwidth. 0 is legal and means "disable
# periodic re-announce" (receive-only nodes).
MIN_ANNOUNCE_INTERVAL_MIN = 1.0

# The spec default is 60 minutes (the bridge's standalone default is 30;
# do not copy it — a gateway-connected node is re-announced more rarely
# and must not spam a shared mesh).
DEFAULT_ANNOUNCE_INTERVAL_MIN = 60.0

# Propagation node policy. "auto" lets LXMF autopeer with a node it discovers;
# a 32-hex destination hash pins one explicitly (a user's own node, or one they
# trust). "off" disables propagated delivery entirely, so a pathless reply fails
# instead of parking somewhere.
PROPAGATION_MODE_AUTO = "auto"
PROPAGATION_MODE_OFF = "off"
PROPAGATION_MODE_PINNED = "pinned"


def validate_propagation_node(
    value: Any, source: str = "propagation node"
) -> tuple[str, str | None]:
    """Parse the propagation setting into (mode, destination_hash).

    Accepted forms:

    - ``auto`` (or empty/unset) -> autopeer, LXMF's own default behaviour.
    - ``off`` -> never propagate; a pathless reply fails honestly.
    - a 32-character hex destination hash -> pin that node.

    Anything else raises, at startup, rather than silently falling back to a
    different delivery policy: this setting decides whether a reply can reach a
    phone that is offline, so a typo must not quietly change the answer.
    """
    if value is None:
        return PROPAGATION_MODE_AUTO, None
    text = str(value).strip()
    if not text:
        return PROPAGATION_MODE_AUTO, None
    lowered = text.lower()
    if lowered == PROPAGATION_MODE_AUTO:
        return PROPAGATION_MODE_AUTO, None
    if lowered == PROPAGATION_MODE_OFF:
        return PROPAGATION_MODE_OFF, None
    if len(lowered) != 32 or any(c not in "0123456789abcdef" for c in lowered):
        raise ValueError(
            f"Invalid {source}={value!r}: expected 'auto', 'off', or a "
            f"32-character hex destination hash."
        )
    return PROPAGATION_MODE_PINNED, lowered


MAX_DISPLAY_NAME_BYTES = 64

# Character classes a display name may never carry (see
# validate_display_name). Cc covers C0/DEL/C1 controls — including
# U+0085 NEL, a line break to several log consumers; Zl/Zp are U+2028
# LINE SEPARATOR and U+2029 PARAGRAPH SEPARATOR, line breaks of their own.
# Cf (zero-width joiners, marks) is deliberately ALLOWED: emoji names
# depend on ZWJ. Bidi overrides are rejected by codepoint range instead
# of category (they are Cf members we cannot afford to keep): a name
# full of U+202E renders as something it isn't in a peer's contact list.
_NAME_FORBIDDEN_CATEGORIES = frozenset({"Cc", "Zl", "Zp"})
_BIDI_OVERRIDE_RANGES = ((0x202A, 0x202E), (0x2066, 0x2069))


def _name_char_forbidden(ch: str) -> bool:
    return (
        unicodedata.category(ch) in _NAME_FORBIDDEN_CATEGORIES
        or any(lo <= ord(ch) <= hi for lo, hi in _BIDI_OVERRIDE_RANGES)
    )


def validate_display_name(value: Any, source: str) -> str:
    """Coerce and police a display name before it is announced mesh-wide.

    The YAML bridge seeds the RAW config value into ``extra`` (gateway
    contract), so anything YAML can express can arrive here: an unquoted
    ``123`` is an int, ``true`` a bool. Booleans raise before coercion —
    the same ruling as cadences: a typo must not announce a silently
    plausible value (``display_name: true`` would air "True"). Numbers
    coerce (123 becomes "123"); a bare ``0`` is then the name "0", as
    consistent as any other int. Coerce to str and strip (the env path
    already strips; the YAML path must not skip it), then reject:

    * control characters (Unicode category Cc — C0, DEL, and C1 controls
      including U+0085 NEL), line/paragraph separators (Zl/Zp), and bidi
      overrides (U+202A-U+202E, U+2066-U+2069) — the name is msgpacked
      into the LXMF announce app_data and interpolated into log lines, so
      a newline forges log output and a bidi override renders the name as
      something it isn't. Format characters (Cf) stay allowed: emoji
      names depend on zero-width joiners;
    * more than MAX_DISPLAY_NAME_BYTES UTF-8 bytes — every byte is airtime
      in every announce on a LoRa link, and there is no cap downstream.

    An empty (or whitespace-only) name returns "" and the transport keeps it
    empty: an unnamed node registers its destination but does not announce
    (Card A32). Invalid content raises ValueError at startup. A peer's
    display name is never validated here and is never trusted: it is a
    cosmetic label, not an identity (identity on the mesh is the destination
    hash).
    """
    if isinstance(value, bool):
        raise ValueError(
            f"Invalid {source}={value!r}: booleans are not display names "
            "(an unquoted YAML 'true' would air 'True' mesh-wide)."
        )
    raw = str(value)
    # Scan BEFORE strip: C1 NEL and the line/paragraph separators are
    # Python whitespace, so stripping first would erase them and let a
    # hostile name silently fall through to the default — the swallow is
    # the bug this ordering prevents. Legitimate padding ("  Mesh Relay  ")
    # contains no forbidden char and still strips clean.
    if any(_name_char_forbidden(ch) for ch in raw):
        raise ValueError(
            f"Invalid {source}={raw!r}: display names may not contain "
            "control characters, line/paragraph separators, or bidi "
            "overrides — they are announced mesh-wide and interpolated "
            "into log lines."
        )
    name = raw.strip()
    if not name:
        return ""
    size = len(name.encode("utf-8"))
    if size > MAX_DISPLAY_NAME_BYTES:
        raise ValueError(
            f"Invalid {source}: display name is {size} UTF-8 bytes; the cap "
            f"is {MAX_DISPLAY_NAME_BYTES} (every byte is airtime in every "
            "announce)."
        )
    return name


def validate_announce_interval(value: Any, source: str = "announce interval") -> float:
    """Validate an announce interval in minutes.

    Accepted: a finite number >= 0, where 0 disables periodic
    re-announce. Rejected (ValueError, at startup): booleans (a YAML
    typo like ``announce_interval: true`` would become ``float(True)
    == 1.0`` and silently buy the minimum cadence) and the SAME typo
    arriving as the stringified env copy — ``"True"``/``"False"`` in
    any case — because the two carriers must fail with the same
    message; a reader who sees "expected a number of minutes" for a
    value that reads like a boolean in config.yaml chases the wrong
    bug; non-numeric input, negatives, values strictly between 0
    and MIN_ANNOUNCE_INTERVAL_MIN, and nan/inf/-inf (these pass a naive
    range check — every comparison with nan is False — and then break
    the scheduler).

    This mirrors the bridge's hard-won validation (core/bridge.py):
    invalid values fail loudly instead of silently substituting a
    different cadence.
    """
    if isinstance(value, bool):
        raise ValueError(
            f"Invalid {source}={value!r}: booleans are not cadences "
            "(true would silently become a 1-minute announce floor)."
        )
    if isinstance(value, str) and value.strip().lower() in ("true", "false"):
        raise ValueError(
            f"Invalid {source}={value!r}: booleans are not cadences "
            "(true would silently become a 1-minute announce floor)."
        )
    try:
        interval = float(value)
    except (TypeError, ValueError):
        raise ValueError(
            f"Invalid {source}={value!r}: expected a number of minutes "
            f"(e.g. 1, 60; 0 disables periodic re-announce)."
        ) from None
    if not math.isfinite(interval) or interval < 0:
        raise ValueError(
            f"Invalid {source}={value!r}: must be a finite number >= 0 "
            f"(nan/inf are not valid cadences)."
        )
    if 0 < interval < MIN_ANNOUNCE_INTERVAL_MIN:
        raise ValueError(
            f"{source}={value!r} min is below the minimum "
            f"{MIN_ANNOUNCE_INTERVAL_MIN:g} min — that cadence would spam "
            f"the mesh. Use 0 to disable, or at least "
            f"{MIN_ANNOUNCE_INTERVAL_MIN:g} minutes."
        )
    return interval


class ReticulumTransport:
    """Real LXMF-backed implementation of the ``Transport`` protocol."""

    def __init__(
        self,
        display_name: Any = None,
        announce_interval_min: Any = None,
        storage_path: str | None = None,
        rns_config_path: str | None = None,
        require_shared_instance: bool | None = None,
        extra: dict | None = None,
        hermes_home: str | None = None,
        owner_profile: str | None = None,
    ):
        """Build the transport. For the YAML-bridged keys settings come
        from the scoped env reader first (the gateway contract, see
        below), then ``extra`` (the adapter's PlatformConfig.extra),
        then the named argument, then defaults; ``storage_path`` keeps
        its own chain (``extra``, then its named argument, then the env
        reader, then the per-profile default from ``core.paths``).
        Raises ValueError on an invalid announce interval (fail loudly at
        startup).

        Precedence for the YAML-bridged keys is the gateway contract
        (spec section 17.5, card A7 ruling), not a free choice: the
        bridge writes env only when the operator has NOT set the
        variable, yet seeds the raw YAML value into ``extra``
        regardless — so reading ``extra`` first here would let a YAML
        key outrank the operator's .env and make the documented
        contract a lie. Chain: scoped env reader > extra > named
        argument > default."""
        extra = dict(extra or {})
        # Resolve the profile home at construction, never at import.  The
        # adapter hands in the home it captured when it was constructed; a
        # directly-built transport resolves it now.  Either way a second
        # profile in the same process cannot inherit the first one's home.
        self._hermes_home = (
            str(hermes_home) if hermes_home else current_hermes_home()
        )
        self.owner_profile = (
            owner_profile
            if owner_profile not in (None, "", "default")
            else None
        )
        self._name_lock = threading.Lock()
        with self._name_lock:
            raw_display = _get_scoped_secret("RETICULUM_DISPLAY_NAME")
            display_source = "RETICULUM_DISPLAY_NAME"
            if raw_display is None:
                raw_display = extra.get("display_name")
                display_source = "extra['display_name']"
            if raw_display is None:
                raw_display = display_name
                display_source = "display_name argument"
            # validate_display_name coerces the raw value the YAML bridge
            # seeds into extra (an unquoted 123 is an int, true is a
            # bool — bools raise, numbers coerce) and rejects content
            # that cannot be announced. Empty-after-strip stays empty: an
            # unnamed node registers but does not announce (Card A32).
            self._display_name = ""
            if raw_display is not None:
                self._display_name = validate_display_name(
                    raw_display, display_source
                )
        raw_interval = _get_scoped_secret("RETICULUM_ANNOUNCE_INTERVAL")
        interval_source = "RETICULUM_ANNOUNCE_INTERVAL"
        if raw_interval is None:
            raw_interval = extra.get("announce_interval")
            interval_source = "extra['announce_interval']"
        if raw_interval is None:
            raw_interval = announce_interval_min
            interval_source = "announce_interval_min argument"
        if raw_interval is None:
            raw_interval = DEFAULT_ANNOUNCE_INTERVAL_MIN
            interval_source = "the default announce interval"
        self.announce_interval_min = validate_announce_interval(
            raw_interval, interval_source
        )

        extra_storage = extra.get("storage_path")
        env_storage = _get_scoped_secret("RETICULUM_STORAGE_PATH")
        raw_storage = extra_storage or storage_path or env_storage
        self._using_home_default = False
        if raw_storage:
            self.storage_path = expand_path(raw_storage)
        else:
            self.storage_path = expand_path(
                _core_paths.resolve_storage_path(self._hermes_home)
            )
            self._using_home_default = (
                _norm_storage_path(self.storage_path)
                == _norm_storage_path(
                    _core_paths.default_storage_path(self._hermes_home)
                )
            )
        raw_rns_config = (
            extra.get("rns_config_path")
            or rns_config_path
            or _get_scoped_secret("RETICULUM_RNS_CONFIG_PATH")
        )
        self.rns_config_path = str(raw_rns_config) if raw_rns_config else None
        # Propagation policy: who carries a reply when the peer has no path.
        # "auto" autopeers, "off" disables, or a 32-hex hash pins one node.
        raw_propagation = extra.get("propagation_node")
        if raw_propagation is None:
            raw_propagation = _get_scoped_secret("RETICULUM_PROPAGATION_NODE")
        self.propagation_mode, self.propagation_node_hash = (
            validate_propagation_node(raw_propagation, "RETICULUM_PROPAGATION_NODE")
        )
        # True until a send proves otherwise: the adapter reads this to pace
        # chunks, and a first chunk should never be delayed on a guess.
        self._last_send_direct = True
        # Shared-instance mode is operator policy, not env state: take it
        # only from the explicit argument or PlatformConfig.extra.
        self.require_shared_instance = bool(
            require_shared_instance
            if require_shared_instance is not None
            else bool(extra.get("require_shared_instance", False))
        )

        self.reticulum: RNS.Reticulum | None = None
        self.router: LXMF.LXMRouter | None = None
        self.identity: RNS.Identity | None = None
        self.destination: RNS.Destination | None = None
        self._started = False
        # Periodic re-announce scheduler (set up on start, torn down on stop).
        self._announce_timer: threading.Thread | None = None
        self._announce_timer_stop: threading.Event | None = None
        # The cadence the live timer was armed with, so tests can assert the
        # scheduler carries the configured interval rather than any value.
        self._announce_timer_interval: float | None = None
        # Set by abort_probes()/stop() to end path probes promptly.
        self._probe_stop = threading.Event()
        # Destinations this node has actually DELIVERED to (terminal state
        # DELIVERED only — SENT can be minted by a propagation node
        # accepting a message the peer never receives; rejection replies
        # carry note_proven=False and mint nothing). The probe
        # re-request budget is keyed on this,
        # not on received announces: a stranger mints an announce with a few
        # milliseconds of their own CPU, while proven delivery is minted
        # only by being a real peer (Greptile P2 on PR #10). Survives
        # transport restart — it records a relationship, not a session.
        self._delivery_proven: set = set()

        # Per-message delivery/failure callbacks registered through the
        # protocol. LXMF fires the per-message callback with the message
        # itself, so we wrap each registration.
        self._inbound_cb: Callable | None = None
        self._outbound_cb: Callable | None = None
        self._failed_cb: Callable | None = None

        # A17: the held flock fd and the effective RNS instance settings this
        # start logged/checked against.  None until start().
        self._identity_lock_fd: int | None = None
        self._instance_configdir: str | None = None
        self._instance_shared: bool | None = None
        self._instance_owner: str = self._profile_label()

    # ── Display name ───────────────────────────────────────────────────

    @property
    def display_name(self) -> str:
        with self._name_lock:
            return self._display_name

    def set_display_name(self, name: str) -> None:
        """Change the announced display name at runtime, no restart.

        Updates ``destination.display_name`` (which LXMF's
        ``get_announce_app_data`` reads per-announce to build the versioned
        app_data blob) rather than re-pointing ``set_default_app_data`` —
        the override would replace LXMF's complete msgpack announce blob
        (name, stamp cost, compression support) with a bare UTF-8 string,
        dropping the stamp cost and the versioned announce format. Fires an
        immediate announce so peers see the new name without waiting a full
        interval (spec section 12). Once the transport has started and an
        interval was configured, a rename also starts the periodic timer if
        it was not running (D2). Clearing the name stops the timer and
        announces nothing; the destination stays registered (D5).
        """
        # Same hygiene as at startup: a runtime rename is announced just
        # as loudly, so it goes through the same coercion and rejects
        # control characters / over-long names with ValueError.
        validated = validate_display_name(name or "", "set_display_name")
        with self._name_lock:
            self._display_name = validated
        destination = self.destination
        if destination is not None:
            # LXMF reads this attribute (not default_app_data) to build the
            # versioned announce, so assigning it keeps the full blob intact.
            destination.display_name = validated
        if not validated:
            # D5: clearing is a supported state change. Keep the destination
            # registered, stop re-announcing, and do not burn a LoRa announce
            # to change nothing (an explicit announce carries a zero-length
            # name rather than the old one).
            self._stop_announce_timer()
            logger.info("Display name cleared; node will not announce")
            return
        if destination is not None:
            try:
                destination.announce()
                logger.info("Announced display name change to %s", validated)
            except Exception as e:
                logger.warning("Announce after rename failed: %s", e)
        if (
            self._started
            and self.announce_interval_min
            and self.announce_interval_min > 0
            and self._announce_timer is None
        ):
            self._start_announce_timer(self.announce_interval_min)
            logger.info(
                "Periodic re-announce every %.0f min (display name %s)",
                self.announce_interval_min, validated,
            )
        logger.info("Display name changed to %s", validated)

    # ── Lifecycle ──────────────────────────────────────────────────────

    @property
    def is_running(self) -> bool:
        return self._started

    def _profile_label(self) -> str:
        return identity_guard.profile_label(self.owner_profile)

    def _effective_rns_settings(self) -> tuple[str, bool]:
        """Return ``(config_dir, require_shared_instance)`` this adapter resolves.

        Mirrors RNS's own default when no ``rns_config_path`` is configured:
        ``/etc/reticulum`` if it holds a config, else the user config dir, else
        ``~/.reticulum``.  The value is what the single live instance is
        compared against (D2) and what the INFO line names.
        """
        if self.rns_config_path:
            configdir = os.path.abspath(
                os.path.expanduser(str(self.rns_config_path))
            )
        else:
            userdir = os.path.expanduser("~")
            etc_dir = "/etc/reticulum"
            xdg_dir = os.path.join(userdir, ".config", "reticulum")
            if os.path.isdir(etc_dir) and os.path.isfile(
                os.path.join(etc_dir, "config")
            ):
                configdir = etc_dir
            elif os.path.isdir(xdg_dir) and os.path.isfile(
                os.path.join(xdg_dir, "config")
            ):
                configdir = xdg_dir
            else:
                configdir = os.path.join(userdir, ".reticulum")
        return configdir, bool(self.require_shared_instance)

    def _release_identity_lock(self) -> None:
        fd = getattr(self, "_identity_lock_fd", None)
        if fd is not None:
            identity_guard.release_identity_lock(self.storage_path, fd)
            self._identity_lock_fd = None

    def start(self) -> None:
        """Start the transport, claiming this profile's identity path first.

        A17: the profile home is resolved by the transport (from the home the
        adapter captured at construction), the single RNS instance's effective
        settings are checked against the live one (D2), and the storage path is
        claimed with an exclusive flock before the identity is created or
        loaded.  The claim is released on any failure and in ``stop()``.
        """
        if getattr(RNS.Transport, "_should_run", True) is False:
            # Let the stack method raise the same restart-gate error it always
            # has, ahead of any claim or directory work.
            self._start_stack()
            return
        if self._started:
            self._start_stack()
            return

        configdir, require_shared = self._effective_rns_settings()
        identity_guard.check_instance_conflict(
            live_instance=RNS.Reticulum.get_instance(),
            config_path=configdir,
            require_shared=require_shared,
            requester=self._profile_label(),
        )
        os.makedirs(self.storage_path, exist_ok=True)
        owner = self._profile_label()
        self._identity_lock_fd = identity_guard.acquire_identity_lock(
            self.storage_path, owner=owner, requester=owner
        )
        try:
            self._start_stack()
        except BaseException:
            self._release_identity_lock()
            raise

    def _start_stack(self) -> None:
        """Start the RNS instance, the LXMF router, and our delivery
        identity. Idempotent while up; a start after ``stop()`` re-initialises
        the LXMF layer (teardown dropped the router and identity) and reuses
        the live RNS instance, which is a strict process singleton and cannot
        be re-created without killing the process. No reattach/supervision
        loop: RNS owns reconnect internally (spec section 13)."""
        # A previous RNS exit handler in this process (RNS.exit(), or the
        # atexit hook it registers) set Transport._should_run False, and
        # nothing in RNS ever sets it back: every transport loop is gone for
        # the life of the process. owner and ready stay set, so the ownership
        # and readiness guards below would both pass and start() would report
        # "connected" over a stack that processes nothing. This has to sit
        # ahead of the idempotent return: a live adapter whose daemon died
        # under it is still _started, and a repeat start() would otherwise
        # return "already started" about dead loops.
        if getattr(RNS.Transport, "_should_run", True) is False:
            raise RuntimeError(
                "RNS Transport is no longer running in this process: its exit "
                "handler ran and set Transport._should_run = False, and RNS "
                "never re-arms it — restart the gateway process to reconnect"
            )

        if self._started:
            logger.info("Transport already started (idempotent start)")
            return

        # A stop() armed the probe-abort flag; a start() after stop() is a
        # supported sequence and must re-arm probing, or every later
        # cold-path send silently skips its request and wait (Greptile P1
        # on PR #10).
        self._probe_stop.clear()

        os.makedirs(self.storage_path, exist_ok=True)

        reticulum_kwargs = {}
        if self.rns_config_path:
            reticulum_kwargs["configdir"] = self.rns_config_path
        if self.require_shared_instance:
            reticulum_kwargs["require_shared_instance"] = True

        self.reticulum = RNS.Reticulum.get_instance()
        if self.reticulum is not None:
            # RNS is a strict process singleton: the constructor raises
            # "Attempt to reinitialise Reticulum, when it was already running"
            # on a second call. A first connect that failed deeper down (LXMF
            # router init, identity registration) leaves the instance running,
            # and the gateway's reconnect loop then dead-ends on that guard
            # forever — the process must restart to recover. Reuse the live
            # instance instead, and re-attempt the LXMF layer below, which is
            # the part that actually failed.
            logger.warning(
                "RNS instance already running in this process; reusing it "
                "for the Reticulum platform connect"
            )
        else:
            self.reticulum = RNS.Reticulum(**reticulum_kwargs)
        self._record_instance_settings()
        self._log_instance_state()

        # No identity argument: RNS 1.5.4's Reticulum exposes no identity to
        # hand over (there is no `internal_identity`), and LXMRouter takes the
        # delivery identity at register_delivery_identity below. This matches
        # how core/bridge.py constructs the router in production.
        self._quarantine_corrupt_ratchets()

        self.router = LXMF.LXMRouter(
            storagepath=str(self.storage_path),
        )
        self._apply_propagation_policy()

        identity_path = f"{self.storage_path}/gateway_identity"
        identity_existed = os.path.exists(identity_path)
        self.identity = self._load_or_create_identity(identity_path)
        self._maybe_warn_storage_migration(created=not identity_existed)

        # RNS refuses to register a second destination with the same hash
        # (Transport.register_destination raises KeyError for any duplicate
        # IN destination). If an earlier connect attempt left this profile's
        # delivery destination registered on the reused RNS singleton — a
        # partially failed attempt, or a reconnect that rebuilt the LXMF
        # layer — the fresh router's register call dies with
        # KeyError('Attempt to register an already registered destination.'),
        # and the gateway reconnect loop can never recover. Drop the stale
        # entry before re-registering.
        self._drop_stale_delivery_destination()

        self.destination = self.router.register_delivery_identity(
            self.identity,
            display_name=self.display_name,
        )
        if self.destination is None:
            raise RuntimeError(
                "register_delivery_identity returned None — a delivery "
                "identity is already registered with this router instance"
            )

        # LXMF's register_delivery_identity already set the destination's
        # default app_data to a callable returning get_announce_app_data(hash)
        # — the versioned msgpack [name, stamp_cost, functionality] blob.
        # Do NOT override with set_default_app_data: that would replace the
        # complete blob with a bare UTF-8 name, dropping stamp cost and the
        # versioned announce format. Runtime renames mutate
        # destination.display_name (set_display_name), which that callable
        # reads per announce.

        # Router-level inbound delivery callback: forward incoming
        # messages (the adapter drains them into its queue).
        self.router.register_delivery_callback(self._on_router_delivery)

        # The transport thread is the stack lifecycle. RNS >= 1.6 starts the
        # transport daemon INSIDE RNS.Reticulum.__init__ itself (Reticulum.py
        # calls RNS.Transport.start(self) unconditionally); calling start() a
        # second time re-creates the daemon's internal path/tunnel
        # destinations and dies with KeyError('Attempt to register an
        # already registered destination.') — the symptom that killed every
        # embedded (no shared rnsd) deployment on first connect.
        # Transport.start() is not idempotent, so never call it on a guess:
        # start only when nobody owns the transport yet, and refuse to report
        # "connected" over a daemon that is not actually running.
        reticulum = self.reticulum
        assert reticulum is not None  # assigned in both branches above
        if reticulum.is_connected_to_shared_instance:
            logger.info(
                "Attached to a shared RNS instance; the daemon owns the "
                "transport thread, so it is not started here"
            )
        else:
            owner = getattr(RNS.Transport, "owner", None)
            if owner is not None and owner is not reticulum:
                raise RuntimeError(
                    "RNS Transport is already owned by another instance; "
                    "Transport.start() is not idempotent, so it cannot be "
                    "restarted here — restart the gateway process"
                )
            if owner is None:
                RNS.Transport.start(reticulum)
            if not getattr(RNS.Transport, "ready", False):
                # A start that died partway leaves owner set and ready unset.
                # Proceeding would report "connected" on a stack that never
                # finished starting, and RNS has no stop/re-arm path, so the
                # process cannot recover in place.
                raise RuntimeError(
                    "RNS Transport is not ready (an earlier start did not "
                    "complete); this process cannot recover in place — "
                    "restart the gateway"
                )

        self._started = True

        # An unnamed node stays silent: the destination is registered (so a
        # peer holding the hash can still reach it) but the adapter does not
        # broadcast. A named node announces now and re-announces on a timer.
        # LXMF does not announce the delivery destination itself. On a shared
        # instance RNS answers path requests and emits a PATH_RESPONSE
        # announce at registration (and again on reconnect); those answer a
        # known hash and are not broadcasts, so they are accepted rather than
        # counted here. interval 0 still means one announce, no timer.
        if self.display_name:
            if self.destination is not None:
                self.destination.announce()
                logger.info("Announced delivery identity %s", self.display_name)
            if self.announce_interval_min and self.announce_interval_min > 0:
                self._start_announce_timer(self.announce_interval_min)
                logger.info(
                    "Periodic re-announce every %.0f min (display name %s)",
                    self.announce_interval_min, self.display_name,
                )
            else:
                logger.info("Periodic re-announce disabled (interval=0)")
            logger.info(
                "LXMF transport started (display name %s, announce every %g min)",
                self.display_name,
                self.announce_interval_min if self.announce_interval_min > 0 else 0,
            )
        else:
            logger.warning(
                "Reticulum: no display name configured — this node will not "
                "announce. Set RETICULUM_DISPLAY_NAME (or the YAML "
                "display_name key) in the profile whose storage path is %s.",
                self.storage_path,
            )
            logger.info(
                "LXMF transport started (silent: no display name; storage %s)",
                self.storage_path,
            )

    def _apply_propagation_policy(self) -> None:
        """Configure the router's outbound propagation node.

        Three modes, from ``RETICULUM_PROPAGATION_NODE`` / PlatformConfig.extra:

        - ``auto``: leave LXMF's own autopeering alone. It peers with nodes it
          discovers, within ``AUTOPEER_MAXDEPTH`` (4) hops.
        - ``off``: disable autopeering and clear any pinned node, so a reply
          with no path fails instead of parking on a third party.
        - a 32-hex hash: pin that node explicitly. Needed for a self-hosted or
          trusted node, because autopeering only sees nodes that happen to
          sync with us and gives no say over which one carries our traffic.

        A pinned hash whose identity is not yet known is not fatal: the node's
        announce populates it, and ``set_outbound_propagation_node`` accepts the
        hash regardless. We log the current knowledge so a misconfigured hash
        is visible rather than silent.
        """
        router = self.router
        if router is None:
            return

        if self.propagation_mode == PROPAGATION_MODE_OFF:
            router.autopeer = False
            try:
                router.set_outbound_propagation_node(None)
            except Exception as e:
                logger.debug("Clearing propagation node failed: %s", e)
            logger.info(
                "Propagation disabled (RETICULUM_PROPAGATION_NODE=off); a reply "
                "with no path to the peer will fail rather than be propagated"
            )
            return

        if self.propagation_mode == PROPAGATION_MODE_AUTO:
            logger.info(
                "Propagation node: auto (LXMF autopeering, max depth %s)",
                getattr(router, "autopeer_maxdepth", "?"),
            )
            return

        dest_hash = bytes.fromhex(self.propagation_node_hash or "")
        try:
            router.set_outbound_propagation_node(dest_hash)
        except Exception as e:
            logger.error(
                "Could not pin propagation node %s: %s",
                (self.propagation_node_hash or "")[:8],
                e,
            )
            return
        known = RNS.Identity.recall(dest_hash) is not None
        logger.info(
            "Propagation node pinned to %s.. (identity %s)",
            (self.propagation_node_hash or "")[:8],
            "known" if known else "not yet announced — awaiting its announce",
        )

    def _log_instance_state(self) -> None:
        """Log which kind of RNS instance we landed on, with the RNS
        version, the instance's effective settings, and its owner profile in
        the same line. A shared instance couples versions by start order with
        no warning (spec section 11), so this line must answer 'which RNS am I
        talking to' and which profile's settings it carries (A17)."""
        r = self.reticulum
        if r.is_shared_instance:
            kind = "shared instance (created this rnsd)"
        elif r.is_connected_to_shared_instance:
            kind = "connected to existing shared instance (rnsd)"
        elif r.is_standalone_instance:
            kind = "standalone instance"
        else:
            kind = "unknown instance state"
        configdir = getattr(self, "_instance_configdir", None)
        shared = getattr(self, "_instance_shared", None)
        owner = getattr(self, "_instance_owner", None)
        if configdir is None or shared is None:
            configdir, shared = self._effective_rns_settings()
        if not owner:
            owner = self._profile_label()
        logger.info(
            "Reticulum instance: %s (RNS %s); config %s, shared=%s, owner=%s",
            kind,
            RNS.__version__,
            configdir,
            shared,
            owner,
        )

    def _record_instance_settings(self) -> None:
        """Record/read the live RNS instance's effective settings and owner."""
        configdir, require_shared = self._effective_rns_settings()
        record = identity_guard.record_instance_settings(
            instance=self.reticulum,
            config_path=configdir,
            require_shared=require_shared,
            owner=self._profile_label(),
        )
        self._instance_configdir = record.config_path
        self._instance_shared = record.require_shared
        self._instance_owner = record.owner

    def _old_literal_is_platform_default(self, old_path: str) -> bool:
        """True when the old literal is the platform-default home's resolved path.

        The platform-default home is ``~/.hermes`` when ``HERMES_HOME`` is
        unset (or when it names that same directory), never the adapter's own
        profile home: a profile's migration must not claim the default
        profile's identity as its own.
        """
        platform_default_home = os.path.join(
            os.path.expanduser("~"), ".hermes"
        )
        platform_default_storage = os.path.join(
            platform_default_home, ".reticulum-gateway", "storage"
        )
        if _norm_storage_path(old_path) != _norm_storage_path(
            platform_default_storage
        ):
            return False
        env_home = os.environ.get("HERMES_HOME", "").strip()
        if not env_home:
            return True
        try:
            return _norm_storage_path(expand_path(env_home)) == _norm_storage_path(
                platform_default_home
            )
        except Exception:
            return False

    def _maybe_warn_storage_migration(self, *, created: bool) -> None:
        """One WARNING when a default path moves off the pre-A17 literal (row 9).

        Fires after identity creation (the adapter has already written the
        new identity before an operator could act) and only when this start
        created the new identity from the home's default path, so the message
        appears on the first start after the upgrade.  Nothing is ever moved or
        deleted on the home's behalf.
        """
        if not created or not getattr(self, "_using_home_default", False):
            return
        old_path = os.path.join(
            os.path.expanduser("~"),
            ".hermes",
            ".reticulum-gateway",
            "storage",
        )
        new_path = self.storage_path
        if _norm_storage_path(old_path) == _norm_storage_path(new_path):
            return
        if not os.path.exists(os.path.join(old_path, "gateway_identity")):
            return

        live_owner = identity_guard.held_identity_owner(old_path)
        if live_owner is not None:
            logger.warning(
                "Reticulum storage path changed: old storage path %s still "
                "holds an identity and is held by live profile %s in this "
                "process; this home's new storage directory is %s. Take a "
                "fresh identity for this profile — do not copy the old "
                "directory.",
                old_path,
                live_owner,
                new_path,
            )
            return
        if identity_guard.lock_held_by_another_process(old_path):
            logger.warning(
                "Reticulum storage path changed: old storage path %s still "
                "holds an identity and is in use by another process "
                "(gateway_identity.lock is held); this home's new storage "
                "directory is %s. Take a fresh identity for this profile — do "
                "not copy the old directory.",
                old_path,
                new_path,
            )
            return
        if self._old_literal_is_platform_default(old_path):
            logger.warning(
                "Reticulum storage path changed: old storage path %s is the "
                "platform-default home's resolved path (profile default) and "
                "still holds an identity; this home's new storage directory "
                "is %s. Take a fresh identity for this profile — do not copy "
                "the old directory.",
                old_path,
                new_path,
            )
            return
        logger.warning(
            "Reticulum storage path changed: old storage path %s still holds "
            "an identity and no live owner was detected; this home's new "
            "storage directory is %s. If this home ran on the old path before "
            "the upgrade, stop the gateway, copy the whole old directory over "
            "%s and restart to keep the address (copy the whole directory, not "
            "just gateway_identity: LXMF ratchets are named per destination "
            "hash); otherwise take a fresh identity. Nothing was moved or "
            "deleted.",
            old_path,
            new_path,
            new_path,
        )

    def _load_or_create_identity(self, identity_path: str):
        if os.path.exists(identity_path):
            identity = RNS.Identity.from_file(identity_path)
            if identity is None:
                logger.warning("Corrupt identity at storage path; creating new one")
                identity = RNS.Identity()
                identity.to_file(identity_path)
            else:
                logger.info("Loaded existing identity from storage path")
            return identity
        identity = RNS.Identity()
        identity.to_file(identity_path)
        logger.info("Created new identity at storage path")
        return identity

    def _quarantine_corrupt_ratchets(self) -> None:
        """Move aside zero-byte LXMF ratchet files before the router loads them.

        An unclean shutdown (power loss, SIGKILL) can leave an LRU ratchet
        cache file at 0 bytes; LXMF then fails to read it and the router init
        fails the whole connect. Renaming the file lets the router build
        cleanly and recreate it; the quarantine copy stays for forensics.
        """
        ratchet_dir = os.path.join(self.storage_path, "lxmf", "ratchets")
        if not os.path.isdir(ratchet_dir):
            return
        for name in sorted(os.listdir(ratchet_dir)):
            if not name.endswith(".ratchets"):
                continue
            path = os.path.join(ratchet_dir, name)
            try:
                if os.path.getsize(path) == 0:
                    quarantined = (
                        f"{path}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}"
                    )
                    os.replace(path, quarantined)
                    logger.warning(
                        "Quarantined zero-byte LXMF ratchet %s -> %s",
                        path,
                        quarantined,
                    )
            except OSError:
                logger.exception("Failed to inspect LXMF ratchet %s", path)

    def _drop_stale_delivery_destination(self) -> None:
        """Deregister this profile's delivery destination if a dead attempt
        left it registered on the process-wide RNS transport.

        The delivery destination hash is
        ``Destination.hash(identity, "lxmf", "delivery")`` — SHA-256 over the
        name material concatenated with ``identity.hash``, truncated to 16
        bytes — NOT a slice of the identity's ``full_hash``. Comparing against
        the identity hash never matches and silently leaves reconnect
        poisoned, so compute it exactly the way LXMF/RNS do.
        """
        if self.identity is None:
            return
        try:
            stale_hash = RNS.Destination.hash(
                self.identity, "lxmf", "delivery"
            )
        except Exception:
            logger.exception(
                "Could not compute the delivery destination hash; skipping "
                "the stale-destination sweep"
            )
            return
        with RNS.Transport.destinations_lock:
            stale = [
                destination
                for destination in RNS.Transport.destinations
                if getattr(destination, "hash", None) == stale_hash
            ]
        for destination in stale:
            logger.warning(
                "Deregistering stale delivery destination %s left by a "
                "previous connect on the reused RNS instance (storage %s)",
                RNS.hexrep(destination.hash, delimit=False)[:8],
                self.storage_path,
            )
            RNS.Transport.deregister_destination(destination)

    def stop(self) -> None:
        """Stop the adapter's stack layer. Safe before start and idempotent.

        Deliberately does NOT call ``RNS.Transport.exit_handler()``: in a
        process that hosts its own transport daemon (no shared rnsd) that
        kills the daemon for the rest of the process — ``_should_run`` goes
        False and nothing in RNS re-arms it, while ``ready`` stays True, so
        the existing guards would report a zombie as connected — and the next
        ``start()`` would be refused by the gate at the top of ``start()``
        instead of answering connected. RNS registers its own exit handler with
        atexit, so path-table and announce-cache persistence still happens at
        process exit. What this class owns is its delivery destination:
        deregister it so a later ``start()`` cannot collide with its own
        registration.
        """
        self._probe_stop.set()
        if not self._started and self.reticulum is None:
            self._release_identity_lock()
            return
        self._stop_announce_timer()
        destination = self.destination
        if destination is not None:
            try:
                RNS.Transport.deregister_destination(destination)
            except Exception as e:
                logger.warning(
                    "Failed to deregister delivery destination: %s", e
                )
        self.reticulum = None
        self.destination = None
        self.identity = None
        self._started = False
        # Release the identity claim only after the destination is gone, so a
        # concurrent start on the same path cannot grab the lock mid-teardown.
        self._release_identity_lock()
        logger.info("LXMF transport stopped")

    # ── Periodic re-announce ──────────────────────────────────────────

    def _announce_job(self, interval_min: float):
        """Re-announce the delivery identity every ``interval_min`` minutes.

        Runs on a daemon thread so it never blocks shutdown. Checks a stop
        event each cycle so a stopped transport does not keep announcing.
        """
        while not self._announce_timer_stop.wait(interval_min * 60):
            destination = self.destination
            if destination is None or not self._started:
                break
            try:
                destination.announce()
                logger.info("Periodic re-announce %s", self.display_name)
            except Exception as e:
                logger.warning("Periodic re-announce failed: %s", e)

    def _start_announce_timer(self, interval_min: float):
        """(Re)start the periodic re-announce scheduler thread."""
        self._stop_announce_timer()
        self._announce_timer_stop = threading.Event()
        self._announce_timer = threading.Thread(
            target=self._announce_job,
            args=(interval_min,),
            name="reticulum-announce",
            daemon=True,
        )
        self._announce_timer.start()
        # Set the seam only after the thread is actually running, so a
        # never-started replacement cannot satisfy the test that proves the
        # scheduler was armed.
        self._announce_timer_interval = interval_min

    def _stop_announce_timer(self):
        """Signal and join the announce thread (no-op if none running)."""
        if self._announce_timer_stop is not None:
            self._announce_timer_stop.set()
        if self._announce_timer is not None:
            self._announce_timer.join(timeout=2)
        self._announce_timer = None
        self._announce_timer_stop = None
        self._announce_timer_interval = None

    # ── Outbound ───────────────────────────────────────────────────────

    # How long to wait for a path to appear before giving up on direct
    # delivery. Sized to LXMF's own delivery cycle (five attempts at
    # DELIVERY_RETRY_WAIT spacing, roughly 50-70s on slow media) so the
    # pre-dispatch probe is as patient as the router's post-dispatch
    # retries. It only applies when there is no path, so a warm path
    # never pays it.
    PATH_WAIT_SECONDS = 60.0

    # A cold peer may simply have missed our single PATH_REQUEST (LoRa
    # collisions, an interface that was down when it flew). The router's
    # own attempts re-request between tries, so we do the same inside the
    # window, on the same 10s cadence LXMRouter.DELIVERY_RETRY_WAIT uses,
    # capped at the same five requests.
    PATH_REREQUEST_SECONDS = 10.0
    PATH_REQUEST_MAX = 5
    # (Re-request spacing must stay below the window: if it exceeds
    # PATH_WAIT_SECONDS the window goes silent after the first request,
    # which is the single-request failure mode this loop exists to fix.)

    # Poll interval inside that wait. Injectable so a test can drive the
    # deadline without sleeping for it (a mocked sleep does not advance
    # time.time, so the loop would otherwise spin for the full real
    # window).
    PATH_POLL_SECONDS = 0.5

    # The clock the probe pacing runs on. Tests substitute a fake clock
    # so the ten-second cadence can be proven without ten seconds of
    # real waiting — the probe is now the only unbounded wait on the
    # send path, so this is what keeps send_to tests fast by default.
    TIME_SOURCE = time

    def abort_probes(self) -> None:
        """Tell in-flight and future path probes to stop waiting.

        Teardown calls this before quiescing sends. A probe can now run
        for ``PATH_WAIT_SECONDS`` — longer than the adapter's idle wait —
        and the reject worker's ``shutdown(wait=True)`` would then block
        the event loop for the remainder of the window. The probe polls
        at ``PATH_POLL_SECONDS``, so it notices within half a second and
        its send fails cleanly instead of stalling disconnect.
        """
        self._probe_stop.set()

    def _probe_path(self, dest_hash: bytes) -> tuple[bool, int | None]:
        """(has_path, hops) for a destination, requesting one if absent.

        DIRECT sends do not request paths (only OPPORTUNISTIC does), so a cold
        router cancels a direct message in about a second
        (``MAX_PATHLESS_TRIES = 1``) even when the peer is reachable and simply
        has not announced recently. Asking first turns that guaranteed
        cancellation into a likely delivery.

        Re-requests stay capped at ``PATH_REQUEST_MAX`` only for
        destinations this node has delivered to before. Announces are the
        wrong discriminator (Greptile P1+P2 on PR #10): an announce is
        minted by the stranger — a rotating identity would farm five
        broadcasts per message for the price of one signed announce.
        Proven delivery is the signal only a real peer can mint. A
        never-delivered destination gets one request, and the wait still
        runs: 60s of patience (four times the pre-#9 window) bought with
        one broadcast rather than five.
        """
        try:
            if RNS.Transport.has_path(dest_hash):
                return True, RNS.Transport.hops_to(dest_hash)
        except Exception as e:
            logger.debug("path probe failed: %s", e)
            return False, None
        if self._probe_stop.is_set():
            return False, None

        try:
            RNS.Transport.request_path(dest_hash)
            requests_sent = 1
        except Exception as e:
            logger.debug("path request failed: %s", e)
            return False, None

        # Full re-request budget only for destinations this node has
        # actually delivered to — see the docstring for why announces (not
        # delivery) being the discriminator was wrong twice over.
        cap = self.PATH_REQUEST_MAX if dest_hash in self._delivery_proven else 1

        clock = self.TIME_SOURCE
        deadline = clock.time() + self.PATH_WAIT_SECONDS
        next_rerequest = clock.time() + self.PATH_REREQUEST_SECONDS
        while not self._probe_stop.is_set() and clock.time() < deadline:
            clock.sleep(self.PATH_POLL_SECONDS)
            try:
                if RNS.Transport.has_path(dest_hash):
                    hops = RNS.Transport.hops_to(dest_hash)
                    logger.info(
                        "Path to peer appeared after a request (hops=%s)",
                        "unknown" if hops is None else hops,
                    )
                    return True, hops
            except Exception:
                pass
            # One PATH_REQUEST may be lost; keep asking on the router's
            # cadence until the cap or the window runs out.
            if self._probe_stop.is_set():
                # Re-check after the sleep: an abort landing inside the
                # poll step must not still buy one more broadcast
                # (senior review on PR #10).
                return False, None
            if requests_sent < cap and clock.time() >= next_rerequest:
                try:
                    RNS.Transport.request_path(dest_hash)
                    requests_sent += 1
                    logger.info(
                        "Repeated path request to peer (%d/%d)",
                        requests_sent,
                        cap,
                    )
                except Exception as e:
                    logger.debug("path re-request failed: %s", e)
                next_rerequest = clock.time() + self.PATH_REREQUEST_SECONDS
        return False, None

    def _select_method(self, dest_hash: bytes, has_path: bool) -> int:
        """Pick the LXMF delivery method for this send.

        A path means DIRECT (the whole message travels end to end and we get a
        real delivery receipt). No path means PROPAGATED when a node is
        configured, so the reply parks on the node and reaches a phone that is
        offline -- which is the normal state for a phone. With propagation
        disabled we still try DIRECT, since the router may find a path in the
        meantime; it will fail honestly if not.
        """
        if has_path:
            return LXMF.LXMessage.DIRECT
        if self.propagation_mode == PROPAGATION_MODE_OFF:
            logger.info(
                "No path to peer and propagation is off; attempting direct anyway"
            )
            return LXMF.LXMessage.DIRECT
        node = None
        router = self.router
        if router is not None:
            try:
                node = router.get_outbound_propagation_node()
            except Exception as e:
                logger.debug("could not read outbound propagation node: %s", e)
        if not node:
            logger.warning(
                "No path to peer and no propagation node configured; the message "
                "will fail. Set RETICULUM_PROPAGATION_NODE to 'auto' or a node hash."
            )
            return LXMF.LXMessage.DIRECT
        logger.info("No path to peer; sending via propagation node")
        return LXMF.LXMessage.PROPAGATED

    def last_send_was_direct(self) -> bool:
        """True when the most recent send used a live path (DIRECT).

        The adapter reads this to pace a multi-part reply: direct sends burst,
        propagated sends are spaced. Defaults to True before any send, so the
        first send of a turn is never paced on a guess.
        """
        return self._last_send_direct

    def send_to(
        self, destination_hash: str, payload: str, *, note_proven: bool = True
    ) -> bool:
        """Send ``payload`` to a destination hash (32 hex chars).

        ``note_proven=False`` delivers without minting the proven-delivery
        flag: the rejection reply to a denied sender must not hand that
        stranger the full path-probe budget (Greptile round 4 on PR #10).

        Returns False (never raises) when the message could not be handed to
        the mesh, or when the router cancels or fails it. A path is probed
        first so the method can be chosen from real reachability rather than
        assumed.

        The renderer field is inferred from the payload: a part carrying a
        ``[pN i/N]`` prefix (delivery.sequence_chunks) declares RENDERER_PLAIN,
        everything else declares RENDERER_MARKDOWN. See _stamp_renderer.
        """
        if not self._started or self.router is None or self.destination is None:
            logger.debug("send_to: transport not started")
            return False
        try:
            dest_hash = bytes.fromhex(destination_hash)
        except ValueError:
            logger.error("send_to: malformed destination hash")
            return False

        try:
            identity = RNS.Identity.recall(dest_hash)
            has_path, hops = self._probe_path(dest_hash)
            if identity is None:
                if not has_path:
                    logger.info(
                        "Peer identity unknown and no path after %.0fs — "
                        "cannot send",
                        self.PATH_WAIT_SECONDS,
                    )
                    return False
                identity = RNS.Identity.recall(dest_hash)
                if identity is None:
                    logger.info("Path exists but identity still unknown — cannot send")
                    return False

            dest = RNS.Destination(
                identity, RNS.Destination.OUT, RNS.Destination.SINGLE,
                LXMF.APP_NAME, "delivery",
            )
            method = self._select_method(dest_hash, has_path)
            self._last_send_direct = method == LXMF.LXMessage.DIRECT
            # Build the message the way the standalone bridge does. There is no
            # LXMRouter.message_for_destination in LXMF — it is LXMessage's
            # constructor — and the router must dispatch it via
            # handle_outbound(), which owns path selection, stamp costing,
            # propagation fallback and retries. Calling lxm.send() directly
            # bypasses all of that.
            lxm = LXMF.LXMessage(
                dest,
                self.destination,
                payload,
                desired_method=method,
                include_ticket=True,
            )
            # Declare the renderer so markdown-capable clients (NomadNet with
            # render_markdown=yes, Columba >=2.2.x, MeshChat) actually format
            # the reply instead of printing **bold** and ``` fences literally.
            # Clients that ignore FIELD_RENDERER fall back to plain text — the
            # field costs 1-2 bytes on the wire and changes nothing for them.
            # LXMessage has no set_field(); mutate the fields dict directly.
            self._stamp_renderer(lxm, payload)
            if not note_proven:
                # Read by _note_proven; a plain attribute on the message so
                # both the synchronous wait and the async callbacks see it
                # without tracking live sends in a set.
                lxm._hermes_note_proven = False
            # Per-message callbacks (they live on LXMessage, not the router).
            # Register BEFORE dispatch so an immediate failure is not missed.
            # These fire on the RNS thread and report OUR OWN message's fate,
            # so they go to the outbound slot -- NOT the inbound one, which
            # would feed our outgoing message back in as peer traffic.
            if self._outbound_cb is not None:
                lxm.register_delivery_callback(self._on_message_outcome)
            if self._failed_cb is not None:
                lxm.register_failed_callback(
                    lambda msg, _cb=self._failed_cb: _cb(
                        self._extract_payload(msg), self._extract_reason(msg)
                    )
                )
            self.router.handle_outbound(lxm)

            # handle_outbound only QUEUES the message: it returns while the
            # router is still deciding whether a route exists. Reporting True
            # here is what made every dropped message look delivered, so give
            # the router a moment to reach a terminal state and report the
            # truth. CANCELLED with no path is the common case this catches.
            cancelled = self._await_outcome(lxm)
            if cancelled:
                logger.warning(
                    "Message to %s.. was cancelled before leaving (hops=%s, "
                    "method=%s) — not delivered",
                    destination_hash[:8],
                    hops,
                    "propagated" if method == LXMF.LXMessage.PROPAGATED else "direct",
                )
                return False
            logger.info(
                "Message handed to the mesh for %s.. (hops=%s, method=%s)",
                destination_hash[:8],
                hops,
                "propagated" if method == LXMF.LXMessage.PROPAGATED else "direct",
            )
            return True
        except Exception as e:
            logger.error("Failed to send to destination: %s", e)
            return False

    @staticmethod
    def _stamp_renderer(lxm, payload: str) -> None:
        """Declare the message's renderer in its fields.

        A whole reply declares RENDERER_MARKDOWN so markdown-capable clients
        format it. A multi-part chunk (recognised by the ``[pN i/N]`` prefix
        delivery.sequence_chunks adds) declares RENDERER_PLAIN instead:

        - NomadNet only parses ``[pN i/N]`` part headers on plain-renderer
          messages (Conversation.py), so labelling the parts markdown breaks
          exactly the reassembly the labels exist for.
        - The prefix glued onto the first line breaks an opening code fence,
          and a fence split across parts cannot reopen per-part — rendering
          each part as markdown turns code lines into headings/lists.

        Plain-renderer parts stay legible everywhere: clients that ignore
        FIELD_RENDERER already show plain text, and NomadNet's plain path
        reassembles the labeled parts. LXMessage has no set_field(); mutate
        the fields dict directly.
        """
        from hermes_reticulum.plugin import delivery

        if delivery.PART_LABEL_RE.match(payload):
            renderer = LXMF.RENDERER_PLAIN
        else:
            renderer = LXMF.RENDERER_MARKDOWN
        lxm.get_fields()[LXMF.FIELD_RENDERER] = renderer

    # Grace period for the router to reach a terminal state after queueing.
    # A couple of seconds is enough to catch the pathless-cancel
    # (MAX_PATHLESS_TRIES = 1) without holding the caller for a real delivery
    # round trip. Injectable for the same reason as PATH_POLL_SECONDS.
    OUTCOME_GRACE_SECONDS = 2.5
    OUTCOME_POLL_SECONDS = 0.1

    def _await_outcome(self, lxm) -> bool:
        """True when the message reached a terminal failure state.

        LXMF states: GENERATING, OUTBOUND, SENDING, SENT, DELIVERED,
        FAILED, REJECTED, CANCELLED. SENT counts as success — a propagated
        message is complete once the node accepts it. Only FAILED, REJECTED
        and CANCELLED mean the reply did not leave.
        """
        terminal_failure = {
            LXMF.LXMessage.FAILED,
            LXMF.LXMessage.REJECTED,
            LXMF.LXMessage.CANCELLED,
        }
        deadline = time.time() + self.OUTCOME_GRACE_SECONDS
        # Always check at least once: with a zero grace period the loop body
        # would never run, and a message already in a terminal state (the
        # router can cancel synchronously inside handle_outbound) would be
        # reported as delivered.
        while True:
            state = getattr(lxm, "state", None)
            if state in terminal_failure:
                return True
            if state in (LXMF.LXMessage.DELIVERED, LXMF.LXMessage.SENT):
                # Proven is minted by DELIVERED only. A propagated send
                # reaches SENT when some propagation node accepted it —
                # the peer may never receive anything, and an attacker
                # running (or autopeering to) that node mints SENT for
                # free (Greptile round 3 on PR #10). The send itself
                # still counts as accepted either way.
                if state == LXMF.LXMessage.DELIVERED:
                    self._note_proven(lxm)
                return False
            if time.time() >= deadline:
                break
            time.sleep(self.OUTCOME_POLL_SECONDS)
        # Still in flight after the grace period: in progress, not failed.
        return False

    def _note_proven(self, message) -> None:
        """Record that this node has DELIVERED to the message's destination.

        Proven delivery is the only path-probe discriminator a stranger
        cannot mint: they can announce at will, but they cannot fake
        having actually received our message. Never raises into RNS
        callback internals.
        """
        try:
            if not getattr(message, "_hermes_note_proven", True):
                return  # rejection reply: delivered, but mints nothing
            dest_hash = getattr(getattr(message, "destination", None), "hash", None)
            if isinstance(dest_hash, bytes) and dest_hash:
                self._delivery_proven.add(dest_hash)
        except Exception:
            pass

    @staticmethod
    def _extract_inbound(message) -> tuple:
        """(source_hash, text) for the adapter's drain loop; (None, None)
        to drop. Mirrors the bridge's inbound normalization.

        A message whose signature did not validate is dropped here, before
        the ACL ever sees it. ``source_hash`` is an unauthenticated header
        field — any sender can put any 16 bytes there — and LXMF only
        *reports* the outcome of the signature check in
        ``signature_validated``/``unverified_reason``; its router still
        hands unverified messages to the delivery callback. Matching that
        hash against the allowlist authenticates the sender only once the
        hash is known to be bound to the key that signed the payload, so a
        forged header would otherwise walk straight through the gate.
        """
        try:
            if not getattr(message, "signature_validated", False):
                _drop_log.drop(
                    getattr(message, "source_hash", None),
                    getattr(message, "unverified_reason", None),
                )
                return (None, None)
            content = (
                message.content_as_string()
                if hasattr(message, "content_as_string")
                else str(message.content)
            )
            src = message.source_hash
            src_hash = (
                src.hex() if isinstance(src, (bytes, bytearray)) else str(src)
            )
            return (src_hash, content)
        except Exception:
            return (None, None)

    @staticmethod
    def _extract_payload(message) -> str:
        """The text of a message WE sent (used for outcome reporting)."""
        content = getattr(message, "content", None)
        if content is None:
            return ""
        if isinstance(content, bytes):
            return content.decode("utf-8", errors="replace")
        return str(content)

    @staticmethod
    def _extract_reason(message) -> str:
        """Human-readable failure reason: the STATE NAME, from the repo's map.

        LXMF exposes state constants but no name function, so the mapping
        lives in ``plugin.delivery`` alongside the state values. Falling back
        to the raw integer keeps a malformed message from raising here.
        """
        state = getattr(message, "state", None)
        try:
            return delivery.state_name(state)
        except Exception:
            return str(state)

    # ── Protocol callback registration ─────────────────────────────────

    def register_inbound_callback(self, callback) -> None:
        """Store the adapter's inbound callback.

        Fired from the router's delivery callback (RNS thread) with
        ``(source_hash, payload)`` when a message is addressed to US.
        """
        self._inbound_cb = callback

    def register_outbound_callback(self, callback) -> None:
        """Store the adapter's outbound-outcome callback.

        Fired from a per-message LXMessage delivery callback (RNS thread) with
        ``(payload, state_name)`` for a message WE sent. Separate from inbound
        because the two carry different things: inbound has a source hash,
        outbound has a terminal state. One slot serving both ran the inbound
        parser over our own outgoing message (2026-09-25 findings).
        """
        self._outbound_cb = callback

    def register_failed_callback(self, callback) -> None:
        """Store the adapter's callback; fired from LXMessage failed
        callbacks (RNS thread) with a human-readable reason string."""
        self._failed_cb = callback

    # ── Router inbound ─────────────────────────────────────────────────

    def _on_router_delivery(self, message) -> None:
        """Router-level delivery callback for messages that reach our
        identity (runs on the RNS thread). Forwards to the stored
        inbound callback; never raises into RNS internals."""
        try:
            if self._inbound_cb is not None:
                self._inbound_cb(*self._extract_inbound(message))
        except Exception as e:
            logger.error("Inbound callback error: %s", e)

    def _on_message_outcome(self, message) -> None:
        """Per-message callback for a message WE sent (RNS thread).

        Reports the terminal state to the outbound slot so a caller can tell
        delivery from mere acceptance, and so a receipt can be matched back to
        the peer it was addressed to.

        Passes the INTEGER state: LXMF's LXMessage has no state-name method
        (only the constants), so the adapter maps it with the repo's own
        ``delivery.state_from_name`` counterpart. Never raises into RNS
        internals.
        """
        try:
            if getattr(message, "state", None) == LXMF.LXMessage.DELIVERED:
                self._note_proven(message)
            if self._outbound_cb is not None:
                self._outbound_cb(
                    self._extract_payload(message), getattr(message, "state", None)
                )
        except Exception as e:
            logger.error("Outbound outcome callback error: %s", e)
