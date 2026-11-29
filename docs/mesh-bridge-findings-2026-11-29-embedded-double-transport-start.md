# Findings 2026-11-29 — embedded mode died on double Transport.start

## Symptom

A second Hermes host (a fresh Arch box, Python 3.14, no shared `rnsd`) was
brought up from a clean checkout of `dev` (`76d7696`) as a user-experience
control for the desktop deployment. The gateway came up, the plugin loaded,
and the connect attempts died with:

```
KeyError('Attempt to register an already registered destination.')
```

On the first attempt the throw comes out of the daemon re-creation inside
`Transport.start` (`path_request_destination` at `Transport.py:496`); on the
retries it comes out of the delivery destination registration:

```
transport.py start() -> LXMF/LXMRouter.py:421 register_delivery_identity
  -> RNS/Destination.py:219 __init__ -> RNS.Transport.register_destination
  -> raise at Transport.py:3395
```

Both are the same defect at different points of the same call. The adapter
retried with 60s/120s/240s backoff and every retry failed the same way.
Desktop (shared `rnsd`) had never shown this, which is exactly the "works on
my machine" gap the control host was meant to catch.

## Root cause

RNS 1.6's `RNS.Reticulum.__init__` calls `RNS.Transport.start(self)` itself —
unconditionally, at `Reticulum.py:404` (the `if not
self.is_connected_to_shared_instance` guard on line 403 belongs to
`RNS.Identity._clean_ratchets()` on the line above it, not to the
constructor's start). Our `start()` then called
`RNS.Transport.start(self.reticulum)` again whenever
`is_connected_to_shared_instance` was false — i.e. on exactly the embedded
hosts where the constructor had *already* started the daemon.

`Transport.start()` is not idempotent: it creates control destinations
(`path_request_destination`, tunnels, announce cache) against the process
registry, and `Transport.register_destination` raises
`KeyError('Attempt to register an already registered destination.')` for
**any** duplicate IN destination (`Transport.py:3388-3400` — there is no
type branch and no fall-through; every duplicate raises).

Why the retries looked different from the first attempt: `Reticulum` is a
strict process singleton (`Reticulum.py:252` raises
`OSError('Attempt to reinitialise Reticulum...')` on a second construction),
so the reconnect reuses the live instance, builds a fresh `LXMRouter` and
re-registers the same delivery identity. Attempt one had already appended
that delivery destination before the crash, so the retry collides on it
instead of on the daemon's control destinations.

Desktop never hit this because it attaches to the shared `rnsd` singleton
(`is_connected_to_shared_instance` true) and skips the call.

## Fix (this PR)

1. **Owner guard, with a readiness check.** `Transport.owner` is set by the
   first `Transport.start()` call (`Transport.py:455`), whoever makes it.
   `start()` now starts the daemon only when nobody owns it. If a different
   instance owns it, or if the owner is our instance but
   `Transport.ready` never flipped (a start that died partway —
   `ready` is set at the end, `Transport.py:699`), `start()` raises instead
   of proceeding: `Transport.start()` cannot be re-run safely, and RNS has
   no stop/re-arm path, so the honest answer is "restart the gateway".
2. **Stale-destination sweep.** Before `register_delivery_identity`, drop
   any destination registered on the reused transport whose hash equals
   `RNS.Destination.hash(identity, "lxmf", "delivery")` — the actual
   delivery destination hash (`Destination.hash = full_hash(name_hash ‖
   identity.hash)[:16]`, `Destination.py:118-132`). It is **not** a slice of
   `full_hash(public_key)`, and comparing against that (as the first draft
   of this fix did) can never match. The sweep iterates a copy under
   `Transport.destinations_lock`.
3. **`stop()` no longer stops the transport.** Calling
   `Transport.exit_handler()` from `stop()` sets `Transport._should_run =
   False` (`Transport.py:4980`) for the rest of the process; nothing ever
   sets it back, so on an embedded host the next `start()` would come back
   as a silent zombie — no jobloop, no inbound workers — while reporting
   "connected". RNS registers its own exit handler with `atexit`
   (`Reticulum.py:417`), so persistence still happens at process exit.
   `stop()` now deregisters its own delivery destination instead, so a
   later `start()` cannot collide with its own registration.

## Tests

`tests/test_reticulum_transport.py` (fake RNS now models the real
behaviour — name-material destination hash, duplicate registration raises,
`start()` sets `owner`/`ready`):

- constructor-started transport is not started again;
- embedded start still starts a transport nobody started, and waits for
  `ready`;
- a transport owned by another instance is refused, not started on a guess;
- a half-started transport (`ready` unset) is refused, not reported as
  connected;
- a stale delivery destination left by a crashed attempt is swept before
  re-registration (the fake raises on duplicates, so this only passes if
  the comparator matches the real hash);
- stop/start rebuilds the LXMF layer without stopping the daemon, and
  `stop()` deregisters its own destination.

`tests/test_embedded_real_reticulum.py` runs the same reconnect sequence
against real RNS 1.6.1 / LXMF in a child process with an isolated config dir
(`share_instance = No`), because RNS is a strict process singleton.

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
