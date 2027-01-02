"""Reading a page's source as a browser does: its pieces, a tag's attributes,
and the page without its comments.

The steps that work on a finished page (`pagekit.link_refs`, `link_marked`,
`restyle`, `strip_comments`) must change only what they mean to. What looks
like a tag or a comment may be the text of a script, of a style or of an
attribute, so they read the page through `pieces`, which tells them apart by
the rules of the HTML standard that matter here, in one pass from start to end.
"""

from __future__ import annotations

import html as _html
import re
from collections.abc import Container, Iterator

#: Elements with no content and no end tag.
VOID = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param",
                  "source", "track", "wbr"})
#: Elements of HTML whose content is text, not markup, up to their own end tag.
_RAW = frozenset({"script", "style", "title", "textarea", "xmp", "iframe", "noembed", "noframes", "plaintext"})
#: The two other languages a page may hold, where a tag may close itself and a
#: style or a title holds markup, each with the elements that hold HTML again.
_FOREIGN = {"svg": frozenset({"foreignobject", "desc", "title"}), "math": frozenset({"mi", "mo", "mn", "ms", "mtext"})}

_OPENS = re.compile(r"<(?=[a-zA-Z/!?])")
_NAMED = re.compile(r"</?[a-zA-Z]")
_COMMENT = re.compile(r"<!--(?:-?>|.*?--!?>)", re.S)
#: A quote opens a value only straight after an equals sign, so an apostrophe
#: in an unquoted value ends nothing. Each step can match one way only.
_TAG = re.compile(r"""</?(?P<name>[a-zA-Z][^\s/>]*)(?:[^>=]|=\s*"[^"]*"|=\s*'[^']*'|=(?!\s*["']))*>""")
_ATTR = re.compile(r"""([^\s"'<>/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>][^\s>]*)))?""")
_SCRIPT = re.compile(r"<!--(?:-*>)?|-->|<(/?)script(?=[\s/>])", re.I)
_DRAWN_SCRIPT = re.compile(r"<!--.*?-->|<!\[CDATA\[.*?\]\]>|(</script(?=[\s/>])[^>]*>)", re.S | re.I)
_CDATA = "<![CDATA["


def _raw_end(html: str, at: int, name: str, foreign: bool) -> int:
    """Where the content that starts at ``at`` ends with its end tag, or -1.
    A script that holds ``<!--`` and then ``<script`` runs past its first
    ``</script>``, as it does in a browser."""
    if foreign:
        return next((m.end() for m in _DRAWN_SCRIPT.finditer(html, at) if m.group(1)), -1)
    if name == "plaintext":
        return -1
    if name != "script":
        m = re.compile(rf"</{name}(?=[\s/>])[^>]*>", re.I).search(html, at)
        return m.end() if m else -1
    depth = 0
    for m in _SCRIPT.finditer(html, at):
        if m.group(1) is None:
            depth = 0 if m.group(0).endswith(">") else max(depth, 1)
        elif not m.group(1):
            depth = 2 if depth else 0
        elif depth == 2:
            depth = 1
        else:
            end = html.find(">", m.end())
            return end + 1 if end >= 0 else -1
    return -1


def tag_name(piece: str) -> str:
    """The element a tag names, in lower case, or ``""``."""
    m = re.match(r"</?([a-zA-Z][^\s/>]*)", piece)
    return m.group(1).lower() if m else ""


def pieces(html: str) -> Iterator[tuple[str, str]]:
    """``html`` as ``(kind, text)`` pairs which joined give it back exactly.

    The kinds are ``text``; ``open``, ``close`` and ``empty`` (a tag that holds
    nothing: in HTML only a void element's, whatever slash it ends with);
    ``raw``, an element whose content is text, whole (a script, a style, a
    title, a text box); ``comment``; and ``other`` (a doctype, a CDATA section,
    or anything never closed, which a browser reads to the end)."""
    at, size = 0, len(html)
    inside: list[str] = []      # drawings and formulas, and the HTML they may hold
    while at < size:
        m = _OPENS.search(html, at)
        start = m.start() if m else size
        if start > at:
            yield "text", html[at:start]
        if not m:
            return
        foreign = inside[-1] if inside and inside[-1] in _FOREIGN else ""
        end, kind = -1, "other"
        if html.startswith("<!--", start):
            c = _COMMENT.match(html, start)
            if c:
                end, kind = c.end(), "comment"
        elif inside and inside[-1] != "foreignobject" and html.startswith(_CDATA, start):
            end = html.find("]]>", start)
            end = end + 3 if end >= 0 else -1
        elif not _NAMED.match(html, start):
            end = html.find(">", start) + 1 or -1
        else:
            t = _TAG.match(html, start)
            if t:
                end, name = t.end(), t["name"].lower()
                if html[start + 1] == "/":
                    kind = "close"
                    if name in inside:
                        while inside.pop() != name:
                            pass
                elif (name == "script" and html[end - 2] != "/") if foreign else name in _RAW:
                    kind, end = "raw", _raw_end(html, end, name, bool(foreign))
                else:
                    closes = html[end - 2] == "/" and (foreign or name in _FOREIGN)
                    kind = "empty" if closes or name in VOID else "open"
                    if kind == "open" and (name in _FOREIGN or (foreign and name in _FOREIGN[foreign])):
                        inside.append(name)
        if end < 0:
            yield ("raw" if kind == "raw" else "other"), html[start:]
            return
        yield kind, html[start:end]
        at = end


def attributes(piece: str) -> dict[str, str]:
    """A tag's attributes, named in lower case, their values unescaped. The
    first of two with one name counts, as in a browser."""
    out: dict[str, str] = {}
    m = _TAG.match(piece)
    if m:
        for a in _ATTR.finditer(m.group(0), m.end("name"), m.end() - 1):
            out.setdefault(a.group(1).lower(), _html.unescape(next((v for v in a.groups()[1:] if v is not None), "")))
    return out


def with_attribute(tag: str, name: str, value: str) -> str:
    """``tag`` with ``name`` set to ``value``, where it stands or at the end."""
    m = _TAG.match(tag)
    if not m:
        return tag
    new = f'{name}="{_html.escape(value, quote=True)}"'
    for a in _ATTR.finditer(tag, m.end("name"), m.end() - 1):
        if a.group(1).lower() == name:
            return tag[:a.start()] + new + tag[a.end():]
    end = m.end() - (2 if re.search(r"""[\s"']/\Z""", tag[:m.end() - 1]) else 1)
    return tag[:end].rstrip() + " " + new + tag[end:]


def outline(html: str) -> str:
    """``html`` at the same length with only its tags, their attributes' names
    and its words left: scripts, comments and attributes' values are blanks. A
    pattern run over it finds real elements only, where they are in ``html``."""
    def name_only(m: re.Match) -> str:
        return m.group(1) + ("=" if len(m.group(0)) > len(m.group(1)) else "").ljust(len(m.group(0)) - len(m.group(1)))
    out = []
    for kind, piece in pieces(html):
        m = _TAG.match(piece) if kind in ("open", "close", "empty") else None
        if m:
            at = m.end("name")
            piece = piece[:at] + _ATTR.sub(name_only, piece[at:-1]).replace("<", " ") + ">"
        out.append(piece if m or kind == "text" else " " * len(piece))
    return "".join(out)


# ── words as a reader sees them ──────────────────────────────────────────────

#: Elements that leave the words either side of them joined. ``sup`` and ``sub``
#: are not here: a raised 2 after an identifier is a note's number, not its end.
_INLINE = frozenset({"a", "abbr", "b", "bdi", "bdo", "big", "cite", "code", "data", "del", "dfn", "em", "font", "i",
                     "ins", "kbd", "label", "mark", "nobr", "s", "samp", "small", "span", "strike", "strong",
                     "textpath", "time", "tspan", "tt", "u", "var", "wbr"})
#: The kit's own labels that its styles set apart as boxes, and the kit's
#: elements that set each of their children apart.
BOXES = frozenset({"pk-chip", "pk-lvl", "pk-pn", "pk-pt", "pk-ps", "pk-org", "pk-org-alt", "pk-org-name",
                   "pk-ch-sw", "pk-dg-sw", "pk-em-ltag"})
_SPACED = frozenset({"pk-docmeta", "pk-stat"})
#: Characters with no width, which a reader cannot see between two others.
_NO_WIDTH = dict.fromkeys([0, 0xAD, 0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF])
_REFERENCE = re.compile(r"&#?[0-9A-Za-z]*;?")
_REACH = 80         # how many characters either side of a name are read
_TAGGED = "\0"      # where an inline tag stands among them
_HYPHENS = frozenset("-\u2010\u2011")
_JOINERS = _HYPHENS | {"."}
#: How every link the kit makes begins.
OWN_LINK = '<a class="pk-ref'


def _shown(text: str) -> str:
    return _html.unescape(text).translate(_NO_WIDTH)


def surroundings(read: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """For each piece of a page that is text, the characters shown just before
    it and just after it, read through comments and inline tags (each tag leaves
    a mark, but for the links the kit makes, so that linking a page again finds
    what it found before). A line break stands for whatever ends a word: any other element, a
    label the kit draws as a box, and a new line of a drawing's label."""
    shown: list[str] = []
    line = ""
    held: list[tuple[str, bool, bool]] = []     # the open elements: name, a box, spaces its children
    count: dict[str, int] = {}
    own = False     # the link last opened is one the kit made
    for kind, piece in read:
        words = ""
        if kind == "text":
            words = _shown(piece)
        elif kind == "other" and piece.startswith(_CDATA):
            words = piece[len(_CDATA):].removesuffix("]]>").translate(_NO_WIDTH)
        elif kind == "raw":
            words = "" if tag_name(piece) in ("script", "style") else "\n"
        elif kind not in ("comment", "other"):
            name = tag_name(piece)
            ends = name not in _INLINE
            if kind == "close":
                while count.get(name):
                    was, box, _ = held.pop()
                    count[was] -= 1
                    if was == name:
                        ends = ends or box
                        break
            else:
                at = attributes(piece)
                classes = set(at.get("class", "").split())
                box = bool(classes & BOXES) or bool(held and held[-1][2])
                if name in ("text", "tspan"):
                    above, line = line, at.get("y", line if name == "tspan" else "")
                    ends = ends or line != above or not re.fullmatch(r"[-+]?[0.]*[a-z%]*", at.get("dy", "").strip())
                ends = ends or box
                if kind == "open":
                    held.append((name, box, bool(classes & _SPACED)))
                    count[name] = count.get(name, 0) + 1
                own = name == "a" and piece.startswith(OWN_LINK)
            words = "\n" if ends else "" if name == "wbr" or (name == "a" and own) else _TAGGED
        shown.append(words)
    before: list[str] = []
    after: list[str] = []
    tail = head = ""
    for (kind, _), words in zip(read, shown, strict=True):
        before.append(tail if kind == "text" else "")
        if words != _TAGGED or not tail.endswith(_TAGGED):
            tail = (tail + words[-_REACH:])[-_REACH:]
    for (kind, _), words in zip(reversed(read), reversed(shown), strict=True):
        after.append(head if kind == "text" else "")
        if words != _TAGGED or not head.startswith(_TAGGED):
            head = (words[:_REACH] + head)[:_REACH]
    return list(zip(before, reversed(after), strict=True))


def _wordy(c: str) -> bool:
    """A character that makes one word with its neighbour. Scripts written
    without spaces are left out, or no name could be found among their words;
    so is a raised figure, which is a note's number."""
    return c == "_" or ((c.isalpha() or c.isdecimal()) and c < "\u2e80")


def _run(beyond: str) -> tuple[str, set[int]]:
    """The letters, digits, full stops and hyphens that touch a name, read away
    from it, and where among them a tag stands."""
    run: list[str] = []
    tags: set[int] = set()
    for c in beyond[:_REACH]:
        if c == _TAGGED:
            tags.add(len(run))
        elif _wordy(c) or c in _JOINERS:
            run.append(c)
        else:
            break
    return "".join(run), tags


def _words(run: str) -> list[str]:
    """Each length of ``run`` that ends where a word does, the first few."""
    return [run[:k] for k in range(1, len(run) + 1) if _wordy(run[k - 1]) and not _wordy(run[k:k + 1])][:8]


def _meets(beyond: str, known: Container[str], back: bool) -> bool:
    """Whether a known name, whole at its far end, comes next in ``beyond``."""
    return any((beyond[:k][::-1] if back else beyond[:k]) in known and not _wordy(beyond[k:k + 1]) for k in range(1, len(beyond) + 1))


def stands_alone(text: str, start: int, end: int, around: tuple[str, str] = ("", ""),
                 known: Container[str] = (), rx: re.Pattern | None = None) -> bool:
    """Whether ``text[start:end]`` is a whole name as a reader sees it, and not
    part of what could be another. ``around`` is what `surroundings` gives for
    this text, ``known`` the other names there are, ``rx`` what a name looks like.

    What joins it into another name, with comments and character references read
    through:

    * a letter, a digit or ``_`` straight against it;
    * a digit after it, or before it, with one ``.`` or ``-`` between;
    * across a tag (a link the kit made is not one), digits only: one after it,
      straight or past one ``.`` or ``-``; and one before it if the name begins
      with a digit;
    * anything that makes a longer name with it that is known, or that ``rx``
      matches whole.

    A hyphen, a full stop or a tag between it and another known name joins
    nothing: they are a range, a list, or two labels side by side. A full stop
    with a digit on each side is a decimal point, and does join."""
    for at in (start, end):
        amp = text.rfind("&", max(0, at - 40), at)
        ref = _REFERENCE.match(text, amp) if amp >= 0 else None
        if ref and ref.end() > at and _html.unescape(ref.group(0)) != ref.group(0):
            return False
    name, size = _shown(text[start:end]), 2 * _REACH
    while True:     # enough on each side to hold as many characters as are read
        left, right = _shown(text[max(0, start - size):start]), _shown(text[end:end + size])
        if (len(left) >= _REACH or size >= start) and (len(right) >= _REACH or end + size >= len(text)):
            break
        size *= 4
    after, before = right + around[1], (around[0] + left)[::-1]
    ahead, behind = _run(after), _run(before)
    longer = [a[::-1] + name + b for a in ["", *_words(behind[0])] for b in ["", *_words(ahead[0])] if a or b]
    if any(x in known for x in longer):
        return False
    unsure = False
    for (run, tags), rest, edge, back in ((ahead, after, name[-1:], False), (behind, before, name[:1], True)):
        joined = run[:1] in _JOINERS
        near = run[1:2] if joined else run[:1]
        if not _wordy(near) or not _wordy(edge):
            continue
        tagged = 0 in tags or (joined and 1 in tags)
        digit = near.isdecimal() and not (back and tagged and not edge.isdecimal())
        apart = run[:1] in _HYPHENS or (joined and not (edge.isdecimal() and near.isdecimal())) or (tagged and not joined and not digit)
        if apart and _meets(rest.replace(_TAGGED, "")[joined:][:_REACH], known, back):
            continue
        if digit or not (joined or tagged):
            return False
        unsure = True
    return not (unsure and rx and any(rx.fullmatch(x) for x in longer))


# ── comments ─────────────────────────────────────────────────────────────────

#: What may hold ``/*`` without starting a comment (an escape, a string, an
#: address), or a run of comments. A string ends at its line's end if unclosed.
_CSS = re.compile(r"""\\.|"(?:\\.|[^"\\\n\r\f])*"?|'(?:\\.|[^'\\\n\r\f])*'?"""
                  r"""|(?<![\w-])url\(\s*(?!["'\s])(?:\\.|[^)\\])*\)|(?P<comment>(?:/\*(?!!).*?\*/)+)|/\*!.*?\*/""", re.S | re.I)
_CSS_BREAKS = " \t\r\n\f{};,"
#: A comment some mail programs and old browsers read as an instruction.
_CONDITIONAL = re.compile(r"<!--\s*(?:\[if\b[^\]]*\]>|<!\[endif\])", re.I)
#: Text that would run on into what follows it: an open bracket or an unfinished
#: character reference.
_UNFINISHED = re.compile(r"(?:<|&#?[0-9A-Za-z]*)\Z")


def strip_css_comments(css: str, notices: list[str] | None = None) -> str:
    """The rules of ``css`` alone, unchanged in effect. Where a comment is the
    only thing between two words, ``/**/`` stays between them. A comment never
    closed is kept, and so is ``/*! … */``, the form a licence notice takes,
    unless ``notices`` is a list: then each is moved there."""
    def one(m: re.Match) -> str:
        if m["comment"] is None and (notices is None or not m.group(0).startswith("/*!")):
            return m.group(0)
        if m["comment"] is None and notices is not None:
            notices.append(m.group(0))
        before, after = css[m.start() - 1:m.start()], css[m.end():m.end() + 1]
        return "" if not before or not after or before in _CSS_BREAKS or after in _CSS_BREAKS else "/**/"
    return _CSS.sub(one, css)


def _is_css(tag: str) -> bool:
    return tag_name(tag) == "style" and attributes(tag).get("type", "").strip().lower() in ("", "text/css")


def _drawn_style(read: list[tuple[str, str]]) -> str:
    """The content of a style in a drawing, which a browser reads as markup: a
    comment there is a real one, and its text may hold character references. One
    that holds a conditional comment is left whole."""
    if any(_CONDITIONAL.match(p) for kind, p in read if kind == "comment"):
        return "".join(p for _, p in read)
    css = "".join(p[len(_CDATA):-3] if kind == "other" else _html.unescape(p) for kind, p in read if kind != "comment")
    bare = strip_css_comments(css)
    if bare == css and all(kind != "comment" for kind, _ in read):
        return "".join(p for _, p in read)
    return bare.replace("&", "&amp;").replace("<", "&lt;")


def strip_comments(html: str) -> str:
    """``html`` without the notes its makers left in its source, which anyone
    who views the source can read: HTML comments, those in a drawing included,
    and the comments in its styles. What the page shows does not change.

    Kept: scripts, whole, because ``//`` and ``/*`` can be part of code there;
    whatever looks like a comment in an attribute, a title or a
    text box, where it is text; a comment never closed; everything after a
    drawing never closed, where a browser and `pieces` may differ on what is
    text; ``/*! … */`` in a
    style, the form a licence notice takes; a style in another language than
    CSS; and conditional comments (``<!--[if mso]>``), which hold markup for
    the programs that read them, and a drawing's style that holds one. A comment that is all that keeps a stray ``<``
    or ``&`` from joining what follows becomes an empty one. Run it last, on a
    page whose own script does not look for comments. Idempotent."""
    out: list[str] = []
    at, before = 0, ("", "")
    style: list[tuple[str, str]] | None = None      # the content of a drawing's style, as it is read
    read = list(pieces(html))
    drawn: list[tuple[str, int]] = []
    for n, (kind, piece) in enumerate(read):
        name = tag_name(piece) if kind in ("open", "close") else ""
        if name in _FOREIGN and kind == "open":
            drawn.append((name, n))
        elif name in _FOREIGN and any(name == d for d, _ in drawn):
            while drawn.pop()[0] != name:
                pass
    stop = drawn[0][1] if drawn else len(read)
    for n, (kind, piece) in enumerate(read):
        at += len(piece)
        if n >= stop:
            out.append(piece)
            continue
        if style is not None:
            if kind in ("text", "comment") or (kind == "other" and piece.startswith(_CDATA) and piece.endswith("]]>")):
                style.append((kind, piece))
                continue
            out.append(_drawn_style(style))
            style = None
        if kind == "comment" and not _CONDITIONAL.match(piece):
            if before[0] == "text" and _UNFINISHED.search(before[1]):
                piece = "<!---->"
            elif before[0] == "open" and tag_name(before[1]) in ("pre", "listing") and html[at:at + 1] in ("\n", "\r"):
                # A line break straight after <pre> is not shown; this one was.
                out.append("\n")
                continue
            else:
                continue
        elif kind == "raw" and _is_css(piece):
            m = _TAG.match(piece)
            end = piece.rfind("</")
            if m and end >= m.end():
                piece = piece[:m.end()] + strip_css_comments(piece[m.end():end]) + piece[end:]
        out.append(piece)
        before = (kind, piece)
        if kind == "open" and _is_css(piece):
            style = []
    return "".join(out + [p for _, p in style or []])
