# An estate map's flows as sequences, on a page of their own

## What changed

- **A page of sequences.** `estatemap_sequence_page(model, map_href=…)`
  (and `estatemap_sequence()` for the figure alone) takes the same model as
  the estate map and needs nothing more in it. The reader picks a point in
  time and a flow or integration, listed as the map lists them; the flow is
  drawn with a column for each box on its path, in the order the path first
  reaches it, and an arrow for each step, numbered and labelled as the map
  labels it and drawn by how we know it, with its detail, how it was seen
  and the evidence meter. The labels are laid out down the page by their
  measured height, so long details are never cut short. Column widths share
  the window between a floor and a ceiling; a long path scrolls sideways
  with the title and list held in view, and the column heads stay in view
  as the steps scroll. The same steps follow as a list.
- **Points in time.** A flow that does not exist at the point in time chosen
  stays drawn, faded, with a note naming when it does exist, and is marked
  in the list of flows; a box on the path that does not exist then is drawn
  dashed and tagged. A step with steps inside opens into them, numbered as
  the map numbers them.
- **Linked both ways.** With `map_href`, each column and step links to its
  box on the map with the flow drawn, its path opened and marked and the
  box's detail shown, at a point in time when both exist. With
  `sequence_href` on `estatemap` or `estatemap_page`, the map's flow list
  (once a flow is chosen), a flow's panel and the map's lists link to that
  flow's sequence. Each address is checked: relative, or http or https, and
  no `#`. Without one, no link is drawn.
- **The address.** The page keeps the point in time and flow in its address
  and opens at what it names; a flow named without a point in time opens at
  the first at which it exists.
- **Scripting off, phones and paper.** With scripting off every flow's steps
  show as lists, flows then integrations, each step naming where it goes
  from and to. On a phone the controls sit above the chosen flow's steps as
  a list; on paper the chosen flow prints as its title and steps.
- **Small.** The page carries only the flows and the boxes, sources and
  changes their steps name, not the whole estate, so it is a fraction of the
  map page's size.
- The sequence page lives in the `estate-map` feature and reuses its parts
  (the evidence meter and its popover, icons, the fill control, the flow's
  steps). The legend's line key is now one shared function.
- `examples/estate.py` writes both pages, each linked to the other.

## How it was checked

- The changed test module, ruff and mypy, clean. New tests: the page carries
  only what the steps name, with each box's states its own within its
  parent's; its data cannot close its script; the lists for scripting off,
  with and without links to the map; which point in time a link opens at;
  the map's lists linking each flow to its sequence only when told where;
  addresses refused and accepted; the page's title and window; the example
  building both pages.
- `tools/probe.py` gained checks for the page of sequences (the drawing
  replacing the lists, a column per box and an arrow per step for every
  flow, column order, each arrow's style, no step's words over another's,
  the list, every link's address, the heads staying in view, a flow and a
  box not there at a point in time, a step opening into its steps, how a
  step was seen, the address kept and opened, the phone and paper forms)
  and for the links between the pages (a column opening the map at its box
  with the flow drawn; the map linking the flow back). Both example pages
  pass in Chromium and WebKit, four ways each, wide and phone.
- Each new check was proved by breaking its feature once in a copy of the
  built page (eighteen breaks in seven copies) and seeing that check fail.
  Two checks were weak and were fixed on the way: the heads check scrolled
  past the drawing to the list, so it failed on a good page; and the
  column-to-map check passed when the link dropped the box, because it read
  only that a panel opened, so it now compares the panel with the box.
- Screenshots of a large model's longest flows, at a wide screen and a
  phone, light and dark, read for overlap, column width and legibility.

## Owed

- Nothing known.
