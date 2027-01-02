"""Check a typed ✅ or ❌ against the latest readings.

A document often carries a verdict somebody typed after reading a result: "✅
every plot is watered". The result is measured again and the typed mark is not,
and nothing says so. A marker beside the mark names the requirement it speaks
for, and ``check`` compares the two each time the document is built.

## The marker

    | Every plot is watered weekly | MUST | ✅ all of them <!--verdict:GARDEN-WATER-01--> |

It is an HTML comment, so no reader sees it. It names the requirement by the
identifier the readings already carry, so there is no second name to keep in
step.

A **scope** after ``@`` narrows the readings a marker is checked against, for a
table about some of the things a requirement covers:

    | Every plot is watered weekly | MUST | ✅ <!--verdict:GARDEN-WATER-01@raised--> the raised beds are |

The caller says what each scope keeps (``check``'s ``scopes``). A scope it does
not define is reported, never read as every reading.

## What it compares, and what it leaves alone

Only a plain ✅ or ❌, the nearest one before the marker on its own line. A ⚠️,
in colour or plain, is skipped: its reader already meets a caveat there, and
which half of a split result it speaks for is in the words, not the mark.

It forbids nothing and never raises on what a document holds: a marker it
cannot check is reported as unresolved. So is a comment that is nearly one. Its
first word starts ``verdict`` (``verdictdrift`` aside), or ``verdict:`` stands
straight before something else, in its first 400 characters or so, and it is not
written as a marker: no colon or another sign for it, spaces or a line break
inside it, a capital, an identifier with anything but letters, digits, ``-`` and
``_``, an ``@`` with no scope, or no end on its line. The caller decides whether
drift stops a build.

**Anything further out is not reported.** For example: the word spelt wrong, an
opening that is not ``<!--``, or ``<!-- see the verdict: ID -->``.

**A marker shown in a code span or a code block is checked as a live one.** This
module reads lines and not Markdown, so an example of a marker needs a requirement
the readings have, or is reported.

The sentences it writes are English. ``report`` takes a heading of your own.
"""
from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Mapping
from dataclasses import dataclass

_MARKER = re.compile(r"<!--verdict:([A-Za-z0-9_-]+)(?:@([A-Za-z0-9_-]+))?-->")

#: A comment that was meant for one: it starts with the word, or has it straight
#: before something else. "The verdict: a good year" is neither, and nor is a
#: note that names this module.
_MEANT = re.compile(r"^\s*verdict(?!drift)|verdict:\S", re.IGNORECASE)
_COMMENT_MOST = 400          # how much of a comment is looked at

# ⚠ may have a second character after it, which asks for its colour. The marks
# are matched on the sign alone.
_PASS, _FAIL, _HEDGED = "✅", "❌", "⚠"
_MARKS = re.compile("[" + _PASS + _FAIL + _HEDGED + "]")

#: A reading's ``status``.
PASS = "pass"
FAIL = "fail"
NOT_MEASURED = "not-measured"

#: What a marker came to (``Event.kind``).
AGREE = "agree"
DRIFTED = "drifted"
UNRESOLVED = "unresolved"

#: Whether a scope keeps a reading.
Scope = Callable[[dict], bool]


@dataclass
class Event:
    """One marker, checked once."""
    requirement: str
    document: str
    line: int
    asserted: str            # PASS or FAIL, or "" where no mark was found
    kind: str                # AGREE, DRIFTED or UNRESOLVED
    detail: str              # what the readings say, for a person to check
    scope: str = ""          # the marker's scope, "" for every reading

    @property
    def label(self) -> str:
        """The marker's name as typed: ``ID`` or ``ID@SCOPE``."""
        return f"{self.requirement}@{self.scope}" if self.scope else self.requirement


def _judge(typed: str, requirement: str, scope: str, rows: list[dict],
           scopes: Mapping[str, Scope]) -> tuple[str, str]:
    """What one marker came to, and why, as ``(kind, detail)``."""
    if not typed:
        return UNRESOLVED, "no ✅ or ❌ found before the marker on this line"
    if scope and scope not in scopes:
        known = ", ".join("@" + s for s in scopes)
        return UNRESOLVED, f"unknown scope @{scope} — " + (
            f"the scopes are {known}" if known else "no scopes are defined")
    matching = [r for r in rows if r.get("requirement") == requirement]
    if not matching:
        return UNRESOLVED, "no reading for this requirement — check its identifier against the readings"
    if scope:
        matching = [r for r in matching if scopes[scope](r)]
        if not matching:
            return UNRESOLVED, f"no reading for this requirement in scope @{scope}"
    measured = [r.get("status") for r in matching if r.get("status") in (PASS, FAIL)]
    if not measured:
        return UNRESOLVED, ("no reading for this requirement was measured, so there is nothing to "
                            "check the mark against")
    failing = measured.count(FAIL)
    if typed == PASS and failing:
        return DRIFTED, (f"typed ✅, but {failing} of {len(measured)} reading(s) for this requirement "
                         "now fail")
    if typed == FAIL and not failing:
        return DRIFTED, (f"typed ❌, but all {len(measured)} reading(s) for this requirement now pass: "
                         "it may have been put right since")
    return AGREE, f"{len(measured)} reading(s), and the typed {typed} agrees"


def check(text: str, document: str, rows: list[dict],
          scopes: Mapping[str, Scope] | None = None) -> list[Event]:
    """Every marker in ``text``, checked against ``rows``.

    ``document`` is the name to report. A row is a dictionary with a
    ``requirement`` and a ``status`` (``PASS``, ``FAIL`` or ``NOT_MEASURED``),
    and whatever else the scopes read. A requirement passes when every reading
    of it that was measured passes. ``scopes`` maps a scope's name to a
    function that says whether it keeps a row.
    """
    events: list[Event] = []
    lines = [0, *(m.end() for m in re.finditer("\n", text))]       # where each starts
    marks = [(m.start(), m.group()) for m in _MARKS.finditer(text)]
    for start in re.finditer("<!--", text):
        at = start.start()
        line = bisect_right(lines, at)
        m = _MARKER.match(text, at)
        if not m:
            # A marker inside this comment is looked at by itself.
            held = re.split("-->|<!--", text[start.end():at + _COMMENT_MOST], maxsplit=1)[0]
            meant = _MEANT.search(held)
            if meant:
                words = held[held.rfind("\n", 0, meant.end()) + 1:].partition("\n")[0].strip()
                events.append(Event(words, document, line, "", UNRESOLVED,
                                    "not written as a marker, so nothing was checked — it is "
                                    "`<!--verdict:ID-->` or `<!--verdict:ID@SCOPE-->`, with no spaces"))
            continue
        requirement, scope = m.group(1), m.group(2) or ""
        # The nearest mark before it on the same line. The line is the bound because
        # a table row is one line: the row above has a verdict of its own.
        near = bisect_left(marks, (at,)) - 1
        mark = marks[near][1] if near >= 0 and marks[near][0] >= lines[line - 1] else ""
        if mark == _HEDGED:
            continue
        typed = {_PASS: PASS, _FAIL: FAIL}.get(mark, "")
        kind, detail = _judge(typed, requirement, scope, rows, scopes or {})
        events.append(Event(requirement, document, line, typed, kind, detail, scope))
    return events


def _as_code(words: str) -> str:
    """Words in a code span they cannot end. A marker that could not be read is
    the author's text, and the report may be made into a page."""
    return "`" + " ".join(words.replace("`", "'").split()) + "`"


def report(events: list[Event], heading: str = "Typed verdicts against the latest readings") -> str:
    """The events as a Markdown section, or ``""`` where there are none.

    Printed when everything agrees too, with the count checked: silence would
    read the same as a check that never ran.
    """
    if not events:
        return ""
    drifted = [e for e in events if e.kind == DRIFTED]
    unresolved = [e for e in events if e.kind == UNRESOLVED]
    agree = len(events) - len(drifted) - len(unresolved)
    lines = [f"## {heading}", "",
             f"**{len(events)} marker(s) checked · {agree} agree · {len(drifted)} drifted · "
             f"{len(unresolved)} unresolved.**", ""]
    lines += [f"{sign} {_as_code(f'{e.document}:{e.line}')} — {_as_code(e.label)}: {e.detail}"
              for sign, group in (("🛑", drifted), ("⚠️", unresolved)) for e in group]
    return "\n".join(lines) + "\n"
