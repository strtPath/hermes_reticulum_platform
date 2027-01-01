# A17 spec: one mesh identity per Hermes profile

Status: merged 2026-12-22 (PR #13, squash `bef978d`). Both rulings landed
2026-11-19: D1 keeps the display-name gate, D2 refuses a conflicting RNS
instance setting (option A). This spec is kept as the design record; the
two-profile harness and the nine-row verification landed with the PR. Card:
`tasks.md`, "Card A17".

## The problem, as observed

A gateway with `gateway.multiplex_profiles: true` serves several profiles from
one process. On 2026-11-19 the second profile's Reticulum adapter failed every
attempt with

```
✗ reticulum error (profile: <name>): 'Attempt to register an already registered destination.'
Secondary reticulum reconnect retry in 30s (profile: <name>)
```

then 60s, 120s, 240s, 300s, 300s, 300s: the backoff never stops, and nothing in
the message says the cause is configuration rather than a bad radio.

Two facts in the code produce it.

1. `transport.py:307-311` resolves the storage path to the literal
   `~/.hermes/.reticulum-gateway/storage` when nothing sets
   `RETICULUM_STORAGE_PATH`. `expand_path` expands `~` from `HOME`, never from
   the profile's `HERMES_HOME`, so every profile lands in the same directory.
2. `transport.py:505-507` loads `<storage>/gateway_identity` and
   `transport.py:520-523` registers it with the process-wide RNS instance
   (`RNS.Reticulum.get_instance()`, `transport.py:476`). A destination hash is
   derived from the identity, so one identity yields one delivery hash: the
   second adapter asks RNS to register a destination the first adapter already
   owns. RNS refuses, correctly.

Card A11 made the ACL knobs and the display name profile-scoped and proved the
trust lists do not leak, but it left the identity directory global. "Co-resident
profiles can each carry their own identity" is therefore true only when the
operator sets `RETICULUM_STORAGE_PATH` for every profile but the first, and no
doc or default says so.

## What must stay true

- **Address stability.** An existing install must not change its LXMF address on
  upgrade. The platform-default home (`~/.hermes`) keeps its path. Every other
  home whose resolved default moves off that literal — a non-default profile, or
  a root home installed under a custom `HERMES_HOME` — gets a WARNING with the
  ownership-carved remedy; that case is spelled out under "Migration" below.
- **One RNS instance per process.** `transport.py:476-492` already documents and
  handles the strict singleton: a second `RNS.Reticulum()` raises, so the second
  adapter reuses the live instance. Both adapters therefore share the
  interfaces, the path table, and the announce machinery.
- **Per-identity LXMF storage.** `LXMRouter(storagepath=...)` holds ratchets and
  message queues. Two identities must not share a directory even by accident:
  the ratchet quarantine at `transport.py:709-736` exists because a corrupt
  ratchet dir wedges delivery, and cross-identity ratchets would be
  indistinguishable from corruption.
- **Outbound propagation is per router, downloads are not implemented.** LXMF
  would scope a download to one identity: `request_messages_from_propagation_node(identity, ...)`
  (`LXMRouter.py:579-596`) identifies to the node with that identity and asks
  for its list only. Nothing requests one today (see §5). Outbound node choice
  is per-router state (`LXMRouter.py:481-487`), so two adapters keep two settings
  without interfering. The peer ruled 2026-11-19 that sharing `rnsd` and the
  interfaces is fine: only the identities are per profile.

## Design

### 1. Resolve the storage path per profile

Order, first hit wins:

1. `platforms.reticulum.storage_path` in the profile's `config.yaml`, then
   `RETICULUM_STORAGE_PATH` in the profile's `.env` (unchanged);
2. legacy `RETICULUM_STORAGE` (unchanged);
3. **new default:** `$HERMES_HOME/.reticulum-gateway/storage`, where
   `HERMES_HOME` is the profile home resolved **at adapter construction**, not
   at import. A module-level constant would freeze the first profile's path and
   hand it to every later adapter in the process.

For the platform-default home (`HERMES_HOME` unset or `~/.hermes`) the resolved
path is exactly today's default and no address moves. For a profile at
`~/.hermes/profiles/<name>` the identity becomes
`~/.hermes/profiles/<name>/.reticulum-gateway/storage`.

The home comes from `hermes_constants.get_hermes_home()` at adapter
construction — context-local override, then `HERMES_HOME`, then the platform
default (`hermes_constants.py:207-214`). Do not read
`os.environ["HERMES_HOME"]` directly: it is process-wide and would freeze the
first profile's home for every later adapter in the process. Import the helper
lazily or stub `hermes_constants` in conftest; CI-stub mode has no Hermes
install, so a top-level import would turn the suite red before any test runs.

The resolver is `core.paths.resolve_storage_path(home)` (A31/D5), which already
implements config.yaml > `.env` > legacy > `<home>/.reticulum-gateway/storage`.
A17 must not add a second implementation. The transport keeps A20's chain above
the resolver: `extra["storage_path"]`, then the constructor argument, then the
scoped `RETICULUM_STORAGE_PATH` reader, then the resolver
(`tests/test_reticulum_transport.py:543` pins extra > kwarg > env). That
preserves the process-env fallback for an unscoped default profile; the resolver
itself reads the home's `config.yaml`/`.env`, not `os.environ`.

### 2. Refuse a shared identity, loudly and once

Before creating or loading the identity, take an exclusive `flock` on
`<storage>/gateway_identity.lock` and record the resolved path in a process
registry. A second adapter that resolves an already-held path raises a named
`IdentityInUse` error carrying:

- the profile whose adapter holds the path,
- the profile that asked for it,
- the resolved path,
- the two remedies: give this profile its own path, or turn its Reticulum
  platform off.

The profile name in the message comes from the adapter's owner label:
`set_owner_profile` stores `None` for the default profile and the name
otherwise (`gateway/platforms/base.py:2314-2317`; the runner stamps it at
`gateway/run_adapters.py:1425-1427`). Report `None` as `default`.

The recovery layer must classify this as non-retryable: raise through
`_set_fatal_error(code, message, retryable=False)`
(`gateway/platforms/base.py:2061-2065`), which publishes `state="fatal"` with
the error code the runtime-status record carries (`gateway/status.py:1134`).
Use `identity_in_use` for this error. A permanent misconfiguration deserves one
clear line, not a reconnect loop that looks like a dead antenna. The same lock
is what makes the check correct across processes (two gateways, or a gateway
plus a stray CLI connect); when another process holds the lock and the owner
name is therefore unknown, say the path is in use rather than inventing a name.

### 3. Name the second node

There is no derived default display name. A profile that enables the platform
without a name runs as a silent node: its destination registers, so a peer
holding the hash can still reach it, but it does not announce (Card A32). Set
`RETICULUM_DISPLAY_NAME`, or the YAML `display_name` key, to name it.

**D1, ruled 2026-11-19: keep the gate.** `registration.py:133-144` continues to
return `None` from `_env_enablement()` unless `RETICULUM_DISPLAY_NAME` is set,
so a new profile turns the mesh platform on deliberately, with one line naming
itself. A profile that reaches the adapter through `plugins.enabled` or a
`platforms.reticulum` config block bypasses that gate and runs silent until a
name is set; the runtime guard does not weaken the gate. A32's D7 keeps this
shape: no config-enablement gate is added, and no A17 row changes.

### 4. RNS config is process-wide (D2, ruled: refuse)

A second adapter asking for a different `rns_config_path`, or a different
`require_shared_instance`, cannot be honoured while the singleton lives: the
first adapter's instance already exists, interfaces are already attached, and
`transport.py:476-492` deliberately reuses it.

**Ruled 2026-11-19: refuse it.** The behaviour:

- The first adapter to start records its effective instance settings (config
  directory, shared-instance requirement) and the profile that owns them.
- A later adapter whose resolved settings differ raises `RnsInstanceConflict`
  naming the owning profile, both values, and the remedy: a profile that needs
  its own RNS instance runs its own gateway process.
- The recovery layer classifies it as non-retryable through
  `_set_fatal_error(..., retryable=False)` with code `rns_instance_conflict`, and
  `gateway status` shows a configuration conflict rather than a transport fault.
  A permanent misconfiguration gets one clear line, not a reconnect loop.
- Every start extends the existing single `Reticulum instance:` line
  (`transport.py:678-692`) with the owner and settings:
  `Reticulum instance: <kind> (RNS <version>); config <dir>, shared=<bool>,
  owner=<profile>` — one line, not a second.

Rejected in the same ruling: warn-and-continue (the per-profile key would
quietly mean something else, which is the failure class this card removes) and
a second gateway process as adapter behaviour (it stays the documented
deployment option for a genuinely separate radio setup).

### 5. Outbound propagation is per router; downloads are not implemented

Each adapter keeps its own outbound propagation policy (`auto`, `off`, or a
pinned node from `RETICULUM_PROPAGATION_NODE`, already profile-scoped) and
`outbound_propagation_node` is per-router state (`LXMRouter.py:481-487`). Two
routers therefore keep two outbound settings without interfering.

Inbound downloads are a different matter: LXMF requires an explicit
`request_messages_from_propagation_node(identity, ...)` (`LXMRouter.py:579-596`)
and does not initiate one on its own. The adapter never calls it
(`grep -rn request_messages_from_propagation_node src/` finds nothing), so
messages a peer leaves at a propagation node for any profile are not fetched
today, by either identity. When a later card adds downloads, it passes its own
delivery identity, and LXMF then asks the node for that identity's list only.

This corrects an earlier draft that proposed giving autopeering to the first
adapter only, on the claim that two routers would duplicate sync traffic. There
is no sync traffic to duplicate while no download is requested, and cutting the
secondary adapter's outbound node would have stopped its replies to pathless
peers for no saving.

## Migration and back-compat

- Default profile at the platform default (`~/.hermes`): identical path,
  identical address. Assert this in a test.
- Any home that explicitly set `RETICULUM_STORAGE_PATH` or
  `RETICULUM_STORAGE`: unchanged.
- Any home whose resolved default path changes from the pre-A17 literal
  (`~/.hermes/.reticulum-gateway/storage`) to a different directory, and whose
  old directory holds a `gateway_identity`: one WARNING on the first start after
  the upgrade, naming the old path and the new directory. The remedy depends on
  ownership, not profile rank (R-2: a custom root `HERMES_HOME` moves too):
  - if the old path is held by a live adapter in this process, the warning names
    that profile — `default` when its owner label is empty — and instructs a
    fresh identity; no copy;
  - if another process holds the old path's `gateway_identity.lock`, the warning
    says the path is in use and instructs a fresh identity; no copy;
  - if the old literal is the platform-default home's resolved path, the warning
    names that owner (`default`) and instructs a fresh identity; no copy;
  - otherwise it says no live owner was detected and gives both conditional
    steps: copy the whole old directory and restart only if this home ran on the
    old path before the upgrade; otherwise take a fresh identity. Copy the whole
    directory, not just `gateway_identity`: ratchets are named per destination
    hash (`transport.py:717`, `LXMRouter.py:424`), and a peer holding the old
    ratchets would otherwise send mail the new install cannot decrypt until its
    own ratchets rotate.
  The warning comes after creation on purpose: `Transport.start()`
  (`transport.py:435`) runs `os.makedirs` (`transport.py:468`) and creates the
  identity (`transport.py:505-507`) before any operator could act, so the
  message names what to overwrite instead of asking for something impossible.
  Nothing is moved or deleted on the home's behalf in any case.

## Acceptance

Each row is Given/When/Then and runs in both gateway modes: real-base, and the
CI-stub mode forced with `HOME=<fresh writable empty directory>`,
`HERMES_GATEWAY_ROOT=/nonexistent`, `HERMES_VENV_PATH=/nonexistent` (recipe:
`docs/specs/adapter/verification.md:219-223`; the `HOME` value correction is at
`:284` — `HOME=/nonexistent` dies in `os.makedirs` before any A17 assertion).

1. Given two profiles on one box, neither setting a storage path, When both
   Reticulum adapters start, Then each has a distinct `gateway_identity`, a
   distinct destination hash, and both connect.
2. Given the platform-default home (`HERMES_HOME` unset or `~/.hermes`) with
   nothing configured, When the adapter resolves its path, Then
   `Path(storage_path) == Path.home() / ".hermes" / ".reticulum-gateway" /
   "storage"` (compare paths, not the literal tilde string) and the identity
   file there is the pre-existing one, so the address does not change.
3. Given two adapters resolving the same storage path in one process, When the
   second starts, Then it raises `IdentityInUse` naming both profiles and the
   path, published as a non-retryable `identity_in_use` runtime-status conflict,
   and the recovery layer does not schedule a retry.
4. Given `gateway status` after a conflict, When it is read, Then the profile is
   listed as a configuration conflict with the remedies and the
   `identity_in_use` code, not as a transport error.
5. Given a profile with an explicit `RETICULUM_STORAGE_PATH`, When it starts,
   Then the explicit path wins over the per-profile default.
6. Given two adapters in one process, When both start, Then each keeps its own
   propagation node setting from its own profile and neither disables nor
   reassigns the other's.
7. Given a second adapter whose resolved `rns_config_path` or
   `require_shared_instance` differs from the running instance's resolved
   settings, When it starts, Then it raises `RnsInstanceConflict` naming the
   owning profile and both settings, no retry is scheduled, and `gateway status`
   reports a configuration conflict with the `rns_instance_conflict` code.
8. Given any start, When the Reticulum adapter comes up, Then the existing
   single `Reticulum instance:` INFO line is extended with the instance owner
   and settings (`config`, `shared`, `owner`) — one line, not a second.
9. Given any home whose resolved default storage path now differs from the
   pre-A17 literal (`~/.hermes/.reticulum-gateway/storage`) and the old directory
   holds an identity, When its gateway starts after the upgrade, Then one WARNING
   names the old path and the new directory. If the old path is held by a live
   adapter in this process, it names that profile (the default profile when the
   owner label is empty) and instructs a fresh identity. If another process holds
   the old path's `gateway_identity.lock`, it says the path is in use and
   instructs a fresh identity. If the old literal is the platform-default home's
   resolved path (the home at `~/.hermes` when `HERMES_HOME` is unset, not the
   adapter's own home), it names `default` and instructs a fresh identity.
   Otherwise it says no live owner was detected and gives both conditional
   steps: copy the whole old directory and restart to keep the address only if
   this home ran on the old path before the upgrade; otherwise take a fresh
   identity. Nothing is moved or deleted either way.

## Not in scope

- Propagation downloads. The adapter requests no messages from a propagation
  node today, for any identity. Adding that, with its per-identity scope, is a
  follow-up card that is not yet numbered. A17 only has to leave each adapter's
  outbound node setting alone.
- Running two RNS instances in one process (not possible; D2 covers the
  workaround).
- Mesh-level discovery of which profile owns which address; the announce name
  and the operator's own records are the discovery mechanism.
- Transport identity migration tooling beyond the warning line.
