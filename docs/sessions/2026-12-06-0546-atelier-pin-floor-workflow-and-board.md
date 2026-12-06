# 2026-12-06 — atelier pin bump, the floor in CI, and an empty board

Dispatched by a fleet health sweep, orchestrator session `5ceec9c9`; this
session is `34ba96b6`, run headless on Opus in a worktree of its own.

- **Pin bumped `70c5c4ad` → `a256691a`, floor re-copied word for word.**
  The block between the stamp markers is atelier's `floor` region at
  `a256691a`, generated from the template text with this repository's four
  fills (the pin, `../atelier`, the visibility fact and its `gh repo view`
  check, both as they stood), not merged by hand. The one change inside the
  block: a hand-up branch is now named `report-` plus a subject and the time
  as HHMM, with no repository token and never `handup-`.
- **The floor now runs in CI.** `.github/workflows/floor.yml` is atelier's
  template, copied unchanged: a thin caller of atelier's reusable workflow,
  `permissions: contents: read`, on every push and pull request. Until now
  the hooks were the only check, and they guard only a clone that has them
  installed. `sign-boundary` stays empty because every commit in the history
  is signed.
- **An empty board.** `docs/roadmap/README.md` (atelier's template, named for
  this repository) and the index `docs/ROADMAP.md` that `board.py --rebuild`
  generates from it. There are no items yet.
- **Onramp text below the block:** *The guards* names the CI workflow and what
  it skips; *Working on it* points at the board and the session read.

**Read.** In full: atelier's `PROPAGATION.md` diff from `70c5c4ad` to
`a256691a`, the floor workflow template and the `REPO-STANDARD.md` entries for
`floor.yml` and `.atelier-floor.json`. From the sweep's digest of the delta,
not read here in full: the rest of `docs/method`, the other templates and the
tool changes.

**Checked.** `pins.py --floor --child .` exits 0 (copy identical at its pin),
and `pins.py --child` shows `current` at `a256691`. `floor.py --plane ci`
passes locally, with one advisory entropy finding on a checksum in
`pagekit/NOTICE` that blocks nothing. `board.py --check`, `sizescan.py
--check`, `allowmarker.py --census` (0 malformed markers), `prefixhook.py
--check` and `stashscan.py` are clean; `archivecut.py --plan` has nothing to
cut. The stale-restatement greps from the sweep's digest find nothing live
outside the floor copy. No code changed, so the package tests were not run.

**Left.**

- `.atelier-floor.json` declares no `visibility`, so CI only warns that it
  cannot compare it with GitHub. Declaring `"public"` also brings the
  personal-data list check into scope; that is the maintainer's call.
- `floor.py --declarations` warns that none of the checks meets all five
  declaration fields. Only the two local checks, `guard` and `extra-hook`,
  are this repository's to declare; the rest is atelier's.
