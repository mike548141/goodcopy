# Estate maps at scale

## What changed

- **Columns take their share of the window.** The grid is as wide as its
  content (`width: max-content`), so a flexible track took its width from
  the longest line of anything in it, and with long sub-lines every column
  drew several times its minimum. Each cell of the grid, and each box in a
  place's zone sub-grid, now contains its inline size, so a track's width
  comes from its minimum and its share; a folded place with zones gives each
  zone an equal part of one column's share rather than a whole share each.
  A dozen places now sit in view on a wide screen.
- **The buttons and fields of an estate map keep their own type sizes.** The
  rule that makes them inherit the page's font had more weight than the
  classes that size them; it now has none (`:where()`).
- **A place drawn as a band** (`band: "top"`) is not a column: it draws as a
  row per layer it fills, across the top of the grid, its boxes wrapping.
- **A place's card shows its `short` line** where it has one (empty means no
  line), otherwise its `sub`.
- **Questions still to confirm** (`open_q` on a box or place) show in the
  box's detail under their own heading and in the lists.
- **How a step was seen** (`seen` on a hop) shows in the step's evidence
  popover and in the lists.
- **A box drawn twice** words its link by direction when it says which view
  it is (`view: "physical"` or `"logical"`): "Show it where it is used" from
  the physical drawing, "Show where it runs" from the logical one.
- **Two icons**: `ns` (a dashed boundary around a box) and `engine` (a grid).
- **`perPlace` inside an environment section**: the copy goes into the same
  environment's section in each place named, made there if the place has
  none.
- **Integrations**: one whose end has no box is left out, listed in the
  prepared model's `skipped` and reported on stderr when the page is built,
  rather than refusing the model; a via that is one of its ends is dropped;
  each via can carry a label (`text.integThrough`, giving "Through: …"); the
  last hop carries the `to` end's `detail`, or the integration's `data`,
  `how` and `when`.
- **Provenance** shows its `where` when it has no link, and its `history`.
- **`examples/estate.py`** grows large on purpose, so the probe works at
  scale: a people band, five geographies, a dozen columns, six hosted
  services each with an application and a workbook engine, environment
  sections of virtual
  machines, a cluster with namespaces and their workloads, boxes nested four
  deep, a physical and logical pair, a per-place box inside an environment,
  open questions, a seen hop and about sixty flows. Every name is invented.
- **`tools/probe.py`** checks the new parts: a folded column's width is its
  share or its folded width, never its longest line; a card shows its short
  line; a band runs across the top; each icon the model names is drawn
  differently, and none falls back to the default drawing (each icon now
  names itself on its drawing, `data-icon`); a seen step shows where it
  comes from; a box's open questions show; a box drawn twice links back in
  words for each direction; a source with no link says where it is kept,
  and its history.
  Flows checked one by one are the authored ones and the first three
  integrations, so the run stays short with sixty flows.

## How it was checked

- The changed test module, ruff and mypy, clean. New tests: a per-place box
  inside an environment, an integration with an end not drawn left out and
  reported, a via equal to an end dropped and vias labelled, open questions
  and seen steps in the lists, and every icon the example names having its
  own drawing.
- The probe on the example in Chromium and WebKit, desktop and phone, in its
  four ways of opening a page: every check passing. Each new check was
  proved by breaking its feature once in a copy of the built page (no width
  containment, no band, `sub` in place of `short`, no open questions, no
  seen, the `ns` icon missing, one word for both directions, no `where`,
  no `history`): each copy
  failed the check for its feature. The icon check first passed with the
  icon removed, because the boxes that use it were folded and a missing
  icon falls back silently; it now opens one box of each kind and reads
  which drawing it got. With the band removed the geography fold check
  failed too, as the band place became a column outside every geography.
- Screenshots of the example on a wide screen, folded and opened, read for
  column widths, the band, overlap and the drawn flows.

## Owed

- Nothing known.
