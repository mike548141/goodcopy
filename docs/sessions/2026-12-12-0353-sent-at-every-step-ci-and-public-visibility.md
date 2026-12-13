# What is sent at every step, the checks on CI, and the repository declared public

## Estate maps

- **Every step after the first shows what is sent to it** (`data`), in the
  drawing, the panel and the lists, on the map and on the page of sequences.
  A step with nothing recorded says so, and nothing is taken from the steps
  around it. The report names the steps with nothing recorded.
- **An evidence meter lists each source with its own strength** where there
  are several, or where the one cited differs from the strength shown.
- **The README says how an arrow runs**, from each step's box to the next
  one's, so a call that returns needs a step back.

The detail is in `pagekit/CHANGELOG.md`.

## Checks

- **`make check` runs on every push and pull request**, on Linux and macOS.
  Until now the lint, type checks and tests ran only on a contributor's
  machine.
- **`.atelier-floor.json` declares the repository public**, so the shared
  checks that apply only to a public repository run here.
  `docs/PERSONAL-DATA.md` is the closed list they read. The author's name
  stays in it, for authorship only: the owner was asked and chose that.

**Checked.** CI and the floor passed on every commit pushed. The package tests
and the browser probe passed on the estate map change.

**Left.** A comment in `pagekit/src/pagekit/kit.js` still says the heading of an
evidence meter is the strongest source. It is the one the model states, where
the model states one.
