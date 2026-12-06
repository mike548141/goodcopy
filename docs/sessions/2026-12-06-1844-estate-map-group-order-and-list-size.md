# Estate maps: group order, group lines and the size of the lists

## What changed

- **A grouping can list its minor members last.** `minorLast: true` on a
  grouping (beside its `label` and `groups`) makes `prepare_estate` list
  each group's `minor` members after the rest, each part in the order the
  model gives. Without it, members stay in the model's order, as before.
- **A group's line names only its members there at the point in time
  shown.** It was written once, when the layer was regrouped, from every
  member; the script now builds it as it draws, from the members that exist
  then, in the group's order. Finding and a box's "Inside" table read the
  same line.
- **The lists under the figure are smaller.** PageKit writes an estate twice:
  the model as data for the script, and every box as nested lists, which is
  what shows with scripting off, on paper and on a phone. Two things in the
  lists repeated: each box's points in time, which a box shares with the box
  it sits in unless it says otherwise (a box exists only where its parent
  does), and each box's id in a `data-em-id` attribute that nothing read. A
  box now gives its points in time only where they differ from its parent's,
  a note under the lists' heading says so (`text.listInStates`, written only
  when something was left out), and the attribute is gone. Every fact the
  lists gave is still in them.
- **Weighed and not taken:** building the lists in the browser from the data
  leaves a reader without scripting nothing; folding them (a closed
  disclosure, or `noscript`) changes what shows, not what the file carries.
- **`examples/estate.py`** has a minor status page in the tenancy, first in
  its "Watching" group, with `minorLast` on that grouping and not on the
  other.

## How it was checked

- The test module, ruff and mypy, clean. New tests: a grouping keeps the
  model's order without `minorLast` and puts minor members last with it,
  including a per-place copy; the lists give points in time only where they
  differ from the parent's, with the note only when one was left out, and
  its words can be changed or emptied; the lists carry no ids.
- The probe's estate checks, run in headless Chrome in a desktop-sized
  window on the example: two new checks (each group's line names only the
  members there at each point in time, in order; a `minorLast` grouping
  lists minor members last) pass, and both fail on the same example drawn
  by the previous code.
  Playwright itself was not run.
- Size, on the example scaled up by two thousand machines in forty pools:
  the lists came out 28 per cent smaller; the data is unchanged.

## Owed

- The probe under Playwright, in Chromium and WebKit, in its four ways.
