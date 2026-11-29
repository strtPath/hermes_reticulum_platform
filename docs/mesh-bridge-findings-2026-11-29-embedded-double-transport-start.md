# Findings 2026-11-29 — embedded mode died on double Transport.start

## Symptom

A second Hermes host (a fresh Arch box, Python 3.14, no shared `rnsd`) was
brought up from a clean checkout of `dev` (`76d7696`) as a user-experience
control for the desktop deployment. The gateway came up, the plugin loaded,
and the first connect attempt died with:

```
KeyError('Attempt to register an already registered destination.')
```

raised at `RNS/Transport.py:3395` inside `register_destination`, reached via:

```
transport.py start() -> LXMF/LXMRouter.py:421 register_delivery_identity
  -> RNS/Destination.py:219 __init__ -> RNS.Transport.register_destination
```

The adapter retried with 60s/120s/240s backoff and every retry failed the
same way. Desktop (shared `rnsd`) had never shown this, which is exactly the
"works on my machine" gap the control host was meant to catch.

## What the probes showed

Temporarily instrumenting `register_destination` in the venv (print on entry
with hash + call stack, print on append, print at the raise site) gave the
whole story in one gateway restart:

- Two separate `RNS.Reticulum()` constructions happened per attempt, each
  registering fresh control destinations (`n_existing=0`, then append ok).
- The first attempt registered the profile's delivery destination
  successfully (`PROBEAPPEND ok: <delivery hash>`), then crashed further
  along in `start()`.
- Every retry reused the process singleton, re-created the LXMRouter, and
  re-registered the same delivery identity — the collision printed
  `matched_type=0` (SINGLE delivery), which is the branch that raises.
- A second collision printed for the daemon's own `path_request_destination`
  (`matched_type=2`) but that branch falls through to the destinations map,
  so it is harmless.

The standalone repro (init RNS, build LXMRouter, register the delivery
identity, no adapter) succeeded — nothing wrong with the identity or storage.
The failure was purely about *who calls `Transport.start()` and how often*.

## Root cause

RNS 1.6's `RNS.Reticulum.__init__` calls `RNS.Transport.start(self)` itself
(`Reticulum.py:404`, only when not attached to a shared instance). Our
`start()` then called `RNS.Transport.start(self.reticulum)` again whenever
`is_connected_to_shared_instance` was false — i.e. on exactly the embedded
hosts where the constructor had *already* started the daemon. The second
start re-created the daemon's internal destinations against the live
registry and threw. On the first attempt the throw landed *after* our
delivery destination had been registered, so every subsequent retry
collided on that stale registration instead.

Desktop never hit this because it attaches to the shared `rnsd` singleton
(`is_connected_to_shared_instance` true) and skips the call.

## Fix (this PR)

1. **Owner guard.** `Transport.owner` is set by whoever starts the daemon
   first. `start()` now calls `RNS.Transport.start()` only when the owner is
   not our instance — so a constructor that already started the daemon is
   respected, and an older RNS that doesn't start it in the constructor
   still gets a working embedded stack.
2. **Stale-destination sweep.** Before `register_delivery_identity`, drop
   any destination on the reused instance whose hash matches our identity's
   public key. This heals the poisoned retry loop for anyone mid-upgrade
   and makes reconnect-after-partial-failure self-cleaning. The sweep is a
   no-op on fresh instances.

Tests added in `tests/test_reticulum_transport.py`: no double-start when the
constructor started the daemon, embedded start still works when nobody did,
and the stale delivery destination is deregistered before re-registration.

## Side hickups found on the fresh host (documented in QUICKSTART)

- A hand-pointed `venv_path.txt` can silently keep a gateway importing an
  old scratch checkout; `install.sh --check` is the only thing that surfaces
  it. Worth running after every upgrade.
- `RETICULUM_REQUIRE_SHARED_INSTANCE=1` on a host with no running `rnsd`
  strands the platform with no useful error. Dropped from the sample env on
  that host; QUICKSTART now names the symptom.
- Two profiles on one host need distinct `RETICULUM_STORAGE_PATH`s (scoped
  env via `install.sh --hermes-home`); sharing one storage dir means sharing
  one identity, and the second profile collides or goes silent.

## Not shipped

The `register_destination` prints and the `FULLTRACE` try/except around the
register call were debug instrumentation only — they live in no commit.
