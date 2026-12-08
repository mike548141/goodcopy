# Estate maps: checks that read the model, and marks that say what is held

## The checks

- **The probe reads the map and the page of sequences against the model they
  carry.** It works out what should be there at each point in time and
  compares it with what is drawn: columns, boxes, marks, lines, arrows,
  words, evidence, links and what finding opens. Several checks had only
  counted things, so a page with the wrong ones passed.
- **It clicks a defined term only where one can be seen**, and leaves a
  figure that fills the window before it tests the page beneath.
- **A new example, `examples/estate_table.py`:** a map that fills the window
  with a table under it, the first defined term of the page being in the
  map's hidden lists.
- Tests for the lists of the sequence page (words, order, route and
  evidence), and one that runs the script's check on the other page's
  address in node.

## How it was checked

- The test module, ruff and mypy, clean; the probe on the three estate
  examples, in Chromium and WebKit, in its four ways.
- Each check was proved by breaking what it reads in a copy of the kit and
  seeing it fail.

## Owed

Nothing.
