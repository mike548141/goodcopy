# copydesk

Part of [goodcopy](../README.md), and its own installable package. It reads the
working files you write in Markdown, turns them into the parts of a page, and
checks the writing. Python 3.11 or later; PyYAML is the only thing it needs.

Licensed under the Apache License 2.0. The install command is in
[goodcopy's README](../README.md#install).

| Module | What it does |
|---|---|
| `copydesk.authored` | Reads a document into a list of blocks: headings, paragraphs, lists, tables, and directives such as a fold or a drawing. One reader for every output |
| `copydesk.pagebuild` | Turns the blocks into the HTML of a page's parts, with ids that hold from one build to the next |
| `copydesk.writingguide` | Lists each phrase your writing guide says to replace, by line |
| `copydesk.verdictdrift` | Checks a typed ✅ or ❌ against the latest readings |

Each works alone. The parts are the shape
[PageKit](../pagekit/README.md)'s `page(parts=…)` takes, but copydesk does not
need PageKit, and any other page maker can use them.

## A worked example

*Example Trust* (invented) writes its season report in one file.

`report.md`:

````markdown
# Season report

The garden had a good and verdant year.

# Harvest

## Plots

| Plot | Picked |
|---|---|
| North | 65% |
| South | 40% |

```fold
title: How we counted

Each plot was weighed **twice**.
```

# Next season

## Watering

Every plot is watered weekly. ✅ <!--verdict:GARDEN-WATER-01-->
````

`words.yaml`:

```yaml
substitutions:
- guide: 'verdant: green, leafy'
  section: Garden words
  use: [green, leafy]
  match: [verdant]
```

`build.py`:

```python
from pathlib import Path

from copydesk import authored, pagebuild, verdictdrift, writingguide


def inline(text):
    """Inline Markdown as HTML."""
    html = ""
    for words, bold, italic, address in authored.runs(text, links=True):
        piece = pagebuild.esc(words)
        piece = f"<strong>{piece}</strong>" if bold else piece
        piece = f"<em>{piece}</em>" if italic else piece
        html += f'<a href="{pagebuild.esc(address)}">{piece}</a>' if address else piece
    return html


text = Path("report.md").read_text(encoding="utf-8")

table = writingguide.load_table(Path("words.yaml"))
for hit in writingguide.scan(text, table):
    print(hit.describe("report.md"))

readings = [{"requirement": "GARDEN-WATER-01", "status": "pass"},
            {"requirement": "GARDEN-WATER-01", "status": "fail"}]
for event in verdictdrift.check(text, "report.md", readings):
    print(f"{event.document}:{event.line}: {event.kind}: {event.detail}")

blocks = authored.parse_authored_doc(text)
page = pagebuild.build(blocks, pagebuild.Hooks(inline=inline, plain=authored.plain))
for part in page.parts:
    print(part["id"], "|", part["title"], "|", part["html"].count("<"), "tags")
```

It prints:

```text
report.md:3 — 'verdant': the guide says use 'green / leafy' (Garden words: 'verdant: green, leafy')
report.md:24: drifted: typed ✅, but 1 of 2 reading(s) for this requirement now fail
overview | Overview | 2 tags
harvest | Harvest | 38 tags
next-season | Next season | 4 tags
```

What `build` gives goes straight to PageKit:

```python
import pagekit

html = pagekit.page(page.title, lead=page.lead, parts=page.parts, body=page.body,
                    brand={"name": "Example Trust"})
```

Pass both `parts` and `body`. A document with one part has its words in `body`
and no `parts`; one with more has `parts` and an empty `body`. For any other page
maker: `body` and each part's `html` are HTML, and `title`, `lead` and each
part's `title` are text, still to be escaped.

## Directives

A fence whose info string is one of these names is a directive, not code.

| Fence | What it holds | What it becomes |
|---|---|---|
| ` ```fold ` | `title:` on the first line, then prose and tables | Detail a reader opens. On paper, a heading and its words (`unfold`) |
| ` ```register ` | `sheet:` and `title:` lines, then one table | Rows for a workbook. `register_pointer` gives the line that says where they are. A page shows that line once `unfold` has run; `pagebuild` refuses a register it is not told how to draw |
| ` ```drawing ` | One inline `<svg>` with `role="img"` and an `aria-label` | The drawing. On paper, its `aria-label` |

Add your own by passing a wider table, and draw what it gives in
`Hooks.draw`:

```python
def read_chart(body, parse):
    title, *rows = body.strip().split("\n")
    return {"title": title, "rows": rows}

FENCES = {**authored.FENCES, "chart": read_chart}
blocks = authored.parse_authored_doc(text, FENCES)
hooks = pagebuild.Hooks(draw={"chart": lambda block, n: f"<figure>{n}</figure>"})
```

Bind the table in one function that all your code calls. A directive read with
a table that does not name it is a code block, and nothing can tell you so.

**A directive is not lost quietly in the ways an author usually loses one.** The
parse stops with `ValueError`, which names the fence and the line in your file,
where one is:

- left open, or opened inside another fence;
- written with words before or after the name, in braces (`{fold}`, `{.fold}`),
  with a colon, four backticks or tildes, or as its name alone after two backticks;
- one letter out in the first word, for a name of four letters or more: one added,
  left out or changed, or two swapped (`folds`, `registr`, `flod`). If that is the
  name of a language, show the code under another name (`text`), or none;
- behind or around a character that cannot be seen: a format or control character
  such as a zero-width space, a variation selector, or a filler that prints
  nothing;
- opened after a list or quotation marker (`>`, `-`, `*`, `+`, `1.`, `1)`).

**Written any other way, it is still lost with no word said.** For example: the
name is further out than that (`fold-1`, `foldout`, `my folds`), in brackets or
quotation marks (`(fold)`), or behind another sign in its braces (`{#fold}`,
`{=fold}`), which makes it a code block like any other; something
else stands before the fence on its line (`Note:`, `a)`, `•`, `- [ ]`), which makes
it part of a paragraph or a list item; two backticks and more than the name; or
marks that are not backticks but look like them. So look at the page.

## How it differs from the Markdown you may know

- **A small set, on purpose.** Lists do not nest, a raw HTML tag is text, and
  there are no pictures, footnotes, automatic links or backslash escapes. `_`
  marks nothing. `+` and `1)` start no list, `***` is no rule, and a line of `===`
  or `---` under words makes no heading of them.
- **`#` needs no space after it**, so a line that starts `#42` is a heading.
  Reword a sentence that wraps there.
- **Backticks open a fence, and tildes do not.** A line with another backtick after
  the three opens none, so "```` ```make``` builds it ````" is words. Any line that
  starts with three backticks closes an open code block, whatever follows them.
- **A pipe always ends a table's cell**, even in a code span or after a backslash.
- **A line shaped like a link's definition is one** (`[label]: address`), in the
  middle of a paragraph too, and is taken out. Where a label is defined twice, the
  last is used.
- **`-->` is refused in prose** that opened no comment. Show it in a code span,
  on one line, or in a code block.
- **Show a comment's mark in a code span on one line.** In a span that wraps it
  would be read as a real comment, and the words up to the next `-->` would go. So
  the parse stops and names the line where a comment's mark stands in a code span
  that wraps, on whichever of its lines. There is one exception: a comment that
  begins and ends on one line, with nothing after it there and no backtick in it that
  closes the span, is taken for a note and taken out. The parse also stops where a
  shown mark cannot be ruled out: a note of your own that runs over several lines,
  after a backtick in the same paragraph that nothing closes. Close the backtick, or
  put the note in a paragraph by itself.
- **A comment runs to the next `-->`**, as in HTML. A `<!--` typed in a sentence as
  it is, with no end of its own, takes everything up to the next one, even one that
  is in a code block further down. Nothing can tell that from a long note. Where the
  next one stands between two backticks on its line, or in a code span that wraps,
  the parse stops.

## What the blocks do not carry

A code block's language; where one paragraph of a quotation ends and the next
starts; and the line of your file a block came from. A numbered item carries its
number, and a line of code says which code block it belongs to.

## Before you rely on it

- **A drawing goes into the page as written**, so it is held to a list of what an
  SVG may hold. It can hold no script, event handler, style or animation, it can
  load nothing, and it can link to and take paint from only an id of its own
  (`aria-labelledby` and `aria-describedby` may name any id). It may not reach
  outside its own box, though the box is as large as it says it is, and it may not
  wear a class that starts `pk-` or `pg-`, or the class `toolbar`: those are the
  page's, and some are fixed over all of it or hidden. Your own stylesheet applies
  to any other class. The check is in `authored.parse_drawing`: a block list you
  build yourself has not been through it.
- **A drawing can still be slow.** One that comes to more than 10,000 elements,
  with every copy it asks for counted, is refused. The count is an estimate that
  can be well under or over, most of all where markers are copied, and it is for
  one drawing and not for the page. It bounds copies, not the work of painting: 50
  lines with a very short dash, in 4 KB, took Chrome from 10 to 50 seconds on one
  machine. So open a drawing from somebody you do not trust before you publish it.
- **A drawing's ids are the page's ids.** `pagebuild` refuses one that a heading,
  a table row or an earlier drawing has, or that PageKit gives to something of its
  own. Two drawings that both call an arrowhead `arrow` have to call it
  something different each.
- **Ids are made from a heading's words**, so changing the words changes the id.
  `Hooks.slug` takes a rule of your own, and an id from it that could not stand in
  a page (empty, or with a space, a quotation mark or any of `<>&`) is refused. A
  heading whose id PageKit keeps for itself gets `section-` in front: "PK main" is
  `section-pk-main`.
- **A link's address is passed on as the author wrote it.** `runs(links=True)`
  keeps `http` and `https` ones, and gives the words alone for any other, one to
  an id in the same page included. An `inline` of your own has to escape the
  words.
- **A register's rows are the author's text.** One that starts with `=` is a
  formula to most writers of a workbook, so write each cell as text.
- **Whose section a pointer is at is told from the words beside it.**
  `cross_reference` leaves "the planting guide § 2" and "RFC 9110 § 9.3" alone and
  moves "§ 2 of the report". Those words are arguments with short defaults:
  `documents`, `standards` and `itself`. If a table of yours lists sources by a
  label, give the label's pattern as `source_row`, and no pointer in such a row is
  moved. Without it every row is read like any other.
- **Some of it is English**: "section", "its" and "of the" beside a pointer, and
  the sentences `verdictdrift` writes. `pagebuild` puts two of its own into a
  page, and both can be changed: "Overview" (`build`'s `overview`) and "Show by
  level" (`Hooks.level_label`).
- **A writing guide's table is all that is checked**: a clean result says
  nothing about passive voice, sentence length or anything else in the guide.
- **Fence readers and hooks are your code**, and are trusted as code.

## Working on it

From the repository's root, `make venv` once and then `make check`. Two tests ask
an installed Chromium or Chrome: how it reads each accepted drawing inside a
page, and whether two drawings and their headings show as they were drawn. Where
neither is installed, or the browser gives no answer, they are skipped and say
so. No other browser is asked.
