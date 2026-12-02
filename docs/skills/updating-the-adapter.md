# Skill: updating the adapter (keeping a running gateway current)

Answers "I pulled the repo — is the gateway running the new adapter yet?" and tells you
what else a given update demands. The short answer is almost always: pull, then restart
the gateway when it suits you.

## Why a pull and a restart are two separate steps

The Hermes gateway does **not** carry a copy of the adapter. What lives in
`plugins/reticulum/` under the home you installed into (default install:
`~/.hermes`) is a thin shim (`__init__.py`, `plugin.yaml`,
`venv_path.txt`). At gateway start the shim reads `venv_path.txt` — written by
`install.sh` with the roots that mode actually uses — a venv install writes the
repo venv and the repo `src/`, a `--global` install writes `src/` only — and prepends to
`sys.path` whichever root actually contains the `hermes_reticulum` package, plus the
venv's `site-packages` (where RNS/LXMF live). The adapter is then imported **live from
this checkout**.

Consequences:

- A `git pull` in the checkout changes what the *next* gateway start imports. There is
  nothing to reinstall or re-copy for adapter code.
- Imports bind at process start: there is no hot reload. A running gateway keeps using
  the code it loaded when it started until it is restarted. Restarting now or later is
  the operator's choice; the pulled code simply waits in the checkout.
- Python's normal mtime checks invalidate stale bytecode inside `src/`, so no
  `__pycache__` clearing is needed there.

## Procedure

```bash
bash scripts/update-adapter.sh          # pulls the current branch, classifies the diff
```

The script fast-forwards the checked-out branch (refusing on divergence or a detached
HEAD — it will not switch branches behind you), lists the new commits, and prints only
the extra steps the diff actually requires. It ends with the restart reminder.

Manual equivalent, if you prefer (follows the checked-out branch's own
upstream, same as the script; explicit fetch+merge rather than `git pull`
because this repo's `pull.rebase` config makes `git pull --ff-only` refuse
dirty trees):

```bash
up="$(git rev-parse --abbrev-ref '@{upstream}')"
git fetch "${up%%/*}" --prune
git merge --ff-only "$up"
git diff --name-only <old>..<new> -- src/hermes_reticulum \
    ':(exclude)src/hermes_reticulum/mesh-tool-gate'
hermes gateway restart
```

## What each kind of change needs

| Diff touches | What it needs beyond the pull |
|---|---|
| `src/hermes_reticulum/` (except `mesh-tool-gate/`) | Gateway restart only — imported live from the checkout |
| `pyproject.toml`, `requirements.txt` | Sync the installed venv first — the one named in the `venv_path.txt` inside `plugins/reticulum/` under the home you installed into (`install.sh --check` lists installed homes and flags stale roots; default install: `venv/`; `--global` installs use `install.sh --global`) — then restart |
| `plugins/reticulum/` (the shim itself, rare) | Re-copy the shim into `plugins/reticulum/` of the home you installed into (re-run `install.sh --hermes-home <home>`), then restart |
| `src/hermes_reticulum/mesh-tool-gate/` | Re-copy — this plugin **is** a copy, not a shim: replace `plugins/mesh-tool-gate/` in the same home and clear its `__pycache__`, then restart |
| docs, tests, `config/` only | Nothing — the gateway imports none of it |
| a pull that shows `src/hermes_reticulum/bridge/` deleted | Nothing beyond the restart: the standalone bridge is archived on branch `archive/hermes-reticulum-bridge` (tag `bridge-archive-v0.3.1`), and `hermes-reticulum` is now a one-sentence shim that exits 2 |

The asymmetry to remember: `reticulum` is a shim pointing at the checkout, while
`mesh-tool-gate` is a real copied directory. A branch that touches the gate without a
re-copy leaves the gateway loading the stale copy.

## A second profile on the same box

A profile is its own Hermes home and therefore its own mesh identity. The
enable-a-second-profile checklist lives in `QUICKSTART.md`'s Common issues table
("Enabling a second profile on the same host"): a distinct storage path, a display name
you chose, and an allowlist before the first connect. `install.sh` offers those writes
for a home you accept, and `install.sh --hermes-home <home> --enable-mesh
--announce-name "<name>"` is the way back for a copied, parked or switched-off home.
The two-profile operator explanation is in `README.md`, "More than one profile on one
machine".

## Restart and verify

If the update needs a venv sync or a re-copy, note that the `install.sh` re-run
rewrites the venv the live gateway is importing the adapter from (`install.sh` runs
`pip install -e` into it) — run installs and `install.sh --check` outside live turns,
and do the restart afterwards.

```bash
hermes gateway restart
```

A restart drops the live gateway session (in-flight chats end); pick the moment. Then
confirm the adapter came back:

- `hermes gateway status` — service running.
- The gateway state file (`gateway_state.json` under the Hermes home) — the
  `reticulum` platform entry should read `state: connected` with a fresh
  `updated_at`.
- The gateway agent log — adapter transport lines (registration, announce) appear on
  startup.

If the platform is missing entirely after a restart, the shim degraded to a no-op
because `hermes_reticulum` or its deps were not importable — check that the checkout
exists at the path written in that home's `plugins/reticulum/venv_path.txt` (run
`install.sh --check` to list installed homes and flag stale roots) and that the
venv has the deps (`venv/bin/pip install -e .`).
