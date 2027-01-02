# Flow diagrams, and boxes in bands

## What changed

- **`flow_diagram`** draws rows that each have a path of two or more stops and a
  state, one band to a flow. The module is `flowdiagram.py`.
- **`box_picture`** draws boxes in bands, each in the colour of its state, with its
  relations and every word of it as tables. The module is `boxes.py`.
- **One geometry for boxes.** `boxes.lay_out` places the boxes of both
  `box_picture` and the report page, which had its own copy of the sums.
- **Two optional features**: `flow-diagram`, with a script, and `box-picture`, which
  is styles alone. The styles are in `diagrams.css`, and what the two share is
  with the charts' styles in `counts.css`.
- **`tools/probe.py`** reads both drawings and works a flow diagram by real clicks and
  keys. **`examples/diagrams.py`** builds a page about an invented toy library.

## Decided in the build

- **Every flow is drawn, or the page is not built.** A flow left out would make the
  total wrong with nothing to show it. So a row that cannot be drawn is refused by
  its number, the bands are counted against the rows once they have places, and the
  total on the page is that count.
- **An unknown stop is a box**, named "unknown". It is not left out and not guessed.
- **A flow is one band, whatever it carries**, and the page says so under the key.
- **A flow in two places at once is refused.** Splitting its band would make half
  a flow. The caller names the combination.
- **A path may start at a later column and end at an earlier one**, so things that
  arrive and things that leave can share one drawing. Such a row has to name the
  column it starts at. Otherwise a slip in the field's name would move the flow to the
  first column and say nothing.
- **Fields of a row that nothing names are left alone**, so that one set of rows
  can feed a diagram and a table to filter.
- **Two names that differ only in an invisible character such as a zero-width space or
  a soft hyphen are one name**, here and in the charts and tables, which had taken them
  for two. The characters are a short list. The joiners and tags that change how a
  flag, an emoji or a word is drawn are not on it.
- **The state that means nobody looked is an empty frame** in both drawings. The
  caller says which state that is.
- **The drawing is hidden from a screen reader until the script has made its boxes
  and ribbons into buttons**, so that without scripting there is no control that does
  nothing. The table is there either way.
- **Neither drawing is scaled down on a screen.** On a narrow one it scrolls in its own
  box, and a line above it says so. Paper fits it to the sheet.
- **Relations between boxes are a table and not lines**, as on the report page.
- **No drawing has an id**, so any number can share a page.

## How it was checked

- The guard, ruff, mypy and PageKit's tests, with new ones for both pieces. Forty sets
  of made-up flows, of two to seven stops, are each read back from the page's markup:
  every band, its width, and the boxes it starts and ends on.
- A flow was lost, doubled and broken inside the drawing on purpose, and each was refused.
- The report page's output was compared before and after, byte for byte, on its example
  and on some three hundred made-up pictures. None changed.
- The probe on the example, in Chromium and WebKit, at desktop and phone widths, in
  each of its four ways of opening a page.
- Pictures read by eye: light, dark, a phone, paper and a selection.

## Owed

- A screen reader's pass by a person. Roles, names and keyboard use were checked by
  machine only.
- The largest diagram read back in the tests has about three hundred flows. One near the
  limit of a thousand was built and not looked at.
