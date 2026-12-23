<!-- Card bundle for the repo-home migration. One card, one ops session.
     The platform repo is the source of the copy; its main/dev are never
     modified. Execution happens after operator review; the fork's default
     branch is force-pushed exactly once. -->

# Repo home migration: platform repo → fork

Operator ruling 2026-12-13: `strtPath/rns_hermes_endpoint` (the fork of
`apolosan/rns_hermes_endpoint`) becomes the active work home.
`strtPath/hermes_reticulum_platform` is the source of the copy; its `main` and
`dev` freeze after the copy and the repo is archived once its open PR/issue
state is settled. It is never made private and never renamed.

The fork stays a GitHub fork of apolosan: with no write access on his repo, a
fork is the only head-repo type that can open PRs against `apolosan:main`, so
the relationship is load-bearing. Do not rename, detach, or delete the fork,
and never use GitHub's "Sync fork".

**Amendment 2026-12-16 — repo names swapped.** After M1 the operator swapped
the two repository names: the fork `strtPath/rns_hermes_endpoint` is now
`strtPath/hermes_reticulum_platform`, and the frozen platform repo
`strtPath/hermes_reticulum_platform` is now
`strtPath/hermes_reticulum_platform_legacy`. The fork relationship (still a
fork of `apolosan/rns_hermes_endpoint`) and the branch roles are unchanged.

Read every name in the body below as it stood on 2026-12-13: a
`strtPath/rns_hermes_endpoint` is the fork's former name, and every
`strtPath/hermes_reticulum_platform` in the 2026-12-13 body below — the intro, step 1's clone
URL, step 6's `gh issue transfer -R` source, "leave origin on the platform
repo", D5's CHANGELOG link target, D9 — denotes today's
`strtPath/hermes_reticulum_platform_legacy`. The "never renamed" wording
above, in D1/D3, and in the Exclusions applies to the 2026-12-13 session and
is superseded on the name only. The pending platform archive now applies to
`hermes_reticulum_platform_legacy`. `rns-release`'s `origin` was briefly
repointed to the legacy repo for that swap; see the 2026-12-18 amendment —
`rns-release` is the gateway's runtime checkout and tracks fork `dev`. The
post-check grep for `hermes_reticulum_platform` in README/QUICKSTART/pyproject
no longer applies (those files now name the fork itself); the check is
`strtPath/rns_hermes_endpoint` there, the same reading as the acceptance
row's old-fork-URL check.

**Amendment 2026-12-18 — `rns-release` tracks fork `dev`.** `rns-release` is
the gateway's runtime and release checkout: every profile with the reticulum
plugin has a `venv_path.txt` pointing at rns-release's `venv` and `src`
(editable-installed to `rns-release/src`), and its `dev` is fast-forwarded
before cuts. On 2026-12-18 the operator directed its `origin` back to
`strtPath/hermes_reticulum_platform`, and its `dev` was fast-forwarded to
`6a7c647` (docs-only delta from `43bbded`). The read-only-reference wording in
step 6's `rns-release` bullet (`leave origin on the platform repo and push
nothing`) and in D9's read-only-reference sentence is superseded; the legacy
repo on GitHub is the platform reference.

Two lineages share the fork and never merge:

- `main`/`dev` — the platform project, history copied from the platform repo:
  `main` is the release line (0.4.0 at copy time), `dev` is the work line that
  feeds the next release. The gateway plugin is the supported path here.
- `upstream` — apolosan-rooted (`ccd3beb`). The standalone bridge lane.
  `step/U1..U4` branch off it and are the only PR candidates to
  `apolosan:main`.

Tips recorded at drafting (2026-12-13): platform `main` `38cbd69`, `dev`
`43bbded` (U-cards merged, PR #47); fork `main` `ccd3beb`, `step/U1-core`
`774b362`, local `upstream` `ccd3beb`. Execution re-checks; if a tip moved,
record the new SHA in the completion note and rerun the post-checks — do not
proceed silently on a different tip.

## Step index

| Card | Build | Blocked by | Acceptance (headline) | Status |
|---|---|---|---|---|
| M1 | Copy platform `main`/`dev`/archive/tags to the fork, keep the upstream lane, update self-references, re-scope the U-cards, freeze the platform repo | - | fork `main`/`dev` match the platform tips at copy time; `upstream` and `step/U1-core` survive; U1 PR diff is only the U1 file set; platform `main`/`dev` unchanged | done 2026-12-13 (copy + ports; docs PRs #1/#2 merged; platform archive pending — see the 2026-12-16 amendment) |

## M1 — Mirror and cut over

**Build:** one ops session from a throwaway platform clone; no code changes.

**Spec basis:** the fork is the work home; the platform repo becomes the public
archive. The upstream lane is the only path to apolosan.

### Steps

1. **Preconditions.** From a throwaway clone (scratch dir), not the shared
   platform checkout:
   `git clone https://github.com/strtPath/hermes_reticulum_platform.git <scratch>/m1-platform`.
   `git fetch origin --prune --tags`; record `git rev-parse origin/main origin/dev`.
   Confirm the working tree is clean and `origin/main`/`origin/dev` match the
   recorded tips (or re-record them).
2. **Push the platform refs.** Add the fork remote, fetch it, push explicit
   refspecs:

   ```bash
   git remote add fork https://github.com/strtPath/rns_hermes_endpoint.git
   git fetch fork --prune
   git push --force-with-lease fork \
     refs/remotes/origin/main:refs/heads/main \
     refs/remotes/origin/dev:refs/heads/dev \
     refs/remotes/origin/archive/hermes-reticulum-bridge:refs/heads/archive/hermes-reticulum-bridge \
     refs/remotes/origin/docs/A38-venv-interpreter:refs/heads/docs/A38-venv-interpreter
   git push fork v0.4.0 v0.3.1 v0.3.0 original-project-end bridge-archive-v0.3.1
   ```

   `--force-with-lease` needs the `git fetch fork` immediately before it. Never
   `--mirror` or `--prune`: the fork's `upstream` and `step/U1-core` are not in
   the source and must survive. If a tag already exists on the fork, stop and
   record — no force-tagged refs without a ruling (none exist today).
3. **Checkout roles.** In `~/.hermes/work/rns-endpoint-fork`:
   `git fetch origin --prune`; `git switch main && git reset --hard origin/main`
   (check clean first); `git switch -c dev --track origin/dev` (or reset an
   existing `dev`); `git switch main`. The checkout now carries
   `main` = platform main (the 0.4.0 release line), `dev` = platform dev (the
   work line that feeds the next release), and `upstream` = the apolosan lane;
   `step/U1-core` stays in the `rns-u1-build` worktree. Then
   `git push origin upstream` creates `origin/upstream` at `ccd3beb`.
   `git fetch upstream --prune` and confirm
   `git merge-base --is-ancestor upstream/main step/U1-core`.
4. **Fork self-references.** One PR into the fork's `dev`:
   - `README.md`: clone URL and `cd` dir → `rns_hermes_endpoint`; add a short
     "Repository layout" section naming `main`/`dev` (platform), `upstream`
     (apolosan-rooted bridge lane), `step/U1-U4` (bridge port PR chain), and the
     no-merge rule.
   - `QUICKSTART.md`: same clone URL/dir.
   - `pyproject.toml` `[project.urls]`: Homepage/Repository/Issues → the fork.
   - `CHANGELOG.md`: historical release links stay on the platform repo; they
     record where those tags were cut.
   - GitHub description → `This project aims for Telegram function parity for
     Hermes Agent over Reticulum` (or the operator's wording).
5. **U-card re-scope.** In `docs/specs/upstream-port/tasks.md` (same docs PR or
   a sibling):
   - Branch naming: `step/U<n>-<slug>` off `upstream` (or the prior card head),
     not `main`.
   - Replace "The Hermes platform adapter (`src/hermes_reticulum/plugin/`,
     `plugins/reticulum/`) does NOT move" with: "The platform line lives on the
     fork's `main`/`dev` (moved by M1); the upstream lane rewires upstream's
     `plugin/adapter.py` in place (O-5) and never carries the platform plugin."
   - Keep the checkout note (builds happen in the fork checkout) but say the
     checkout's `main` is the platform and the U-cards build on `upstream`.
   - Keep every other gate: author `strtPath`, no AI trailers, license/scrub
     exclusions, PRs one at a time.
6. **Platform freeze and ports.** After the copy, zero pushes to platform
   `main`/`dev`; no branch deletion, rename, or visibility change.
   - PR #46 (`docs/A38-venv-interpreter`): its branch is pushed above. Open the
     same docs change as a PR into the fork's `dev`, then close #46 with a
     pointer to the fork PR. The platform PR is not merged.
   - Issues #48/#11: the fork had issues disabled at drafting; enable them if
     still off (`gh repo edit strtPath/rns_hermes_endpoint --enable-issues`),
     then transfer both (`gh issue transfer 48 strtPath/rns_hermes_endpoint -R
     strtPath/hermes_reticulum_platform`, same for 11) and record the new
     numbers. If GitHub refuses a fork destination, recreate the two issues from
     their text and close the originals with a pointer.
   - `rns-release` becomes the read-only platform reference: in
     `~/.hermes/work/rns-release`, `git fetch origin && git switch dev &&
     git merge --ff-only origin/dev`; leave `origin` on the platform repo and
     push nothing. (The reference role and the origin instruction are
     superseded — see the 2026-12-18 amendment.) Its old worktrees stay
     historical.
   - Archive only after the fork is confirmed and the ports are done; public,
     read-only, reversible; never private.

### Post-checks (record outputs)

Copy-time checks run immediately after the push, before the docs PR merges;
the docs PR intentionally moves `dev` off the copied tip.

- `git ls-remote fork refs/heads/main refs/heads/dev refs/heads/upstream refs/heads/step/U1-core refs/heads/docs/A38-venv-interpreter`
  → `38cbd69`, `43bbded`, `ccd3beb`, `774b362`, `f0e05c6` (or the re-recorded
  tips).
- `git fetch fork` then `git diff --stat refs/remotes/origin/main refs/remotes/fork/main`
  and the same for `dev` → empty.
- `git ls-remote --tags fork` contains `v0.4.0`, `v0.3.1`, `v0.3.0`,
  `bridge-archive-v0.3.1`, `original-project-end`.
- Fork issues are enabled; #48/#11 are transferred (record the new numbers);
  PR #46 is closed with a pointer and the fork PR is open (or merged).
- In the fork checkout, `git log --oneline upstream/main..origin/step/U1-core`
  → `3a9aa7e`, `774b362`; `git diff --stat upstream/main...origin/step/U1-core`
  → the U1 file set.
- `git merge-base --is-ancestor refs/remotes/fork/upstream refs/remotes/fork/dev`
  → false, and the reverse → false.
- Platform `main`/`dev` SHAs unchanged from the pre-copy record.
- After the docs PR merges: fork default branch `main`; description updated;
  README layout section present.
- After the docs PR merges:
  `git grep -n hermes_reticulum_platform fork/dev -- README.md QUICKSTART.md pyproject.toml`
  → 0 hits.

### Acceptance

- Given the copy is complete and before the docs PR, when
  `git rev-parse origin/main origin/dev` runs on a fresh fork clone, then it
  returns `38cbd69`/`43bbded` (or the re-recorded tips at execution).
- Given the fork on GitHub, when the branch list and tags are read, then
  `main`, `dev`, `archive/hermes-reticulum-bridge`, `upstream`, `step/U1-core`,
  `docs/A38-venv-interpreter` and the five tags are present.
- Given `step/U1-core`, when compared to `apolosan:main`, then the diff is the
  U1 file set only and a PR is openable.
- Given the platform repo, when checked after the copy, then `main`/`dev` SHAs
  are unchanged and no push has landed.
- Given the fork's `dev` after the docs PR merges, when the
  README/QUICKSTART/pyproject are grepped for `strtPath/rns_hermes_endpoint`
  (the old fork URL; see the 2026-12-16 amendment), then there are zero
  hits; the U-card text no longer says "off `main`" or "does NOT move".
- Given the fork's `dev` after M1, when the U-card branch base is read, then it
  is `upstream`.
- Given PR #46's docs change, when the fork is checked, then the same 112-line
  card diff is open as a PR against the fork's `dev`, and #46 is closed with a
  pointer.
- Given issues #48/#11, when the fork's issues are read, then both are present
  (new numbers recorded) and the platform originals redirect to them.

### Completion record (2026-12-13)

- Copy: fork `main` `38cbd69`, `dev` `43bbded`; both trees identical to the
  platform tips (`git diff --stat` empty). Tags `v0.4.0`, `v0.3.1`, `v0.3.0`,
  `original-project-end`, `bridge-archive-v0.3.1` present. Archive branch
  `f51cf96`.
- Upstream lane: `upstream` `ccd3beb`; `step/U1-core` `774b362` (2 commits,
  29 files against `upstream/main`). Neither line is an ancestor of the other.
- Ports: fork PR #1 (references, layout, U-cards) and #2 (A38, originally
  platform #46); platform #46 closed with a pointer. Issues: platform #48 →
  fork #3, platform #11 → fork #4 (transferred; fork issues enabled).
- Checkout: `rns-endpoint-fork` `main` `38cbd69`, `dev` `43bbded` (tracks
  `origin/dev`), `upstream` `ccd3beb`; `step/U1-core` stays in the
  `rns-u1-build` worktree. `rns-release` `dev` fast-forwarded to `43bbded`;
  no pushes.
- Platform `main`/`dev` unchanged (`38cbd69`/`43bbded`); archive pending.
- Pending: merge fork PRs #1/#2 (owner); the URL/U-card post-checks and the
  platform archive wait on #1.

### Ruled decisions

- D1 (operator, 2026-12-13): fork is the work home; the platform repo freezes
  after the copy and archives later. Never private, never renamed.
- D2: copy histories as-is; no tree graft or orphan commit. Fork `main`/`dev`
  must be identical to the platform tips at copy time.
- D3: keep the GitHub fork relationship (the PR mechanism). Never
  rename/detach/delete the fork; never use "Sync fork".
- D4: explicit refspecs only; no `--mirror`/`--prune`.
- D5: CHANGELOG historical links stay; README/QUICKSTART/pyproject move.
- D6: U-cards re-scope in this card; no other card content changes.
- D7 (operator, 2026-12-13): port PR #46's branch to the fork, open the same
  change against the fork's `dev`, and close #46 with a pointer; never merge it
  on the platform.
- D8 (operator, 2026-12-13): transfer issues #48/#11 to the fork; enable the
  fork's issues first.
- D9 (operator, 2026-12-13): `~/.hermes/work/rns-endpoint-fork` is the standing
  work checkout. Its `main` is the platform `main` line (0.4.0 release,
  `38cbd69`); its `dev` is the platform `dev` work line (`43bbded`) where changes
  are built before a release merge to `main`; its `upstream` is the apolosan
  lane. New platform work uses per-task worktrees off `dev`; the U1 lane keeps
  `rns-u1-build`. `~/.hermes/work/rns-release` keeps the platform origin as a
  read-only reference (superseded — see the 2026-12-18 amendment). Update the
  standing session note at execution.

### Exclusions

- No release cut, version bump, or code change.
- No changes to `step/U1-core` or the U1 tree.
- No platform branch deletion, rename, or visibility change.
- No CI, hooks, or dependency changes.
- No fork rename.

### Risk notes

- The fork's `main` becomes unrelated to apolosan's; GitHub's "Sync fork" and
  the default compare view will mislead. Pick the `step/U1-core` branch
  explicitly when opening the PR.
- `git log upstream` warns because the local branch and the remote share a
  name; scripts should use `refs/heads/upstream`.
- The force-push rewrites the fork's default branch; check
  `gh pr list -R strtPath/rns_hermes_endpoint` is empty first.
- The fork has issues disabled today; `gh issue transfer` needs
  `--enable-issues` first. If GitHub refuses a fork destination, recreate the
  two issues from their text and cross-link the originals.
- The platform's `main` lacks the U-cards (they are on `dev`); that is the
  normal dev→main gap, not a copy error.
