"""One reading of a document's lines, shared by the modules that need it.

What a comment is, what a code span is and what a fence holds depend on each
other: a fence shown inside a comment opens nothing, and a comment shown inside
a code block is that block's text. ``read`` settles all three in one pass, in
time that grows with the document's length and no faster.

* A **fence** is a line that starts with three backticks, or more, once its
  comments and outer spaces are gone. The next such line closes it, whatever
  follows its marks. In a fence whose body is literal, a comment before those
  marks is taken out only if it also ends on their line. Where another backtick
  follows the marks on their line, they open nothing: "```make``` builds it" is
  words. Tildes open nothing.
* A **code span** opens and closes with the same number of backticks, on one
  line.
* A **comment** runs from ``<!--`` to the next ``-->``, over as many lines as it
  takes. In a code span, and in a fence whose body is literal, it is text.

A code span that wraps onto another line prints as code all the same, so a
comment's mark in one was shown to the reader and not meant. Nothing here can tell
it from a note beside a backtick that stands alone, and a wrong guess would lose
words or print a note. So each of these is a stray mark (``Source.stray``):

* a comment that runs on past its line, where a run of backticks before it in the
  same paragraph has no other to close it;
* a comment that ends on its line with words after it, in a code span that wraps, or
  across either end of one. At the end of a line it is a note, as editors and
  checkers leave there, and is taken out;
* a comment that took a fence's marks apart, which would come together without it;
* a comment over several lines whose end stands in a code span: on its own line, or
  seen the same way, where a backtick inside the comment is open there and one after
  it closes it.
"""
from __future__ import annotations

import re
from collections.abc import Container, Mapping
from dataclasses import dataclass, field

MARKS = "```"
#: The mark some editors put at the start of a file. It is no part of the text.
BYTE_ORDER_MARK = "\ufeff"

_PIECE = re.compile(r"`+|<!--|-->")
#: The spaces at the start of a line, and the comments there that end on it.
_LEADING = re.compile(r"\s*(?:<!--(?:(?!-->).)*-->\s*)*")
_SPACES = re.compile(r"\s*")
_COMMENT = re.compile(r"<!--.*?-->")
_ITEM = re.compile(r"[-*] |\d+\.\s")


@dataclass
class Line:
    """A line as it reads once its comments are gone."""
    text: str
    number: int              # the line of the source it stands on, from 1
    fence: str | None        # the info string of the fence it is in, or None
    marks: bool = False      # whether it opens or closes that fence


@dataclass
class Source:
    lines: list[Line] = field(default_factory=list)
    #: Every comment and code span, a line at a time: (line, from, to).
    comments: list[tuple[int, int, int]] = field(default_factory=list)
    spans: list[tuple[int, int, int]] = field(default_factory=list)
    #: The code spans that wrap, in the same way. One may meet a span above, where a
    #: line has backticks that pair both ways.
    wrapped: list[tuple[int, int, int]] = field(default_factory=list)
    #: The first ``<!--`` that is no comment's, or ``-->`` that closes nothing: its
    #: line's number, the line, and whether a code span that wraps is why.
    stray: tuple[int, str, bool] | None = None


def info_of(line: str) -> str:
    """A fence line's info string, in lower case."""
    return line.strip()[len(MARKS):].strip().lower()


def blank(line: str, places: list[tuple[int, int]], hide: Mapping[int, int] | None = None) -> str:
    """The line with the characters at each ``(from, to)`` as spaces, or as
    ``hide`` translates them. The places are in order and do not meet."""
    out, at = [], 0
    for a, b in places:
        out += [line[at:a], " " * (b - a) if hide is None else line[a:b].translate(hide)]
        at = b
    return "".join(out) + line[at:]


def by_line(places: list[tuple[int, int, int]]) -> dict[int, list[tuple[int, int]]]:
    """Places as ``Source`` holds them, by the line they are on, in order."""
    out: dict[int, list[tuple[int, int]]] = {}
    for n, a, b in sorted(places):
        out.setdefault(n, []).append((a, b))
    return out


def _joined_to_a_mark(kept: str, joins: list[int]) -> bool:
    """Whether taking a comment out of a line put a mark of one together there."""
    return any(at < j < at + len(mark) for j in joins for mark in ("<!--", "-->")
               if (at := kept.find(mark, max(0, j - len(mark) + 1), j + len(mark) - 1)) >= 0)


def _closers(pieces: list[re.Match[str]]) -> dict[int, int]:
    """Where the code span that opens at each run of backticks would end."""
    ends: dict[int, int] = {}
    following: dict[int, int] = {}
    for m in reversed(pieces):
        if m.group().startswith("`"):
            size = len(m.group())
            if size in following:
                ends[m.start()] = following[size]
            following[size] = m.end()
    return ends


def is_table_row(line: str) -> bool:
    """Whether a line, its outer spaces gone, is a row of a Markdown table.

    By its shape, a pipe at each end: a sentence that holds a pipe is not one.
    """
    return line.startswith("|") and line.endswith("|") and line.count("|") >= 2


class _Paragraph:
    """The runs of backticks of the paragraph in hand that nothing has closed yet.

    Each may have opened a code span that wraps, or may stand alone. The next run
    of its size closes it, and with it whatever opened inside.
    """

    def __init__(self, out: Source) -> None:
        self.out = out
        self.open: dict[int, tuple[int, int, int]] = {}      # size: line, column, when
        self.now = self.taken = 0       # a count of what has happened, and when a comment last went
        self.taken_on = 0               # its line
        self.quote = self.over = False  # in a quotation; whether the line before was a block by itself

    def line(self, line: str) -> None:
        """A line begins: forget the paragraph before, if it is over. ``line`` is
        without its comments and outer spaces. What starts a block is what
        ``authored`` starts one at."""
        alone = line.startswith("#") or is_table_row(line) or (len(line) >= 3 and set(line) == {"-"})
        quote = line.startswith(">")
        if self.over or alone or _ITEM.match(line) or (quote and not self.quote):
            self.open.clear()
            self.quote = False
        self.quote, self.over = self.quote or quote, alone

    def end(self) -> None:
        self.open.clear()
        self.quote = self.over = False

    def run(self, size: int, n: int, start: int, lines: list[str]) -> int:
        """A run of backticks at ``start`` of line ``n``. Gives the line of a comment
        taken out of the code span it closes, or 0."""
        self.now += 1
        if size not in self.open:
            self.open[size] = (n, start, self.now)
            return 0
        opened = self.open.popitem()
        while opened[0] != size:
            opened = self.open.popitem()
        first, at, when = opened[1]
        if first < n:
            self.out.wrapped += [(k + 1, at if k == first else 0, start + size if k == n else len(lines[k]))
                                 for k in range(first, n + 1)]
        return self.taken_on if self.taken > when else 0

    def took(self, line: int) -> None:
        self.now += 1
        self.taken, self.taken_on = self.now, line

    def text(self, n: int, at: int, end: int, lines: list[str]) -> None:
        """Read part of a line of a comment that runs over several."""
        words = lines[n][at:end].strip()
        if words.startswith(MARKS) or not lines[n].strip():
            return self.end()
        if at == 0 and words:
            self.line(words)
        for m in re.finditer("`+", lines[n][at:end]):
            self.run(len(m.group()), n, at + m.start(), lines)

    def took_over_lines(self, line: int, inside: _Paragraph) -> None:
        """A comment that began on ``line`` ended, with words after it. A backtick still
        open inside it may have a partner after it."""
        self.open.update(inside.open)
        self.now = max(self.now, inside.now)
        self.took(line)


def _shape(source: str, at: int) -> str:
    """What is left of a line from ``at`` once the comments that end on it go."""
    last = source.rfind("-->") + 3
    return (_COMMENT.sub("", source[at:last]) + source[max(at, last):] if last > 2 else source[at:]).strip()


def _in_a_span(source: str, at: int) -> bool:
    """Whether the mark at ``at`` stands in a code span, its line read by itself."""
    pieces = [m for m in _PIECE.finditer(source) if m.group()[0] == "`"]
    ends, done = _closers(pieces), 0
    for m in pieces:
        if m.start() > at:
            break
        if m.start() >= done and m.start() in ends:
            done = ends[m.start()]
    return at < done


def _opens(source: str, at: int) -> bool:
    """Whether the run of backticks at ``at``, which starts a line, opens a fence: no
    other follows it but in a comment. One that runs on past the line and holds the
    marks again is more likely the words of a code span."""
    while source.startswith("`", at):
        at += 1
    words, _, comment = _shape(source, at).partition("<!--")
    return "`" not in words and MARKS not in comment


def read(text: str, into: Container[str] = (), comments: bool = True) -> Source:
    """The document's lines, with what they hold and what fence they are in.

    ``into`` names the fences whose bodies are part of the document, so that
    comments and code spans are looked for there too. Any other fence's body is
    literal. With ``comments=False`` the marks of a comment are ordinary text.
    """
    out = Source()
    sources = text.split("\n")
    if sources[0].startswith(BYTE_ORDER_MARK):
        sources[0] = " " + sources[0][1:]      # a space, so that columns hold
    last_close = max((n for n, s in enumerate(sources) if "-->" in s), default=-1)
    fence: str | None = None
    held: list[str] = []     # the line being put together, in pieces
    size = started = 0       # its length so far, and the line it starts on
    bare = True              # whether it is nothing but spaces so far
    joins: list[int] = []    # where in it a comment was taken out
    fenced = False           # whether it starts with a fence's marks as they were typed
    in_comment = 0           # the line a comment that is still open began on
    leading = _LEADING if comments else _SPACES
    paragraph = _Paragraph(out)
    inside = _Paragraph(Source())       # the same for the comment's own text

    def keep(piece: str) -> None:
        nonlocal size, bare
        held.append(piece)
        size += len(piece)
        bare = bare and not piece.strip()

    def stray(number: int, wraps: bool = False) -> None:
        if out.stray is None:
            out.stray = (number, sources[number - 1].strip(), wraps)

    for n, source in enumerate(sources):
        at = 0
        if in_comment:
            end = source.find("-->")
            out.comments.append((n + 1, 0, len(source) if end < 0 else end + 3))
            inside.text(n, 0, len(source) if end < 0 else end, sources)
            if end < 0:
                continue
            if _in_a_span(source, end):
                stray(in_comment, True)
            if source[end + 3:].strip():
                paragraph.took_over_lines(in_comment, inside)
            in_comment, at = 0, end + 3
            if bare:
                started = n + 1
        else:
            held, size, started, bare, joins, fenced = [], 0, n + 1, True, [], False
        begins = leading.match(source, at)
        opening = begins.end() if bare and begins and source.startswith(MARKS, begins.end()) else -1
        if opening >= 0 and fence is None and not _opens(source, opening):
            opening = -1
        fenced = fenced or opening >= 0
        if fence is not None and fence not in into and opening < 0:
            keep(source[at:])
        else:
            if opening >= 0 or not source.strip():
                paragraph.end()
            elif bare:
                paragraph.line(_shape(source, at) if comments else source.strip())
            pieces = [m for m in _PIECE.finditer(source, at) if comments or m.group()[0] == "`"]
            closes = source.rfind("-->")
            words_end = len(source.rstrip())
            ends = _closers(pieces)
            done = at        # how far the line is dealt with
            dropped = False  # whether what was dealt with last is a comment
            loose = False    # whether a run of backticks before here opened no span
            for m in pieces:
                ticks = len(m.group()) if m.group()[0] == "`" else 0
                if m.start() < done and dropped:
                    if ticks in paragraph.open:
                        stray(n + 1, True)      # the span before it closes inside it
                    continue
                if ticks and m.start() != opening:
                    shown = paragraph.run(ticks, n, m.start(), sources)
                    if shown:
                        stray(shown, True)
                if m.start() < done or m.start() == opening:
                    continue
                if m.group() == "-->":
                    stray(n + 1)
                elif m.group() == "<!--":
                    end = source.find("-->", m.end()) if closes >= m.end() else -1
                    wraps = loose or bool(paragraph.open)
                    if end < 0 and (n >= last_close or wraps):
                        stray(n + 1, wraps)
                        continue
                    keep(source[done:m.start()])
                    joins.append(size)
                    done, dropped = len(source) if end < 0 else end + 3, True
                    out.comments.append((n + 1, m.start(), done))
                    if done < words_end:
                        paragraph.took(n + 1)
                    if end < 0:
                        in_comment, inside = n + 1, _Paragraph(Source())
                        inside.text(n, m.end(), len(source), sources)
                        break
                elif m.start() in ends:
                    keep(source[done:ends[m.start()]])
                    done, dropped = ends[m.start()], False
                    out.spans.append((n + 1, m.start(), done))
                else:
                    loose = True
            keep(source[done:])
            if in_comment:
                continue
        kept = "".join(held)
        if joins and _joined_to_a_mark(kept, joins):
            stray(n + 1)
        marks = kept.strip().startswith(MARKS)
        if marks and not fenced:
            if joins:
                stray(n + 1)
            marks = fence is not None
        if marks and fence is None:
            fence = info_of(kept)
            out.lines.append(Line(kept, started, fence, True))
        else:
            out.lines.append(Line(kept, started, fence, marks))
            if marks:
                fence = None
    return out
