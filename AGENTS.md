# AGENTS.md — start here

This file is the entry point for any agent working in this repo. It routes you to the
right document. It does not teach the system; the specs do that.

Read this file first, then load ONLY the document that matches your task. Do not read the
whole `docs/` tree; it is large on purpose and most of it will be irrelevant to you.

## What this repo is

A bridge between a Reticulum mesh network and a Hermes AI agent. A message arrives over
LXMF from an authorised peer, drives a Hermes agent turn, and the answer goes back over the
mesh. The link may be a radio link: slow, lossy, and operated by someone not at a terminal.
Every design decision follows from that.

There are two architectures in this project's history, and knowing which one you are touching is
the first thing to settle:

- **The platform adapter** (`src/hermes_reticulum/plugin/`, loaded into the Hermes gateway
  process through the `plugins/reticulum/` shim) ships Reticulum as a native Hermes gateway
  platform. This is the supported path — since the v0.3.0 release it is the only path
  accepting new work.
- **The bridge** (`src/hermes_reticulum/bridge/`, the long-lived standalone process) drove the
  Hermes CLI in one-shot mode. It is **retired**: the package is not in `dev` or `main`. It
  lives on, complete and buildable, on branch `archive/hermes-reticulum-bridge` at annotated
  tag `bridge-archive-v0.3.1`, and `hermes-reticulum` is now a shim that prints where to find
  it and exits 2. A shallow clone carries neither ref; fetch them with
  `git fetch origin refs/tags/bridge-archive-v0.3.1:refs/tags/bridge-archive-v0.3.1 refs/heads/archive/hermes-reticulum-bridge:refs/remotes/origin/archive/hermes-reticulum-bridge`.

`docs/spec-feasibility-reticulum-platform.md` settled *whether* to build the adapter;
`docs/specs/adapter/spec.md` is the design. Read the adapter design before
writing any adapter code.

## Why the bridge was retired

The retired bridge drove Hermes' *programmatic* (one-shot) path while expecting *interactive*
behaviour from it. The two halves disagreed about whether a user exists, a feature could work
at every layer and still fail on that disagreement, and no document stated the assumption. That
mismatch is why the adapter exists: it goes through the gateway as a platform instead of
driving a CLI. History: `docs/spec-rns-hermes-endpoint.md`, section 5.

## Where to look for what

| If you are... | Read this |
|---|---|
| new to the repo, need the system shape | `docs/specs/adapter/spec.md` (current design: parts, turn shape, invariants); `docs/spec-rns-hermes-endpoint.md` is the bridge-era history |
| chasing an end-to-end behaviour that "should work" (bridge-era; on the adapter path read `docs/specs/adapter/spec.md` first) | `docs/spec-hermes-cli-interaction-contract.md` |
| working on one message's path (bridge-era) | `docs/spec-turn-lifecycle.md` |
| touching the approve/deny gate or step push (bridge-era) | `docs/spec-approval-and-steppush.md` |
| touching Reticulum/LXMF transport or the send queue (bridge-era) | `docs/spec-transport-downlink.md` |
| building the platform adapter | `docs/specs/adapter/spec.md` (design), `plan.md` (decisions), `tasks.md` (cards) |
| picking up a build task | `docs/specs/adapter/tasks.md` (cards A1+, each one PR — that file is the live card index) |
| about to commit or push | `docs/PII-RULES.md` (mandatory) |
| doing a recurring procedure (PII sweep, lost-work audit, live testing) | `docs/skills/` |
| babysitting a PR for the review bot | `docs/skills/babysit-pr-for-review-bot.md` |

`docs/_notes-*.md` are the raw research behind the specs, kept for their file:line
citations. Read them when a spec assertion needs its source, not first.

`docs/mesh-bridge-findings-*.md` are per-incident findings, dated. They are the history;
read them when debugging a problem that has happened before.

`docs/feature-parity-roadmap.md` is bridge-era history only. The current adapter gap list is
`docs/specs/adapter/plan.md` §19 (§19.2a supersedes the rows).

## Rules that are not optional

**PII.** This repo is treated as public for all artifact rules, whatever its current GitHub
visibility. It is private at present and may be made public again; the rules do not relax
while it is private. No identity hashes in any form (full or 8+ hex
prefix), no hostnames, no host:port endpoints, no absolute home paths, no session ids, no
chat ids — in docs, code, commits, branches, or PR bodies. Full rule and the enforcement
script: `docs/PII-RULES.md`. Run the sweep before every commit and push.

**No AI attribution in commits.** No `Co-Authored-By` naming an AI tool or vendor, no
"Generated with" footer. Authorship is the only identity a commit needs. Set identity in
git config, never in a trailer.

**Spec content is not authored from inference.** If you are an agent: design proposals go
to the human for a ruling BEFORE they land in a spec. A spec records decided rulings,
observed behaviour with a source citation, or an open question explicitly labelled as open.
It does not record what you guessed. When a ruling is decided, spec + code + the relevant
skill update together; a pure spec-planning session touches spec and skill only.

**No code before an approved card.** Work on the adapter moves one card at a time from
`docs/specs/adapter/tasks.md`. Do not start a card that is not approved, and do not begin
editing until the card's scope is agreed. Each card is one branch and one PR.

**No scope expansion past the card.** When implementing, make the change the card names and
nothing else. A defect you notice outside the card becomes a new card or a findings doc, not
an unrequested edit. Completion is claimed only from the card's acceptance criteria, with
the evidence recorded in `docs/specs/adapter/verification.md`; a card is not done because a
test passes, it is done when every acceptance row has evidence a second party can re-run.

**Never comment on the repo while babysitting a PR.** When watching a PR for the review bot,
the agent's only GitHub write is a push of a fix commit to the head branch. It must not post
a PR comment, a review, a review comment, or a reply on any thread; a comment can dismiss the
review bot's review state and a dismissed review reads as resolved when nothing was. The human
owns the conversation with the bot; the agent owns the code. Full procedure and the escalation
path for a finding that conflicts with a settled decision: `docs/skills/babysit-pr-for-review-bot.md`.

**Verify before asserting.** Read the source at file:line before stating how something
behaves. A plausible mechanism stated as fact before the confirming read is the recurring
failure mode in this project's history.

**A new test is seen red before the fix is claimed.** `scripts/red-check.sh <node id> --base
<commit>` proves it in a throwaway worktree: the node runs at HEAD, `src/` is reverted to the
base you pass, and the outcome is classified. `--base` is required and never inferred, and it
is a **commit, not a branch ref** — the merge base of the PR (`git merge-base HEAD <pr-base>`)
or the parent commit a stacked fix sits on — because branch refs move and an inferred base
reverts work the branch never had. Commit the test before running the helper: the worktree is
cut at HEAD, so an uncommitted test is not there. Running pytest by hand needs `-m ambient`
for an `ambient` test (a bare node id is deselected with a count and no reason); the helper
clears the fence itself, so do not pass the flag to it. Put the raw verdict line in the PR
body, not a summary of it — `docs/specs/adapter/tasks.md` (card A24) says what each outcome
means. A diff with nothing under `src/` reports `NOT APPLICABLE`; a fix that also touches a
path outside `src/` and `tests/` reports `NOT COVERED`, because `src/` is all the helper
reverts. `tests/` stays at HEAD, so a test that passes only because of a tests/-side change
is not something the helper can see.

## Layout

- `src/hermes_reticulum/bridge/` — **not in this tree.** The standalone bridge is on
  `archive/hermes-reticulum-bridge` at tag `bridge-archive-v0.3.1`; the fetch line above pulls
  it. Nothing in `dev` imports it.
- `src/hermes_reticulum/core/` — shared modules: `acl.py` (access control, called from the
  adapter); `paths.py` (per-profile storage-path resolver, used by `install.sh` and the
  adapter); `drop_log.py` (bounded drop logger); `tool_emoji.py` (parity reference for
  `tests/test_tool_emoji.py`, no production importer today — the P-1 adapter step pusher was
  dropped, `plan.md` §19.2a).
- `src/hermes_reticulum/plugin/` — the adapter (the supported path). `registration.py` (the
  `ctx.register_platform` declaration), `adapter.py` (the adapter), `transport.py` (the real
  LXMF transport), `delivery.py` (chunking, send accounting, receipt mapping), `identity.py`
  (the hash → display-name map).
- `plugins/reticulum/` — the directory-plugin shim Hermes actually loads; it makes
  `hermes_reticulum` importable from the install venv and delegates to
  `plugin/registration.py`. Not the adapter itself.
- `src/hermes_reticulum/mesh-tool-gate/` — the pre-execution tool approve/deny gate plugin
  written for bridge-era sessions; inert on native gateway sessions.
- `docs/` — specs, findings, notes, procedures.
- `scripts/` — tooling, including `security-sweep.py` (the PII gate).
- `tests/` — see `docs/skills/` for how testing works here.

## Branches

`main` is release, `dev` is integration — the single integration branch for the whole
tree including the platform-adapter work. One build card is one branch is one PR,
squash-merged into `dev`. The legacy `adapter` integration branch and its umbrella
predecessor `feat/reticulum-platform-adapter` were **deleted 2026-10-24**: their work was
re-split into the card series and squash-merged onto `dev`, and `dev` fully contains it
(nothing from those branches is missing from `dev`). Do not go looking for them — other
agents searching for an `adapter` branch won't find one; `dev` is canonical. Branch from
the right base and confirm it first — feature branches here run far ahead of `dev`, so
branching off whatever HEAD happens to be drags unrelated work into your diff.
