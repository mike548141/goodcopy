"""Blocks into the parts of one page.

Takes the block list ``authored`` makes, or one built in code, and gives the
HTML of each part, for ``pagekit.page(parts=)`` or any other page maker, which
it does not import. Standard library only.

A block is ``(kind, level, payload)``:

* ``("h", n, text)``: a heading. The first is the document's title, at level 1;
  each later level-1 heading starts a part;
* ``("p", _, text)``, ``("bullet", _, text)``, ``("quote", _, text)``: a
  paragraph, a list item, a quotation, in inline markup;
* ``("num", n, text)``: a numbered item. A list starts at its first item's
  number and counts on from there, as Markdown does. 0 is no number;
* ``("code", n, text)``: a line or more of code, written as given. Those that
  follow each other with the same ``n`` are one block;
* ``("table", head, rows)``: a table, its cells in inline markup;
* ``("fold", _, {"title": text, "blocks": [...]})``: detail a reader opens;
* ``("drawing", _, {"svg": markup, "alt": words, "ids": [...]})``: a drawing,
  written as given, so check it first (``authored.parse_drawing`` does, and
  gives all three);
* any other kind is drawn by the caller (``Hooks.draw``). A kind nobody draws is
  refused, never dropped.

## Ids

The same blocks always get the same ids, so a link into a page still lands when
the page is built again, and no two are the same:

* an id is made from a heading's words (``slug``, or ``Hooks.slug``). One already
  taken gets the next number that is free: ``summary``, ``summary-2``;
* a part takes its id before any other heading can, so a section called
  "Summary" inside one part does not move a part called "Summary";
* every level-2 and level-3 heading then takes one, in document order;
* words before a part's first level-2 heading sit under a heading called
  "Overview" (``build``'s ``overview``). Whatever stands before the first part is
  a part of that name;
* each row of a table with a long cell has the id ``t{table}r{row}``. Tables are
  counted through the whole document, the ones in folds included;
* no heading takes an id of that form, or one that PageKit gives to
  what it writes itself (``pk-`` and anything, ``pagekit-css`` and its like):
  ``section-`` goes in front. PageKit also gives each part's title the part's id and ``-h``, and
  no other heading takes that either.

A drawing brings ids of its own, and points at them. A page has one set, and a
second element with the same id is never found, so a drawing with an id that a
heading, a table row or an earlier drawing has is refused, and so is one PageKit
gives. What a caller's hooks write is not looked at, but for ``Hooks.slug``: an id
with a space, a quotation mark or any of ``<>&`` in it is refused.

## Long sections, and items with a level

In a section of more than ``fold_words`` words each level-3 subsection is a
fold with its heading in the summary, so the section reads as an index of
itself. The subsections named in ``open_subsections`` start open. This needs
``Hooks.words``.

Where ``Hooks.level`` reads a level from a level-3 heading (a rule's MUST,
SHOULD or COULD), the subsection names it in ``data-pk-levels``. Given
``Hooks.level_filter``, which lists the levels, the sections of a part that hold
such subsections sit in one box with PageKit's level buttons, from the heading
of the first of them on.

## Classes

``pk-`` classes are PageKit's. These are written here for the caller's own
stylesheet: ``pg-sub`` a folded subsection, ``pg-len`` its reading time,
``pg-levels`` the box of items with a level, ``pg-item`` one that is not folded,
``pg-bar`` a cell with a bar, and ``drawing`` the figure around a drawing.
"""

from __future__ import annotations

import html as _html
import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from itertools import groupby
from typing import Any

from . import authored

#: ``(kind, level, payload)``: see the module's own text.
Block = tuple

#: A table with a cell longer than this, markup aside, has an id on each row.
LONG_CELL = 160
_MARKUP = str.maketrans("", "", "*_`[]")
#: The ids in a drawing whose block does not list them.
_IDS = re.compile(r"""\sid\s*=\s*["']([^"']*)["']""")


def esc(s: Any) -> str:
    """Text as HTML, for an element's content or an attribute's value."""
    return _html.escape(str(s), quote=True)


def slug(text: str) -> str:
    """Words as an id: letters and digits of any script, in lower case, without
    accents, and a hyphen for whatever stands between them."""
    # The accents of the Latin, Greek and Cyrillic scripts, and the selectors that
    # say how a sign is drawn. The marks of other scripts are part of the word.
    split = re.sub("[\u0300-\u036f\ufe00-\ufe0f]", "", unicodedata.normalize("NFKD", text.lower()))
    kept = (c if unicodedata.category(c)[0] in "LNM" else " " for c in unicodedata.normalize("NFC", split))
    return "-".join("".join(kept).split()) or "section"


#: The ids no heading may take: a table row's, and PageKit's own.
_KEPT_ID = re.compile(r"t\d+r\d+$|pk-|pagekit-(?:base|composed|css|js|prepaint|tokens)$")
#: What PageKit adds to a part's id for the id of the part's title.
_TITLE_ID = "-h"


def anchor(text: str, seen: dict[str, int], slug: Callable[[str], str] = slug) -> str:
    """The next free id for a heading: its slug, then ``slug-2``, ``slug-3``.

    ``seen`` holds every id given so far. Pass the same one each time. An id kept
    for something else has ``section-`` put in front.
    """
    base = slug(text)
    if not base or re.search(r"""[\s"'<>&]""", base):
        raise ValueError(f"the heading {text!r} was given the id {base!r}: an id is not empty, and holds no "
                         "space, no quotation mark and none of < > &")
    # "PK" itself is nobody's, but a second heading of that name would be "pk-2".
    if _KEPT_ID.match(base) or _KEPT_ID.match(f"{base}-2"):
        base = f"section-{base}"
    n = seen.get(base, 0) + 1
    while (found := base if n == 1 else f"{base}-{n}") in seen:
        n += 1
    seen[base] = n
    seen.setdefault(found, 1)
    return found


@dataclass
class Hooks:
    """What the caller knows about its own markup. Each has a plain default.

    * ``inline`` turns inline markup into HTML, and must escape what it is
      given. The default escapes and reads no markup;
    * ``plain`` gives the words alone, for a title. The default reads the same
      markup as ``authored``;
    * ``slug`` makes an id from a heading, given as its author wrote it, markup
      and all. The default is ``slug`` on its ``plain`` words;
    * ``words`` counts the words in a run of blocks, and ``reading_time`` says
      how long that many take. Long sections fold only with ``words``;
    * ``bar_column`` gives a table heading's label if its column has a bar under
      each number, and ``None`` if not; ``bar`` draws one cell's bar;
    * ``after_table`` adds markup after a table, given its rows as HTML;
    * ``draw`` maps any other block kind to a function of ``(block, n)`` that
      returns HTML, ``n`` counting the blocks of that kind so far;
    * ``level`` gives a level-3 heading's level (``"must"``) or ``None``. With
      ``level_filter`` (``"must = Must, should = Should"``) a part's items get
      PageKit's level buttons, named ``level_label``.
    """

    inline: Callable[[str], str] = esc
    plain: Callable[[str], str] = authored.plain
    slug: Callable[[str], str] | None = None
    words: Callable[[list[Block]], int] | None = None
    reading_time: Callable[[int], str] | None = None
    bar_column: Callable[[str], str | None] = lambda h: None
    bar: Callable[[str], str] = lambda c: ""
    after_table: Callable[[str], str] = lambda h: ""
    draw: dict[str, Callable[[Block, int], str]] = field(default_factory=dict)
    level: Callable[[str], str | None] = lambda text: None
    level_filter: str = ""
    level_label: str = "Show by level"


@dataclass
class Built:
    """A page's content.

    It is in ``parts``, dictionaries with ``id``, ``title`` and ``html``, or, for
    a document with only one part, in ``body``: never in both, so pass both on.
    ``lead`` is its first paragraph's words, and ``kinds`` the kinds of block
    drawn.

    ``html`` and ``body`` are HTML. ``title``, each part's ``title`` and ``lead``
    are text, so escape them before they go into a page (``pagekit.page``
    does).
    """

    title: str
    parts: list[dict]
    body: str
    lead: str
    kinds: set[str]


def lead_of(blocks: Iterable[Block], plain: Callable[[str], str], cap: int = 240) -> str:
    """The first paragraph's words, up to ``cap`` characters: cut at the end of
    a sentence, or else between words with an ellipsis."""
    first = next((b[2] for b in blocks if b[0] == "p"), "")
    text = plain(first) if first else ""
    if len(text) <= cap:
        return text
    cut = text[:cap]
    end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    if end >= 80:
        return cut[:end + 1]
    space = cut.rfind(" ", 80)
    return (cut[:space] if space > 0 else cut[:cap - 3]).rstrip() + "…"


class _Writer:
    def __init__(self, hooks: Hooks, fold_words: int, open_subsections: frozenset[str]):
        self.h = hooks
        self.fold_words = fold_words
        self.open = open_subsections
        self.tables = 0
        self.counts: dict[str, int] = {}
        self.kinds: set[str] = set()
        self.rows: set[str] = set()              # the ids given to table rows
        self.drawings: list[tuple[str, list[str]]] = []

    def table(self, head: list, rows: list) -> str:
        self.tables += 1
        n = self.tables
        long_row = [any(len(str(c).translate(_MARKUP)) > LONG_CELL for c in r) for r in rows]
        addressed = any(long_row)
        bars: set[int] = set()
        ths = []
        for j, c in enumerate(head):
            label = self.h.bar_column(str(c))
            if label is not None:
                bars.add(j)
            ths.append(f'<th scope="col">{self.h.inline(str(c) if label is None else label)}</th>')
        body = []
        for i, r in enumerate(rows):
            tds = []
            for j, c in enumerate(r):
                cell = self.h.inline(str(c))
                tds.append(f'<td class="pg-bar">{cell}{self.h.bar(str(c))}</td>' if j in bars
                           else f"<td>{cell}</td>")
            if addressed:
                self.rows.add(f"t{n}r{i + 1}")
            rid = f' id="t{n}r{i + 1}"' if addressed else ""
            body.append(f"<tr{rid}>" + "".join(tds) + "</tr>")
        rows_html = "".join(body)
        return (f'<div class="pk-tablewrap"><table><thead><tr>{"".join(ths)}</tr></thead>'
                f"<tbody>{rows_html}</tbody></table></div>" + self.h.after_table(rows_html))

    def simple(self, b: Block, out: list[str]) -> bool:
        """Draw a block that needs no heading state; False if it is not one."""
        kind = b[0]
        if kind == "p":
            out.append(f"<p>{self.h.inline(b[2])}</p>")
        elif kind == "quote":
            out.append(f"<blockquote>{self.h.inline(b[2])}</blockquote>")
        elif kind == "code":
            out.append(f"<pre><code>{esc(b[2])}</code></pre>")
        elif kind == "table":
            out.append(self.table(b[1], b[2]))
        elif kind == "drawing":
            svg = str(b[2]["svg"])
            ids = b[2].get("ids")
            self.drawings.append((str(b[2].get("alt") or f"number {len(self.drawings) + 1}"),
                                  _IDS.findall(svg) if ids is None else list(ids)))
            out.append(f'<figure class="drawing">{svg}</figure>')
        elif kind == "fold":
            inner = self.fold_body(b[2]["blocks"])
            out.append(f'<details class="pk-fold"><summary>{self.h.inline(b[2]["title"])}</summary>'
                       f'<div class="pk-fold-body">{inner}</div></details>')
        elif kind in self.h.draw:
            self.counts[kind] = self.counts.get(kind, 0) + 1
            out.append(self.h.draw[kind](b, self.counts[kind]))
        else:
            return False
        self.kinds.add(kind)
        return True

    def lists(self, b: Block, out: list[str], state: list[str | None]) -> bool:
        if b[0] not in ("bullet", "num"):
            if state[0]:
                out.append(f"</{state[0]}>")
                state[0] = None
            return False
        want = "ul" if b[0] == "bullet" else "ol"
        if state[0] != want:
            if state[0]:
                out.append(f"</{state[0]}>")
            first = b[1] if want == "ol" and isinstance(b[1], int) and b[1] > 1 else 0
            out.append(f'<{want} start="{first}">' if first else f"<{want}>")
            state[0] = want
        out.append(f"<li>{self.h.inline(b[2])}</li>")
        return True

    def fold_body(self, blocks: list[Block]) -> str:
        """Inside a fold, headings are labels: no id, no place in the contents."""
        out: list[str] = []
        state: list[str | None] = [None]
        for b in _whole_code(blocks):
            if self.lists(b, out, state):
                continue
            if b[0] == "h":
                tag = "h5" if int(b[1]) <= 4 else "h6"
                out.append(f"<{tag}>{self.h.inline(b[2])}</{tag}>")
            elif b[0] in ("fold", "drawing") or not self.simple(b, out):
                raise ValueError(f"a fold cannot hold a {b[0]!r} block")
        self.lists(("end",), out, state)
        return "\n".join(out)


def _whole_code(blocks: list[Block]) -> list[Block]:
    """The blocks with the lines of each code block put together."""
    out: list[Block] = []
    for code, run in groupby(blocks, lambda b: b[:2] if b[0] == "code" else None):
        held = list(run)
        out += held if code is None or len(held) == 1 else [(*code, "\n".join(str(b[2]) for b in held))]
    return out


def _refuse_shared_ids(headings: dict[str, str], rows: set[str], drawings: list[tuple[str, list[str]]]) -> None:
    """Refuse a drawing with an id that something else on the page has.

    Ids are compared as PageKit writes a page, an accent in one character with
    its letter. An empty one is no id."""
    def written(i: str) -> str:
        return unicodedata.normalize("NFC", i)

    taken = {**{r: "a table row" for r in rows}, **{written(i): f"the heading {t!r}" for i, t in headings.items()}}
    for alt, held in drawings:
        ids = [written(i) for i in held if i]
        for i in ids:
            if i in taken or _KEPT_ID.match(i):
                has = f"and so has {taken[i]}" if i in taken else "which is kept for a table row or for PageKit"
                raise ValueError(f"the drawing {alt!r} has an element with the id `{i}`, {has}. An id is one "
                                 "element's in the whole page: give this one another, and change what points at it")
        taken.update((i, f"the drawing {alt!r}") for i in ids)


def _section_words(blocks: list[Block], hooks: Hooks) -> dict[int, int]:
    """Words under each level-2 and level-3 heading, keyed by its index."""
    out: dict[int, int] = {}
    if hooks.words is None:
        return out
    for i, b in enumerate(blocks):
        if b[0] != "h" or b[1] not in (2, 3):
            continue
        j = i + 1
        while j < len(blocks) and not (blocks[j][0] == "h" and blocks[j][1] <= b[1]):
            j += 1
        out[i] = hooks.words(blocks[i + 1:j])
    return out


def build(blocks: list[Block], hooks: Hooks | None = None, *, fold_words: int = 1500,
          open_subsections: Iterable[str] = ("summary", "executive summary"),
          overview: str = "Overview") -> Built:
    """The document as the parts of a page; the module's own text has the rules.

    ``overview`` names what has no heading of its own. Raises ``ValueError``
    where the first block is not a level-1 heading, where a fold holds what it
    cannot, for a kind of block nobody draws, for a drawing with an id that is
    taken, and for an id from ``Hooks.slug`` that could not stand in a page.
    """
    h = hooks or Hooks()
    if not blocks or blocks[0][:2] != ("h", 1):
        raise ValueError("a document opens with its title, a level-1 heading")
    w = _Writer(h, fold_words, frozenset(s.lower() for s in open_subsections))
    blocks = _whole_code(blocks)
    seen: dict[str, int] = {}
    headings: dict[str, str] = {}

    def heading_id(text: str) -> str:
        found = anchor(text, seen, h.slug or (lambda t: slug(h.plain(t))))
        headings[found] = h.plain(text)
        return found

    def part_id(text: str) -> str:
        """A heading's id whose title's id is free too, and is kept for it."""
        while (found := heading_id(text)) + _TITLE_ID in seen:
            del headings[found]
        seen[found + _TITLE_ID] = 1
        headings[found + _TITLE_ID] = h.plain(text)
        return found

    part_ids = iter([part_id(str(b[2])) for b in blocks[1:] if b[:2] == ("h", 1)])
    words = _section_words(blocks, h)
    parts: list[dict] = []
    out: list[str] = []
    state: list[str | None] = [None]
    in_panel = in_sub = fold_subs = in_box = False
    sub_end = "</div></details>"
    h2_at: int | None = None

    def close_sub() -> None:
        nonlocal in_sub
        w.lists(("end",), out, state)
        if in_sub:
            out.append(sub_end)
            in_sub = False

    def close_box() -> None:
        nonlocal in_box
        close_sub()
        if in_box:
            out.append("</div>")
            in_box = False

    def start_part(pid: str, title: str) -> None:
        nonlocal out, in_panel, h2_at
        close_box()
        h2_at = None
        out = []
        in_panel = False
        parts.append({"id": pid, "title": title, "out": out})

    for i, b in enumerate(blocks[1:], 1):
        kind = b[0]
        if kind == "h" and b[1] == 1:
            start_part(next(part_ids), h.plain(str(b[2])))
            continue
        if kind == "h" and b[1] == 2:
            close_sub()
            if not parts:
                # A document that opens with a section: a part of its own if there
                # are parts further on, and otherwise the whole of it.
                more = any(later[:2] == ("h", 1) for later in blocks[i:])
                start_part(part_id(overview) if more else "", overview if more else "")
            h2_at = len(out)
            out.append(f'<h2 id="{heading_id(b[2])}">{h.inline(b[2])}</h2>')
            in_panel = True
            fold_subs = words.get(i, 0) > fold_words
            continue
        if not in_panel:
            if not parts:
                start_part(part_id(overview), overview)
            else:
                out.append(f'<h2 id="{heading_id(overview)}">{esc(overview)}</h2>')
            in_panel, fold_subs = True, False
        if w.lists(b, out, state):
            continue
        if kind == "h":
            if b[1] == 3:
                heading = f'<h3 id="{heading_id(b[2])}">{h.inline(b[2])}</h3>'
                level = h.level(h.plain(b[2])) if h.level_filter else None
                levels = f' data-pk-levels="{esc(level)}"' if level else ""
                if level and not in_box:
                    out.insert(len(out) if h2_at is None else h2_at,
                               f'<div class="pg-levels" data-pk-filter="{esc(h.level_filter)}" '
                               f'data-pk-filter-label="{esc(h.level_label)}">')
                    in_box = True
                if fold_subs:
                    close_sub()
                    opened = " open" if h.plain(b[2]).strip().lower() in w.open else ""
                    length = (f' <span class="pg-len">{h.reading_time(words.get(i, 0))}</span>'
                              if h.reading_time else "")
                    out.append(f'<details class="pk-fold pg-sub"{levels}{opened}><summary>{heading}{length}'
                               '</summary><div class="pk-fold-body">')
                    in_sub, sub_end = True, "</div></details>"
                elif level:
                    close_sub()
                    out.append(f'<div class="pg-item"{levels}>{heading}')
                    in_sub, sub_end = True, "</div>"
                else:
                    close_sub()
                    out.append(heading)
            else:
                tag = "h4" if b[1] == 4 else "h5"
                out.append(f"<{tag}>{h.inline(b[2])}</{tag}>")
        elif not w.simple(b, out):
            raise ValueError(f"no way to draw a {kind!r} block: give one in Hooks.draw")
    close_box()
    _refuse_shared_ids(headings, w.rows, w.drawings)
    title = h.plain(str(blocks[0][2]))
    lead = lead_of(blocks, h.plain)
    if len(parts) == 1:
        # One part is no parts: its words are the body, under its heading if
        # it has one (the "Overview" above a document's opening words).
        only = parts[0]
        head = f'<h2 id="{only["id"]}">{esc(only["title"])}</h2>\n' if only["id"] else ""
        return Built(title, [], head + "\n".join(only["out"]), lead, w.kinds)
    return Built(title, [{"id": p["id"], "title": p["title"], "html": "\n".join(p["out"])}
                         for p in parts], "", lead, w.kinds)


# ── styles: the rules of a stylesheet that a page uses ───────────────────────

def css_rules(css: str) -> list[tuple[str, str]]:
    """The rules at a stylesheet's top level, as ``(selector or at-rule, body)``,
    without comments."""
    kept, i = [], 0
    while (at := css.find("/*", i)) >= 0:
        kept.append(css[i:at])
        end = css.find("*/", at + 2)
        i = end + 2 if end >= 0 else len(css)       # one never closed runs to the end, as in a browser
    css = "".join(kept) + css[i:]
    out, i = [], 0
    while i < len(css):
        b = css.find("{", i)
        if b < 0:
            break
        depth, j = 1, b + 1
        while depth and j < len(css):
            depth += {"{": 1, "}": -1}.get(css[j], 0)
            j += 1
        out.append((css[i:b].strip(), css[b + 1:j - 1]))
        i = j
    return out


def classes_on(html: str) -> set[str]:
    """Every class named in the markup."""
    return {c for v in re.findall(r'\bclass="([^"]*)"', html) for c in v.split()}


def sift_css(css: str, used: set[str], *, drop: Iterable[str] = (),
             rename: dict[str, str] | None = None) -> str:
    """The rules of ``css`` that a page with the classes ``used`` needs.

    A rule stays if every class it names is in ``used`` and none is in ``drop``.
    One that names no class goes: bare elements are the page maker's to style.
    ``@media`` and ``@supports`` stay around the rules left in them. ``rename``
    changes the custom properties the rules read: ``{"--text": "--ink"}``.
    """
    drop = set(drop)
    rename = rename or {}

    def keep(sel: str) -> bool:
        cls = set(re.findall(r"\.([A-Za-z][\w-]*)", sel))
        return bool(cls) and not (cls & drop) and cls <= used

    def recolour(body: str) -> str:
        return re.sub(r"var\((--[\w-]+)", lambda m: "var(" + rename.get(m.group(1), m.group(1)), body)

    out = []
    for head, body in css_rules(css):
        if head.startswith(("@media", "@supports")):
            inner = [f"{', '.join(s)}{{{recolour(b).strip()}}}" for sel, b in css_rules(body)
                     if (s := [x.strip() for x in sel.split(",") if keep(x.strip())])]
            if inner:
                out.append(f"{head}{{\n" + "\n".join(inner) + "\n}")
        elif not head.startswith("@"):
            sels = [x.strip() for x in head.split(",") if keep(x.strip())]
            if sels:
                out.append(f"{', '.join(sels)}{{{recolour(body).strip()}}}")
    return "\n".join(out)
