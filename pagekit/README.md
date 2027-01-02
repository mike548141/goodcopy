# PageKit

Part of [goodcopy](../README.md), and its own installable package. Commands
below run from this folder.

One self-contained HTML file per document, for any organisation: the same
reader features everywhere, and the brand swapped by data, not by editing
styles. Standard-library Python; the page carries its own stylesheet and
script, so it works opened from disk, from a mail attachment, or inside the
locked-down frames that SharePoint, OneDrive and Teams preview a file in.

Licensed under the Apache License 2.0.

```bash
pip install "pagekit @ git+https://github.com/mike548141/goodcopy#subdirectory=pagekit"
python3 -m pagekit check PAGE.html
python3 -m pagekit apply PAGE.html -o OUT.html --lang en-NZ
```

## Ways in

| You have | Use | You get |
|---|---|---|
| New content | `pagekit.page(title, brand=…, parts=[…] or body=…)` | A whole page: masthead, title, parts, the one stylesheet, the features |
| A page made another way | `pagekit.apply(html, "en-NZ")` | That page plus the features |
| Several existing pages to join | `pagekit.compose(title, [{"html", "title"}, …], brand=…)` | One page, one part per page; each keeps its own styles, scoped to its part with CSS `@scope` |
| A report view: what [takestock](https://github.com/mike548141/takestock) writes for one observation of an IT estate | `pagekit.report_page(view, brand=…)` | A page in three parts: a summary, the architecture, and the inventory with the evidence under each row (*The report page*, below) |
| Any page | `pagekit.check(html)` / `python3 -m pagekit check PAGE…` | What would stop it travelling as one file: anything it loads or sends from outside itself in its markup (scripts, styles, fonts, pictures, embedded objects, a base address, a meta refresh, network hints, form actions, link pings). It does not read what a page's own script fetches |
| Any page | `python3 tools/probe.py PAGE… [--shots DIR]` (needs Playwright) | Every feature exercised in Chromium and WebKit, four ways each (below), and a check that the page carries every feature it uses |
| A page changed after it was built | `pagekit.refit(html)` | Its kit brought up to date with what the page now uses |
| A page `page()` made some time ago | `pagekit.apply(pagekit.restyle(html))` | The same page with today's base styles and reader features. `restyle(html, brand)` also gives it that brand's colours, which it needs if today's styles use a colour the page lacks |
| A finished page on its way to its readers | `pagekit.strip_comments(html)` | The same page without the notes its makers left in its source (*Before a page goes out*, below) |

`examples/sample.py` builds `examples/sample.html`: every feature on invented
content (a community garden's season report). Open it to see the kit, or use it to test a
hosting route. `examples/small.py` builds `examples/small.html` on demand, a
short page that uses only some features, and `examples/table_term.py` builds
`examples/table_term.html`, a page whose first table holds a defined term;
`examples/track.py` builds `examples/track.html`, a page with identifiers in a
drawing and a link it marked itself;
`examples/estate_table.py` builds a page whose estate map fills the window,
with a table under it, and `examples/report.py` builds `examples/report.html`,
a report page with something in every section, and `examples/counts.py` builds
`examples/counts.html`, with every chart of counts, a crosstab and a table to filter.
`examples/diagrams.py` builds `examples/diagrams.html`, with two flow diagrams and a
picture of boxes in bands.

## The brand

```python
{"name": "Example Trust", "name_te_reo": "Te Rōpū Tauira",   # or name_alt + name_alt_lang
 "logo": "path/to/logo.png",                                  # inlined; none if unusable
 "names_beside_logo": False,                                  # show names when a logo is set
 "font": '"Segoe UI", Aptos, sans-serif',
 "palette": {"primary": "#…", "primary_text": "#…", "secondary": "#…",
             "accent": "#…", "attention": "#…", "neutral": "#…", "divider": "#…"}}
```

Light and dark colours are both derived from the palette. Each brand colour
is kept as given where it meets the contrast it is used at, and moved just far
enough where it does not. `contrast_failures(tokens(brand))` must be empty.

## Features

Written for a laptop or desktop screen of 13" or more; a phone or tablet
gets a working fallback. Every feature is an enhancement: with scripting off,
or on paper, the page shows everything. Two figures print what the reader had
chosen instead, each set out below: an estate map of more than eighty boxes,
and a page of sequences.

**A page carries only the features it uses.** Every page carries the core:
the panel with its search and contents, parts, links that land, light and
dark, markings and watermarks, print. The other features (`pagekit.FEATURES`:
tabs, showing items by level, long tables, pinned headings, charts, cards for identifiers and terms,
copying a table or diagram, copying a block, a link to any section, maps, estate maps,
the styles of charts of counts, tables to filter) go into a
page only when its markup uses them, found while the page is built
(`features_needed(html)`); nobody keeps a list. A page names any its markup
does not show (content its own script adds later) with `page(features=…)` or
`apply(html, features=…)`, or `"all"`; the names are kept in the page as
`<meta name="pk-features">`. A page that runs a script of its own and names
none carries every feature. `link_refs`, `link_marked`, `link_sources` and
`link_terms` bring the cards with them; after any other change, `refit(html)`.
The design, and how to add a feature, are in `docs/optional-features.md`.

- **The panel**, down the left of every page with sections: a search over the
  whole document (hidden parts, collapsed rows and closed sections included),
  one Expand all / Collapse all control that names what it will do next, the
  light/dark switch as a sun and moon icon, and the contents. Only the current
  section lists its sub-sections. It is read from the page itself: its parts,
  else its own contents bar (`nav.toc`), else its h2 headings. On a smaller
  screen it opens from a Contents button. On a laptop or desktop its « button
  folds it away to a narrow bar of icons, remembered where the browser allows.
  A page opts out with `<html data-pk-panel="off">`. Keep a region out of the
  contents with `data-pk-nav="off"` (a tree of folds is not a list of
  sub-sections), and out of the search with `data-pk-find="off"` (text a page
  holds hidden for its own script).
- **Parts.** Two or more `<section class="pk-part">` (or `parts=` in `page`)
  show one at a time, chosen in the panel. The rest of the file stays
  reachable through links, search, find-in-page and print, and "Show all parts
  on one page" shows everything. With scripting off, every part shows. Parts
  are numbered in order, except that a part titled "Part 2 · Costs" keeps its
  own number, and beside such parts one without a number goes unnumbered. A page
  made another way becomes parts with `mark_parts(html, cls)`: every
  `<section>` carrying the class `cls` turns into a part, titled by its first
  h2 (without a number shown beside it), and its in-page links are then
  followed by the kit, so a link shows the part it points into.
- **Part groups.** A long document can gather its parts under labels, such
  as "The story", "The detail" and "Reference": `"group": "The detail"` on a
  part in `page(parts=…)`, or `data-pk-group="The detail"` on its `<section
  class="pk-part">`, starts a group that runs to the next part carrying a
  label. The panel and the no-script contents list show each label above its
  parts, and each group's list is named by its label for screen readers.
  Numbering runs on across groups. A part before the first label sits
  unlabelled at the top; a page with no labels is built as before.

  ```html
  <section class="pk-part" id="why" data-pk-title="Why" data-pk-group="The story">…</section>
  <section class="pk-part" id="what" data-pk-title="What changes">…</section>
  <section class="pk-part" id="costs" data-pk-title="Costs" data-pk-group="The detail">…</section>
  ```
- **The title block, one part at a time.** A page's title block
  (`<div class="pk-hero">`: its kicker, h1, lead and anything else in it)
  shows whole only with the first part, with every part shown, and on paper.
  Past the first part it is the h1 alone on one line, so the page keeps its
  title on screen and for a screen reader; the rest is hidden "until found",
  so search and find-in-page still reach it, and reaching it shows the first
  part. Nothing to mark up.
- **Tabs within a section.** A `<div class="pk-tabs">` holding two or more
  `<section class="pk-tab">` shows one pane at a time under a row of tabs:
  options side by side in a decision paper, say. Each tab is named by its
  pane's `data-pk-title`, else by the pane's first heading, which the tab then
  stands in for on screen (screen readers, print and the no-script page still
  have it). Name the group for screen readers with `aria-label` on the
  `div`. Click a tab, or use Left, Right, Home and End once one has focus. A
  link, a search result or find-in-page reaching a pane not shown opens its
  tab (in Safari the find shortcut shows every pane, as it shows every part).
  With scripting off, or on paper, every pane shows under its heading.
- **Show items by level.** A container of items, such as a grid of cards or
  a long list of requirements, gets a row of buttons above it: All, then one
  per level, each with how many items carry it. A button shows only the items
  carrying its level; an item carrying several shows under each, and an item
  carrying none always shows. The buttons say which is pressed
  (`aria-pressed`), and a count ("12 of 40 shown") is read out to screen
  readers. On the container, `data-pk-filter` lists the levels in button
  order, each a one-word key with an optional label after `=`; on each item,
  `data-pk-levels` names its keys. `data-pk-filter-label` names the button
  row for screen readers ("Show by level" if not given) and
  `data-pk-filter-all` relabels All. Items can be cards, list items, sections
  or table rows (a copied table leaves out rows not shown). A search result,
  a link or the find shortcut reaching an item not shown goes back to All;
  with scripting off, or on paper, every item shows.

  ```html
  <ul class="pk-cards" data-pk-filter="must = Must have, should = Should have, could = Could have"
      data-pk-filter-label="Show requirements by level">
    <li class="pk-card" data-pk-levels="must">…</li>
    <li class="pk-card" data-pk-levels="should could">…</li>
  </ul>
  ```
- **Published date.** `<time data-pk-published>` in a masthead is filled by
  `set_published(html, date)`. `fingerprint(html)` digests only the words a
  reader reads (not styling, scripts, controls, spacing, or the masthead,
  parts panel and part numbers `page()` writes), so a caller can keep the
  earlier date when only the look changed. `fingerprint(html, furniture)`
  also leaves out elements named `tag.class`, so a page moved onto `page()`
  from pages made another way keeps its date.
- **Identifiers that explain themselves.** `link_refs(html, refsets, here)`
  turns every identifier a refset knows (a requirement number, a control
  number) into a link with a card: resting the pointer on it, or tabbing to
  it, shows what it is, its level and its name; a click opens the whole entry
  in a pane down the right, with a link to its source. An identifier whose
  entry is on this page links there instead. The entries travel in a JSON
  block on the page (only the ones the page cites), so it still works as one
  file. A refset's `url` must be relative or `http(s)`; any other scheme is
  refused. Inside a SharePoint, OneDrive or Teams viewer the pane works, but its
  link to another file or outside site may not (the viewer blocks both).
  An identifier is linked only when nothing joins it into what could be another
  one. With comments and character references read through, these do:
  - a letter, a digit or `_` straight against it (`SIGN-30`, `SIGN-3b`);
  - a digit with one `.` or `-` between (`SIGN-3.1`, `SIGN-3-4`, `1.SIGN-3`);
  - across a tag (not that of a link the kit made), digits only: one after it
    (`SIGN-3<b>0</b>`), and one before it if the identifier begins with a digit.
    Labels side by side (`<b>SIGN-3</b><span>Mind the step</span>`) join
    nothing;
  - anything that makes a longer name with it that is a known identifier or that
    the pattern matches whole.

  A hyphen or a full stop between two known identifiers joins neither to the
  other, and both are linked (`SIGN-3-SIGN-4`, `SIGN-3.SIGN-4`). Only a full
  stop with a digit on each side, a decimal point, still joins them. A block, a
  cell, a line break, a raised note number (`<sup>`), a new line of a drawing's
  label and the kit's own boxes (`pk-chip`) each end a word. A page's own styles
  are not read, so a digit its styles set apart still counts as joined. An
  identifier the pattern does not match is not linked, and nothing says so.

  A page carries one card for each identifier, so one that two refsets give
  different entries or addresses is refused (the sets' names may differ). A page
  that is already linked keeps its cards: if an entry has changed since,
  `link_marked` refuses the page, and `link_refs` refuses it when it finds that
  identifier unlinked. Keep the page as it was before linking, and link that
  again.
- **Identifiers in a drawing.** An inline drawing is left alone unless the
  refset says `"in_drawings": True`. Then the identifiers in its labels (the
  words in its `text` elements) are links, underlined with dots, with the same
  card and pane; its
  title, its description and anything in `defs` are not touched, nor is HTML
  inside a `foreignObject`. Give such a drawing `role="group"`, not
  `role="img"`, which hides its links from a screen reader.
- **Links a page marks itself.** `link_marked(html, refsets, here)` gives
  `<a data-pk-ref="SIGN-3">the loose stones</a>` the address, card and pane of
  `SIGN-3`. A link with an `href` of its own keeps it and gains the card; an
  empty `href` is filled. Only a link can be marked: a mark on another element
  is an error. The identifier is looked up whole. One that finds nothing to
  point at (no such entry, or an entry with no address) stops the build with a
  `ValueError` naming every such mark; pass a list as `missing=` to be given them
  instead, and their links are left as they were.
- **Sources that explain themselves.** `link_sources(html, here)` reads the
  page's own list of sources: what follows an h2 or h3 titled Sources,
  References, Bibliography or Works cited, or any element marked
  `data-pk-sources`. Each table row or list item with an `id` whose first cell
  is a marker (one token, such as `REF-12` or `[r-wind]`) is a source:
  its next cell the title, the rest its details. Every mention of a marker
  elsewhere on the page then links to the source's row and, when the pointer
  rests on it or it takes keyboard focus, shows a card naming the source and
  its details (who, and when it was read). The list's own rows are left
  unlinked (`data-pk-ref="off"`, which keeps any region out of `link_refs`).
- **Defined terms.** `link_terms(html, glossary, here)` links the first
  mention of each defined term in every section (from one h2, or one part, to
  the next) to a card holding what it means. A glossary is `{"name", "url"?,
  "entries": {term: {"text", "doc"?, "anchor"?, "also"?: [other spellings],
  "source"?, "source_url"?}}}`: with `doc` and `anchor` a click goes to where
  the term is defined (on this page, or another page from the same root,
  as identifiers do); with `source_url` (relative or http(s)) it opens the
  meaning in the pane, with a link to its source. A term written in capitals
  after its first letter (an acronym, a product name) matches only as written;
  any other matches in any case, singular or plural. Headings, table headings,
  captions, links, code, a `pk-message` block and any region marked
  `data-pk-ref="off"` (the glossary's own list) are left alone. Linking a term
  changes no word, so it does not move the published date.
- **Long tables** taller than the screen open at three rows, with "Show all N
  rows". Find, print and links into a hidden row open the table. Set a
  table's preview with `data-pk-preview="5"` or `"all"`; leave a table alone
  with `data-pk="off"`. A page made another way can name tables to leave alone
  with `set_skip(html, "table.layout, #summary")`.
- **Filter and sort a long table.** A table long enough to open at its first
  rows also gets a filter box above it and sortable column headings. The
  filter ignores case and macrons, shows every matching row and says how many
  match; clearing it puts the table back as it was. A heading sorts
  ascending, then descending, then back to the table's own order, announced
  through `aria-sort`; numbers sort as numbers, words in New Zealand English
  order, empty cells last. A filtered table copies only the rows shown. Not on
  a table whose cells span rows or whose headings span columns; off with
  `data-pk-tools="off"`. On paper every row prints.
- **Pinned headings.** A table's heading row stays in view while you scroll
  it, including sideways.
- **Charts draw when seen.** When a chart scrolls into view (or the part or
  fold holding it opens), its bars rise from the baseline, a timeline's bars
  grow left to right in date order, and bars in table cells fill; values,
  whiskers and links between bars follow. Once per page view. Nothing to mark
  up: a bar chart is rects standing on a long horizontal line, a timeline is
  rects over a grid of long vertical lines. Off with `data-pk-motion="off"` on
  the figure or `<html>`; never with reduced motion asked for, or on paper.
- **A security marking and a watermark, set per document.**
  `set_marks(html, marking, watermark)`, or `page(marking=, watermark=)`.
  The marking is a New Zealand classification (`IN-CONFIDENCE`, `SENSITIVE`,
  `RESTRICTED`, …, with any endorsement), shown as the Protective Security
  Requirements set out for a document: capitals, bold, its classification's
  colour, centred at the top and bottom of the screen and of every printed page
  (on paper, in the page's own margins). It is also written as
  `<meta name="protective-marking">`; no recognised standard labels an HTML
  file the way Office files and PDFs are labelled, so that tag is this kit's
  own convention. A marking without a classification word is refused, and so
  is one holding anything but capitals, digits, spaces, hyphens, colons and
  slashes (it is written into the page's print stylesheet). The
  watermark is any word (DRAFT, say) across every page. Neither changes the
  published date. Printing the marking in the margins needs CSS page margin
  boxes: measured in Chromium (Chrome, Edge); not verified in Safari.
- **Links that land**: into a closed fold, a collapsed table or another part.
- **A link to any section.** `apply()` gives every h2 to h4, and every fold
  title that holds no heading, an id made from its words (an id the page
  already has is kept), so a link still lands after a section is added above
  it. A link icon beside each one, shown when the pointer is on the heading,
  copies a link to that section: a titled link for a document or an email, and
  the address for anywhere else. A link that arrives opens the fold, table or
  part holding the section. Inside a SharePoint, OneDrive or Teams viewer the
  page cannot see its own address (measured below), so it copies the section's
  tag (`#…`) and says to add it to the file's own link, unless the page
  carries its published address in `<meta name="pk-home"
  content="https://…">`. Off with `data-pk-link="off"`.
- **Take a copy of a table or a diagram.** A copy button shows at the top
  right of a table or diagram when the pointer is over it (or it has keyboard
  focus), one at a time: the innermost item under the pointer. A table copies
  as a table for Word or an email and as cells for Excel, or saves as CSV. A
  diagram copies as a picture (PNG) or as SVG for a drawing tool, or saves as
  either. Pictures are taken in the light scheme at twice screen size, with
  every shape's styles written in. Inside a SharePoint, OneDrive or Teams
  viewer a page may not put a picture on the clipboard or save a file
  (measured below), so there the picture opens in the pane for the browser's
  own *Copy image* or *Save image as*, and the Save items are not offered;
  copying a table or SVG works there. Off for one table or figure with
  `data-pk-copy="off"`.
- **Copy a code or message block.** Every `<pre>` box carries a labelled
  *Copy code* button above its top right corner, always visible; a
  `<div class="pk-message">` (a draft email, a notice, anything a reader will
  send on) carries *Copy message*; any element can name its own label with
  `data-pk-copy-label="Copy command"`. Code copies as plain text; a message
  copies as plain text and as formatted HTML, so it pastes into an email with
  its paragraphs. It uses the copy command, which works inside SharePoint,
  OneDrive and Teams viewers; where even that is refused, the block's text is
  selected for the reader's own Ctrl+C. Off with `data-pk-copy="off"`.
- **Charts of counts.** `stacked_bar`, `ranked_bars`, `unit_chart` (a mark for
  each thing) and `strip_bar` (a bar in little) each take a tree of data and the
  path of the parts in it: `{key: count}`, or `{key: {"count", "label"}}`.
  They need no script and work the same on paper.

  ```python
  data = pagekit.read_tree("season.json")   # refuses a key given twice, and NaN; rounds nothing
  pagekit.ranked_bars(data, "plots.harvest", title="What the plots grew", unit="Kilograms", whole=True)
  ```

  - **Write 0 where you know there were none.** A tally made by counting usually
    leaves out what it found none of, and here a count left out is unknown, not
    zero.
  - A zero is written 0 and has no bar. A count that is null or left out is
    written "unknown", has no bar, and is in no total and no share, which the
    chart then says. With one unknown the total reads "at least 40".
  - **A total and shares are written only for parts that make up a whole**, each
    thing counted in one of them. `ranked_bars` and `unit_chart` write neither unless
    given `whole=True`: people with a cat and people with a dog don't add up
    to people. A stacked bar and a strip are pictures of a whole, so drawing one says
    that the parts make one, and they always have both.
  - Anything above 0 is drawn wide enough to see, so the smallest parts are drawn
    a little larger than their share. A share is a whole per cent, "<1%" or
    ">99%", never 0% or 100% unless it is; rounded shares may not add to 100. A share
    worked out without an unknown says it is "of the known", beside it or at the head
    of its column. Counts are never rounded.
  - A count that is negative, not finite or not a number is refused
    (`ChartError`), as are a key or a label given twice, a field beside `count` and
    `label`, and a path that leads nowhere (the message says which step failed).
  - Every number is text beside the drawing, and the drawing is hidden from a
    screen reader. In a stacked bar or a strip each part has a number and a
    pattern as well as a colour. A part too narrow for its number is found by its
    pattern and by the order, which the words under the bar keep.
  - `scale=[{"key", "label", "colour"}, …]` gives the parts their order, labels
    and colours, the same on every chart that takes it. A colour is one, or one for
    light and one for dark; each is moved only as far as 3:1 against the page needs.
    A key the scale does not have is refused, and one the data does not have is
    unknown. Without a scale the colours are steps of the brand's.
  - `title` names the figure; `labelled_by`, the id of words of your own, does so
    in its place. `words` replaces any of `COUNT_WORDS`; a word needs a letter in
    it, so that an unknown can't be made to read as blank or as 0. All text is
    escaped.
- **A crosstab.** `crosstab(data, path)` draws `{"row_label", "cols", "rows",
  "totals", "note"}`, each row with a list of `cells`, a count for each column. **It
  writes a total only where the data says that total counts something**: `"totals":
  "across"` for each row's, `"down"` for each column's, `true` for both. A row's own
  `total` is refused when its cells come to something else. A `scale` colours
  the columns, which must be all of its steps.
- **A table to filter.** `filter_table(data, path, ident=…)` draws `{"columns",
  "rows", "facets"}`: a list to choose from for each facet, its values read from the
  rows, a search over every column, sortable headings, and a count of the rows
  shown, read out to screen readers. A null, or a field a row does not have, is
  written "unknown". Numbers sort as numbers, and a blank or an unknown comes last
  either way. In a field that rows can be picked by, two things that would look the same (a
  null and the text "unknown", two names that differ only in their spaces or in an
  invisible character such as a zero-width space or a soft hyphen) are refused. A
  search result or the find shortcut shows every row again; with scripting off, or on
  paper, every row shows.
- **Counts that lead to their rows.** Give a crosstab that table's HTML
  (`table=`), and the fields of it that hold the crosstab's row and column keys
  (`row_key`, `col_key`; both are needed). Each count above 0, and each row's name,
  becomes a link that shows those rows. What the crosstab writes is checked against the table as the page
  is built: a count or a total that is not the number of its rows is refused, and so are an
  unknown the table has rows for and a value there with no column here. Rows of the table
  that no row of the crosstab counts are noticed only where column totals are written. With scripting
  off the link goes to the table, whole.
- **A flow diagram.** `flow_diagram(data, path)` draws what goes where, and through
  what: `{"stops", "rows", "columns", "total"}`.

  ```python
  data = {"stops": [{"key": "from", "label": "Brought by"}, {"key": "shelf", "label": "Its shelf"},
                    {"key": "who", "label": "Borrowed by"}],
          "columns": [{"key": "toy", "label": "Toy"}, {"key": "state", "label": "How it came back"}],
          "rows": [{"toy": "Felt whale", "path": ["A gift", "Animals", "Families"], "state": "whole"},
                   {"toy": "Kaleidoscope", "path": ["A jumble sale", None, "Families"], "state": "unseen"},
                   {"toy": "Marble run", "path": ["Things that roll", "Families"], "start": "shelf", "state": "whole"}]}
  scale = [{"key": "whole", "label": "Came back whole", "colour": "#1f6f8b"},
           {"key": "unseen", "label": "Nobody looked", "colour": "#6b6b6b"}]
  pagekit.flow_diagram(data, title="Where the toys went", scale=scale, empty="unseen", names="toy")
  ```

  - `stops` are the columns, two or more. A row's `path` names the box it is at in
    each. A row that misses columns at either end has to name the one it starts at, as
    its `start`, so that a slip in that name cannot move it. Fields of a row that
    nothing names are neither read nor checked. A null is a stop nobody knows, and is drawn as one. A flow is at one box at a time,
    so one that is in two at once needs a name for the two together.
  - **Every row is drawn or the page is not built.** A row that cannot be drawn from
    its first stop to its last is refused by its number. The bands that were drawn are
    counted against the rows, and the total under the drawing is that count. A `total`
    in the data, or a `key` given to two rows, is checked too.
  - Each flow is one band, all of one width, and the bands that share two stops and a
    state lie together as a ribbon. The page says so, since a wide ribbon is easily
    read as a lot of something. A box is as tall as the busier of its two sides, and
    the number beside it counts all of its flows. In a column between the
    first and the last, a box that every flow passes through has no name or number
    beside it: the column's heading has both.
  - `scale` is as for the charts of counts, and is the key, with a count of each
    state. `empty` names the state that means nobody looked, drawn as an empty frame.
  - Pointing at a box or a ribbon says what it is. Selecting one, or a state in the key,
    picks its flows out from end to end and lists them with the fields in `columns`.
    The drawing has one tab stop, and the arrow keys move in it. `names` is the field
    that says whose each flow is. With scripting off, and on paper, there are the
    drawing, the key and a table of every path with its state, number and names. The
    other `columns` are only in the list, so give the rows a `filter_table` as well
    where a reader needs them without it.
  - A box stands by its number of flows, or by the `order` its stop gives. At most
    1,000 rows are drawn (`FLOW_LIMIT`). `words` replaces any of `FLOW_WORDS`, `flow`
    and `flows` among them ("{n} parcels").
- **Boxes in bands.** `box_picture(data, path, scale=…)` draws strips across the page
  with boxes three to a row: `{"bands", "edges", "legend", "caveats"}`, the shape a
  report view gives its picture of an estate, and placed as the report page places
  that one. A box has a `label`, a `state` of the scale, and may have a `detail`, a
  `note` and a `figure`, the line in bold at its foot; without one it has its state's
  name there. A row is as tall as its fullest box needs, so nothing is cut short.
  `edges` are a table under the picture, each end written by its box's or band's label,
  or as it is given where it is the id of neither. A second
  table holds every word of the picture, and is what a screen reader has. A box with no
  state, a state that is not in the scale and an id given twice are refused.
- **A map of places.** `geomap(places, frame=…)` returns a
  `<figure class="pk-map">` to put in a page's content: the coastline from
  the bundled atlas (Natural Earth's 1:50m countries; `land(["554"])` gives
  one country's rings, or pass `coast=` your own), a dot per place with its
  label to the left or right, and each place's detail (`detail=`, HTML)
  shown when the reader points at the dot or its label. Selecting it (click,
  tap, Enter or Space) keeps the detail open until it is selected again,
  another place is, the reader selects elsewhere or presses Escape; a link
  to a detail opens it (like any figure, a map is outside the panel's
  search). Labels on one side that would meet
  are spread apart and lined up in a column. A place of `kind="city"` is a
  small mark and a name, for bearings. Where a frame spans two land masses
  with wide sea between, `gaps=[{"west_of": lon, "close": degrees}]` draws
  that sea narrower than scale: land west of `west_of` moves east, each land
  mass whole, break marks (short waves) sit in the sea that is left, clear
  of the labels, and the
  map's accessible name says the distance is not to scale. With scripting
  off, on paper, or on a phone, where the map is too small to point at,
  every detail shows as a list under the map.
- **An estate map.** `estatemap(model)` returns a `<figure class="pk-estate">`:
  a layered diagram of what runs where. Places are columns under their
  hosting geography, layers are rows drawn from the model's last layer down
  to its first, and boxes nest inside boxes. The reader steps through points
  in time (`states`, a box present per its `in`), with what arrives, changes,
  leaves or has gone marked; a place with no box shown in any of its layers
  at a point in time takes no column there, and appears at the first point in
  time that shows something in it; geographies start open; folds and opens any row, box, environment
  section or geography; regroups a layer (`groupings`: each group's line
  names its members there at the point in time shown, in the group's order,
  and a grouping with `minorLast: true` lists its `minor` members after the
  rest); finds by name, description, software or detail, and is told how many
  were found or at which other points in time there is one; turns on who runs
  each box and every integration (one line for each pair of ends, styled as
  the least sure of those on it); and draws a flow over the diagram, hop by
  hop, with its steps numbered, its line styled by evidence (measured solid,
  from records dashed, inferred dotted, not known dash and dot) and any
  hop's sub-steps opened in the flow's panel. A path through something that
  is not there at the point in time shown has a dotted grey line across the
  gap. While a flow is drawn the places keep full strength and the boxes off
  its path lose their background, not the strength of their words. Selecting a box opens its detail beside the diagram:
  where it sits, the states it is in, its role and fate, its facts, its
  software with its support dates and what they mean, how we know (a three-bar
  meter opening where the fact came from: the strength shown is the one the
  model states, or else that of the strongest source, and where there are
  several each source is listed with its own; pointed at, the meter names a
  source of the strength it shows, or none where none cited has it), who runs it, its changes and the
  same thing drawn elsewhere (`alt`). The address keeps the point in time,
  flow and open box (`#s=…&f=…&n=…`) for the first estate map on a page.
  `estatemap_page(model)` makes a page of one map, opening it to fill the
  window (a control returns it to the page); in a longer page it sits at
  the content's width with the same control. With scripting off, on paper,
  or on a phone, every box and flow shows as nested lists under the figure,
  after what the map says of itself, its limits and its sources; past eighty
  boxes the lists fold to the places, their layers and the flows, and paper
  prints them to the depth the diagram had open: what is inside a shut layer
  or box is counted there (`text.paperInside`) and left out, and the list's
  heading says so (`text.paperDepth`; empty for none). The flows always print
  whole. From a phone, or with scripting off, all of it prints. A place, a
  layer or a section is not counted as a box, here or in the eighty.
  A box in those lists gives its points in time only where they differ from
  those of the box it sits in, and a note under the lists' heading says so
  (`text.listInStates`; empty for none), which keeps a large estate's page
  from repeating one line for every box. The diagram's script reads the
  model, never the lists.

  The model travels compressed, since on a large estate it is most of the
  page's weight: JSON, gzipped with no time in the header (the same model
  gives the same bytes), then base64 in lines of thirty characters, short
  enough that a secret scanner does not read a line as key material. The
  script opens it with the browser's own `DecompressionStream` (every
  current engine; Safari from 16.4), which needs no origin, so the page
  works opened from a file and in a sandboxed viewer's frame. Opening takes
  a moment: until it is done the lists stay hidden on a wide screen, and the
  address (`#s=…&f=…&n=…`) is read once the model has opened. A browser that
  cannot open the model keeps the lists, and says so above them
  (`text.cannotOpen`; empty for none). The lists hold every box, its points
  in time, software, support dates and open questions, and every flow's
  steps, with what is sent and how we know each; a box's facts, role, changes and sources are only in the diagram. `estate_data(html)` (or
  `estate_data(html, "sequence")`) gives back the model a built page
  carries, as the browser reads it, for tests and tools.

  `estatemap_sequence_page(model, map_href=…)` draws the same model's flows
  and integrations on a page of their own, one at a time, as a sequence: a
  column for each box on the path, in the order the path first reaches it,
  with the place it sits in; an arrow for each step, numbered and labelled
  as the map labels it, drawn by how we know it (as the map's legend), with
  what is sent under it, its detail, how it was seen and the evidence meter;
  then the same steps as a list. A step whose model records nothing of what is
  sent says so. The reader picks a point in time and a flow (listed as the map
  lists them); a flow that does not exist then, or a box on its path that
  does not, is drawn as such, and a step with steps inside opens into them.
  The column heads stay in view as the steps scroll. It needs nothing more
  in the model. Its file carries every flow and integration whole, at every
  point in time, those not drawn and the page's words included, whatever is on
  screen; of the boxes, sources and changes it carries only those the steps
  name, and of a box its name, kind, icon, place and points in time. An arrow runs
  from the box of the step before, so a step's label says what happens on
  reaching its box. A flow that goes both ways has an
  arrowhead at each end; one whose direction is not recorded has none; what
  it passes through in no recorded order is a ring on its column, unnumbered.
  The address keeps the point in time and flow (`#s=…&f=…`) and the
  page opens at what it names. The two pages link both ways when each is
  told where the other is: with `map_href`, each column and step links to
  its box on the map, which opens with the flow drawn, its path opened and
  marked and the box's detail shown (`#s=…&f=…&n=…`, at a point in time
  when both exist); with `estatemap(…, sequence_href=…)` or
  `estatemap_page(…, sequence_href=…)`, the map's flow list and a flow's
  panel link to that flow's sequence. Either address is relative, or http
  or https, with no `#` and no spaces (write `%20`); without one, no link is
  drawn. With scripting off
  every flow's steps show as lists (linked to the map); on a phone and on
  paper, the chosen flow shows as its steps listed, and paper adds the
  integrations not drawn. `estatemap_sequence()`
  gives the figure alone for a page's content.

  The model is plain dicts, set out under *The estate map's model* below.
  Columns take their share of the window, never the width of their longest
  line: how many are in view at once depends on the window, and the rest
  scroll sideways under the pinned row names. `examples/estate.py` builds an
  invented estate with every part in use, large on purpose (a dozen columns,
  boxes nested four deep, about sixty flows), and its page of sequences
  beside it, each linked to the other.
- **Macrons**: UTF-8 declared first, text stored composed (NFC), `lang`
  attributes on the page and on the te reo name.
- **Print**: everything open, every part, black on white, link addresses shown.

## The estate map's model

Plain dicts and lists, read by `estatemap`, `estatemap_sequence` and the two
functions that make a page of each. The caller's model is never changed. Only
`states` and an `id` on each thing are needed; everything else is optional.
A key starting with an underscore is yours and is never read or reported.

| On the model | What it holds |
|---|---|
| `title`, `lede`, `asof`, `about`, `sources`, `limits` | Words about the map: the last two are lists. There is no as-of line without `asof` |
| `states` | The points in time, in order: `id` (a year may be a number), `label`, `short`, `when`, `summary` |
| `envs` | Environments: `id`, `label`, `short`, `c` (the name of one of the page's colour tokens) |
| `layers` | The rows, bottom first: `id`, `label`, `desc`, `within` (the layer it folds inside, to any depth) |
| `geos`, `hosts` | Bands over the columns: `id`, `label`, `places` (ids), and `sub` on a host. A place in two is drawn in the first |
| `places` | The columns, below |
| `software`, `thresholds` | Support dates, below |
| `provenance` | By id: `title`, `ev`, `when`, `by`, `link`, `where` (shown when there is no link), `history` (a list of `{"when", "what"}`) |
| `who_runs` | By box id: `by` (`us`, `supplier` or `shared`), `who`, `ev`. It holds for everything inside that box which has no entry of its own, unless it says `only: true`, which keeps it to that box |
| `supported_by`, `support_answers` | Who supports each thing, below |
| `changes` | A list of `when`, `what`, `ids` (the boxes it touched) |
| `flows`, `integrations` | Below |
| `text` | Any word the diagram shows, over the English of `DEFAULT_TEXT` |

| On a box | What it does |
|---|---|
| `id`, `label`, `sub`, `icon`, `children` | Two boxes of one id are both drawn: the second becomes `x~2`, and whatever names `x` reaches the first |
| `in` | The points in time it exists at, within those of what it sits in; all of them without it |
| `kind: "env"` with `env` | Makes it an environment section, in a layer or in another box. `env` is read on a section only |
| `envTag` | An environment's short name as a tag on an ordinary box |
| `zone`, `below` | Which of its place's `zones` it sits under, or under all of them. Read directly in a layer, or in a section there |
| `role`, `fate`, `facts`, `chg` | What it does; what happens to it; a list of `[name, value]`; what changes, by point in time |
| `about`, `url`, `urlText`, `kindLabel` | A product's description and page; the small line over its name in its detail |
| `sw` | Ids in `software` |
| `prov`, `src`, `ev` | Ids in `provenance`; names of sources, which `src_prov` turns into such ids; the strength of evidence for the box. How a box with none of these is told is under *How we know*, below |
| `supported_by` | Who supports this box, below |
| `open_q` | Questions still to confirm, in its detail and in the lists |
| `alt`, `view` | The same thing drawn elsewhere, by id; `physical` or `logical` words the link each way |
| `minor`, `logical`, `planned`, `off` | How it is drawn: quieter, as a container only, dashed, as switched off |
| `perPlace` | `{place id: changes}`: one copy in the same layer of each place named, its id `place/id`. Read only directly in a layer, or directly in a section there, whose environment's section is found or made in the other place |

A place takes a box's keys except `children`, `zone`, `below`, `perPlace`,
`minor` and `logical`, and has `layers` (`{layer id: [boxes]}`), `zones`
(`id`, `label`), `short` (its card's line, instead of `sub`; empty for none),
`layerLabels` (`{layer id: words}`), `groupings` (`{layer id: {name: {"label",
"note", "minorLast", "groups": [{"id", "label", "members"}]}}}`), `ground`
(boxes drawn on its card, for what serves the whole place) and `band: "top"`,
which draws it as a band across the top, a row per layer it fills. A band has
no card, so it can have no `ground`.

**Support dates.** A `software` entry has `name`, `version`, `about`, `note`,
`url`, `src`, `conf` and these dates (`YYYY-MM-DD`; a missing month or day is
the first):

| Date | Meaning |
|---|---|
| `eos` | The last day of full support, where security fixes go on after it |
| `eol` | The last day security fixes reach everyone without buying more: the end of ordinary support |
| `ext`, `extNote` | The last day of an extension you hold, and a word on it |
| `extOffer`, `extOfferNote` | The last day of an extension the vendor sells and nobody is said to hold |

The mark is worked out from `eol`, or from `eos` where there is no `eol`,
never from the sooner of the two, against `thresholds`: `red` (a date, or
`"today"` for the reading day plus `redWindowMonths`) and `amber` (two years
past the red date by default).

| Mark on the i | When |
|---|---|
| Filled disc, red | Ordinary support ends on or before the red date |
| Square, red outline | The same, but an extension held (`ext`) runs past the red date |
| Thick ring, amber | Ordinary support ends before the amber date |
| Thin ring | Supported past the amber date |
| Dashed ring | No date, or words where a date should be |

`extOffer` never changes a mark; the detail and the lists name it. A box's i
is marked for the box's own software, and an arrow on it for the worst of the
first three marks inside. `support_band(entry, thresholds)` gives the same
answer in Python (`red`, `ext`, `amber`, `ok`, `unknown`), for a table beside
the map.

**Who supports a thing.** A box has its own answer or none: unlike
`who_runs`, nothing passes down to what is inside it. An answer is a list of
supporters in tier order, or the word `unknown` or `none` (nothing to
support), and is given on the box (`supported_by`) or in the model's
`supported_by`, by box id (`place/id` for a copy made by `perPlace`). A box's
own goes first. Many boxes can give one answer by its name in
`support_answers`, and the page carries each answer once, named or not.
The order of the list is the order of the tiers, first to last; `tier` is only
a label and sorts nothing.

```python
"support_answers": {
    "duty-first": [{"tier": "Tier 1", "name": "Duty engineer", "kind": "us"},
                   {"tier": "Tier 2", "name": "Systems support partner", "kind": "supplier", "ev": "records",
                    "source": {"title": "Support agreement", "date": "2029-07-01"}}]},
"supported_by": {"vm-db": "duty-first", "vm-app": "unknown", "shelf": "none",
                 "core-sw": [{"name": "The switch maker", "kind": "maker"}]},
```

| A box's answer | What it says |
|---|---|
| A list, or the name of an answer | Who supports it |
| `"unknown"` | It should have support, and who gives it is not known or not recorded. Shown as "Support not known" |
| `"none"` | There is nothing to support. Shown as "Nothing to support" |
| Left out | Nothing is said of support, and none is shown |

| On a supporter | What it is |
|---|---|
| `name` | The team, supplier or maker. Needed |
| `kind` | `us`, `supplier` or `maker` |
| `tier` | Its label, such as "Tier 1"; left out where there are no tiers |
| `ev` | The strength of evidence. Without it, the best of the sources cited; with none of those either, no meter is shown |
| `prov`, `source` | Ids in `provenance`; or the source written out, as an integration's is (`title`, `date`, `link`, `ev`) |

A box's detail lists its supporters; the "Who runs it" overlay names the
first and is coloured by its kind, in place of who runs the box; and the lists
under the figure give them all (an answer that more than ten boxes give is
written once, before the boxes, and each names it by number). The same thing
drawn elsewhere (`alt`, either way round) has the answer of the thing unless
it has its own. `estate_support(model)` gives each box's answer by id, as the
page shows it, for a table beside the map. `text.whoOverlay` words the
overlay's button apart from the detail's line (`text.whoRuns`).

**Flows.** A flow has `id`, `kind`, `label`, `summary`, `in`, `planned` and
`hops`; a hop has `node` (a box id), `label`, `data` (what is sent to it),
`detail`, `seen` (how the step was observed), `ev`, `prov` and `sub` (hops
inside it). An integration has `id`, `label`, `data`, `how`, `when`, `note`,
`ev`, `source` (`title`, `date`, `link`, `ev`), `in_states`, `planned`, `from` and
`to` (each `node`, `name`, `ev`, `prov`; `data` and `detail` on `to`) and
`via`, a list of box ids or of `{"node", "name", "data", "ev", "prov"}`.
It is drawn as a flow from its `from` end through each `via` to its `to` end;
a via that is one of its ends is dropped.

The hops are a chain: an arrow runs from each hop's box to the next one's, as
from sender to receiver. Where one box calls another, gets its answer and then
calls a third, write the return as a hop of its own, or the call as a hop
inside; without it the second box is drawn as calling the third.

`data` says what moves along the arrow that reaches a hop. An integration's
`data` is said at every hop after its first, unless a `via` or `to` has its
own. That is right for a `via` that only carries it; give one where something
joins, leaves or changes its own `data`. `estate_report` names every `via` that
says the integration's, so each can be read once. A hop with none says "What is sent is not recorded" (`text.sentUnknown`),
hops inside a hop too: nothing is taken from the hop around it. The hop a path
starts at has no arrow to it and says nothing. `ev` and `prov` are of the whole
step, so cite the source of its `data` there as well.

| On a flow or an integration | Values |
|---|---|
| `direction` | `one` (without it), `both`, or `unknown` |
| `order` | `given` (without it), or `unknown`: what lies between the ends is passed through at no known step |
| `ev` | `measured`, `records`, `inferred` or `unknown`. A flow's step with none takes the best of the `prov` it cites, else `unknown`. An integration's step with none takes the integration's, and an integration with none its `source`'s, else `unknown` |
| `prov` | Ids in `provenance`. On an end or a `via`, sources of its own, listed before the integration's `source` |

**How we know.** The strength a meter shows is the `ev` of the box, step or
supporter it is on, or, without one, that of the strongest source cited (an
integration's step takes the integration's first, as above). A
source in `provenance` has its own `ev`, and one with none is listed as not
known. A source written out where it is used (an integration's or a supporter's
`source`) has the `ev` written in it, or else that of the integration or
supporter citing it. The same source cited at two strengths is listed at each,
and `estate_report` says so: give it its own `ev` (a register is a document,
however sure a tool made you of one line in it).

A box with no `prov` of its own takes the sources of the nearest thing around
it that has some, and the strength of the strongest of them unless the box
gives its own `ev`. Its meter lists those sources either way, and says whose
they are: "recorded for Rack 2, which it sits in" (`text.borrowed`). So give a container
the source that covers what is inside it, and give a box the outer one's source
does not cover a source, or an `ev`, of its own.

An integration with an end that names no box cannot be drawn. Both pages list
it under "Integrations not drawn" with the names of its ends, and so does the
prepared model (`skipped`).

**Checking a model.** Building a page refuses a model that would draw with
something missing, and names on stderr what would draw with less than was
written. `check_estate(model, src_prov=…)` raises the first as
`EstateModelError`, a line for each, and returns the software cited with no
entry. `estate_report` gives both as lists (`errors`, `warnings`, `software`):

| Refused | Reported |
|---|---|
| A point in time, in an `in`, that the model does not have | A key the map does not read |
| Boxes under a layer the model does not have; a layer within none, or within itself | Two boxes of one id |
| A box at none of the points in time that what it sits in exists at | A box or flow said to exist at no point in time (`in: []`) |
| `perPlace` naming no place, or where it is not read | The steps an integration passes through that say its own `data` because they give none, in one line |
| `ground` in a band, or in a place with no box in a layer | A path through a box that is not there at that point |
| Two states, layers, flows or integrations of one id | A support date that is not a date |
| A hop, via, `who_runs` or `supported_by` entry naming no box; `prov` with no entry | An `alt`, `zone`, `envTag`, grouping, change, geography or host naming what is not there |
| A threshold that is not a date; a number that is not one; `data` on a step given as a list or a table | A word for `ev`, `by`, `kind`, `direction` or `order` that is not in these tables |
| Support naming no answer; an answer with no supporter; a supporter with no name | A tier named twice in one answer; an answer no box gives |
| | A source written out with no `ev` of its own and cited at more than one strength |
| | The steps with no `data` recorded, in one line; `data` on the hop a path starts at, which is not shown |

`prepare_estate(model, src_prov=…)` gives the model as the page draws it. It
refuses only a model with no point in time, and keeps what was found in the
model as written: a prepared model is refused, and reported on, for the same
faults when it is checked or drawn. To mend one, change the model and prepare
it again.

## The report page

```python
view = json.loads(Path("report-view.json").read_text())        # or give the path itself
html = pagekit.report_page(view, brand=brand)
```

A **report view** is one JSON file holding everything a page says about one
observation of an IT estate: the graded rows, the gaps, the staged report and
the evidence. takestock writes it (`takestock view`) and sets out the format in
its `docs/REPORT-VIEW.md`. PageKit imports nothing from takestock: it reads that
shape. It refuses by name a `format` or `version` it does not know, a label the
page needs and the view does not have, and a list or an object that is something
else wherever the page reads one. Anything else may be missing, and what a field
of text or a number holds is not checked: the page shows whatever is there.

This page has its own stylesheet and script (`report.css`, `report.js`) and
none of the reader features above. It needs its script: with scripting off it
says so and shows no more. The page's file holds nearly all of the view, much of it
never drawn, so read the view before the page goes anywhere the view should not.
Left out are `format`, `version`, `markdown`, any top-level key the format does not
name, and the two sentences of `observation.disposition_set` (`headline` and `note`)
that say whether the decisions have changed since. The page does not show those,
so say it yourself, in `sections`, where a reader needs to know.

| Argument | What it does |
|---|---|
| `words` | Replaces any of the page's own headings, sentences and longer labels, by name. `pagekit.REPORT_WORDS` has them all, with the `{fields}` each can use; `{org}`, the organisation's name, works in every one. Short labels (*Channel*, *Hosts*, *Units of work*) are fixed. In the three parts, a heading or paragraph with nothing left in it is left off |
| `brand` | The brand dict: name, `name_te_reo` or `name_alt`, logo, font and palette. Both schemes are worked out from the palette |
| `bodies` | What each source named on the page is, as `{"name", "what"}`, listed at its foot |
| `stamp` | Adds to, or replaces, what tells this copy from another at its foot. `{"grading": "…"}` names what graded the view, which the view does not say |
| `sections` | HTML of your own, by the section it follows: `{"architect:findings": "<h2>…"}`. `pagekit.REPORT_SECTIONS` lists the places |
| `track_colours` | `{track: (light, dark)}`, for tracks of your own. One without a colour is grey |
| `rewrite` | Called on the text of each field that may carry Markdown, before it is read |
| `lang` | The page's language, which also sets how numbers are written |

For a section of your own, `report_chart(months, series, label=…, top=…)`
draws lines by month in the page's style. A month with no value leaves a gap in
its line. `report_key` is the chart's key and `report_fold`
puts HTML behind a button (paper shows it). The page does not draw a block the
view carries for its caller alone, such as `executive.programme`: write it as a
section.

**What is trusted.** The view is not: it holds names and notes collected from
other machines. Every value is escaped as it goes into markup. The fields that
may carry Markdown are made into HTML by a small renderer that lets through no
markup but its own, and no link but http and https. The data sits in the page as
JSON that is never run, with every `<` written as an escape, so no text in it can
end the element it is in. A word may hold a short list of inline tags, and
nothing else. `sections` are yours and are written as given, but for a paragraph or
heading left empty, which is dropped: escape what you put in them.

## Where it has to work (measured November 2026)

| Route | What happens | Covered by |
|---|---|---|
| Opened from disk, or downloaded from a webmail attachment | Opens in the browser as a plain file | probe `direct` |
| SharePoint and OneDrive file viewer | Runs the page in a frame with `sandbox="allow-scripts allow-forms"`: no storage, pop-ups, downloads or print dialog. The viewer also takes over plain `#` links | probe `sandboxed` and `viewer`, and checked by hand in a SharePoint library |
| SharePoint viewer, copying (Chrome 158) | No `allow=` on the frame, so the browser's clipboard API is refused by policy; pop-ups and downloads blocked; the older copy command works (a table pasted as HTML and as tab-separated text, macrons intact); a diagram can still be drawn as a PNG | probe copy checks in `sandboxed`, `viewer` and `srcdoc` |
| SharePoint viewer, its own address | The page runs as `about:srcdoc` inside a `blob:` frame, with no referrer, so it cannot learn the file's web address. A `#tag` on SharePoint's own address reaches the page (the frame becomes `about:srcdoc#tag`) | probe `srcdoc`: a tag arriving opens and lands |
| Teams file viewer | Loads the page as `about:srcdoc` in a frame. A browser extension cannot see inside it, so Teams itself is not machine-verified | probe `srcdoc` (runs; does not reproduce Teams' link handling) |
| Mail | A mail service may scan an `.html` attachment before delivery; in the case measured the file arrived byte-identical after the scan | — |

Engines: Chromium is what Chrome and Edge run; WebKit is what Safari runs.
The probe uses Playwright's builds of both, not the installed browsers.

## Before a page goes out

Anyone who opens a page can view its source, so what its makers wrote in
comments travels with it. `strip_comments(html)` takes out:

- HTML comments, those in a drawing and its styles included;
- the comments in its CSS styles.

It leaves:

- scripts, whole: `//` and `/*` can be part of code there;
- what only looks like a comment: in an attribute (a `style=` included), a
  title, a text box, or a CSS string or address;
- a comment that is never closed, and everything after an `<svg>` that is never
  closed;
- `/*! … */` in a style, the form a licence notice takes;
- a style in another language than CSS;
- conditional comments (`<!--[if mso]>`), which hold markup for the programs
  that read them, and a drawing's style that holds one.

Where a comment is all that keeps two things apart, an empty one stays in its
place. Run it last, and not on a page whose own script looks for comments. It
does not look for notes anywhere else, such as attributes or a script's comments.

## Changing the kit: traps already paid for

- A step that changes a page reads it through `markup.pieces`, never with a
  pattern over the whole source: `>` may sit in an attribute, and a script may
  hold what looks like a tag or a comment.
- `kit.js` is one scope: check a new function's name is not already taken
  (`grep -n "function name(" src/pagekit/kit.js`). A second `say()` once
  silently replaced one feature's screen-reader announcement with another's
  on-screen notice.
- An optional feature lives between `pk:feature NAME` and `pk:end NAME` lines
  in `kit.js` and `kit.css`, and is named in `FEATURES` with a detector in
  `_Uses`. Nothing outside it may call its functions, because on a page that
  does not use it they do not exist: it lends its behaviour with `on(moment,
  fn)` and the core asks with `fire(moment)`. A test fails on any name used
  across that line.
- Never write a link as text inside the script (`'<a href="' + …`): a link
  checker reading a page may take any `href="` in it as one of the page's own.
  Build it through the DOM (`el("a")`, `setAttribute("href", …)`, `outerHTML`).
- Keep `/*` out of strings and regular expressions in `kit.js`: comments are
  stripped before a page ships, and a test holds that.
- A page's own furniture (its side pane `.pane`, toolbars, headings inside a
  `figure`) gets no kit controls; search leaves the same things out.
- An icon the kit puts among a page's content carries the class `pk-svg`, and
  its size is set by `--pk-svg-w` and `--pk-svg-h`, never by `width`: a page's
  rule for its drawings (`figure svg`, `figure .drawing svg`) matches the icon
  too, and outweighs the kit's.
- A check that copies must use real mouse clicks (a browser only copies in
  answer to one); a check must wait for the page to act, not for something
  that was already on screen; prove each new check by breaking the feature.
- A closed section's contents still have a box in both engines, laid out
  over what follows the section: `getClientRects()` does not say a thing is on
  screen. Test `details:not([open])` as well.
- A probe check that reads whether something shows only when pointed at must
  move the mouse off the page first: an earlier check may have left it there.
- In `report.js` a value goes into a template through `esc()` or `num()`. The only
  ones that do not are the fields `reportview.HTML_FIELDS` names, the page's own
  words, and the caller's sections. A test puts markup in every text and every
  number of a view, runs the script in node, and fails if any of it comes out as a
  tag.
- A picture of boxes has one geometry, `boxes.lay_out`. The report page's script breaks
  a box's words itself (`svgWrap`) at the widths that sized the box, `LABEL_CHARS` and
  `UNDER_CHARS`; change them together.
- An estate figure is built only after its model has been opened, which is
  asynchronous: a check waits until no figure is marked `pk-em-wait`, and
  reads the model the way the page does (gzip, then base64), never as JSON.
- A caller that stamps a published date should compare `fingerprint()` before
  and after a kit change, so a change of look never moves a date.
