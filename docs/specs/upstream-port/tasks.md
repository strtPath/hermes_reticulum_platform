<!-- Card bundle for the upstream port. Build work happens in the fork
     checkout (~/.hermes/work/rns-endpoint-fork), NOT in the shared platform
     checkout. -->

# Upstream port: bridge-era work back into apolosan/rns_hermes_endpoint

Peer ruling 2026-12-08: the archived standalone bridge (branch
`archive/hermes-reticulum-bridge` @ `f51cf96`, platform repo) is contributed
back upstream. Upstream maintainer accepts "all your contribution" (issue #1,
2026-12-04) and requires a real fork — `strtPath/rns_hermes_endpoint` exists,
its `main` is synced with upstream `main` (`ccd3beb`; the stray `dev` mirror
was deleted 2026-12-10 after the maintainer mistook it for an independent
repo). Peer rulings: the mesh tool
gate plugin ships upstream too, and the work is split into 4 PRs. The Hermes
platform adapter (`src/hermes_reticulum/plugin/`, `plugins/reticulum/`) does
NOT move; it stays the platform repo's own path.

Lineage: no shared git history — upstream code was copied in as the platform
repo's seed (`396f1fa`). Each card is a tree transplant + reconcile against
upstream `main`, not a merge. Upstream layout is `core/{bridge,hermes_client,
adapter,profiler}.py` + `cli.py`; we ship our `bridge/ + core/ + utils/`
layout and delete the superseded upstream files in the card that replaces them.

Cross-cutting gates for every PR:
- author `strtPath` only; no AI trailers; no `Holo` persona anywhere.
- `scripts/security-sweep.py` (run from the platform checkout's venv) clean
  before every commit — the bridge tree's known-benign hits are
  `~/.local/bin/hermes` fallback and "holographic-memory" tool-name comments.
- Excluded from every PR: `docs/` internals, `AGENTS.md`,
  `tests/test_pr_babysit.py`, `tests/vendor/mesh_tool_events_handler.py`,
  `scripts/update-adapter.sh`, all adapter tests (`test_reticulum_*`,
  `test_install_sh.py` adapter rows), `mesh-tool-gate` internals that name
  our private repos.
- License: upstream's LICENSE governs in the fork; do not restate the
  platform repo's RNS terms-disclosure machinery.
- Branch naming on the fork: `step/U<n>-<slug>` off `main`/prior card head.
  PRs open against `apolosan:main` strictly one at a time; the next opens
  when the previous merges (rebase the chain on each merge).
- PR bodies state mechanisms exactly as the shipped code does them: the
  bridge's outbound reliability is first-hop delivery tracking (ack vs
  propagation vs timeout sweep in `downlink.py`) — "path verification"
  belongs to the platform adapter and must not appear in upstream bodies.
  Gate scope: `{terminal, write_file, patch, execute_code}` gated, hardline
  commands blocked outright, `/hold` `/go` are the reply checkpoint, not
  approval commands.

## Step index

| Card | Build | Blocked by | Acceptance (headline) | Status |
|---|---|---|---|---|
| U1 | Core bridge transplant: `bridge/{bridge,adapter,downlink,hermes_client,context_verify,bridge_liveness,preflight,profiler,cli}.py`, `core/{acl,drop_log}`, `utils/`, entrypoint + packaging + `install.sh`/`start.sh`/service units; deletes upstream `core/{bridge,hermes_client,adapter}.py`, `cli.py` | - | bridge boots from the fork tree and answers a Sideband DM; `python -c "import hermes_reticulum.bridge.bridge"` clean at U1 head (senior finding 2026-12-10: `bridge.py:23` imports `profiler`, so it ships here, not in U2); upstream's three deleted files leave no dangling imports; core tests green at the pinned rns/lxmf | open, proposed 2026-12-08 |
| U2 | Command suite + model discovery: `bridge/{commands,model_command}.py` — `/status /new /help /usage /pause /resume /retry`, runtime `/model` list+switch, channel detection/auto-sizing wired onto the profiler already shipped in U1 | U1 | every named command answers on the mesh; `/model` lists and switches; oversized answers auto-size to the channel | open, proposed 2026-12-08 |
| U3 | Tool gate end-to-end: `bridge/control_server.py`, `core/tool_emoji.py`, the `mesh-tool-gate` Hermes plugin (plugin.yaml, triage) as shipped upstream; `/approve /deny /steer /hold /go`, 900 s window, per-tool step pushes | U1 (U2 rebase) | unauthorized tool call parks at the gate; approve/deny/steer/hold/go each behave; the plugin installs from the fork docs | open, proposed 2026-12-08 |
| U4 | CI + docs + suite hardening: CI workflow (stub-mode pytest), README/QUICKSTART rewrite for the ported feature set, remaining transplanted tests wired | U1-U3 | CI green on a clean runner with no Hermes install; docs describe the shipped feature set only | open, proposed 2026-12-08 |

## U1 — Core bridge transplant

Spec basis: the bridge-era tree at `f51cf96` as archived (A30 retired it from
the platform repo; issue #1 lists it as the contribution).
Build steps: copy the tree from `archive/hermes-reticulum-bridge`, delete the
superseded upstream modules, rewire `pyproject` console script to
`bridge.cli`, fold upstream-only fixes from `ccd3beb` if our tree lacks them
(diff `58d4db7`, `b83259d`, `5292bff` against ours before assuming).
Acceptance:
- G: fork checkout with rns==1.6.1/lxmf==1.3.1 W: `hermes-reticulum` starts
  T: destination registers, Sideband DM gets a reply through the CLI bridge.
- G: `git grep` for the deleted modules' import paths W: at head T: zero hits.
- G: transplanted core tests W: `pytest -q` T: 0 failures; the base suite at
  `ccd3beb` minus deleted-file tests equals head minus new tests in count.

## U2 — Commands + model discovery

Acceptance rows as headline above; each command's Given/When/Then inherited
from the bridge-era `commands.py` tests (they transplant with the card).

## U3 — Tool gate

Also includes: replace the internal `mesh_tool_events_handler` fixture with a
generic pre_tool_call hook fixture so no private-repo references ship.
Ruled by peer: the gate plugin ships upstream.

## U4 — CI + docs

Docs must not read as review-round logs; keep upstream's README voice, add
the new feature list plainly. Rewrite, never transplant: the archived
READMEs say the standalone bridge is archived with the gateway plugin as the
supported path (senior finding 2026-12-10) — upstream is the opposite
situation, so copying them would contradict the port itself.

## Ruled decisions

- O-1 (peer, 2026-12-08): pin exact, at current PyPI tops — `rns==1.6.2`,
  `lxmf==1.3.2` (same pair platform 0.4.0 ships). Applies at U1; re-check
  tops at each card build and say so in the PR body.
- O-2 (peer, 2026-12-08): keep upstream's package name and version scheme;
  the fork adds no rename.
- O-3 (peer, 2026-12-08): the mesh tool-gate plugin ships upstream (U3).
