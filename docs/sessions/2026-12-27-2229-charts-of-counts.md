# Charts of counts, crosstabs and tables to filter

## What changed

- **`stacked_bar`, `ranked_bars`, `unit_chart` and `strip_bar`** draw counts as
  parts, from a tree of data and the path of the parts in it. The module is
  `counts.py` and the styles are `counts.css`.
- **`crosstab`** draws counts by two things.
- **`filter_table`** draws rows with a list to choose from for each facet, a search,
  sortable headings and a count of the rows shown. A crosstab given that table links
  each count above 0 to its rows.
- **`value_at` and `read_tree`** find a value by its path and read a JSON file.
  A path that leads nowhere, a key given twice and a `NaN` are refused, and a
  long decimal is read exactly.
- **A colour followed by a line break** passed as a colour, for any piece that
  takes one. It is now refused.
- **Two optional features**: `count-charts`, which is styles alone, and
  `filter-table`.
- **`tools/probe.py`** checks what the charts draw and works the table by real clicks
  and keys.
- **`examples/counts.py`** builds a page with every piece, about an invented
  museum's kites.

## Decided in the build

- **A zero, an unknown and a very small count each look like what they are.**
  Zero is written as 0 and has no bar. An unknown is a word, has no bar and is in no
  total or share. Anything above 0 is drawn at least four pixels wide.
- **A part the scale has and the data does not is unknown, not zero.** The data
  has not said there were none.
- **Counts are exact.** They are added as the decimals they were written as, and
  written in full. Shares are whole per cents, with "<1%" and ">99%" at the ends.
- **No total and no shares unless the parts are said to make up a whole.** A
  thing can be in two parts, and then their sum counts nothing. A stacked bar is
  a picture of a whole, so drawing one says it. A crosstab names which of its
  sums count something.
- **A share without the unknowns says so where it is printed.**
- **The numbers are the page's own text**, in a table or a list beside the drawing,
  which is hidden from a screen reader. So nothing needs a description of its own.
- **The table's controls are made by the script**, so a page without scripting has
  no control that does nothing.
- **A crosstab that links to a table is held to it** when the page is built:
  every count, total and unknown. A link that would show another number of rows
  than the one clicked is refused, so both of the fields that join the two are
  needed.
- **Two things that would look the same in a filter are refused**, not merged: a
  null and the text "unknown", a number and the same digits as text, two names that
  differ only in their spaces. The words for each state can be changed to tell them
  apart. A field nobody can pick rows by is left as it is.
- **A part's number shows whole or not at all.** Cut short on a phone it would read
  as another number, so a part without room for it shows none.
- **Only a table's own box scrolls sideways**, never the page under it.

## How it was checked

- The guard, ruff, mypy, and PageKit's tests, with new ones for these pieces.
- Each behaviour the tests hold was broken once, in a copy, and a test failed
  each time. Two breaks went unnoticed at first (a scale with one label twice,
  and a grand total that left out rows of the table), and each has a test of its
  own now.
- The probe on the example, and on a scratch page of bars with many parts, in
  Chromium and WebKit, at desktop and phone widths, in each of its four ways of
  opening a page. The page was then broken one way at a time, in Chromium, and
  the probe's check failed each time.
- Pictures of both pages, read by eye: light, dark, a phone, paper and scripting off.
  They showed a table wider than a phone, which the probe now looks for.

## Owed

- A screen reader's pass by a person. Roles, labels and keyboard use were
  checked by machine only.
- The colours of a page printed while it is dark were not looked at.
