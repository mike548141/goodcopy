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

## The map and the sequences

- **A support mark is worked out from the end of ordinary support**: `eol`,
  else `eos`, not the sooner of the two. Existing maps change colour. Past
  it, an extension held (`ext`) has a mark of its own, a square outline,
  until its date; an extension on offer (`extOffer`) is named in the detail
  and changes no mark. Every mark has a shape of its own, so none rests on
  colour. `support_band` gives the same answer in Python, and one list of
  cases is fed to both.
- **`check_estate` refuses what would vanish from the drawing**, and
  `estate_report` also names what draws with less than was written. The rules
  are in a new file, `estatecheck.py`, with the keys each thing may carry.
- **An integration with no box at an end is listed on both pages.**
- **Direction and order can be both ways or not known**, and a step shows the
  evidence the model holds for it. With none, it says "not known".
- The rest is in the changelog: both marks on a box that changes and leaves,
  gaps in a path, counts beside the integration lines, what finding says,
  contrast, focus, long names, the lists' order and folds, and the README's
  tables of the model.
- **Weighed and not taken:** grading an extension held as supported, which
  hides that ordinary support has ended; refusing a model with two boxes of
  one id, since both are drawn and the second can be told by its place.
- **Left as it is:** paper prints every fold of the lists open, not only
  those open on screen; a flow's line can still cross a box between its ends.

## Who supports each thing

- **A box can say who supports it, in tiers**, with a source and evidence for
  each supporter. `unknown` and `none` are answers of their own, so a box
  nobody has asked about, one nobody could answer for and one with nothing to
  support all look different.
- **It never passes down.** Who runs a room is true of what is in it; who
  supports a room is not. `who_runs` still passes down unless an entry says
  `only: true`.
- **Each answer is held once**, named or not, and boxes point to it, which
  keeps a large map small.
- **In the overlay a box's support goes before who runs it**, coloured by the
  kind of its first supporter.

## The address between the two pages

- The script's check and the Python check of the other page's address now
  follow one rule, written the same way in both, and one test feeds both the
  same list.

## A count broken over two lines

- Letting long names break anywhere also let the count beside a heading
  break: in a narrow column a count of two digits stood one above the other.
  A count now keeps to one line. No example had such a count in a narrow
  column, so the probe could not see it: one has now, and the probe reads
  every count at each point in time, folded and open.
- A step with one step inside no longer offers to show "the 1 steps inside".

## A link to a box that is larger than the view

- Following a link put the middle of the box in the middle of the map. For a
  box larger than the room, that left its name behind the row names or above
  the view. The box's top left corner is now kept clear of both, and the
  detail panel, which takes room from the map, opens before the box is placed.
  The probe follows links to the largest boxes in a small window.
- A long choice in a list of flows ran under the arrow, and a phone showed a
  control to fill the window that did nothing there.

## Icons that took the size of a page's drawings

- A page's rule for its drawings (`figure svg`, or a stronger one such as
  `figure .drawing svg`) also matched the icon in a button the kit had put in the
  figure, and drew it as wide as the drawing. Every icon and line the kit puts
  among a page's content now has one class whose size, margin and display are
  held with `!important`, since no selector of the kit's can outweigh every
  page's. Only a page's own `!important` rule of more weight still can.
- The icons of the panel and of the light and dark control are not among the
  content and are as they were. The map of places is a drawing, not an icon,
  and a page may still style it. The copy menu and the side pane hold no icons.
- The probe adds a figure and both forms of rule to each page it reads, and
  compares every such icon and line with the same page without them.

## How it was checked

- The test module, ruff and mypy, clean; the probe on the three estate
  examples, in Chromium and WebKit, in its four ways.
- Each check was proved by breaking what it reads in a copy of the kit and
  seeing it fail.
- Looked at by eye in light and dark, on a wide screen, a phone and paper.

## Owed

Nothing.
