# Changelog

## 0.1.0 (unreleased)

First public version.

- `authored` reads a Markdown document into blocks: headings, paragraphs,
  lists, quotations, tables, code, inline markup and reference links, and the
  directives `fold`, `register` and `drawing`. A caller adds directives of its
  own through the fence table.
- A directive lost in one of the usual ways stops the parse, which names the fence
  and the line: left open, opened inside another fence, written with another word
  beside its name, one letter out, behind a character that cannot be seen, or
  opened after a list or quotation marker. `README.md` says exactly which. Written
  any other way it is still lost.
- A comment's mark shown in a code span on one line, or in a code block, is that
  code's text. One in a code span that wraps, on any of its lines, stops the parse,
  which names the line; so does a note that cannot be told from one. The exception,
  a whole comment at the end of a line, is in `README.md`. A comment on the line of a
  fence's marks changes nothing.
- A numbered item carries its number, and a line of code the block it is in.
- A `drawing` is held to a list of the elements, attributes and functions an
  inline SVG may use. A `title` and a `desc` hold words only, because a browser
  reads an element inside one by HTML's rules, and the rest of the page could
  end up inside the drawing. It may not reach outside its own box, wear a class of
  the page's (`pk-`, `pg-` or `toolbar`) or point at another drawing's id, and
  copies of copies are counted and bounded. What it takes to paint is not:
  `README.md` says what that leaves.
- `authored` also numbers the headings of a document joined to others and moves
  its "see section 4" pointers to match (`number_headings`, `cross_reference`; the
  words that say a pointer is at another document are the caller's to change),
  and gives a reading time, a byline and the share a table cell states.
- `pagebuild` turns blocks into the parts of a page. Ids hold from one build to
  the next, are never the same twice and keep the letters of any script. Long
  sections fold, and items with a level can be filtered with PageKit's buttons.
- `writingguide` lists each phrase a writing guide's table says to replace,
  with a line-by-line way out that needs a reason.
- `verdictdrift` checks a typed ✅ or ❌ against the latest readings of the
  requirement a marker beside it names, and reports a marker that is nearly one.
- The time each of these takes grows with the length of what it is given, in long
  lines and in many lines, and not with its square.
