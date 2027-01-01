<!-- Card bundle for the upstream port. Build work happens in the fork
     checkout (~/.hermes/work/rns-endpoint-fork), NOT in the shared platform
     checkout. After the M1 repo-home migration the checkout's `main` is the
     platform line; the U-cards build on `upstream`. -->

# Upstream port: bridge-era work back into apolosan/rns_hermes_endpoint

Peer ruling 2026-12-08: the archived standalone bridge (branch
`archive/hermes-reticulum-bridge` @ `f51cf96`, platform repo) is contributed
back upstream. Upstream maintainer accepts "all your contribution" (issue #1,
2026-12-04) and requires a real fork — `strtPath/hermes_reticulum_platform`
(fork of apolosan's repo; named `strtPath/rns_hermes_endpoint` until the
2026-12-16 rename) exists.
Since the 2026-12-13 repo-home migration (M1), its `main`/`dev` carry the
platform line; the `upstream` branch is the apolosan-rooted base (`ccd3beb`)
the U-cards build on. The platform adapter
(`src/hermes_reticulum/plugin/`, `plugins/reticulum/`) moved to the fork's
`main`/`dev` with that migration; the upstream lane rewires upstream's own
`plugin/adapter.py` in place (O-5) and never carries the platform plugin.

Re-scoped 2026-12-12 after three senior card rounds (rounds 1–2 NO-GO,
round 3 GO 4/5; 2026-12-12). The order is U1 core →
U2 gate → U3 commands/model → U4 CI+docs (O-4). U1 ships a reduced run path
so the program actually starts before the command and gate layers exist; U2
ships the gate plumbing unwired; U3 adds the dispatcher and restores the
full run path.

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
- Branch naming on the fork: `step/U<n>-<slug>` off `upstream`/prior card head.
  The fork's `main` is the platform line; never branch a U-card from it.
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
| U1 | Core transplant, the U1 file set only: `bridge/{bridge,adapter,downlink,hermes_client,context_verify,bridge_liveness,preflight,profiler}.py`, `bridge/__init__.py`, `bridge/README.md` (rewritten), `bridge/cli.py` with a reduced `cmd_run` (bridge + HermesClient), `core/{acl,drop_log}.py`, `core/__init__.py`, `hermes_reticulum/__init__.py`, `utils/`, `conftest.py`, pyproject (scripts + pins), `start.sh` + the service units (rebranded); keeps upstream `install.sh`; rewires upstream `plugin/adapter.py`; owns env rename + allow-flip (`registration.py`, `config/env.example`); deletes upstream `core/{bridge,hermes_client,adapter,profiler}.py`, `cli.py`; replaces upstream `tests/test_core.py` (minus `TestVersion`, whose manifest assertion needs the plugin.yaml and lands in U2) and `tests/test_profiler.py` | - | `hermes-reticulum` starts at U1 head and answers a Sideband DM over the plain chat path (no slash commands yet); console-script path imports clean; deleted modules leave no dangling imports; `test_core.py` minus `TestVersion` and `test_profiler.py` collect and pass at the pinned rns/lxmf | open, review 4/5 2026-12-12 (PR #47) |
| U2 | Tool gate plumbing, unwired: `bridge/control_server.py`, `core/tool_emoji.py`, `mesh-tool-gate/` (plugin.yaml, `__init__.py`, triage.py) with Jev/TypeSafe detail scrubbed, generic pre_tool_call fixture replacing `tests/vendor/mesh_tool_events_handler.py`; gate tests (`test_mesh_tool_gate_triage*.py` scrubbed, `test_control_server.py`, `test_gate_timeout_validation.py`, `test_tool_emoji.py`); `TestVersion` (incl. its manifest assertion) joined to `test_core.py` here, where the manifest exists | U1 | control-server contract: `/gate/notify` blocks and returns the decision, `/approve`/`/deny` answer a parked session, `/steer` queues; hardline commands blocked by the plugin; plugin loads from a local checkout path (mesh slash commands are U3, docs claim is U4) | open, review 4/5 2026-12-12 (PR #47) |
| U3 | Command suite + model discovery + full run path: `bridge/{commands,model_command}.py`, new `tests/test_commands.py` driving `COMMANDS` through `CommandDispatcher` with a stub Hermes client/gate, `cmd_run` restored to full form (dispatcher, control server, model handler); `/status /new /help /usage /pause /resume /retry`, `/model` list+switch, `/approve /deny /steer` and reply-checkpoint `/hold` `/go`; channel detection/auto-sizing inherited from U1 and tested here | U2 | every named command answers (executor: `test_commands.py`); live-mesh rows labelled, driven by `tests/test_loopback_lxmf.py` (manual script — running bridge, shared rnsd, destination via `--dest`/`BRIDGE_LOG`, and `HERMES_RETICULUM_ALLOW_ALL=true` or the identity allowlisted; its default identity is ACL-rejected); `/model` lists and switches; approve/deny/steer and the reply checkpoint `/hold` `/go` proven end-to-end here — the first card with the full run path | open, review 4/5 2026-12-12 (PR #47) |
| U4 | CI + docs + hardening: new CI workflow (written, not transplanted), README/QUICKSTART rewrite for the ported feature set, version bump decision beyond the 0.3.1 U1 carries (O-9), remaining documentation rows | U3 | CI green on a clean runner with no Hermes install (conftest stub from U1); docs describe the shipped feature set only | open, review 4/5 2026-12-12 (PR #47) |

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
  `cmd_run` constructs its classes unconditionally (round 2, B2). U2 ships
  `control_server.py` and its contract unwired; U3 restores the full
  `cmd_run` (dispatcher, control server, model handler);
- keep upstream `install.sh` (never transplant the platform adapter
  installer or its RNS license-disclosure text, O-6);
- rewire upstream `plugin/adapter.py`: lazy imports point at
  `hermes_reticulum.bridge.bridge` / `bridge.hermes_client`, and
  `_on_lxmf_message` takes the profile argument the bridge passes (2→3 args,
  O-5);
- rewrite archived-disposition wording in `bridge/__init__.py`, `start.sh`,
  `bridge/README.md`, `hermes_reticulum/__init__.py` and `core/__init__.py`
  — the package `__init__`'s docstring calls the bridge "archived", and
  `core/__init__.py` still frames it as the former home; no such text
  survives into the first PR;
- rebrand the unit files (`config/hermes-reticulum.service` carries
  `Documentation=`; `.user.service` has none): the URL points at
  `apolosan/rns_hermes_endpoint`; keep the watchdog settings if intended;
- pyproject: keep upstream's `[project.urls]` and `authors`; run entry
  `hermes-reticulum = "hermes_reticulum.bridge.cli:main"` (the archive file
  already carries that value; upstream's points at `cli:main`); set
  dependencies to `rns==1.6.2`, `lxmf==1.3.2` (O-1) and keep
  `pyyaml>=6.0`, `python-dotenv>=1.0` — `/model` reads Hermes's
  `config.yaml` and `cli.py` loads `.env`; version stays `0.3.1` (U4
  decides any bump beyond it);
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
  `TestVersion` (its `test_plugin_manifests_match_package_version` needs a
  `plugin.yaml`; it moves to U2 with it) T: collects and passes;
  `tests/test_profiler.py` likewise (no count identity claimed).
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
U3. The server ships **unwired** (no `cmd_run` edit in this card); U3
restores the full run path. `TestVersion` lands on `test_core.py` here —
its manifest assertion needs the `plugin.yaml` this card ships.

## U3 — Commands + model discovery

`commands.py` imports `control_server.py` at module top, so this card rides
on U2. Add `tests/test_commands.py` — round 1 found no test material existed
for four of the seven commands — driving `COMMANDS` through
`CommandDispatcher` with a stub Hermes client/gate; name that executor on
every row. Restore `cmd_run` to its full form (dispatcher, control server,
model handler). Channel detection/auto-sizing is already wired in U1's
files: this card inherits it and proves it, it does not re-wire it.
Live-mesh rows (the loopback check) are labelled and driven by
`tests/test_loopback_lxmf.py` — a manual script, not pytest: it needs a
running bridge, the shared rnsd, a destination via `--dest`/`BRIDGE_LOG`,
and `HERMES_RETICULUM_ALLOW_ALL=true` or the test identity allowlisted (its
own docstring notes the default identity is ACL-rejected).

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
