# Changelog

## 0.1.0 (unreleased)

- PageKit now lives in `pagekit/` of the goodcopy repository, still its own
  package: install it with
  `pip install "pagekit @ git+https://github.com/mike548141/goodcopy#subdirectory=pagekit"`.
  The package itself is unchanged by the move.
- First public version: `page`, `apply`, `compose`, `check`, `mark_parts`,
  `link_refs`, `set_marks`, `set_published`, `fingerprint`, `set_skip`; the
  panel, parts, long tables, pinned headings, links that land, a link to any
  section, copying a table or a diagram, charts that draw when seen, markings
  and watermarks; `tools/probe.py` for real-engine checks.
- A marking may hold only capitals, digits, spaces, hyphens, colons and
  slashes; anything else is refused, because it is written into the print
  stylesheet.
- The logo address is escaped; the docstring of `page()` names the three
  arguments written as given (`footer`, `head_extra`, `body_extra`).
- A refset's `url` must be relative or http(s); the page holds to the same.
- `check()` also finds a base address, a meta refresh, network hints, an
  external video poster or SVG image, form actions and link pings.
- The generator version is the package version.
- Filter and sort a long table: a filter box above it and sortable column
  headings, macron- and case-insensitive, announced to screen readers.
- Copy a code or message block: a labelled, always-visible button on every
  `<pre>`, every `.pk-message` and any element with `data-pk-copy-label`.
- `set_skip` replaces its tag where it stands, so it and `set_marks` can be
  re-applied in either order without moving anything.
- A table's filter matches the words in its cells, never the end of one cell
  run into the start of the next.
- Sources that explain themselves: `link_sources` turns every citation of a
  listed source into a link to it with a card naming the source, who wrote
  it and when it was read; `data-pk-ref="off"` keeps a region out of
  `link_refs`.
- A link a page already makes to one of its listed sources gets the source's
  card too.
- Inside a document viewer's frame the kit follows every page's in-page
  links itself, so a link into a closed section opens it there as well.
- Tabs within a section: `<div class="pk-tabs">` with `<section class="pk-tab">`
  panes shows one at a time under a row of tabs, by mouse or keyboard; links,
  search, find-in-page and print reach every pane.
- Defined terms: `link_terms` links the first mention of each glossary term in
  every section to a card with its meaning, and a click goes to where it is
  defined or opens it in the pane with its source.
- One part at a time, the parts not shown no longer leave a gap above the part
  shown: the rule meant to remove their margin never matched, so each hidden
  part above it added 3rem of blank space.
- Part groups: `"group"` on a part in `page(parts=…)`, or `data-pk-group` on a
  part's section, labels a group of parts in the panel and the no-script
  contents; numbering runs on across groups.
- One part at a time, the title block shows whole only with the first part;
  past it the page keeps its h1 on one line, and search and find-in-page still
  reach the rest.
- Show items by level: `data-pk-filter` on a container and `data-pk-levels` on
  its items give a row of buttons (All and one per level) that shows only the
  items carrying a level, with a count read out to screen readers.
- `tools/probe.py`: the copy check brings the copy button itself to the
  middle of the screen before clicking it, so the check no longer depends on
  where an earlier step left the page (a long table's button could sit under
  its pinned heading).
- `fingerprint` leaves out the masthead, parts panel, skip link and part
  numbers `page()` writes, so moving a page onto `page()` keeps its published
  date; `fingerprint(html, furniture)` also leaves out elements named
  `tag.class`, for the furniture of pages made another way.
- `tools/probe.py`: the defined-term check moves the mouse away before each
  hover, since two terms can sit at the same screen point once each is
  scrolled into view and a hover that does not move the mouse shows nothing.
- A part titled "Part 2 · Costs" keeps its own number in the parts panel and
  the contents; beside such parts, a part with no number of its own is shown
  unnumbered rather than out of step.
- A page carries the kit's core and only the features it uses. Tabs, long
  tables, pinned headings, charts, cards, copying a table or diagram, copying
  a block and section links (`FEATURES`) go into a page only when its markup
  uses them (`features_needed`), with the parts they share (cells, the side
  pane, the copy command) included once. `page(features=)` and
  `apply(features=)` name more, kept in the page as `<meta name="pk-features">`;
  a page running a script of its own and naming none carries every feature.
  `link_refs`, `link_sources` and `link_terms` bring the cards with them, and
  `refit` brings any other changed page up to date. `assets()` with no
  argument still returns the whole kit. `features_carried` reads what a page
  carries.
- A link to a row of a long table in a part or tab not on screen now shows
  the part, then the tab, then opens the table; the find shortcut opens long
  tables after showing every part and tab, so a table that can only be
  measured once its part or tab shows is opened after it is measured.
- `tools/probe.py` loads each page again with every feature put back, and
  fails when the page uses a feature whose code was left out, or a feature it
  carries does not act as it does with the whole kit.
- `examples/small.py` builds a short page that uses only some features.
- A table in a closed section no longer pins its heading over the page.
  Both engines keep a box for what a closed section holds, laid out over
  whatever follows it, so on a page with tables in a closed section, two or
  three heading copies could be pinned at once over a table being read.
  `tools/probe.py` checks it on any page with a table in a closed section.
- `tools/probe.py`: the copy check moves the mouse off the page's content
  before reading whether a table's copy button waits to be pointed at. An
  earlier check could leave the mouse over that table (a defined term clicked
  in one of its cells), where the button rightly shows. `examples/table_term.py`
  builds a page with that shape for the probe.
- Maps of places: `geomap(places, frame=…)` draws coastlines from a bundled
  atlas (Natural Earth's 1:50m countries, `land()`), a labelled dot per
  place with its detail on hover or select, labels spread so they never
  meet, and seas drawn narrower than scale where a frame spans two land
  masses. The `map` feature comes into a page only when it holds one.
- Estate maps: `estatemap(model)` draws a layered, interactive diagram of
  what runs where (places as columns, layers as rows, points in time to step
  through, a place taking a column only when something in it is shown,
  flows and integrations drawn over it, who runs what, find, and a
  detail panel with lifecycle risk and where each fact came from);
  `estatemap_page(model)` makes a page of one, filling the window.
  `prepare_estate` and `check_estate` do the model work and refuse a model
  that names what is not there. The `estate-map` feature comes into a page
  only when it holds one; with scripting off, on paper or on a phone every
  box shows as nested lists. `examples/estate.py` builds an invented estate.
- Estate maps at scale: columns take their share of the window, never the
  width of their longest line; a place can draw as a band across the top
  (`band: "top"`) and show a `short` line on its card; a box's `open_q`
  shows in its detail and the lists, and a hop's `seen` beside its evidence;
  `view` words the two directions of an `alt` link; `ns` and `engine`
  icons; a `perPlace` box inside an environment section is copied into that
  environment in each place; an integration with an end that has no box is
  left out and reported, a via equal to an end is dropped, vias can be
  labelled and the last hop carries the integration's detail. The buttons
  and fields of an estate map keep their own type sizes.
- Estate map groupings: a group's line names only its members there at the
  point in time shown; `minorLast: true` on a grouping lists its `minor`
  members after the rest. The lists under the figure give a box's points in
  time only where they differ from those of the box it sits in, with a note
  saying so (`text.listInStates`), and no longer carry each box's id, which
  nothing read. On the example scaled up by two thousand machines the lists
  came out 28 per cent smaller.
- Estate maps and their pages of sequences carry their model compressed:
  JSON, gzipped with no time in the header, then base64 in lines of thirty
  characters (`<script type="application/gzip">`), opened by the browser's
  own `DecompressionStream`, so it works from a file and in a sandboxed
  frame with no origin. A browser without one keeps the lists and says so
  above them (`text.cannotOpen`). `estate_data(html, kind)` reads the model
  back. On the example scaled up by two thousand machines the model came out
  88 per cent smaller and the page 30 per cent smaller.
- Estate maps tell a box's own support dates from those of what is inside it.
  A box's i takes the colour of the box's own software only; where something
  inside is red or amber, a small arrow pointing down sits on the i, in the
  colour of the worst of it. The mark's tooltip counts the two apart, the
  "Inside" table shows the same marks, and the key explains the arrow
  (`thresholds.insideText`). Before, the i took the worst of both.
- `tools/probe.py` reads an estate map and its page of sequences against the
  model the page carries: every column, box, mark of change, support mark and
  integration line, what finding opens, each flow's arrows, numbers, words,
  details, evidence and links, and the chooser. Before, several of these were
  only counted. It clicks only a defined term that can be seen, and leaves
  a figure that fills the window before it tests the page beneath.
  `examples/estate_table.py` builds such a page: a map that fills the window,
  then a table with a defined term.
- **Estate maps: existing maps change colour.** A support mark is now worked
  out from the end of ordinary support: `eol` (the last day security fixes
  reach everyone), or `eos` (the last day of full support) where there is no
  `eol`. It took the sooner of the two, so a product still getting security
  fixes was marked as if it were out. Where ordinary support has ended and an
  extension you hold (`ext`) runs past the red date, the box has a mark of
  its own, a square, on its i, on the arrow for what is inside, on headings,
  in the key and in its detail (`thresholds.extText`). An extension that
  could be bought goes in `extOffer` and `extOfferNote`: it is named in the
  detail and never changes a mark. The marks differ in shape as well as
  colour. `support_band(entry, thresholds)` gives the same answer in Python,
  for a table beside the map.
- **`check_estate` refuses a model that would draw with something missing**:
  an `in` naming a point in time the model does not have, boxes under a layer
  it does not have, `perPlace` naming no place or written where it is not
  read, `ground` boxes of a band or of a place with no box in a layer, two
  states, layers, flows or integrations of one id, a layer within itself or
  within none, a threshold that is not a date, and a value that is not a
  number, besides what it refused before. These built before, with the thing
  left out. `estate_report` gives the same errors as a list, and warnings for
  what draws with less than was written (keys the map does not read among
  them), which are named on stderr when a page is built.
- **An integration that cannot be drawn is listed on the page.** Both the map
  and the page of sequences list, under "Integrations not drawn", each one
  with no box at an end, with the names of its ends and what it moves.
- **An integration or a flow can go both ways, or say what is not known**:
  `direction` (`one`, `both`, `unknown`) and `order` (`given`, `unknown`), and
  `planned`. Each end and each `via` of an integration can carry its own
  `ev`, and a `via` can be `{"node", "name", "ev"}`. **A step with no evidence
  of its own now reads "not known"**, unless it cites sources that say; it
  read "from documents".
- Estate maps: a box that arrives or leaves and also changes shows both marks;
  a path through something not there at that point has a dotted line across
  the gap; a line for several integrations is styled as the least sure of
  them, and a line under the control counts those on a line, those folded
  inside one box and those with an end not there; lines between boxes of one
  row pass over them, not through their names. Finding says how many were
  found or at which other points in time, and reaches places and what is on
  their cards. What stands back while a flow is drawn keeps the contrast of
  its words. Long names wrap. A section with no label is named by its
  environment, a band's place opens its own detail, and one zone is labelled.
- Estate maps: layers fold inside each other to any depth; a renamed box never
  takes an id the model uses; a copy's `alt` follows the box copied beside it;
  a place in two geographies is drawn once. A key or an address that is one of
  the script's own words (`constructor`) is only a key.
- Estate maps, for the keyboard and for paper: closing a detail puts the focus
  back on its box, and opening the steps inside a step keeps it. The lists
  begin with what the map says of itself, its limits and its sources, keep
  each box's open questions, and fold to places, layers and flows on a map of
  more than eighty boxes. The steps inside a step are listed under it. On
  paper a sequence says its point in time and how each step is known. Folding
  every section of a page leaves an estate map alone.
- Estate maps: a link out of a detail sends no referrer and, in a viewer's
  frame, shows its address to copy. The map's address keeps the box a link
  opened it at.
- The README sets out the estate map's model key by key.
- Estate maps say who supports each thing, in tiers: `supported_by`, on a box
  or in the model by box id, is a list of supporters (a team of yours, a
  supplier or a maker, each with an optional tier, source and evidence), or
  `unknown`, or `none`. Many boxes can give one named answer
  (`support_answers`), which the page carries once. It never passes down to
  what is inside a box, and the same thing drawn elsewhere has the same
  answer. It shows in the box's detail, in the "Who runs it" overlay and in
  the lists; `estate_support(model)` gives it in Python. A `who_runs` entry
  can say `only: true`, which keeps it to the box it names; without it, it
  passes down as before.
- Estate maps: the script and the Python hold the address that links a map
  and its page of sequences to one rule (relative, or http or https; no `#`,
  no spaces and no control characters), and one test feeds both the same list.
- Estate maps: a count beside a heading stays on one line in a narrow column;
  letting long names break anywhere had let it break too. The control for a
  step with one step inside says so (`text.openHopOne`).
- Estate maps: a link to a box shows the box's name even when the box is larger
  than the room beside the detail panel; before, the middle of the box was
  shown and its name could be out of sight.
- Estate maps: a long choice in a list of flows stops short of the arrow, and
  on a phone the page of sequences has no control to fill the window, which a
  phone never does.
- The kit's own icons and lines among a page's content (the copy and link
  buttons, the estate map's and the sequences') keep their size whatever the
  page's rules for its drawings say. A rule on `figure svg` that set a width
  used to reach them too. A page that means to change the size of one sets
  `--pk-svg-w` on it (and `--pk-svg-h` where it is not square).
- Estate maps and their sequences say what is sent at every step: a hop's
  `data`, or an integration's own `data` at each step after its first unless
  a `via` or its `to` end has one. A step with nothing recorded says "What is
  sent is not recorded". `estate_report` counts those steps in one line and
  names the first six, and `data` given as a list or a table is refused. An integration's last step no longer
  repeats its `data` in its detail.
- Estate maps: what opens from an evidence meter gives each source its own
  strength where there are several, or where the one cited differs from the
  strength shown, so a reader can tell which of them a tool read. The strength
  shown is, as before, the one the model states, or else the strongest of the
  sources cited. An integration's end or `via` can cite sources of its own
  (`prov`); with no `ev` of its own it still takes the integration's.
- The page of sequences no longer carries a box's `sub`, the map's `lede` or
  the summaries of its points in time, which it never showed; the README says
  what it does carry.
- Estate maps: how we know is told of the right source. A source written out
  where it is used can give its own strength (`ev`); without one it has that of
  the integration or supporter citing it, never that of another that cites the
  same source, and `estate_report` names a source cited at two strengths with
  none of its own. An integration with no `ev` takes its source's. A box with
  no source, which takes that of the nearest thing around it, says so and names
  it (`text.borrowed`). A meter pointed at names a source only of the strength
  it shows. A box citing a source that does not say its strength shows "not
  known" and opens the source; before, its detail said nothing.
- The page of sequences says what its lines mean and what they do not: the
  line shows how we know the step, and what is sent comes from the sources its
  meter lists.
- Estate maps: a word for who runs or supports a box that the map does not
  know no longer reaches a class name.
- Estate maps: the lists say what the drawing does. Both pages' lists leave a
  step in no known order without a number and say so beside it, and the next
  step takes the number the drawing gives it; before, such a step was numbered
  like the rest. The map's lists say how we know each step, as the sequences'
  lists do, and what was seen at a step inside another. A step with no words of
  its own shows its box's name everywhere, where the map showed the box's id.
  On paper the page of sequences adds the integrations not drawn.
- **A box at none of the points in time that what it sits in exists at is
  refused**, since it would never be drawn; it was a warning. `in: []`, which
  says so on purpose, is still one.
- A model prepared first (`prepare_estate`) is refused and reported on for the
  same faults as one drawn at once. Before, a box under a layer the model does
  not have, or at a point in time it does not have, went missing without a word
  if the model had been prepared.
- `estate_report` names, in one line, the steps an integration passes through
  that say its own `data` because they give none.
- A point in time whose id is a number (a year, in a model read from a file)
  works as one in words does. Before, a box or an integration that existed
  only at some of them was never drawn.
- The page of sequences carries, of a change, only the ids of the boxes it
  shows.
- `tools/probe.py`: the check that a box draws what is inside it says how many
  boxes it opened and how many it left shut.
- An estate map of more than eighty boxes prints its lists to the depth the
  diagram had open, where it printed every box: what is inside a shut layer or
  box is counted in its place, and the list's heading says how to print more.
  The eighty counts boxes alone; it had counted places, layers and sections too.
  A smaller map prints whole, as does any from a phone or with scripting off.
- In the estate map the line of a flow or an integration runs under the words
  it crosses, where it and the pale band beside it were painted over them.
- **The page of a report view**: `report_page(view)` draws the JSON file that
  takestock writes for one observation of an IT estate (`takestock-report-view`,
  version 1) as one self-contained page: a summary, the architecture, and the
  inventory with the evidence under each row. It refuses by name a format or
  version it does not know, and a list or an object that is something else where
  the page reads one. Every heading, sentence and longer label of its own can be
  replaced (`REPORT_WORDS`), a caller can add sections (`REPORT_SECTIONS`), and
  every value in the view is treated as text from outside. `report_chart`,
  `report_key` and `report_fold` draw for those sections. Its data and script are
  its own: it carries none of the kit's features.
- `tools/probe.py` checks such a page by real clicks and keys: its parts and
  tabs, a group opened down to the evidence, the filter, a requirement followed
  to its records, the picture's words inside their boxes, and paper.
- **Charts of counts, crosstabs and tables to filter**: `stacked_bar`,
  `ranked_bars`, `unit_chart`, `strip_bar`, `crosstab` and `filter_table`, each
  drawn from a tree of data and a path into it (`value_at`, `read_tree`). A zero is
  written as 0 and an unknown count as unknown, neither has a bar, and an unknown is
  in no total. A total is written only for parts said to make up a whole, which a
  stacked bar says by being one. Negative, infinite and non-numeric counts, keys
  given twice, keys a scale does not have and paths that lead nowhere are refused
  (`ChartError`). A crosstab linked to a table is refused when a count is not the
  number of its rows there.
- A colour followed by a line break is no longer taken for a colour.
- Two optional features go with them: `count-charts`, which is styles alone, and
  `filter-table`.
- `tools/probe.py` checks that what a chart draws can be seen and is in proportion,
  and filters, searches, sorts and prints a table by real clicks and keys.
- Identifiers in a drawing: a refset with `"in_drawings": True` has `link_refs`
  link the identifiers in an inline drawing's labels, with the same card and
  pane as in the text. Without it a drawing is left alone, as before.
- `link_marked(html, refsets, here)` gives a link the page marks with an
  identifier (`<a data-pk-ref="SIGN-3">the loose stones</a>`) that identifier's
  address, card and pane. A mark with nothing to point at raises an error that
  names it, or is handed back in `missing=`.
- `strip_comments(html)` takes the HTML and CSS comments out of a finished page
  and changes nothing it shows.
- `restyle(html, brand)` puts today's base styles on a page `page()` made
  earlier; `apply(restyle(html))` renews all the kit's styles and its script.
- `link_refs` links an identifier only when nothing joins it into what could be
  another one (the README has the rule). A loose pattern no longer takes `SIGN-3`
  out of `SIGN-30`, `SIGN-3<b>0</b>`, `SIGN-3.1` or `SIGN-3-4`, or a number out of
  `&#39;`. Labels side by side, and two known identifiers with a hyphen or a full
  stop between them, are linked.
  Where a pattern can match two known identifiers from one place, the longer is
  taken. `link_sources` and `link_terms` follow the same rule, so a term `amp` is
  not found in `&amp;`.
- An identifier that two refsets give different entries is now an error: a page
  carries one card for each, and a link could show one entry's address and the
  other's card. So is linking a page again after an entry it shows has changed:
  keep the page as it was before linking, and link that.
- Two refsets given to `link_refs` together no longer link inside each other's
  links. Before, a set whose identifiers appeared in the title or address of a
  link an earlier set had made broke that link.
- `link_refs`, `link_sources` and `link_terms` read a page as a browser does: an
  identifier after a `>` inside an attribute is left alone, a `<SCRIPT>` in
  capitals no longer stops everything after it from being linked, the slash in
  `<code/>` closes nothing, and a list of sources written in a script or a
  comment is not taken for one.
- `link_refs` refuses an address with another scheme than http(s) wherever it
  comes from, an entry's `anchor` included; it had checked the refset's `url` only.
- An entry whose text holds `<!--` and then `<script` no longer makes a browser
  read the page's data block past its end.
- A comment in the CSS of a composed page (`compose`) is told from a `/*` inside
  a string or an address, which it had cut, and `/*! … */` notices are kept.
- `tools/probe.py` checks identifiers in a drawing and links the page marks:
  pointed at, reached with Tab and clicked. It says when a page has none.
  `examples/track.py` builds a page that has both.
  Its check that a table to filter sorts now presses the table's own heading, not
  the copy pinned to the top of a longer page.
- **A flow diagram**: `flow_diagram` draws rows that each have a path of two or more
  stops and a state, one band to a flow. Every row is drawn from end to end or
  refused, and the total on the page is counted from what was drawn. Selecting a
  box, a ribbon or a state picks its flows out and lists them.
- **Boxes in bands**: `box_picture` draws a picture of boxes in the colours of their
  states, with its relations and its words as tables. It and the report page place
  boxes with one function; the report page's output is unchanged.
- Two more optional features, `flow-diagram` and `box-picture` (styles alone), with
  their styles in `diagrams.css`. `tools/probe.py` checks both, and
  `examples/diagrams.py` builds a page that has them.
- Two names that differ only in an invisible character such as a zero-width space or a
  soft hyphen are taken for one, as names that differ only in their spaces are: refused
  in a chart, a crosstab or a diagram, and in a field of a table that rows can be
  picked by. A joiner is not such a character, since it changes how emoji and some
  scripts are drawn. Text with nothing in it to see is blank.
- `anchor_headings`, and so `apply`, sees an id written in single quotation marks, in
  none, or with spaces round its `=`, so a heading no longer takes a drawing's id.
