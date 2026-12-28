# Finishing a page: links, base styles and comments

## What changed

- **Identifiers in a drawing's labels** can carry the same card and pane as in
  the text: a refset says `"in_drawings": True`, as it says `in_code` for code.
  Off by default.
- **What counts as a whole identifier has changed** in `link_refs`,
  `link_sources` and `link_terms`, so a page built again can gain or lose links.
  The README has the rule.
- **`link_marked`** gives a link the page marks itself the address, card and
  pane of the identifier it names. A mark that finds nothing is an error, or is
  handed back to a caller who asks for the list.
- **`strip_comments`** takes the notes out of a finished page's source.
- **`restyle`** puts today's base styles on a page `page()` made earlier.
  `apply` renewed the reader features only.
- **`markup.py`** reads a page in pieces as a browser does: tags, text,
  comments, and elements whose content is text. Every step that links or strips
  now reads through it.

## Faults found in the link steps, and fixed

- Two refsets in one call could link inside each other's links.
- A loose pattern could take one identifier out of a longer one, or a number out
  of a character reference. `link_terms` did the second as well.
- Two refsets with different entries for one identifier shared one card.
- A `>` inside an attribute ended the tag early, so the rest of the attribute was
  read as words. A `<SCRIPT>` in capitals stopped all linking after it. A slash
  before the `>` was taken to close any element.
- `link_sources` looked for lists in scripts and comments too.
- An entry's address was not checked for its scheme when the refset had no `url`.
- An entry holding `<!--` and then `<script` could make a browser read the data
  block past its end.

## Decided in the build

- **A mark with nothing to point at stops the build by default.** A caller who
  wants to go on has to ask for the list, so none is lost by accident.
- **An identifier in a drawing's title, description or `defs` is left alone.**
  No reader sees it there as a label.
- **Conditional comments and `/*! … */` stay.** Some programs act on the first;
  the second is how licences are carried.
- **Scripts keep their comments.** `//` can be part of an address and `/*` part
  of a pattern, and this package does not parse JavaScript.
- **Whether an identifier stands alone is read from the markup, not a page's own
  styles.** Words those alone push apart, or together, are read as they are
  written. The kit's own boxes are known, and end a word.
- **Across a tag a digit joins an identifier, and a letter alone does not.**
  Labels are often written side by side with no space between them, and an
  identifier that goes on past a tag goes on in digits.
- **A clash of entries is refused rather than settled by order.** Whichever set
  came first would otherwise decide what a reader is shown, without a word.
