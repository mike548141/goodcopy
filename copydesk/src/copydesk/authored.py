"""Read a Markdown document into a list of blocks.

One reader for every output: a page, a Word copy and a spreadsheet can all be
made from the same blocks. Standard library only.

## The Markdown it reads

Headings, paragraphs, bulleted and numbered lists, block quotations, tables,
fenced code, and inline bold, italics, code and links, reference links
included. Lines are rejoined: a paragraph wrapped in the source is one
paragraph. Lists do not nest, and a raw HTML tag is text. An HTML comment is
removed, unless it is shown in a code block or a code span.

``README.md`` lists where this differs from the Markdown you may know.

## Directives, and the fence table

A fenced block whose info string names an entry in the fence table is a
**directive**: that entry reads the fence's body into a block of the same
kind. Any other fence of backticks is a code block and reaches the page as its
own text. Tildes open no fence here: their lines are read as paragraphs.
``FENCES`` holds the three directives read here: ``fold``, ``register`` and
``drawing``. A caller with directives of its own passes a wider table to
``parse_authored_doc``. A reader is given the fence's body and a parse bound to
the same table, for any Markdown inside it.

A table too narrow for the document gives a code block where the directive
stood, and nothing here can tell. So bind the table once, in one function that
every caller goes through.

## What is refused

A document that has lost a directive looks finished, so each of these raises
``ValueError`` and names the fence:

* a directive never closed, which would take the rest of the document with it;
* a fence opened inside an open directive. Fences do not nest: the inner
  fence's closing line would end the outer one. So a fold holds prose and
  tables, never a drawing or a caller's directive;
* a directive opened inside a code block that was never closed;
* a fence that names a directive but is not written as its opener (``fold more
  words``, ``my fold``, four backticks, ``{.fold}``, tildes), or its name alone
  after two backticks;
* a fence whose name is one letter away from a directive's, where the
  directive's name has four letters or more: one letter added, left out or
  changed, or two side by side swapped (``folds``, ``registr``, ``flod``);
* a fence that would name a directive, or be one letter from it, but for a
  character that cannot be seen, before its marks or in its name: a format or
  control character, a variation selector, or a filler that prints nothing
  (``_unseen``);
* a directive opened after a list or quotation marker (``> ```fold``), which
  would otherwise be the words of that item or quotation;
* whatever the directive's own reader refuses.

All but the last also give the line in the author's own file, or leave the
number out where a reader has rewritten the body the line stood in. The fence
table is checked too, each time it is passed in.

**Anything else is not refused, and is lost with no word said.** For example: a
name further from a directive's than one letter, one letter out and not the first
word, or in brackets or quotation marks, which is a code block as any unknown
name is; a fence with anything else before it on its line (``Note: ```fold``, or
a marker this reader does not know, such as ``a)``), which is a paragraph; two
backticks and more than the name; and marks that only look like backticks.

## Who supplies what, and what it can do

The Markdown is treated as untrusted text: it becomes blocks, never code. The
one construct whose markup is passed on as given, a ``drawing``, is held to a
list of what is allowed (``parse_drawing``). A link's address is carried as
text; whatever makes it clickable decides which addresses it accepts. The fence
table is the caller's code and is trusted as code.
"""
from __future__ import annotations

import re
import unicodedata
from bisect import bisect_right
from collections import Counter
from collections.abc import Callable, Container, Iterable, Iterator, Mapping, Sequence
from functools import lru_cache
from itertools import count
from types import MappingProxyType
from xml.parsers import expat

from . import _source

#: A block: ``(kind, level, payload)``. ``parse_authored_doc`` lists the kinds.
Block = tuple

#: A directive's reader: the fence's body, and the parse to use on any Markdown
#: inside it (the caller's, so the caller's fence table reaches it).
FenceReader = Callable[[str, Callable[[str], list[Block]]], object]


# ── comments and inline markup ───────────────────────────────────────────────

def _uncommented(text: str, table: Container[str], where: Callable[[int], str]) -> list[_source.Line]:
    """The lines without their comments; refused if any mark of one is left."""
    source = _source.read(text, table)
    if source.stray:
        n, line, wraps = source.stray
        if wraps:
            raise ValueError(
                f"an HTML comment begins{where(n)} and a backtick on one side of it may pair with one on the "
                f"other or inside it, so its words may be code that is shown, and would be lost: {line[:120]!r}. "
                "Put a code span that shows a comment's mark on one line. If this is a note of your own, close "
                "the backtick that stands alone, or put the note in a paragraph by itself.")
        raise ValueError(
            f"an HTML comment did not close where its author thought it did{where(n)}, so this would "
            f"reach the page as text: {line[:120]!r}. The usual cause is a comment inside another one: "
            "comments do not nest, so the outer one ends at the first `-->`. Close the outer comment "
            "before the inner one, and open it again after. To show the mark itself, put it in a code "
            "span that opens and closes on one line, or in a code block.")
    return source.lines


def strip_comments(text: str, fences: Container[str] = ("fold", "register", "drawing")) -> str:
    """The text without its HTML comments; refused if any mark of one is left.

    A comment shown in a code span or a code block is that code's own text and
    stays. ``fences`` names the directives, whose bodies are part of the
    document and lose their comments too.

    HTML comments do not nest: the outer one ends at the first ``-->``, and
    what its author thought was still a comment becomes words on the page. A
    reading that allowed nesting would differ from every other reader of HTML,
    so a comment that did not close where it seemed to is refused instead, along
    with one never closed, a stray mark, and one that may be shown in a code span
    that wraps, which ``README.md`` describes.
    """
    return "\n".join(line.text for line in _uncommented(text, fences, lambda n: f" on line {n}"))


#: Inline markup, in one pass over a line. Bold is tried before italics: the
#: other way round takes the first two asterisks of ``**must**`` as an empty
#: pair of italics. A link's words and its address stop at 2,000 characters
#: each, so that a line of opening brackets is not read again from every one.
INLINE = re.compile(
    r"\*\*(?P<bold>.+?)\*\*"
    r"|(?<![*\w])\*(?P<ital>[^*\n]+?)\*(?![*\w])"
    r"|`(?P<mono>[^`]+?)`"
    r"|\[(?P<ltext>[^\]]{1,2000})\]\((?P<lurl>[^)]{1,2000})\)"
)

#: A link's title, after its address: ``(https://example.org "Notes")``.
_LINK_TITLE = re.compile(r"""(?<!\s)\s+(?:"[^"]*"|'[^']*')$""")


def runs(text: str, bold: bool = False, ital: bool = False, links: bool = False) -> list[tuple]:
    """Inline markup as runs of ``(text, bold, italic)``.

    A link to a web address becomes its words and then the address in
    brackets, so it can be followed from paper; any other link keeps its words
    alone. With ``links=True`` each run is ``(text, bold, italic, address)``,
    the address on the link's own words (``None`` elsewhere) and nothing added
    after them, for a writer that makes a clickable link. Only an address that
    starts ``http://`` or ``https://`` is kept: a link to an id in the page, or
    to a file beside it, is its words. A picture (``![words](address)``) is not
    read as one.

    Markup nests (a link inside bold, code inside italics) and is read all the
    way down. A code span's contents are literal: nothing in it is markup.
    """
    out: list[tuple] = []
    pos = 0
    tail: tuple = (None,) if links else ()
    for m in INLINE.finditer(text):
        if m.start() > pos:
            out.append((text[pos:m.start()], bold, ital, *tail))
        if m.group("bold") is not None:
            out.extend(runs(m.group("bold"), True, ital, links))
        elif m.group("ital") is not None:
            out.extend(runs(m.group("ital"), bold, True, links))
        elif m.group("mono") is not None:
            out.append((m.group("mono"), bold, ital, *tail))
        else:
            url = _LINK_TITLE.sub("", m.group("lurl").strip())
            web = url.lower().startswith(("http://", "https://"))
            inner = runs(m.group("ltext"), bold, ital, links)
            if links:
                out.extend((t, b, i, url if web else None) for t, b, i, _u in inner)
            else:
                out.extend(inner)
                if web:
                    out.append((f" ({url})", bold, ital))
        pos = m.end()
    if pos < len(text):
        out.append((text[pos:], bold, ital, *tail))
    return [r for r in out if r[0]]


def plain(text: str) -> str:
    """The words a reader sees, without the markup around them."""
    return "".join(t for t, _b, _i in runs(text or ""))


# ── a table column drawn as bars ─────────────────────────────────────────────

#: At the end of a table's header cell, marks the column as one to draw with a
#: bar beside each number. It is taken off before the header prints.
BAR_MARKER = "{bar}"

#: ``62%``, ``62.5 %`` or ``62,5 %``: a comma between digits is a decimal one.
_PERCENT = re.compile(r"(?<!\d)(?<!\d[.,])(\d+(?:[.,]\d+)?)\s*%")
#: ``12 of 30``, ``12/30``, ``12 out of 30``. The first number may not follow
#: a letter, a digit or a comma, so the year label ``FY30/31`` is not a share.
_SHARE = re.compile(r"(?<![A-Za-z0-9,])([\d,]+(?:\.\d+)?)\s*(?:of|/|out of)\s*([\d,]+(?:\.\d+)?)")
#: Three numbers with slashes are a date: ``3/4/2031`` is not three quarters.
_DATE = re.compile(r"\d{1,4}\s*/\s*\d{1,4}\s*/\s*\d{1,4}")


def wants_bar(header: str) -> bool:
    """Whether a table's header marks its column as a bar column."""
    return BAR_MARKER in (header or "")


def strip_bar(header: str) -> str:
    """A table's header as it prints, without the bar marker."""
    return (header or "").replace(BAR_MARKER, "").strip()


def bar_share(text: str) -> float | None:
    """The share a cell states, from 0 to 1, or ``None`` if it states none.

    ``62%``, ``62,5 %`` and ``12 of 30`` are shares, and a percentage wins where
    a cell holds both. Anything over the whole is ``None``, never cut down to 1: a
    full bar would say "all of them", which the cell did not.
    """
    words = plain(text)
    m = _PERCENT.search(words)
    if m:
        percent = float(m.group(1).replace(",", "."))
        if re.fullmatch(r"\d+,\d{3}", m.group(1)):
            return None             # 1,200%: far more likely thousands than thousandths
        return None if percent > 100.0 else percent / 100.0
    if _DATE.search(words):
        return None
    m = _SHARE.search(words)
    if m:
        try:
            part, whole = (float(g.replace(",", "")) for g in m.groups())
        except ValueError:
            return None
        if whole > 0 and part <= whole:
            return part / whole
    return None


# ── reference links ──────────────────────────────────────────────────────────

#: A link definition on a line of its own: ``[label]: address "title"``. The
#: title is ignored, and an HTML comment may follow.
_LINK_DEF = re.compile(r"[ ]{0,3}\[(?P<label>[^\]\n]+)\]:[ \t]*(?P<url><[^>\n]*>|\S+)(?P<rest>.*)")
_DEF_TITLE = re.compile(r""""[^"]*"|'[^']*'|\([^)]*\)""")


def _link_defined(line: str) -> tuple[str, str] | None:
    """The label and the address a line defines, or ``None`` if it defines none."""
    m = _LINK_DEF.match(line)
    if not m:
        return None
    rest = m.group("rest")
    if rest.rstrip().endswith("-->"):
        rest = rest.partition("<!--")[0]
    if rest.strip() and not (rest[0] in " \t" and _DEF_TITLE.fullmatch(rest.strip())):
        return None
    return m.group("label"), m.group("url").strip("<>")


def _on_one_line(words: str) -> str:
    """Wrapped words with a space for each break and the spaces around it."""
    first, *more = words.split("\n")
    if not more:
        return words
    *middle, last = more
    return " ".join([first.rstrip(" \t"), *(w.strip(" \t") for w in middle), last.lstrip(" \t")])


#: The label of a use, ``[words][label]`` or ``[words][]``, from where its
#: words end.
_LABEL = re.compile(r"\]\[(?P<label>[^\]\n]*)\]")
#: A line that starts a block of its own, so no link's words wrap onto it.
_STARTS_A_BLOCK = re.compile(r"[ \t]*(?:$|[-*+] |\d+\. |#|\||>|```)")


def _words_before(text: str, at: int, end: int) -> int:
    """Where the words of a use begin, given where they end; -1 if they do not.

    They run back to the first ``[`` of the nearest line that holds one, over
    lines that carry on the same paragraph, and never past ``at`` or a ``]``.
    """
    at = max(at, text.rfind("]", at, end) + 1)
    while True:
        line = max(at, text.rfind("\n", at, end) + 1)
        bracket = text.find("[", line, end)
        if bracket >= 0:
            return bracket if text[bracket + 1:bracket + 2] not in ("", "\n", "]") else -1
        if line == at or _STARTS_A_BLOCK.match(text[line:end]):
            return -1
        end = line - 1


def _with_links(lines: list[_source.Line], table: Container[str]) -> list[_source.Line]:
    """The lines with each reference link written out and its definition gone."""
    def key(label: str) -> str:
        return " ".join(label.split()).lower()

    defs: dict[str, str] = {}
    kept: list[_source.Line] = []
    for line in lines:
        found = _link_defined(line.text) if line.fence is None else None
        if found:
            defs[key(found[0])] = found[1]
        else:
            kept.append(line)
    if not defs:
        return lines

    text = "\n".join(line.text for line in kept)
    # The same text with the brackets of code hidden, which is what is searched.
    shown = [line.text for line in kept]
    hide = str.maketrans("[]", "\0\0")
    for n, line in enumerate(kept):
        if line.fence is not None and (line.marks or line.fence not in table):
            shown[n] = line.text.translate(hide)
    code = _source.read(text, table, comments=False)
    for n, places in _source.by_line(code.spans).items():
        shown[n - 1] = _source.blank(shown[n - 1], places, hide)
    for n, places in _source.by_line(code.wrapped).items():
        shown[n - 1] = _source.blank(shown[n - 1], places, hide)
    searched = "\n".join(shown)

    out: list[str] = []
    starts = [0]
    for line in kept:
        starts.append(starts[-1] + len(line.text) + 1)
    gone: set[int] = set()              # lines whose words moved up to the one before
    done = at = 0
    while m := _LABEL.search(searched, at):
        begin = _words_before(searched, at, m.start())
        if begin < 0:
            at = m.start() + 1
            continue
        words = text[begin + 1:m.start()]
        at = m.end()
        url = defs.get(key(m.group("label") or words))
        if url:
            out += [text[done:begin], "[", _on_one_line(words), f"]({url})"]
            done = at
            first = bisect_right(starts, begin) - 1
            gone.update(range(first + 1, first + 1 + words.count("\n")))
    texts = ("".join(out) + text[done:]).split("\n")
    left = [line for n, line in enumerate(kept) if n not in gone]
    return [_source.Line(t, line.number, line.fence, line.marks) for t, line in zip(texts, left, strict=True)]


def resolve_reference_links(text: str, fences: Container[str] = ("fold", "register", "drawing")) -> str:
    """Reference links written as inline links, and their definitions removed.

    Labels match whatever their case and spacing. A use whose label nobody
    defined is left as written, so that its author sees it. Code, in a block or
    a span, is left alone, and a definition inside any fence stays there.
    ``fences`` names the directives, whose bodies may use a link defined outside
    them.
    """
    lines = _source.read(text, fences, comments=False).lines
    return "\n".join(line.text for line in _with_links(lines, fences))


# ── the drawing directive ────────────────────────────────────────────────────

#: The elements a drawing may hold, spelled as SVG spells them. None of them
#: runs, animates, loads a file or holds another language.
_SVG_ELEMENTS = frozenset("""
    svg g defs symbol use marker title desc path rect circle ellipse line polyline
    polygon text tspan textPath linearGradient radialGradient stop clipPath mask
    pattern""".split())

#: The elements that hold words and no element (``parse_drawing`` says why).
_SVG_WORDS_ONLY = frozenset({"title", "desc"})

#: The attributes they may carry: identity, geometry and presentation. No
#: ``style``, which is a second language inside an attribute, and no ``on…``.
_SVG_ATTRIBUTES = frozenset("""
    id class role aria-label aria-labelledby aria-describedby aria-hidden focusable
    lang xml:lang xml:space xmlns xmlns:xlink href xlink:href
    viewBox preserveAspectRatio width height x y x1 y1 x2 y2 cx cy r rx ry fx fy
    dx dy d points pathLength transform rotate
    fill fill-opacity fill-rule stroke stroke-width stroke-opacity stroke-dasharray
    stroke-dashoffset stroke-linecap stroke-linejoin stroke-miterlimit opacity
    color display visibility paint-order vector-effect shape-rendering
    text-rendering
    marker-start marker-mid marker-end markerWidth markerHeight markerUnits refX
    refY orient
    text-anchor dominant-baseline alignment-baseline baseline-shift font-family
    font-size font-style font-weight letter-spacing word-spacing text-decoration
    textLength lengthAdjust startOffset method spacing
    offset stop-color stop-opacity gradientUnits gradientTransform spreadMethod
    patternUnits patternContentUnits patternTransform
    clip-path clip-rule clipPathUnits mask maskUnits maskContentUnits""".split())

#: The most elements a drawing may come to once every copy it asks for is made.
_SVG_MOST = 10_000

#: The attributes whose value is words, not something a browser interprets.
_SVG_WORDS = frozenset({"aria-label"})
_SVG_NAMESPACES = {"xmlns": "http://www.w3.org/2000/svg",
                   "xmlns:xlink": "http://www.w3.org/1999/xlink"}
#: The functions a value may call. ``url(...)`` is taken out first, and only in
#: the form that points inside the same drawing.
_SVG_FUNCTIONS = frozenset("""
    translate scale rotate skewX skewY matrix rgb rgba hsl hsla var calc""".split())
_SVG_OWN_URL = re.compile(r"""url\(\s*(["']?)#([\w:.-]+)\1\s*\)""")
_SVG_FRAGMENT = re.compile(r"#[\w:.-]+")
#: Classes a page maker writes and styles itself. Some of PageKit's (``pk-``) are
#: fixed over the whole page, ``pg-`` ones are ``pagebuild``'s, and PageKit hides a
#: page's own ``toolbar``.
_SVG_NOT_ITS_OWN = re.compile(r"p[kg](?:-|$)|toolbar$")
#: The shapes a marker is drawn on, and how many numbers each letter of a path
#: takes to reach its next point.
_SVG_SHAPES = frozenset({"path", "line", "polyline", "polygon"})
_PATH_STEP = re.compile(r"([MLTHVCSQAZmlthvcsqaz])([^MLTHVCSQAZmlthvcsqaz]*)")
_PATH_NUMBERS = {"M": 2, "L": 2, "T": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "A": 7}
_NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _drawing_attribute(tag: str, name: str, value: str) -> str:
    """Why a drawing may not carry this attribute, or ``""``."""
    if name not in _SVG_ATTRIBUTES:
        return f"the attribute `{name}` on <{tag}> is not one a drawing may carry"
    if name in _SVG_WORDS:
        return ""
    if name == "class":
        taken = next((c for c in value.split() if _SVG_NOT_ITS_OWN.match(c)), "")
        return (f"the class `{taken}` on <{tag}> is the page's own, and may hide it or place it over the page"
                if taken else "")
    if name in _SVG_NAMESPACES:
        return "" if value == _SVG_NAMESPACES[name] else f"`{name}` names a language other than SVG"
    if name in ("href", "xlink:href"):
        return ("" if _SVG_FRAGMENT.fullmatch(value) else
                f"`{name}` on <{tag}> points outside the drawing (only `#id` is taken)")
    rest = _SVG_OWN_URL.sub(" ", value)
    called = {re.split(r"[\s(),]", before.rstrip())[-1] for before in rest.split("(")[:-1]}
    # A backslash can spell a name in a way a browser reads and the list above
    # does not, so no value may hold one, whether or not it calls anything.
    if called - _SVG_FUNCTIONS or "\\" in rest:
        return (f"`{name}` on <{tag}> holds {value!r}, which may load something "
                "(only `url(#id)`, a transform or a colour is taken)")
    return ""


def _points(tag: str, attrs: Mapping[str, str]) -> int:
    """How many points a shape has, each of which may carry a marker."""
    if tag == "line":
        return 2
    if tag != "path":
        return len(_NUMBER.findall(attrs.get("points", ""))) // 2 + 1
    return sum(max(1, len(_NUMBER.findall(held)) // _PATH_NUMBERS.get(letter.upper(), 1) + 1)
               for letter, held in _PATH_STEP.findall(attrs.get("d", "")))


class _Copies:
    """What a drawing comes to once each element another points at is drawn.

    A ``use`` draws its target again, and so may a pattern or a mask. A marker is
    drawn once for each point of the shape that has it. Set on anything else, it
    reaches every shape inside, and is counted as if that were every shape of the
    drawing. Copies of copies multiply: twenty short lines can ask a browser for a
    million elements. ``None`` stands for whatever is in no element with an id.
    """

    def __init__(self) -> None:
        self.own: dict[str | None, int] = {None: 0}
        self.asks: dict[str | None, Counter[str]] = {None: Counter()}
        self.reaching: list[tuple[str | None, str]] = []     # a marker on something not a shape
        self.points = 0

    def add(self, holder: str | None, tag: str, attrs: Mapping[str, str]) -> None:
        """An element inside ``holder``, the nearest one with an id, if any."""
        name: str | None = attrs.get("id")
        if name is not None:
            self.asks[holder][name] += 1
            self.own[name], self.asks[name] = 0, Counter()
            holder = name
        self.own[holder] += 1
        points = _points(tag, attrs) if tag in _SVG_SHAPES else 0
        self.points += points
        for key, value in attrs.items():
            if key in ("href", "xlink:href"):
                self.asks[holder][value[1:]] += 1
            elif key not in _SVG_WORDS:
                for m in _SVG_OWN_URL.finditer(value):
                    if not key.startswith("marker-"):
                        self.asks[holder][m.group(2)] += 1
                    elif points:
                        self.asks[holder][m.group(2)] += points if key == "marker-mid" else 1
                    else:
                        self.reaching.append((holder, m.group(2)))

    def missing(self) -> str:
        """An id that is pointed at and stands on nothing here, or ``""``."""
        asked = [a for each in self.asks.values() for a in each] + [a for _, a in self.reaching]
        return next((a for a in asked if a not in self.own), "")

    def total(self) -> int:
        """Every element counted as often as it is drawn; -1 if one draws itself."""
        for holder, marker in self.reaching:
            self.asks[holder][marker] += self.points
        self.reaching = []
        cost: dict[str | None, int] = {}
        open_: set[str | None] = set()
        todo: list[str | None] = [None]
        while todo:
            name = todo[-1]
            if name in cost:
                todo.pop()
                continue
            waiting = [a for a in self.asks[name] if a not in cost]
            if not waiting:
                cost[name] = self.own[name] + sum(cost[a] * times for a, times in self.asks[name].items())
                open_.discard(name)
                todo.pop()
            elif name in open_:
                return -1
            else:
                open_.add(name)
                todo += waiting
        return cost[None]


def parse_drawing(text: str) -> dict:
    """The ``drawing`` directive: one inline SVG, passed on as written.

    The fence holds the ``<svg>`` element itself, so the drawing is kept and
    reviewed with the words around it. Gives ``{"svg": markup, "alt": words,
    "ids": [...]}``, the last being every id the drawing declares.

    It must name itself for a screen reader: ``role="img"`` and a non-empty
    ``aria-label``. And because its markup goes into a page as given, and other
    people open the page, it is held to a list of what is **allowed**:

    * well-formed XML with one root, and no document type, comment, processing
      instruction or CDATA section;
    * every element in ``_SVG_ELEMENTS`` and every attribute in
      ``_SVG_ATTRIBUTES``;
    * a link, and a ``url(...)``, may point only at an id the drawing declares
      (``aria-labelledby`` and ``aria-describedby`` may name any id);
    * no class that starts ``pk-`` or ``pg-``, and not ``toolbar``, which are the
      page's own;
    * a ``title`` and a ``desc`` hold words, never an element;
    * no ``transform`` on the ``<svg>`` itself, and no ``overflow`` anywhere:
      either lets a drawing paint over the page outside its own box;
    * no id twice, and none that draws itself;
    * no more than ``_SVG_MOST`` elements once every copy it asks for is made.

    Script, event handlers, styles, foreign content, animation and anything
    fetched from elsewhere are refused because they are not on the list, not
    because a pattern recognised them. To allow one thing more, add its name.

    The rule on words is there because two parsers read these bytes. The check here
    reads them as XML. A browser reads them inside a page with its HTML parser,
    which takes SVG as SVG except inside a ``title`` or a ``desc``. There it
    goes back to HTML's rules, in which the ``/`` of ``<rect/>`` closes nothing,
    and the rest of the page ends up inside the drawing, unseen.

    The check reads the drawing alone, and an id belongs to the whole page. So
    whoever puts drawings into a page must see that no id is used twice there:
    ``pagebuild.build`` does, from ``ids``. The bound on elements is for one
    drawing, and a page may hold many; the count is an estimate, since a marker
    set on a group is counted once for shapes that arrive in it through ``use``.
    And it bounds elements, not the work of painting them: a few lines with a very
    short dash, or one path of very many points, can still hold a browser for
    a long time.
    Any other class means whatever the page's stylesheet makes of it, and the
    drawing is as large as it says it is.
    """
    body = text.strip()
    if not (body.startswith("<svg") and body.endswith("</svg>")):
        raise ValueError("a `drawing` fence holds one `<svg>` element and nothing else")
    root: dict[str, str] = {}
    inside: list[str] = []
    holders: list[str | None] = [None]       # the nearest id at each depth
    copies = _Copies()

    def refuse(why: str) -> None:
        raise ValueError("a `drawing` may not carry script, event handlers, foreign content or "
                         f"outside links: {why}")

    def start(tag: str, attrs: dict[str, str]) -> None:
        if tag not in _SVG_ELEMENTS or (tag == "svg") != (not inside):
            refuse(f"the element <{tag}> is not one a drawing may hold")
        if inside and inside[-1] in _SVG_WORDS_ONLY:
            refuse(f"the element <{tag}> stands inside a <{inside[-1]}>, which holds words only")
        for name, value in attrs.items():
            why = _drawing_attribute(tag, name, value)
            if why:
                refuse(why)
        if not inside:
            root.update(attrs)
            if "transform" in attrs:
                raise ValueError("a `drawing` may not carry a `transform` on the <svg> itself, which could "
                                 "put it over the page around it. Put it on a <g> inside")
        own = attrs.get("id")
        if own is not None and own in copies.own:
            raise ValueError(f"a `drawing` gives the id `{own}` to two elements")
        copies.add(holders[-1], tag, attrs)
        holders.append(holders[-1] if own is None else own)
        inside.append(tag)

    def end(_tag: str) -> None:
        inside.pop()
        holders.pop()

    # Names are read as written, with no namespace processing: a prefix is
    # part of the name, and no prefixed element is on the list. A document type
    # needs no handler: it can only stand before the root.
    reader = expat.ParserCreate()
    reader.StartElementHandler = start
    reader.EndElementHandler = end
    reader.CommentHandler = lambda _data: refuse("a comment")
    reader.ProcessingInstructionHandler = lambda *_a: refuse("a processing instruction")
    reader.StartCdataSectionHandler = lambda: refuse("a CDATA section")
    try:
        reader.Parse(body, True)
    except expat.ExpatError as exc:
        raise ValueError("a `drawing` fence holds one `<svg>` element, written as well-formed "
                         f"XML: {exc}") from exc
    if root.get("role") != "img":
        raise ValueError('a `drawing` needs role="img" on its <svg>')
    if root.get("aria-hidden", "false").strip().lower() == "true":
        raise ValueError('a `drawing` has aria-hidden="true" on its <svg>, which keeps its name from a screen reader')
    label = " ".join(root.get("aria-label", "").split())
    if not label:
        raise ValueError("a `drawing` needs a non-empty aria-label saying what it shows")
    if copies.missing():
        raise ValueError(f"a `drawing` points at the id `{copies.missing()}`, which nothing in it has")
    drawn = copies.total()
    if drawn < 0:
        raise ValueError("a `drawing` holds an element that draws itself, by way of an id it points at")
    if drawn > _SVG_MOST:
        raise ValueError(f"a `drawing` comes to {drawn:,} elements once every copy it asks for is made, "
                         f"and {_SVG_MOST:,} is the most it may: copies of copies can hold a browser for minutes")
    return {"svg": body, "alt": label, "ids": [name for name in copies.own if name is not None]}


# ── the fold directive ───────────────────────────────────────────────────────

#: The block kinds a fold may hold, named as what it takes, so a directive a
#: caller adds is refused without this module knowing its name.
_FOLD_TAKES = ("h", "p", "bullet", "num", "quote", "code", "table")
#: A fold is depth under a section, never a section, so a heading in one is a
#: label: level 4 or deeper.
_FOLD_MIN_HEADING = 4


def parse_fold(text: str, parse: Callable[[str], list[Block]] | None = None) -> dict:
    """The ``fold`` directive: detail a reader opens if they want it.

    ``title:`` on the first line is what the reader clicks, and Markdown
    follows. Gives ``{"title": words, "blocks": [...]}``. ``parse`` reads that
    Markdown (``parse_authored_doc`` with ``FENCES`` when not given).

    Refused: no title; nothing inside; a heading above level 4, which would
    make the fold a section; and any block but prose and tables. In a document
    a fence inside a fold is refused before this is reached, so that last
    refusal is for a caller that reads a fold's body itself.
    """
    lines = text.split("\n")
    first = next((k for k, ln in enumerate(lines) if ln.strip()), None)
    if first is None or not lines[first].strip().lower().startswith("title:"):
        raise ValueError("a `fold` fence opens with `title: <what the reader clicks to open>` "
                         "on its first line")
    title = lines[first].split(":", 1)[1].strip()
    if not title:
        raise ValueError("a `fold` fence's `title:` is empty")
    inner = (parse or parse_authored_doc)("\n".join(lines[first + 1:]))
    if not inner:
        raise ValueError(f"the fold {title!r} has nothing inside it")
    for b in inner:
        if b[0] not in _FOLD_TAKES:
            raise ValueError(f"the fold {title!r} holds a {b[0]}: a fold takes prose and tables only")
        if b[0] == "h" and b[1] < _FOLD_MIN_HEADING:
            raise ValueError(f"the fold {title!r} holds a level-{b[1]} heading: a fold is not a "
                             "section, so use #### or deeper")
    return {"title": title, "blocks": inner}


# ── the register directive ───────────────────────────────────────────────────

#: A spreadsheet's own limits on a sheet's name.
_SHEET_MAX = 31
_SHEET_FORBIDDEN = set("[]:*?/\\")


def parse_register(text: str, parse: Callable[[str], list[Block]] | None = None) -> dict:
    """The ``register`` directive: a table whose rows belong in a workbook.

    ``sheet:`` and ``title:`` lines, then one table. Gives ``{"sheet",
    "title", "headers", "rows"}``. The page can print one line that says where
    the rows are (``register_pointer``), and a workbook can print them under
    the sheet's name; the words around the table stay in the document.

    Refused: no ``sheet:``, or a name a spreadsheet would not take; no
    ``title:``; anything but exactly one table; and a table with no rows.

    The rows are the author's text and nothing here makes them safe for a
    spreadsheet. One that starts with ``=`` is a formula to most writers of a
    workbook, so write each cell as text.
    """
    lines = text.split("\n")
    head: dict[str, str] = {}
    body_from = len(lines)
    for k, line in enumerate(lines):
        words = line.strip()
        if not words and not head:
            continue
        key, colon, value = words.partition(":")
        if colon and key.strip().lower() in ("sheet", "title"):
            head[key.strip().lower()] = value.strip()
            continue
        body_from = k
        break
    sheet, title = head.get("sheet", ""), head.get("title", "")
    if not sheet:
        raise ValueError(f"a `register` fence opens with `sheet: <the sheet's name, {_SHEET_MAX} "
                         "characters or fewer>` and `title: <what the rows are>`")
    if len(sheet) > _SHEET_MAX or set(sheet) & _SHEET_FORBIDDEN:
        raise ValueError(f"the register sheet name {sheet!r} is not one Excel accepts: at most "
                         f"{_SHEET_MAX} characters and none of [ ] : * ? / \\")
    if not title:
        raise ValueError(f"the register {sheet!r} has no `title:` line")
    inner = (parse or parse_authored_doc)("\n".join(lines[body_from:]))
    if len(inner) != 1 or inner[0][0] != "table":
        kinds = ", ".join(b[0] for b in inner) or "nothing"
        raise ValueError(f"the register {sheet!r} must hold exactly one table and nothing else; it "
                         f"holds {kinds}. Prose goes beside the fence, and a second table in a "
                         "register of its own")
    _kind, headers, rows = inner[0]
    if not rows:
        raise ValueError(f"the register {sheet!r} has a header and no rows")
    return {"sheet": sheet, "title": title, "headers": list(headers), "rows": [list(r) for r in rows]}


#: The sentence printed where a register stood, when the caller gives none.
#: ``{title}``, ``{rows}``, ``{workbook}`` and ``{sheet}`` are filled in.
POINTER = "**{title}**: {rows} rows, in the workbook *{workbook}*, on the sheet *{sheet}*."


def register_pointer(reg: dict, workbook: str, sentence: str = POINTER) -> str:
    """The line that says where a register's rows are, and how many.

    ``workbook`` is the title of the workbook they are written into. With none
    to name it is refused, never printed as a pointer to nothing.
    """
    if not (workbook or "").strip():
        raise ValueError(f"the register {reg.get('sheet')!r} has no workbook to point at: give the "
                         "workbook's title")
    return sentence.format(title=reg["title"], rows=f"{len(reg.get('rows') or []):,}",
                           workbook=workbook, sheet=reg["sheet"])


def unfold(blocks: list[tuple], workbook: str = "", pointer: str = POINTER,
           keep: Container[str] = ()) -> list[tuple]:
    """The blocks for an output that cannot fold, such as paper.

    A fold becomes a heading, one level below the heading it sits under, and
    its blocks. A register becomes its pointer (``register_pointer``) and a
    drawing its text alternative, unless ``keep`` names the kind: the caller
    draws that one itself. Every other block passes through.
    """
    out: list[tuple] = []
    level = 1
    for b in blocks:
        if b[0] == "h":
            level = int(b[1])
            out.append(b)
        elif b[0] == "fold":
            out.append(("h", min(level + 1, 6), b[2]["title"]))
            out.extend(unfold(b[2]["blocks"], workbook, pointer, keep))
        elif b[0] in keep:
            out.append(b)
        elif b[0] == "register":
            out.append(("p", 0, register_pointer(b[2], workbook, pointer)))
        elif b[0] == "drawing":
            out.append(("p", 0, b[2]["alt"]))
        else:
            out.append(b)
    return out


# ── the parser ───────────────────────────────────────────────────────────────

#: The directives read here, by info string. A caller with more passes a wider
#: table: ``{**FENCES, "chart": read_chart}``.
FENCES: Mapping[str, FenceReader] = MappingProxyType({
    "fold": parse_fold,
    "register": parse_register,
    "drawing": lambda body, _parse: parse_drawing(body),
})

#: A line that opens or closes a fence: its run of marks, and the rest.
_FENCE_LINE = re.compile(r"(?P<marks>`{3,}|~{3,})(?P<info>.*)")
_FENCE_NAME = re.compile(r"[a-z0-9][a-z0-9_-]*")
_WORD = re.compile(r"[\w-]+")
#: The markers of a quotation or a list item, one or several, at a line's start.
_MARKERS = re.compile(r"(?:>\s*|(?:[-*+]|\d+[.)])\s+)+")


def _check_fences(table: Mapping[str, FenceReader]) -> None:
    """Refuse a fence table that could not work, naming the entry.

    Names are matched in lower case, so one with a capital or a space would
    never match. One that is already a kind of block (``table``, ``p``) would
    make blocks that every writer misreads.
    """
    for name, reader in table.items():
        if not isinstance(name, str) or not _FENCE_NAME.fullmatch(name):
            raise ValueError(f"the fence table names {name!r}: a directive's name is lower case "
                             "letters, digits, `-` and `_`, and not empty")
        if name in _FOLD_TAKES:
            raise ValueError(f"the fence table names `{name}`, which is already a kind of block "
                             "this parser makes")
        if not callable(reader):
            raise ValueError(f"the fence table's `{name}` is not a function")


def _one_letter_apart(a: str, b: str) -> bool:
    """Whether one letter added, dropped or changed, or two swapped, joins them."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    n = next((k for k, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b)))
    return (a[n + 1:] == b[n:] or a[n:] == b[n + 1:] or a[n + 1:] == b[n + 1:]
            or (a[n:n + 2] == b[n:n + 2][::-1] and a[n + 2:] == b[n + 2:]))


#: Characters that print nothing and that Unicode puts among the letters, marks
#: and signs: fillers, a joiner, the blank braille cell, a note head nobody sees and
#: variation selectors; and the places it keeps for more characters of that kind.
_BLANKS = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2065\u2800\u3164\ufe00-\ufe0f\uffa0"
                     "\ufff0-\ufff8\U00016fe4\U0001d159\U000e0000-\U000e0fff]")


def _unseen(c: str) -> bool:
    """Whether a character prints nothing, spaces aside: a format or control
    character, or one of ``_BLANKS``."""
    return not c.isspace() and (unicodedata.category(c) in ("Cf", "Cc") or bool(_BLANKS.match(c)))


def _seen(line: str) -> str:
    """The line without the characters nobody can see."""
    return "".join(c for c in line if not _unseen(c))


EXACT, LOOSE, HIDDEN, MISSPELT = "exact", "loose", "hidden", "misspelt"


def _directive_named(line: str, table: Mapping[str, FenceReader]) -> tuple[str, str]:
    """The directive a fence line names, and how it names it; ``("", "")`` if none.

    Marks and braces aside, ``EXACT`` is a directive's own opener. ``LOOSE`` is its
    name written any other way: first, or as a word further on (``{.fold}``,
    ``fold more words``, ``my fold``), or alone after two backticks. ``MISSPELT``
    is a first word one letter from it, and ``HIDDEN`` a line that would be one of
    the others without its unseen characters.
    """
    m = _FENCE_LINE.match(line)
    if m:
        info = m.group("info").strip().lower()
        word = _WORD.search(info)
        if word and not info[:word.start()].strip("{.:`~ "):
            if word.group() in table:
                return word.group(), EXACT if m.group("marks") == "```" and info == word.group() else LOOSE
        later = next((w for w in (part.strip("{.:}") for part in info.split()) if w in table), "")
        if later:
            return later, LOOSE
        if word and not info[:word.start()].strip("{.:`~ "):
            near = next((n for n in table if len(n) >= 4 and _one_letter_apart(word.group(), n)), "")
            if near:
                return near, MISSPELT
    elif line.startswith("``") and line[2:].strip().lower() in table:
        return line[2:].strip().lower(), LOOSE
    seen = line if line.isascii() and line.isprintable() else _seen(line).strip()
    if seen != line:
        name = _directive_named(seen, table)[0]
        if name:
            return name, HIDDEN
    return "", ""


def _after_a_marker(line: str, table: Mapping[str, FenceReader]) -> str:
    """The directive a line names after a list or quotation marker, or ``""``.

    ``- ```fold``` opens a fold`` is a sentence with a code span in it: a
    fence's own line holds no backtick after its marks, so it is left alone.
    """
    m = _MARKERS.match(line)
    if not m:
        return ""
    rest = line[m.end():]
    if rest.startswith("```") and "`" in rest.lstrip("`"):
        return ""
    return _directive_named(rest, table)[0]


def _why_not(line: str, name: str, how: str, where: str) -> str:
    """What to say of a fence that names a directive and is not its opener."""
    if how == HIDDEN:
        found = next(c for c in line if _unseen(c))
        return (f"the fence{where}, {line!r}, holds a character that cannot be seen (U+{ord(found):04X}), so "
                f"it would not be read as the `{name}` directive. Type the line again.")
    if how == MISSPELT:
        return (f"the fence{where}, {line!r}, is one letter from the `{name}` directive. Write `{name}`, or, if "
                "it is code, give it another name or none: ```text.")
    return (f"the fence{where}, {line!r}, nearly names the `{name}` directive. Write three backticks and "
            f"`{name}` on its own, or the fence would reach the page as text.")


def _start_of(part: Sequence[str], lines: Sequence[str]) -> int | None:
    """Where ``part`` stands in ``lines``, or ``None`` unless it is once."""
    at = [k for k in range(len(lines) - len(part) + 1) if lines[k:k + len(part)] == part]
    return at[0] if len(at) == 1 else None


#: Whether a line, its outer spaces gone, is a row of a Markdown table.
is_table_row = _source.is_table_row


def _is_separator(cells: list[str]) -> bool:
    """The ``|---|---|`` row under a table's header."""
    return bool(cells) and all(set(c) <= set("-: ") and "-" in c for c in cells)


def parse_authored_doc(text: str, fences: Mapping[str, FenceReader] | None = None) -> list[tuple]:
    """A Markdown document as a list of blocks.

    * ``("h", level, text)``, levels 1 to 6;
    * ``("p", 0, text)``, ``("bullet", 0, text)`` and ``("quote", 0, text)``, in
      inline markup (``runs`` reads it);
    * ``("num", n, text)``, a numbered item and the number its author gave it;
    * ``("code", n, text)``, one for each line of a code block, ``n`` saying which
      code block of the document it belongs to, from 1;
    * ``("table", headers, rows)``, cells in inline markup. It is the one kind
      whose second item is not a level;
    * ``(name, 0, payload)`` for each fence whose info string names an entry in
      ``fences`` (``FENCES`` when not given), the payload being what that entry
      returned: a dictionary from ``parse_fold``, ``parse_register`` or
      ``parse_drawing``.

    The module's own text lists what is refused, with ``ValueError``.
    """
    table = FENCES if fences is None else fences
    _check_fences(table)
    return _parse(text, table, lambda n: n, count(1))


def _parse(source: str, table: Mapping[str, FenceReader], place: Callable[[int], int],
           codes: Iterator[int]) -> list[tuple]:
    """``parse_authored_doc``'s work, on a document or on Markdown inside a fence.

    ``place`` gives the author's own line for a line of ``source``, 0 where it
    is not known. ``codes`` numbers the code blocks.
    """
    def where_from(n: int) -> str:
        n = place(n)
        return f" on line {n}" if n else ""

    lines = _with_links(_uncommented(source, table, where_from), table)
    blocks: list[tuple] = []
    buf: list[str] = []
    kind: str | None = None
    rows: list[list[str]] = []
    in_fence = False
    fence = ""                      # the open fence's info string
    opened = 0                      # the index of its opening line
    level = 0                       # the number of the item in hand, or of the code block
    separated = False               # whether the table in hand has had its separator

    def where(i: int) -> str:
        return where_from(lines[i].number)

    def flush() -> None:
        nonlocal buf, kind, rows, separated
        if buf and kind:
            blocks.append((kind, level if kind == "num" else 0, " ".join(buf).strip()))
        if rows:
            blocks.append(("table", rows[0], rows[1:]))
        buf, kind, rows, separated = [], None, [], False

    def read_directive(end: int) -> None:
        first = opened + 1
        body = [line.text for line in lines[first:end]]

        def nested(inner: str) -> list[Block]:
            def inner_place(n: int) -> int:
                start = _start_of(inner.split("\n"), body)
                return 0 if start is None else place(lines[first + start + n - 1].number)
            return _parse(inner, table, inner_place, codes)

        payload = table[fence]("\n".join(body), nested)
        if payload is None:
            raise ValueError(f"the reader of the `{fence}` fence opened{where(opened)} returned nothing")
        blocks.append((fence, 0, payload))

    for i, read in enumerate(lines):
        line = read.text.strip()
        named, how = _directive_named(line, table) if read.marks or not in_fence else ("", "")
        if named and how != EXACT and not in_fence:
            raise ValueError(_why_not(line, named, how, where(i)))
        if read.marks:
            info = _source.info_of(line)
            if in_fence and fence in table and info.strip("`"):
                raise ValueError(f"a `{info.strip('` ')}` fence opens{where(i)}, inside the `{fence}` "
                                 f"fence opened{where(opened)}. Fences do not nest: close the "
                                 f"`{fence}` first. A closing line is three backticks and nothing "
                                 "else.")
            if in_fence and fence not in table and named:
                raise ValueError(f"a `{named}` fence opens{where(i)}, inside the code block "
                                 f"opened{where(opened)}. Close the code block first, or the "
                                 f"`{named}` would reach the page as text.")
            flush()
            if not in_fence:
                in_fence, fence, opened = True, info, i
                level = 0 if fence in table else next(codes)
                continue
            if fence in table:
                read_directive(i)
            in_fence, fence = False, ""
            continue
        if in_fence:
            if fence not in table:
                blocks.append(("code", level, read.text))
            continue

        marked = _after_a_marker(line, table)
        if marked:
            raise ValueError(f"a `{marked}` fence opens after a list or quotation marker{where(i)}, "
                             f"{line!r}, so it would reach the page as text. Put the fence on a line "
                             "of its own, outside the list or the quotation.")
        if is_table_row(line):
            if kind:
                flush()
            cells = [c.strip() for c in line.strip("|").split("|")]
            # Only the row under the header is a separator. Further down, a row
            # of hyphens is a row whose cells are empty.
            if len(rows) <= 1 and not separated and _is_separator(cells):
                separated = True
            else:
                rows.append(cells)
            continue
        if rows:
            flush()

        if not line or (set(line) == {"-"} and len(line) >= 3):
            flush()                 # a blank line, or a rule, which has no words
        elif line.startswith("#"):
            flush()
            words = line.lstrip("#")
            if words.strip():
                blocks.append(("h", min(len(line) - len(words), 6), words.strip()))
        elif line.startswith(("- ", "* ")):
            flush()
            kind, buf = "bullet", [line[2:].strip()]
        elif m := re.match(r"(\d+)\.\s+(.*)$", line):
            flush()
            kind, buf, level = "num", [m.group(2).strip()], int(m.group(1)[:9])
        elif line.startswith(">"):
            if kind != "quote":
                flush()
                kind = "quote"
            words = line.lstrip("> ").strip()
            if words:
                buf.append(words)
        else:                       # carries on the block in hand, or starts one
            kind = kind or "p"
            buf.append(line)

    if in_fence and fence in table:
        raise ValueError(f"the `{fence}` fence opened{where(opened)} is never closed, so everything "
                         "after it would be lost. End it with a line of three backticks.")
    flush()
    return blocks


# ── one document inside a larger one: its numbers and its pointers ───────────
#
# Several documents joined into one report each bring their own section numbers,
# so the report can hold several sections called 2, and a pointer ("see section
# 2") that leads to none of them for certain. ``number_headings`` gives each document
# a prefix, keeping the number its author chose: under ``6``, "2 · Costs"
# becomes "6.2 · Costs". ``cross_reference`` then moves the pointers.
#
# A heading with no number keeps its words, and a pointer whose
# target is not known is left as written: a reader follows a wrong pointer, and
# only stops at an unresolved one. Every change is returned in a log.

#: A heading's own number: ``2``, ``2.5``, ``2.5a``, a letter group ``C`` or
#: ``C.1``, or ``Part 3``; what separates it from the words; and the words.
@lru_cache(maxsize=8)
def _numbered(separator: str) -> re.Pattern[str]:
    return re.compile(r"^(?:Part\s+)?([0-9]+(?:\.[0-9]+)*[a-z]?|[A-Z](?:\.[0-9]+)*)"
                      rf"(\s*(?:[·:.—–]|{re.escape(separator)})\s*|\s+)(\S.*)$")


#: A number that may as well be a year or somebody's initial.
_YEAR_OR_INITIAL = re.compile(r"[12]\d{3}|[A-Z]")


def heading_number(text: str, separator: str = "·") -> tuple[str | None, str]:
    """A heading's own number and the words after it, or ``(None, text)``.

    "7 plots were empty" opens with a figure and "A plan for spring" with an
    article, and neither is numbered. So a number with only a space after it
    has to hold a dot ("1.1 The plots") to be taken for one. A year or a single
    letter on its own ("2031: a dry year", "A. Writer's notes") is one only with
    ``separator`` after it ("A · Tools"). The word "Part" before a number is left
    out of both.
    """
    m = _numbered(separator).match(text.strip())
    if not m:
        return None, text
    number, gap, words = m.groups()
    if not gap.strip() and "." not in number:
        return None, text
    if _YEAR_OR_INITIAL.fullmatch(number) and gap.strip() != separator and not text.strip().startswith("Part"):
        return None, text
    return number, words


def number_headings(blocks: list[tuple], prefix: str, separator: str = "·") -> tuple[list[tuple], dict[str, str]]:
    """The blocks with each numbered heading's number put under ``prefix``.

    ``separator`` goes between the number and the words, a space either side,
    whatever the author wrote there.

    Also gives a dictionary from the number the author wrote to the new one,
    which is what ``cross_reference`` needs. It holds only headings that exist.
    """
    out: list[tuple] = []
    numbers: dict[str, str] = {}
    for b in blocks:
        own, words = heading_number(str(b[2]), separator) if b[0] == "h" else (None, "")
        if own is None:
            out.append(b)
            continue
        numbers[own] = f"{prefix}.{own}"
        out.append((b[0], b[1], f"{prefix}.{own} {separator} {words}"))
    return out, numbers


#: The word that opens a pointer at a numbered section.
_POINTER = re.compile(r"(?:\b[Ss]ections?\b|§)")
#: The number after it. It may not end on a dot, which closes the sentence.
_POINTER_NUMBER = re.compile(r"\s*([0-9A-Z](?:[0-9A-Za-z.]*[0-9A-Za-z])?)")
#: What joins one number to the next: "sections 2 and 5", "sections A to C".
_POINTER_JOIN = re.compile(r"\s*(?:,|and|to|through|&|–|—)\s*")

#: Bodies and series whose documents have sections of their own. A pointer
#: just after one of these names is theirs: "RFC 9110 § 9.3". Pass a longer
#: list to ``cross_reference`` for others your documents cite.
STANDARDS = ("RFC", "ISO", "IEC", "NIST", "FIPS", "ETSI", "CIS", "OWASP")

#: What a document is called, directly before a pointer: "the planting guide
#: § 2", "the framework's § 5", "the Example Manual, section 12.1". A word with a
#: capital is matched as written, so the verb "act" is not a statute, and any
#: other in either case. "Plan", "report" and "document" are left out: writers
#: use them for the document in hand. Pass a list of your own to
#: ``cross_reference``.
DOCUMENTS = ("guide", "guides", "guidance", "framework", "frameworks", "standard", "standards", "policy",
             "policies", "manual", "specification", "specifications", "regulation", "regulations", "Act")
#: What a document calls itself after its numbers: "§ 2 of the report".
ITSELF = ("report",)

#: "its section 5.2" belongs to whatever the sentence named before.
_ITS_BEFORE = re.compile(r"\b[Ii]ts\s*$")

_INLINE_LINK = re.compile(r"\[([^\]\n]+)\]\([^)\s]*\)")

#: How far back the tests for a pointer's owner read: characters a reader would
#: see, and the source that may take, since a link's address is not seen.
_LOOKBEHIND = 90
_LOOKBEHIND_NAME = 70
_LOOKBEHIND_SOURCE = 400


@lru_cache(maxsize=32)
def _owned_by(standards: tuple[str, ...]) -> re.Pattern[str]:
    """What stands before a pointer that is somebody else's.

    The end of a title in italics, or one of ``standards`` in the same clause:
    up to 60 characters back, with no full stop and no "and", "or" or "but"
    between. A longer reach would take a pointer of ours for theirs, and leave
    an old number that still looks like a good one.
    """
    names = "|".join(re.escape(s) for s in standards)
    named = rf"|\b(?:{names})\b(?:(?!\b(?i:and|or|but)\b)[^.]){{0,60}}" if names else ""
    return re.compile(rf"(?:\*{named})\s*$")


@lru_cache(maxsize=32)
def _called(documents: tuple[str, ...]) -> re.Pattern[str]:
    """One of ``documents`` directly before a pointer. Nothing may stand between them
    but a possessive or a comma: in "the Watering Standard (§ 2)" the brackets
    make the pointer the author's own aside, and it is ours."""
    names = "|".join(re.escape(d) if d != d.lower() else f"(?i:{re.escape(d)})" for d in documents)
    return re.compile(rf"\b(?:{names})(?:['’]s)?,?\s*$" if names else r"(?!)")


@lru_cache(maxsize=32)
def _of_another(itself: tuple[str, ...]) -> re.Pattern[str]:
    """ "§ 2 of the planting guide": the owner named after the numbers. "Of this
    document", and "of the" with one of ``itself``, are the document in hand."""
    own = "|".join(map(re.escape, itself))
    ours = rf"|(?:the|our)\s+(?:{own})\b" if own else ""
    return re.compile(rf",?\s+of\s+(?!(?:this|these|which|them)\b{ours})")


def _seen_before(text: str, i: int) -> str:
    """The source before ``i`` with each link as its words, not its address.

    An address between a document's name and the pointer after it would
    otherwise push the name out of reach.
    """
    return _INLINE_LINK.sub(lambda m: m.group(1), text[max(0, i - _LOOKBEHIND_SOURCE):i])


class Sibling:
    """Another document the text may point at, by name or by section number.

    ``aliases`` are the names the prose uses for it, matched whatever their
    case. ``pointer`` is what a reader is told: "section 6" for a document
    inside the same report, or "a separate file". ``numbers`` is its own
    dictionary from ``number_headings``, and ``display`` its title as printed.
    """

    def __init__(self, key: str, aliases: list[str], pointer: str,
                 numbers: dict[str, str] | None = None, display: str = "") -> None:
        self.key = key
        self.display = display or key
        self.aliases = sorted((a.lower() for a in aliases), key=len, reverse=True)
        self.pointer = pointer
        self.numbers = numbers or {}


def _named_in(text: str, siblings: list[Sibling]) -> Sibling | None:
    return next((s for s in siblings if any(a in text for a in s.aliases)), None)


def _retarget(text: str, own_numbers: dict[str, str], siblings: list[Sibling], log: list[str], *,
              row_is_citation: bool, standards: tuple[str, ...], documents: tuple[str, ...],
              itself: tuple[str, ...]) -> str:
    """Each "section N" in one text, pointed at where N now is.

    A pointer just after a sibling's name is that sibling's, one owned by an
    outside document is left alone, and any other is this document's. So is
    every pointer in a row that ``row_is_citation`` says is about a source. A
    list of numbers is moved whole, up to the first that names no heading.

    Wherever a test here could reach further, it does not: a pointer of ours
    taken for somebody else's keeps an old number, and nothing shows it.
    """
    out: list[str] = []
    at = 0
    for word in _POINTER.finditer(text):
        if word.start() < at:
            continue                       # already moved, in a list
        source = _seen_before(text, word.start())
        before = source[-_LOOKBEHIND:]
        owner = _named_in(before.lower()[-_LOOKBEHIND_NAME:], [s for s in siblings if s.numbers])
        if owner is None:
            if row_is_citation or _owned_by(standards).search(before) or _called(documents).search(before):
                continue
            if _ITS_BEFORE.search(before):
                sentence = re.split(r"(?<=[.!?])\s+", source)[-1].lower()
                owner = _named_in(sentence, siblings)
                if owner is None or not owner.numbers:
                    continue
        numbers = own_numbers if owner is None else owner.numbers
        via = f" (via {owner.key})" if owner else ""

        moves: list[tuple[int, int, str]] = []
        pos = end = word.end()
        while (m := _POINTER_NUMBER.match(text, pos)) and m.group(1) in numbers:
            moves.append((*m.span(1), m.group(1)))
            end = m.end()
            join = _POINTER_JOIN.match(text, end)
            if not join:
                break
            pos = join.end()
        if not moves:
            continue
        # The owner may be named after the numbers, so read on past any number
        # the walk stopped at, and judge the list whole.
        while (join := _POINTER_JOIN.match(text, end)) and (m := _POINTER_NUMBER.match(text, join.end())):
            end = m.end()
        if owner is None and _of_another(itself).match(text, end):
            continue
        for start, stop, number in moves:
            out += [text[at:start], numbers[number]]
            log.append(f"{number} → {numbers[number]}{via}")
            at = stop
    return "".join(out) + text[at:]


def _name_siblings(text: str, siblings: list[Sibling], seen: set[str], log: list[str]) -> str:
    """The first mention of each sibling, given its pointer in brackets.

    The longest name goes first, across all of them, and a name that has its
    pointer is not searched again: one sibling's short name may be the start of
    another's title.
    """
    names = sorted(((s, a) for s in siblings if s.key not in seen for a in s.aliases),
                   key=lambda pair: len(pair[1]), reverse=True)
    done: list[tuple[int, int]] = []
    for sib, alias in names:
        if sib.key in seen:
            continue
        pos = 0
        while (i := text.lower().find(alias, pos)) >= 0:
            end = i + len(alias)
            if any(a <= i < b for a, b in done):
                pos = end
                continue
            if text[end:end + 1] in "*_":
                end += 1                   # the emphasis closes before the pointer
            if re.match(r"\s*,?\s*(section|§)", text[end:end + 12].lower()):
                break                      # it already has one
            seen.add(sib.key)
            log.append(f"{alias} → {sib.pointer}")
            added = f" ({sib.pointer})"
            text = text[:end] + added + text[end:]
            done.append((i, end + len(added)))
            break
    return text


def cross_reference(blocks: list[tuple], own_numbers: dict[str, str], siblings: list[Sibling], *,
                    prose: Mapping[str, tuple[str, ...]] | None = None,
                    standards: Iterable[str] = STANDARDS,
                    documents: Iterable[str] = DOCUMENTS,
                    itself: Iterable[str] = ITSELF,
                    source_row: re.Pattern[str] | None = None,
                    _seen: set[str] | None = None,
                    _log: list[str] | None = None) -> tuple[list[tuple], list[str]]:
    """The blocks with every pointer in them moved to where its target now is.

    ``own_numbers`` is this document's dictionary from ``number_headings``.
    Each sibling's first mention also gets its pointer in brackets. Tables,
    registers and folds are read as well as prose. Gives the new blocks and a
    log with one line for each change; the blocks passed in are not altered.

    ``prose`` names, for a directive of the caller's own, the fields of its
    payload that a reader meets as sentences: ``{"chart": ("caption",)}``.
    Those are moved too, and every other field is left as it is.

    Whose section a pointer is at is told from the words beside it, and the words
    are yours to change. ``standards`` are the names whose sections are never this
    document's ("RFC 9110 § 9.3"), ``documents`` what another document is called
    straight before a pointer ("the planting guide § 2"), and ``itself`` what this
    one is called after "of the" ("§ 2 of the report"). ``source_row`` is for a
    table that lists sources by a label, each row about the source it names: where
    the pattern matches the whole of a row's first cell, every pointer in that row
    is the source's and is left alone. With none given, no row is read that way.

    The words it knows a pointer by, and an outside document by, are English:
    "section", "guide", "its", "of the". ``§`` works in any language, and a
    pointer it does not know is left as written.
    """
    log: list[str] = [] if _log is None else _log
    seen: set[str] = set() if _seen is None else _seen
    standards, documents, itself = tuple(standards), tuple(documents), tuple(itself)

    def move(s: object, cited: bool = False) -> str:
        return _retarget(str(s), own_numbers, siblings, log, row_is_citation=cited, standards=standards,
                         documents=documents, itself=itself)

    def fix(s: object, cited: bool = False) -> str:
        return _name_siblings(move(s, cited), siblings, seen, log)

    out: list[tuple] = []
    for b in blocks:
        if b[0] == "fold":
            inner, _ = cross_reference(b[2]["blocks"], own_numbers, siblings, prose=prose,
                                       standards=standards, documents=documents, itself=itself,
                                       source_row=source_row, _seen=seen, _log=log)
            out.append((b[0], b[1], {**b[2], "blocks": inner}))
        elif b[0] == "table":
            head = [fix(c) for c in b[1]]
            cited = [bool(source_row and row and source_row.fullmatch(str(row[0]).strip())) for row in b[2]]
            out.append((b[0], head, [[fix(c, is_source) for c in row]
                                     for row, is_source in zip(b[2], cited, strict=True)]))
        elif b[0] == "register":
            out.append((b[0], b[1], {**b[2], "headers": [fix(c) for c in b[2]["headers"]],
                                     "rows": [[fix(c) for c in row] for row in b[2]["rows"]]}))
        elif b[0] in ("p", "bullet", "num", "quote"):
            out.append((b[0], b[1], fix(b[2])))
        elif b[0] == "h":
            # A heading's pointers move, but a name in one is not a sentence
            # and gains no brackets.
            out.append((b[0], b[1], move(b[2])))
        elif prose and b[0] in prose and isinstance(b[2], dict):
            moved = {k: move(b[2][k]) for k in prose[b[0]] if isinstance(b[2].get(k), str)}
            out.append((b[0], b[1], {**b[2], **moved}))
        else:
            out.append(b)
    return out, log


# ── what a document says about itself ────────────────────────────────────────

def visible_words(blocks: list[tuple]) -> int:
    """How many words a reader meets without opening anything.

    A fold, a register, a drawing and a caller's own directive count for
    nothing: the first two are elsewhere until asked for, and a picture is not
    read at reading speed.
    """
    n = 0
    for b in blocks:
        if b[0] == "table":
            n += sum(len(str(c).split()) for row in [b[1], *b[2]] for c in row)
        elif b[0] in ("h", "p", "bullet", "num", "quote", "code"):
            n += len(str(b[2]).split())
    return n


#: A middling pace for technical prose, in words a minute.
WORDS_A_MINUTE = 220


def reading_time(words: int, minutes: str = "about {n} min", hours: str = "about {n} hr") -> str:
    """How long ``words`` words take to read, in the words given.

    Rounded to five minutes from ten up, and to a quarter of an hour past
    ninety: "43 minutes" would claim a precision nobody has.
    """
    took = max(1, round(words / WORDS_A_MINUTE))
    if took < 10:
        return minutes.format(n=took)
    if took <= 90:
        return minutes.format(n=5 * round(took / 5))
    return hours.format(n=f"{round(took / 15) / 4:.2f}".rstrip("0").rstrip("."))


def byline(document: Mapping[str, object] | None, words: str = "By {author}") -> str:
    """The line that names a document's author, or ``""`` if it gives none.

    ``document`` is any mapping with an ``author``. One function for every
    output, so that they all name the author the same way.
    """
    author = str((document or {}).get("author") or "").strip()
    return words.format(author=author) if author else ""
