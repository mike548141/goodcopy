# Estate maps: a box's own mark, and what is inside it

## What changed

- **A box's i takes the colour of the box's own software only.** It took the
  worst of the box and everything inside it, so a group with no software of
  its own looked out of support because one machine in it was.
- **Something red or amber inside adds a small arrow pointing down on the
  i**, in the colour of the worst of it. It sits on the i's lower edge and
  takes no room of its own, so no box grows. An i and its arrow can differ: a
  supported box that holds something out of support, or a box going out of
  support that holds something already out.
- **The tooltip counts the two apart**, the box's own first, then "Inside:".
  The "Inside" table in a box's detail shows the same marks.
- **The key explains the arrow** (`thresholds.insideText`), and the default
  line under it (`thresholds.groupText`) now describes the dot beside a
  heading, which is unchanged.
- **Weighed and not taken:** an arrow in place of the i, which leaves no way
  to show a box and its contents both out of support; colouring the control
  that opens a box, where a red circle with a minus reads as "no entry".

## How it was checked

- The test module, ruff and mypy, clean. A new test runs the script's own
  count in node: own, inside and both, leaving out a box not there at the
  point in time shown.
- The probe under Playwright on the example, in Chromium and WebKit, in its
  four ways: every check passes. A new check reads each box's i and arrow
  against the model, and fails when the i is given the old count.
- Looked at by eye in light and dark, on the map, in the key and in the
  detail.

## Owed

Nothing.
