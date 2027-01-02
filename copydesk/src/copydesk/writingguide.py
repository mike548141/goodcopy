"""Find the phrases a writing guide says to replace.

A house writing guide often holds a table of plainer words: "prior
to: before". Kept by care, it holds only as long as every author has read
it. This module reads such a table from YAML and lists each phrase from it that
a document uses, with the line and the guide's own words.

## The table

    substitutions:
    - guide: 'prior to: before'           # the guide's own line
      section: Plain words                # where in the guide it stands
      use: [before]                       # what it says to write
      match: [prior to]                   # the phrases to look for
    exempt:                               # optional
    - phrase: the harvest
      reason: a noun; the guide's "pick" is a verb

``match`` is written out, endings included ("irrigate", "irrigates",
"irrigated"), so what is checked can be read in the table. A phrase matches
whatever its case, on whole words, across a line break, and whether an accent or a
macron is typed as one character with its letter or as one of its own.

## What it does not check

Anything else in the guide. Passive voice, sentence length, contractions and
the rest are not looked at, and a clean result says nothing about them. Passive
voice in particular needs a reader: a pattern for "was … by" stops at correct
sentences and misses most passives.

## What is not the author's own prose, and is skipped

* fenced code and inline code, but for the fences named in ``prose_fences``,
  whose bodies a reader meets as prose. What is a fence is settled the way
  ``authored`` settles it, so what that prints as prose is checked here;
* HTML comments;
* quotations: ``"…"`` or ``“…”`` within a paragraph, ``'…'`` or ``‘…’`` within
  a line, up to 1,000 characters. Those are somebody else's words;
* the addresses of links and images.

## The two ways out

An ``exempt`` phrase in the table is for a use that recurs, where a word stands
in a sense the guide's replacement does not carry. For a single line, put
``guidescan:allow: <reason>`` on it, in an HTML comment. Each needs its reason,
which is what lets the next author judge it.
"""
from __future__ import annotations

import re
import unicodedata
from bisect import bisect_right
from collections.abc import Container, Iterable
from dataclasses import dataclass
from pathlib import Path

import yaml

from . import _source

ALLOW_MARKER = "guidescan:allow"

#: The fences read as prose when the caller names none: the two directives of
#: ``authored`` whose bodies are sentences and tables. A caller with prose in
#: directives of its own passes a wider set.
PROSE_FENCES = frozenset({"fold", "register"})

_ALLOWED = re.compile(re.escape(ALLOW_MARKER) + r":(.*?)(?:-->|$)")

#: What else is not the author's own prose, once code and comments are gone, in
#: the order it is blanked. Each has a length it stops at, so that a line of
#: marks nothing closes is not read again from every one.
_NOT_PROSE = (
    re.compile(r"\]\([^)\n]{0,2000}\)"),
    # Double quotation marks, straight or curly, never across a blank line.
    re.compile(r"\"(?:[^\"\n]|\n(?![ \t]*\n)){0,1000}?\"|“(?:[^”\n]|\n(?![ \t]*\n)){0,1000}?”"),
    # Single ones open where no word runs into them, close where none follows
    # and stay on one line, so the apostrophe in "didn't" ends nothing. The one
    # in "the growers' plots" does end a quotation early, and the rest of it is
    # then checked: too much is reported, never too little.
    re.compile(r"(?<![\w'’])'(?=\S)(?:[^'\n]|'(?=\w)){0,1000}?(?<=\S)'(?!\w)"
               r"|(?<![\w‘’])‘(?=\S)(?:[^’\n]|’(?=\w)){0,1000}?(?<=\S)’(?!\w)"),
)


class TableError(ValueError):
    """The table is not one this module can use. It is never a clean result."""


@dataclass(frozen=True)
class Substitution:
    guide: str               # the guide's own line
    section: str             # where in the guide it stands
    use: tuple[str, ...]     # what the guide says to write
    match: tuple[str, ...]   # the phrases looked for
    pattern: re.Pattern[str]


@dataclass(frozen=True)
class Table:
    substitutions: tuple[Substitution, ...]
    exempt: re.Pattern[str] | None


@dataclass(frozen=True)
class Hit:
    line: int
    found: str
    substitution: Substitution

    def describe(self, path: str) -> str:
        sub = self.substitution
        return (f"{path}:{self.line} — {self.found!r}: the guide says use {' / '.join(sub.use)!r} "
                f"({sub.section}: {sub.guide!r})")


def _any_of(phrases: Iterable[str]) -> re.Pattern[str]:
    """A pattern for any of the phrases, the longest first."""
    each = []
    for phrase in sorted({unicodedata.normalize("NFC", p) for p in phrases}, key=len, reverse=True):
        words = phrase.split()
        if not words:
            raise TableError("an empty match phrase")
        each.append(r"\s+".join(re.escape(w) for w in words))
    return re.compile(r"(?<![\w-])(?:" + "|".join(each) + r")(?![\w-])", re.IGNORECASE)


def load_table(path: Path) -> Table:
    """The table in a YAML file, or ``TableError`` naming what is wrong in it.

    A file that is not there raises what reading it raises.
    """
    text = path.read_text(encoding="utf-8")
    try:
        loaded = yaml.safe_load(text) or {}
    except yaml.YAMLError as exc:
        raise TableError(f"{path}: not YAML that can be read: {exc}") from exc
    rows = loaded.get("substitutions") if isinstance(loaded, dict) else None
    if not isinstance(rows, list) or not rows:
        raise TableError(f"{path}: no `substitutions:` list")
    subs: list[Substitution] = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise TableError(f"{path}: entry {i} is not a mapping")
        try:
            guide, section = str(row["guide"]), str(row["section"])
            if isinstance(row["use"], str) or isinstance(row["match"], str):
                raise TableError(f"{path}: entry {i} ({guide!r}): `use` and `match` are lists, in [ ]")
            # An unquoted `no`, `on` or `null` is not read as the word.
            odd = next((v for v in (row["guide"], row["section"], *row["use"], *row["match"])
                        if v is None or isinstance(v, bool)), "")
            if odd != "":
                raise TableError(f"{path}: entry {i} ({guide!r}): YAML reads a word of it as {odd}, not as the "
                                 "word. Put it in quotation marks")
            use, match = (tuple(str(v) for v in row[k]) for k in ("use", "match"))
        except (KeyError, TypeError) as exc:
            raise TableError(f"{path}: entry {i} lacks guide/section/use/match") from exc
        if not match or not use:
            raise TableError(f"{path}: entry {i} ({guide!r}) has an empty use or match")
        subs.append(Substitution(guide, section, use, match, _any_of(match)))
    exempt = []
    let_off = loaded.get("exempt") or []
    if not isinstance(let_off, list):
        raise TableError(f"{path}: `exempt:` is not a list")
    for i, row in enumerate(let_off):
        if not isinstance(row, dict) or not all(str(row.get(k) or "").strip() for k in ("phrase", "reason")):
            raise TableError(f"{path}: exempt entry {i} needs a phrase and a reason")
        exempt.append(str(row["phrase"]))
    return Table(tuple(subs), _any_of(exempt) if exempt else None)


def _blank(m: re.Match[str]) -> str:
    """A match as spaces, its line breaks kept, so line numbers stay true."""
    return re.sub(r"[^\n]", " ", m.group(0))


def mask(text: str, prose_fences: Container[str] = PROSE_FENCES) -> str:
    """The text with everything but the author's own prose blanked out."""
    lines = text.split("\n")
    source = _source.read(text, prose_fences)
    for n, places in _source.by_line(source.comments + source.spans).items():
        lines[n - 1] = _source.blank(lines[n - 1], places)
    for line in source.lines:
        if line.marks or (line.fence is not None and line.fence not in prose_fences):
            lines[line.number - 1] = " " * len(lines[line.number - 1])
    out = "\n".join(lines)
    for pattern in _NOT_PROSE:
        out = pattern.sub(_blank, out)
    return out


def allowed_lines(text: str) -> dict[int, str]:
    """Each line that carries ``guidescan:allow:`` with a reason, and the reason."""
    found = ((n, _ALLOWED.search(line)) for n, line in enumerate(text.split("\n"), 1))
    return {n: m.group(1).strip() for n, m in found if m and m.group(1).strip()}


def unreasoned_markers(text: str) -> list[int]:
    """The lines that carry the marker and give no reason: they allow nothing."""
    allowed = allowed_lines(text)
    return [n for n, line in enumerate(text.split("\n"), 1) if ALLOW_MARKER in line and n not in allowed]


def scan(text: str, table: Table, prose_fences: Container[str] = PROSE_FENCES) -> list[Hit]:
    """Every phrase of the table in the author's own prose, in line order."""
    prose = unicodedata.normalize("NFC", mask(text, prose_fences))
    if table.exempt is not None:
        prose = table.exempt.sub(_blank, prose)
    allowed = allowed_lines(text)
    starts = [0, *(m.end() for m in re.finditer("\n", prose))]
    hits: list[Hit] = []
    for sub in table.substitutions:
        for m in sub.pattern.finditer(prose):
            first = bisect_right(starts, m.start())
            last = first + m.group(0).count("\n")
            if not any(n in allowed for n in range(first, last + 1)):
                hits.append(Hit(first, " ".join(m.group(0).split()), sub))
    return sorted(hits, key=lambda h: (h.line, h.found))
