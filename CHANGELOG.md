# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

_Nothing yet._

## [0.5.0] — 2026-12-24

### Added
- **`install.sh` can pick the interpreter that owns the venv (A38).** Pass
  `--python <value>` — a path containing `/` or a command name on `PATH`,
  resolved to an absolute path (the parent directory is canonicalized) — or
  set `HERMES_RETICULUM_PYTHON`; it must be Python 3.11+. `--python` is
  refused with `--global`, where the env var is ignored. Without either the
  installer still tries the interpreter on `hermes`'s `#!` line, then
  `python3.13`/`3.12`/`3.11`/`3` on `PATH`. The plugin shim logs one WARNING
  per process when the venv's Python minor differs from the gateway's.

### Changed
- **One mesh identity per profile (A17).** The default storage path is now
  per-profile, `<home>/.reticulum-gateway/storage` (the platform-default home
  keeps `~/.hermes/.reticulum-gateway/storage`), with the home resolved at
  adapter construction; an explicit `RETICULUM_STORAGE_PATH` (or the
  constructor argument / `extra` / `platforms.reticulum.storage_path` in
  `config.yaml`) still wins. A second adapter that resolves a path already
  held in this process is refused once with `IdentityInUse` naming both
  profiles and the remedies, published as the non-retryable `identity_in_use`
  status conflict; a path locked by another process is refused the same way,
  naming the path in use with no owner; an adapter asking for different
  `rns_config_path` / `require_shared_instance` settings than the live
  instance is refused with `RnsInstanceConflict` (`rns_instance_conflict`). A
  home whose resolved default moves off the pre-A17 literal gets one migration
  WARNING naming the old path, the new directory and any live owner; nothing
  is moved or deleted. `rnsd` and its interfaces stay shared — a profile that needs its
  own RNS instance runs its own gateway process.

### Fixed
- **A deleted profile's leftover home is no longer installable or reported
  live.** `install.sh` now reads Hermes' `profiles/.deleted/<name>` tombstone:
  `--check` prints `deleted profile (tombstoned)` and exits nonzero when that
  home's listing says enabled (informational at exit 0 otherwise); the sweep
  names a tombstoned home `deleted profile (not offered)` instead of offering
  it or calling it already set up; an explicit `--hermes-home`, including
  `--enable-mesh --announce-name`, refuses before writing and names the
  finish-delete/rename commands. The detection is shared by all three
  surfaces, and a marker-less directory with no tombstone keeps its previous
  classification.
- **A relative `--venv` no longer leaves the marker pointing at the caller's
  working directory.** `install.sh --venv venv` resolves the path against the
  directory the installer was run from before writing
  `plugins/reticulum/venv_path.txt`, so the gateway — which never starts in
  that directory — imports the adapter and its RNS/LXMF dependencies from the
  venv the operator actually installed into. `--check` now reports a relative
  marker root as drift instead of validating it against its own CWD, and
  `--help` names `$SCRIPT_DIR/venv` as the default.

## [0.4.0] — 2026-12-04

### Removed
- **The standalone bridge is gone from this branch — breaking for anyone
  still running `hermes-reticulum`.** `src/hermes_reticulum/bridge/` (13
  modules and its README) and the two systemd units were removed, together
  with the eleven test files that only tested them. The complete package is
  preserved, with no history rewritten, on branch
  `archive/hermes-reticulum-bridge` at annotated tag
  `bridge-archive-v0.3.1`; a `--depth=1` clone carries neither ref, so fetch
  them with the line in AGENTS.md or README. The `hermes-reticulum` console
  script stays as a one-sentence shim: no arguments, `address`, `run`,
  `status` and `--help` all print the archive branch and tag and exit 2
  (`--help` also prints the exit-code note), `--version` prints the version
  plus that sentence and exits 0. An enabled unit under
  `Restart=on-failure` / `StartLimitBurst=5` therefore fails five times and
  hits its start limit instead of stopping cleanly. `core/tool_emoji.py` and
  `core/acl.py` stay — the adapter's ACL gate imports the latter and the
  table has a decided future consumer. This release removes the bridge from
  `main` as well.

### Changed
- **A node with no display name is now silent.** The package name
  ("Hermes for Reticulum") is no longer used as a mesh identity anywhere in
  the plugin or the example env file. An unnamed node still registers its
  delivery destination, so a peer that already holds its address can reach
  it, but it does not announce and does not start the re-announce timer; one
  WARNING names the setting and the profile's storage path. An existing
  unnamed node stops announcing on upgrade — there is no final announce. Set
  `RETICULUM_DISPLAY_NAME` (or `platforms.reticulum.display_name`) to put it
  back on the mesh. A runtime rename still announces immediately and now
  starts the periodic timer when the transport is up; clearing the name
  stops the timer and announces nothing.
- **The mesh-tool-gate is opt-in.** `install.sh` still copies the plugin
  directory, but only `reticulum` goes into `plugins.enabled` by default.
  Pass `--enable-tool-gate` (or add `mesh-tool-gate` manually) to enable the
  bridge-session approve/deny gate. A config that already enables the gate
  is left alone, so an archive deployment keeps it.
- **RNS and LXMF move to 1.6.2 / 1.3.2.** RNS activates full network stamp
  enforcement and the universal stamp format; LXMF 1.3.2 requires RNS 1.6.2
  and keeps legacy stamp compatibility for this release. Stamp difficulties
  are now consistent across layers, so LXMF stamp values may need to go up.
  `uv.lock` resolves the pair exactly.
- **The gateway-parity test is an on-demand check.** `TestParityWithInstalledGateway`
  now carries a registered `ambient` marker and the default `addopts` deselects it, so
  `pytest tests/` no longer depends on the Hermes build installed on the machine running
  it. Run it with `-m ambient`. No CI job runs it any more; reconciling the tool table
  with what the gateway actually registers is tracked as candidate A25 in
  `docs/specs/adapter/tasks.md`.
- **`scripts/red-check.sh` shows a new test red before the fix is claimed.** It runs the
  node at `HEAD` in a throwaway worktree, reverts `src/` to a base commit you pass, and
  classifies the outcome (`RED`, `GREEN WITHOUT THE FIX`, `NOT APPLICABLE`, `NOT COVERED`,
  `DID NOT RUN`); `--self-test` builds its own three-commit fixture. `AGENTS.md` now
  requires the red run, with the base named as a commit.

### Fixed
- **Embedded (no shared `rnsd`) hosts can actually connect.** RNS >= 1.6
  starts the transport daemon inside `RNS.Reticulum()` itself, so the
  adapter's extra `Transport.start()` call re-registered the daemon's
  internal destinations and died with
  `KeyError('Attempt to register an already registered destination.')`
  on first connect; on a retry the same call collided on the delivery
  destination the failed attempt had already registered. `start()` now
  defers to whoever owns the transport, refuses to report connected over a
  daemon that never finished starting, and clears stale delivery
  registrations before re-registering; `stop()` deregisters its own
  destination instead of stopping the process-wide transport (which RNS
  cannot restart, and which left reconnect running with no workers)
  (docs/mesh-bridge-findings-2026-11-29-embedded-double-transport-start.md).

### Added
- **Per-profile mesh bring-up** (card A31): `install.sh` sweeps a Hermes root's
  homes on a TTY and classifies each by its plugin directory, its
  `plugins.enabled`/`plugins.disabled` listing and its resolved storage path,
  then offers the ones that need work (all, choose each, or none), including an
  enabled, named home that has no storage key, which gets its own path written
  while its name is kept, and the rotate-fresh notice for that repair (worded
  so a home that never ran is not told it has an old address to bury). An
  interactive run installs the target only if the sweep accepts it; the
  single-target install is the pipe path. An accepted
  home gets the plugin directory, a `# Reticulum` block in its `.env` with its
  own path from the new stdlib-only `hermes_reticulum.core.paths` resolver, a
  display name typed by the operator (never a default) and the `reticulum`
  entry in `plugins.enabled`, with `reticulum` removed from
  `plugins.disabled`; the gate is copied but enabled only with
  `--enable-tool-gate`.
  A non-interactive run never sweeps: it does the single-target install and
  prints the block lines, plus for a non-default target the exact
  `--enable-mesh --announce-name` command.
  `--enable-mesh` brings one home back onto the mesh and refuses a storage path
  that another home under this root, or the default home, already resolves,
  printing the rotate-fresh instruction instead
  of copying a shared identity. `--check` now prints `<home>: <resolved path>
  [enabled|not enabled]` for each installed home, plus an enabled home whose
  plugin is not installed, and names shared paths. README and
  QUICKSTART gain the "More than one profile on one machine" section and
  QUICKSTART's troubleshooting table gains the enable-a-second-profile
  checklist; the skill doc points at it.
- **Behaviour settings in `config.yaml`** (card A7, PR #15): `display_name`
  and `announce_interval` under the platform's plugin config now reach the
  adapter through the gateway's YAML bridge hook, with an operator env var
  still winning; a cadence-only block does not enable the platform.

### Fixed
- **Allowlisted hashes are only trusted once the signature verifies**: both
  inbound paths now drop messages whose LXMF signature did not validate
  *before* the ACL sees them. `source_hash` is an unauthenticated header
  field — LXMF only records the check result in `signature_validated` and its
  router delivers unverified messages anyway — so a forged header could
  previously present itself as an allowlisted peer. Peers whose key is not in
  the local store (`SOURCE_UNKNOWN`) fail closed: RNS keeps peer keys in
  `known_destinations.db` for about a week after the last announce it heard,
  so a peer that has been quiet longer, or that only reaches the node through
  a propagation node, is dropped until it announces again. Drops are logged
  at WARNING with the reason: one line per source a minute, capped at ten drop
  lines plus one flood summary per minute on each inbound path. The summary
  counts every suppressed packet (not every source) and rides on the first
  drop of the next window.
- **Config typos fail loudly instead of killing or fooling the transport**:
  an unquoted `display_name: 123` (raw int from YAML, per the gateway's
  `extra` contract) is coerced instead of crashing the announce encoder,
  and `announce_interval: true` is rejected rather than `float()`-ing into
  a silent 1-minute cadence.
- **Display names are announce-fit before they air**: surrounding
  whitespace trimmed, control characters and names over 64 UTF-8 bytes
  rejected at startup and at runtime rename — a newlined name forges peer
  log lines and an unbounded one buys open-ended announce airtime.
- **Named constructor arguments are honoured**: `display_name`,
  `announce_interval_min` and `rns_config_path` now fold into the resolution
  chain (scoped env > extra > argument > default); previously all three were
  accepted and ignored (issue #8). Validation errors name the source the
  value came from.

## [0.3.1] — 2026-11-27

### Added
- **Exact dependency pins and license placement**: the installer pins
  `rns`/`lxmf` to exact versions, and the Reticulum License text is placed
  where users meet it — README terms and install-time disclosure (card A19).

### Fixed
- **`storage_path` is honoured**: the transport config argument now folds into
  the chain that resolves the storage location; previously it was accepted and
  ignored (card A20, PR #7).
- **Cold-link courtesy**: path probes abort on disconnect and route
  re-requests are limited to previously delivered-to peers, ending endless
  re-asking of unreachable peers (PRs #9, #10).
- **Docs orientation**: stale claims naming the archived standalone bridge as
  the supported path were corrected across `AGENTS.md`, the bridge README, and
  module docstrings (PR #3).

## [0.3.0] — 2026-11-20

### Added
- **Gateway adapter as the primary mesh path**: the Reticulum/LXMF delivery
  now runs in-process inside the Hermes gateway — no standalone bridge daemon,
  no central messaging server. The legacy standalone bridge module is archived
  and no longer the supported path.
- **Deny-by-default mesh ACL with structured rejections**: unknown senders are
  refused with an explicit reason; the allow list is explicit config (card A3).
- **Markdown renderer field + plain-text fallback**: LXMF clients advertise
  rendering support, and non-rendering clients get a platform hint instead of
  raw markdown (card A13, PRs #37, #38).
- **Word-boundary-aware chunking**: long outbound replies split at word
  boundaries rather than mid-word (PR #41).
- **False-desync detection fixed** (card A12, PR #40) and per-profile secret
  isolation documented and verified on a live two-profile broker
  (enforcement lives in Hermes' secret scope; card A11).
- **PII sweep gate**: `scripts/security-sweep.py` runs in CI over the pushed
  tree *and* the commit range of every push/PR, with a matching pre-push hook
  (PR #32) and a written policy in `docs/PII-RULES.md`.

### Changed
- **BREAKING**: ACL environment prefixes renamed `RETICUM_*` → `RETICULUM_*`;
  update your service environment when upgrading.
- Control server binds loopback-only and requires a token.
- Version metadata aligned across package and plugin manifests.

### Deprecated
- The standalone bridge service as a supported install path: archived, no
  longer the documented way to run the mesh path (still ships, bug fixes only).

## [0.2.0] — 2026-09-19

### Added
- **Tool gate reliability**: split the *deny* and *timeout* block messages, so an
  unanswered approval prompt tells the model it may continue on safe tools
  instead of wedging every subsequent tool call.
- **Startup gate-timeout validation**: the bridge fails loudly at boot if
  `MESH_GATE_TIMEOUT` and `HERMES_MESH_APPROVAL_TIMEOUT` are mis-ordered or
  non-positive (rejects `0`, negatives, `NaN`, infinity).
- **Jev pre-gate triage**: optional automatic pre-approval of routine/gated
  tools (`MESH_GATE_TRIAGE=allow_benign`), with a documented confidence floor.
- **Tool emoji parity**: mesh tool output uses the same emojis as the gateway's
  tool annotations.
- **Periodic re-announce**: configurable announce cadence (`RETICULUM_ANNOUNCE_INTERVAL`)
  and an `/announce` command, hardened against invalid values.
- **Service installer**: `install.sh` can auto-render the systemd user service
  for the current user.
- **Liveness marker refresh**: keeps long `-q` turns alive past the idle timeout
  by refreshing the marker on real tool activity.
- The control server's `/status` now reports its effective `approval_timeout_s`,
  and the gateway plugin validates its timeout against it at load.

### Changed
- Raised runtime floors to the current releases: `rns>=1.5.4,<2.0` and
  `lxmf>=1.1.1,<2.0`.
- README deployment docs now spell out the required three-layer gate-timeout
  ordering (`approval <= gate < hook_callback < 600`) and warn that the shipped
  defaults are not safe to run as-is.

### Fixed
- Gate wedge when an approval prompt was left unanswered while AFK — the hook
  wrapper could fire before the control-server deny clock, failing closed every
  tool for the rest of the turn.
- Rejected invalid timeout values that previously parsed as floats but were
  semantically meaningless (e.g. negative or non-finite gate timeouts).

[0.3.0]: https://github.com/strtPath/hermes_reticulum_platform/releases/tag/v0.3.0
