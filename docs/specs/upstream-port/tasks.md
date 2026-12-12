<!-- Card bundle for the upstream port. Build work happens in the fork
     checkout (~/.hermes/work/rns-endpoint-fork), NOT in the shared platform
     checkout. -->

# Upstream port: bridge-era work back into apolosan/rns_hermes_endpoint

Peer ruling 2026-12-08: the archived standalone bridge (branch
`archive/hermes-reticulum-bridge` @ `f51cf96`, platform repo) is contributed
back upstream. Upstream maintainer accepts "all your contribution" (issue #1,
2026-12-04) and requires a real fork — `strtPath/rns_hermes_endpoint` exists,
its `main` is synced with upstream `main` (`ccd3beb`; the stray `dev` mirror
was deleted 2026-12-10). The Hermes platform adapter
(`src/hermes_reticulum/plugin/`, `plugins/reticulum/`) does NOT move; the
fork's own `plugin/adapter.py` is rewired in place (O-5).

Re-scoped 2026-12-12 after two senior card rounds (round 1 and round 2 both
NO-GO; verdicts in the platform repo's review log). The order is U1 core →
U2 gate → U3 commands/model → U4 CI+docs (O-4). U1 ships a reduced run path
so the program actually starts before the command and gate layers exist; U2
adds the gate plumbing; U3 adds the dispatcher and restores the full run
path.

Lineage: no shared git history — upstream code was copied in as the platform
repo's seed (`396f1fa`). Each card is a tree transplant + reconcile against
upstream `main`, not a merge. Upstream layout is `core/{bridge,hermes_client,
adapter,profiler}.py` + `cli.py`; we ship our `bridge/ + core/ + utils/`
layout and delete the superseded upstream files in the card that replaces
them.

Cross-cutting gates for every PR:
- author `strtPath` on commits only; no AI trailers; no `Holo` persona
  anywhere. This scopes to commits/trailers — upstream's `__author__` stays
  "Einar Cesar" (O-9).
- `scripts/security-sweep.py` (run from the platform checkout's venv) clean
  before every commit — known-benign hits are `~/.local/bin/hermes` fallback
  and "holographic-memory" tool-name comments.
- Excluded from every PR: `docs/` internals, `AGENTS.md`,
  `tests/test_pr_babysit.py`, `tests/vendor/mesh_tool_events_handler.py` and
  its byte-parity consumer `tests/test_mesh_tool_events_control_url.py`
  (replaced by a generic fixture in U2), `tests/test_license_posture.py`
  (asserts the RNS terms disclosure that must not be restated),
  `tests/test_security_sweep.py` (loads `scripts/`, which does not ship),
  `tests/test_install_sh.py` (760 lines keyed to the platform's 659-line
  adapter installer, which does not ship), adapter tests
  (`test_reticulum_*`), and every `mesh-tool-gate` private integration
  reference (Jev/TypeSafe — scrubbed in U2 per O-8).
- License: upstream's MIT LICENSE governs in the fork; do not restate the
  platform's RNS terms-disclosure machinery anywhere. `install.sh` stays
  upstream's (O-6).
- Branch naming on the fork: `step/U<n>-<slug>` off `main`/prior card head.
  PRs open against `apolosan:main` strictly one at a time; the next opens
  when the previous merges (rebase the chain on each merge).
- PR bodies state mechanisms exactly as the shipped code does them: outbound
  reliability is first-hop delivery tracking (ack vs propagation vs timeout
  sweep in `downlink.py`) — "path verification" belongs to the platform
  adapter and must not appear in upstream bodies. Gate scope:
  `{terminal, write_file, patch, execute_code}` gated, hardline commands
  blocked outright, `/hold` `/go` are the reply checkpoint, not approval
  commands.

## Step index

| Card | Build | Blocked by | Acceptance (headline) | Status |
|---|---|---|---|---|
| U1 | Core transplant, the U1 file set only: `bridge/{bridge,adapter,downlink,hermes_client,context_verify,bridge_liveness,preflight,profiler}.py`, `bridge/__init__.py`, `bridge/README.md` (rewritten), `bridge/cli.py` with a reduced `cmd_run` (bridge + HermesClient), `core/{acl,drop_log}.py`, `core/__init__.py`, `hermes_reticulum/__init__.py`, `utils/`, `conftest.py`, pyproject (scripts + pins), `start.sh` + both service units (rebranded); keeps upstream `install.sh`; rewires upstream `plugin/adapter.py`; owns env rename + allow-flip (`registration.py`, `config/env.example`); deletes upstream `core/{bridge,hermes_client,adapter,profiler}.py`, `cli.py`; replaces upstream `tests/test_core.py` (minus `TestVersion`/`TestPluginManifests`, which land in U2) and `tests/test_profiler.py` | - | `hermes-reticulum` starts at U1 head and answers a Sideband DM over the plain chat path (no slash commands yet); console-script path imports clean; deleted modules leave no dangling imports; `test_core.py` minus the manifest/version classes and `test_profiler.py` collect and pass at the pinned rns/lxmf | open, re-scoped 2026-12-12 |
| U2 | Tool gate plumbing: `bridge/control_server.py`, `core/tool_emoji.py`, `mesh-tool-gate/` (plugin.yaml, `__init__.py`, triage.py) with Jev/TypeSafe detail scrubbed, generic pre_tool_call fixture replacing `tests/vendor/mesh_tool_events_handler.py`; gate tests (`test_mesh_tool_gate_triage*.py` scrubbed, `test_control_server.py`, `test_gate_timeout_validation.py`, `test_tool_emoji.py`); `TestVersion`/`TestPluginManifests` joined to `test_core.py` here, where the manifest exists | U1 | control-server contract: `/gate/notify` blocks and returns the decision, `/approve`/`/deny` answer a parked session, `/steer` queues; hardline commands blocked by the plugin; plugin loads from a local checkout path (mesh slash commands are U3, docs claim is U4) | open, re-scoped 2026-12-12 |
| U3 | Command suite + model discovery + full run path: `bridge/{commands,model_command}.py`, new `tests/test_commands.py` driving `COMMANDS` through `CommandDispatcher` with a stub Hermes client/gate, `cmd_run` restored to full form (dispatcher, control server, model handler); `/status /new /help /usage /pause /resume /retry`, `/model` list+switch, `/approve /deny /steer` and reply-checkpoint `/hold` `/go`; channel detection/auto-sizing inherited from U1 and tested here | U2 | every named command answers (executor: `test_commands.py`); live-mesh rows labelled and driven by `tests/test_loopback_lxmf.py` against a running bridge; `/model` lists and switches; gate approve/deny/steer/hold/go proven end-to-end here — the first card with the full run path | open, re-scoped 2026-12-12 |
| U4 | CI + docs + hardening: new CI workflow (written, not transplanted), README/QUICKSTART rewrite for the ported feature set, version bump decision beyond the 0.3.1 U1 carries (O-9), remaining documentation rows | U3 | CI green on a clean runner with no Hermes install (conftest stub from U1); docs describe the shipped feature set only | open, re-scoped 2026-12-12 |

## U1 — Core transplant

Spec basis: the bridge-era tree at `f51cf96` as archived (A30 retired it from
the platform repo; issue #1 lists it as the contribution).

Build steps:
- copy the U1 file set from the archive tree (the index row is the list); do
  not copy `commands.py`, `control_server.py`, `model_command.py`,
  `core/tool_emoji.py`, `mesh-tool-gate/`, or the tests belonging to U2/U3;
- delete upstream `core/{bridge,hermes_client,adapter,profiler}.py` and
  `cli.py`. `profiler.py`'s importers at ccd3beb are `core/bridge.py`,
  `core/__init__.py` and `tests/test_profiler.py` — all three are replaced
  in this card;
- ship a reduced `cmd_run`: bridge + HermesClient only — no dispatcher, no
  control server, no model command. Slash commands are unavailable and the
  startup text says so. Deferring the three imports alone is not enough:
  `cmd_run` constructs its classes unconditionally (round 2, B2). U2 re-adds
  the control server; U3 restores the full `cmd_run`;
- keep upstream `install.sh` (never transplant the platform adapter
  installer or its RNS license-disclosure text, O-6);
- rewire upstream `plugin/adapter.py`: lazy imports point at
  `hermes_reticulum.bridge.bridge` / `bridge.hermes_client`, and
  `_on_lxmf_message` takes the profile argument the bridge passes (2→3 args,
  O-5);
- rewrite archived-disposition wording in `bridge/__init__.py`, `start.sh`,
  `bridge/README.md`, `hermes_reticulum/__init__.py` and `core/__init__.py`
  — their docstrings call the bridge "archived"; no such text survives into
  the first PR;
- rebrand both unit files (`config/hermes-reticulum.service` and
  `.user.service`): `Documentation=` points at
  `apolosan/rns_hermes_endpoint`; keep the watchdog settings if intended;
- pyproject: keep upstream's `[project.urls]` and `authors`; rewrite
  `[project.scripts]` to `bridge.cli:main`; set dependencies to the O-1
  pins; version stays `0.3.1` (U4 decides any bump beyond it);
- own the env rename (`HERMES_RETICUM_*` → `HERMES_RETICULUM_*` in
  `plugin/registration.py`, `config/env.example`) and the allow-all →
  deny-by-default flip in `core/acl.py`; call the breaking change out in the
  PR body (O-7);
- name the `__init__` files explicitly: `hermes_reticulum/__init__.py`
  (carries `__version__`; `__author__` stays upstream's), `core/__init__.py`
  (exports the archive's `AccessControl` only), `bridge/__init__.py`;
- fold upstream-only fixes from `ccd3beb` if our tree lacks them (diff
  `58d4db7`, `b83259d`, `5292bff` against ours before assuming).

Acceptance:
- G: fork checkout with rns==1.6.2/lxmf==1.3.2 W: `hermes-reticulum` starts
  T: destination registers, Sideband DM gets a plain reply through the
  reduced CLI bridge.
- G: `python -c "import hermes_reticulum.bridge.cli"` (the console-script
  path) W: at U1 head, with U2/U3 modules absent T: no ImportError.
- G: `git grep` for the deleted modules' import paths W: at head T: zero
  hits.
- G: upstream `tests/test_core.py` W: replaced by the archive's copy minus
  `TestVersion` and `TestPluginManifests` (they move to U2, where the plugin
  manifest exists) T: collects and passes; `tests/test_profiler.py` likewise
  (no count identity claimed).
- G: upstream `plugin/adapter.py` W: conftest stub in place, RNS and
  HermesClient stubbed T: module imports, a direct
  `_on_lxmf_message(hash, text, profile)` call returns without TypeError,
  and `connect()` reaches `_connected = True`.

## U2 — Tool gate

Ships `control_server.py`, `core/tool_emoji.py` and the `mesh-tool-gate`
plugin. Scrub Jev/TypeSafe integration detail from `__init__.py` and
`triage.py` (38 and 20 hits at `f51cf96`) and from the two triage tests
before shipping; replace `tests/vendor/mesh_tool_events_handler.py` with a
generic `pre_tool_call` hook fixture and drop its byte-parity consumer
`tests/test_mesh_tool_events_control_url.py` (O-8). Acceptance is the
control-server contract — the mesh slash commands that drive it arrive in
U3. `TestVersion` and `TestPluginManifests` land on `test_core.py` here,
because this is the first card that ships a `plugin.yaml`.

## U3 — Commands + model discovery

`commands.py` imports `control_server.py` at module top, so this card rides
on U2. Add `tests/test_commands.py` — round 1 found no test material existed
for four of the seven commands — driving `COMMANDS` through
`CommandDispatcher` with a stub Hermes client/gate; name that executor on
every row. Restore `cmd_run` to its full form (dispatcher, control server,
model handler). Channel detection/auto-sizing is already wired in U1's
files: this card inherits it and proves it, it does not re-wire it.
Live-mesh rows (the loopback check) are labelled and driven by
`tests/test_loopback_lxmf.py` with a running bridge and the shared rnsd.

## U4 — CI + docs

Write a new workflow (do not transplant the archive's `ci.yml`: it targets
`scripts/` and `docs/`, which do not ship). README/QUICKSTART rewritten, not
transplanted — the archived READMEs call the standalone bridge archived with
the gateway plugin as the supported path; upstream is the opposite situation.
`conftest.py` ships in U1; the CI job relies on it for stub mode. Version
bump beyond the 0.3.1 U1 carries is decided here, in one place (O-9).

## Ruled decisions

- O-1 (peer, 2026-12-08): pin exact, at current PyPI tops — `rns==1.6.2`,
  `lxmf==1.3.2` (same pair platform 0.4.0 ships). Applies at U1; re-check
  tops at each card build and say so in the PR body.
- O-2 (peer, 2026-12-08): keep upstream's package name and version scheme;
  the fork adds no rename.
- O-3 (peer, 2026-12-08): the mesh tool-gate plugin ships upstream (U2).
- O-4 (peer, 2026-12-12): four PRs kept; order U1 core → U2 gate →
  U3 commands/model → U4 CI+docs. U1 ships a reduced run path (bridge +
  HermesClient) that boots and answers DMs; the gate and command layers land
  in U2/U3 and U3 restores the full `cmd_run`.
- O-5 (peer, 2026-12-12): upstream `plugin/adapter.py` is rewired in U1
  (imports to `bridge.*`, callback to 3 args), never deleted.
- O-6 (peer, 2026-12-12): `install.sh` is upstream's, kept; the archive's
  659-line adapter installer and its RNS terms text are never transplanted.
- O-7 (peer, 2026-12-12): U1 owns the `HERMES_RETICUM_*` →
  `HERMES_RETICULUM_*` rename and the allow-all → deny-by-default flip, with
  `registration.py` and `config/env.example` in the same PR; README/QUICKSTART
  follow in U4.
- O-8 (peer, 2026-12-12): the gate ships generic — Jev/TypeSafe detail
  scrubbed from code and tests.
- O-9 (peer, 2026-12-12): `__author__` stays "Einar Cesar"; the author gate
  scopes to commits/trailers. U1 carries `__version__` 0.3.1; U4 decides any
  bump beyond it.
- O-10 (peer, 2026-12-12): `conftest.py` ships in U1; U4's CI references it.
