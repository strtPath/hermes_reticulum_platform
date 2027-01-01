# Skill: repo navigation

How to find the document that owns a topic, so you load the one you need instead of the
whole tree. `AGENTS.md` routes at the top level; this file goes one layer deeper for the
adapter work and the recurring questions.

## The document set

**Specs** (`docs/spec-*.md`) describe behaviour and record decisions. The historical main
spec is `spec-rns-hermes-endpoint.md` (bridge-era; the current design is
`docs/specs/adapter/spec.md`); everything else is a sub-spec. The `docs/spec-*.md`
sub-specs under `docs/` are bridge-era history too — for the adapter path read
`docs/specs/adapter/spec.md` and `plan.md`. Convention: a sub-spec
describes behaviour, the main spec records decisions. Change a behaviour and you update the
sub-spec in the same commit. Settle a decision and it moves out of the main spec's open list
into its decisions section.

**Findings** (`docs/mesh-bridge-findings-<date>-*.md`) are per-incident, dated. This is the
history. When a problem feels familiar, search these before re-deriving a cause.

**Notes** (`docs/_notes-*.md`) are the raw research behind the specs, kept because they
carry file:line citations the polished docs avoid (line numbers go stale). Read when a spec
assertion needs its source.

**The adapter feature bundle** (`docs/specs/adapter/`) carries the design and build units:
`spec.md` (the design, §1-17), `plan.md` (working decisions, old spec §18-21 with numbering
kept), `tasks.md` (build cards A1-A38 — 31 index rows, with A22/A25-A29/A37 uncarded — each
sized to one PR, with blocking edges and deliverables), and `verification.md` (acceptance
criteria to evidence). Pick your card in `tasks.md`; record its proof in `verification.md`.

## Where code lives

| Area | Path |
|---|---|
| access control (the adapter's shared gate) | `src/hermes_reticulum/core/acl.py` |
| per-profile storage-path resolver (stdlib-only; used by `install.sh` and the adapter) | `src/hermes_reticulum/core/paths.py` |
| tool-emoji table (parity reference for `tests/test_tool_emoji.py`; no production importer today) | `src/hermes_reticulum/core/tool_emoji.py` |
| bounded drop logger | `src/hermes_reticulum/core/drop_log.py` |
| retired-console-script shim | `src/hermes_reticulum/cli.py` |
| adapter declaration | `src/hermes_reticulum/plugin/registration.py` |
| adapter itself | `src/hermes_reticulum/plugin/adapter.py` |
| transport (RNS/LXMF) | `src/hermes_reticulum/plugin/transport.py` |
| chunking, send accounting, receipt mapping | `src/hermes_reticulum/plugin/delivery.py` |
| pre-execution tool gate | `src/hermes_reticulum/mesh-tool-gate/` |
| PII gate | `scripts/security-sweep.py` |

The standalone bridge's modules (`cli.py`, `bridge.py`, `hermes_client.py`, `control_server.py`,
`downlink.py`, `preflight.py`, `profiler.py`, ...) are **not** in this tree. The package is
archived on branch `archive/hermes-reticulum-bridge`, annotated tag `bridge-archive-v0.3.1`;
read any file with `git show bridge-archive-v0.3.1:src/hermes_reticulum/bridge/<name>.py`, and
do not "fix" a path that grep finds only in an old findings doc.

## The recurring questions and where their answers live

- **"Why doesn't feature X work end to end?"** On the supported adapter path, read
  `docs/specs/adapter/spec.md` first; §17.10 covers gateway command dispatch and the
  implementation-delta sections list known wiring traps (`plan.md` holds the working
  decisions). The old bridge answer is history: the bridge drove Hermes' one-shot CLI path
  while expecting interactive behaviour (CLI interaction contract, main spec §5); its tree is
  on `archive/hermes-reticulum-bridge` at tag `bridge-archive-v0.3.1`.
- **"The agent replied but nothing came over the mesh."** Outbound delivery layer. There is a
  procedure covering the send path, the capabilities flag, and the config half.
- **"Messages are not reaching the agent."** Inbound. Check the allowlist boundary and the
  identity files first; a component that finds no identity file generates a new one silently,
  so two components can end up with two addresses.
- **"The platform is enabled but never serves."** The enablement gate treats `is_connected`
  as "is configured". A display name is required for env-only enablement (without it the
  platform does not register), and required to be discoverable in every case: a
  `plugins.enabled` home runs without one but stays silent. Both are in the gateway platform
  env config procedure.

## Branch and commit model

- `main` is release; `dev` is integration — the single integration branch for the whole tree
  including the adapter. The legacy `adapter` branch was deleted 2026-10-24.
- One build card is one branch is one PR against `dev`.
- Feature branches here run far ahead of `dev`. Before branching, check the base with
  `git log --oneline dev..HEAD` (what would come along) and `git log --oneline HEAD..dev`
  (what you would miss). When the current branch is ahead of `dev`, ask which base rather
  than assuming.
- Never add AI tool attribution to a commit. Set identity in git config, never in a trailer.
