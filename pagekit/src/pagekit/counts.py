"""Charts of counts, crosstabs and tables a reader can filter, for a page's content.

Each function takes a tree (what a JSON file holds) and the path of the value to
draw in it, and returns HTML:

- `stacked_bar`, `ranked_bars`, `unit_chart` and `strip_bar` draw *parts*:
  ``{key: count}``, or ``{key: {"count", "label"}}``;
- `crosstab` draws a table of counts by two things;
- `filter_table` draws rows, with a list for each thing to filter them by.

**A count is what the data says or it is unknown.** Zero is written as 0 and
has no bar. A count that is null, or left out, is written as unknown, has no bar, and
is in no total and no share. So data that leaves out what there was none of has to
be given its zeros. A share under 1% is never written 0%, nor one short of the
whole 100%, and one worked out without the unknowns says so. Counts are written in
full, never rounded. A count that is negative, not finite or not a number is
refused, and so is a key or a label given twice, a key a scale does not have, a
field these functions do not know beside a count, and a path that leads nowhere
(`ChartError`, which names it).

**A total is written only where it counts something.** `ranked_bars` and
`unit_chart` write one, and shares of it, when told that the parts make up a whole,
and `crosstab` when told which of its sums do. A stacked bar is a picture of a whole,
so to draw one (`stacked_bar`, `strip_bar`) is to say that the parts make one.

Every number is on the page as text, in a table or a list, and the drawing beside
it is hidden from a screen reader. Nothing rests on colour: a part of a bar has a
number and a pattern as well. No script is needed for any of it. Filtering and
sorting `filter_table` is the kit's ``filter-table`` feature; without scripting,
and on paper, every row shows.

The styles are ``counts.css``. All text given here is escaped.
"""
from __future__ import annotations

import html as _html
import json
import math
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any


class ChartError(ValueError):
    """Data, a scale or a setting that cannot be drawn as it is; the message names it."""


#: The words these pieces write themselves. A caller can replace any with
#: ``words=``, keeping the fields in braces.
COUNT_WORDS: dict[str, str] = {
    "unknown": "unknown",
    "none": "none",                    # an empty list in a table's cell
    "blank": "blank",                  # read out for a cell whose text is empty
    "yes": "yes",
    "no": "no",
    "part": "Part",
    "count": "Count",
    "share": "Share",
    "share_known": "Share of the known",
    "of_known": "{share} of the known",
    "total": "Total",
    "at_least": "at least {n}",
    "in_bar": "In the bar",
    "not_drawn": "not drawn",
    "left_out": "Not known, so not in the total or the shares: {parts}.",
    "all_zero": "Nothing to draw: every count is 0.",
    "none_known": "Nothing to draw: no count above 0 is known.",
    "one_mark": "One mark stands for one.",
    "no_rows": "No rows.",
    "rows_all": "Rows shown: all {n}",
    "rows_some": "Rows shown: {shown} of {n}",
    "search": "Search these rows",
    "any": "All",
    "clear": "Show every row",
}

#: Words that say what a value is, so each has to be a word, and no two the same.
_STATES = ("unknown", "none", "blank", "yes", "no")

#: The most marks `unit_chart` draws. Past it nobody counts them.
UNIT_LIMIT = 1000

#: The longest number written in full.
_DIGITS = 1000

_FIELDS = re.compile(r"\{(\w+)\}")
_IDENT = re.compile(r"[A-Za-z][\w-]*", re.A)
#: How many patterns and steps of colour counts.css has. They differ, so a part
#: repeats another's look only after both have run out together.
_PATTERNS, _STEPS = 5, 4


def _e(value: object) -> str:
    return _html.escape(str(value), quote=True)


def _show(value: object) -> str:
    """A value as a message quotes it, cut short when it is long."""
    text = str(value) if isinstance(value, Decimal) else repr(value)
    return text if len(text) <= 60 else text[:57] + "..."


def _words(given: Mapping[str, str] | None, own: Mapping[str, str] = COUNT_WORDS) -> dict[str, str]:
    for name, text in (given or {}).items():
        if name not in own:
            raise ChartError(f"there is no word named {name!r}; the words are {', '.join(own)}")
        if not isinstance(text, str):
            raise ChartError(f"the word {name!r} must be text")
        if set(_FIELDS.findall(text)) != set(_FIELDS.findall(own[name])):
            raise ChartError(f"the word {name!r} must hold the same fields as {own[name]!r}")
        # "at least" lost, or "0" for unknown, would turn what is not known into a count.
        if not any(c.isalpha() for c in _FIELDS.sub("", text)):
            raise ChartError(f"the word {name!r} must have a letter in it, not {text!r}")
    said = {**own, **(given or {})}
    _once((said[name].strip().casefold() for name in _STATES if name in said), f"in the words for {', '.join(_STATES)}, the word")
    return said


# ── reading the data ─────────────────────────────────────────────────────────

def read_tree(source: str | Path) -> Any:
    """The tree a JSON file holds, for the functions here.

    `json.load` keeps the last of two keys of one name, reads ``NaN`` as a number,
    and rounds a long decimal (``1e-400`` becomes 0). This refuses the first two and
    reads a number with a point or an exponent as a `decimal.Decimal`, exactly as it is written."""
    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key, value in items:
            if key in out:
                raise ChartError(f"{source}: the key {key!r} is given twice in one object")
            out[key] = value
        return out

    def constant(name: str) -> Any:
        raise ChartError(f"{source}: holds {name}, which is not a number")
    try:
        return json.loads(Path(source).read_text(encoding="utf-8"), object_pairs_hook=pairs,
                          parse_constant=constant, parse_float=Decimal)
    except ChartError:
        raise
    except ValueError as exc:
        raise ChartError(f"{source}: is not JSON: {exc}") from exc


def value_at(tree: Any, path: str | Sequence[str] = "") -> Any:
    """What ``tree`` holds at ``path``: keys joined by dots, a number being a
    place in a list (``"garden.beds.0.sown"``). A key with a dot in it needs the
    path as a list of keys. An empty path is the whole tree."""
    steps = [str(s) for s in (path.split(".") if isinstance(path, str) else path)] if path else []
    node, walked = tree, ""
    for step in steps:
        held: list[str]
        if isinstance(node, Mapping):
            named = _keyed(node, walked or "the top")
            if step in named:
                node, walked = named[step], f"{walked}.{step}" if walked else step
                continue
            held = list(named)
        elif isinstance(node, (list, tuple)):
            if step.isascii() and step.isdigit() and int(step) < len(node):
                node, walked = node[int(step)], f"{walked}.{step}" if walked else step
                continue
            held = [f"places 0 to {len(node) - 1}"] if node else []
        else:
            held = []
        has = f"it has {', '.join(held[:8])}{' and more' if len(held) > 8 else ''}" if held else "it holds nothing by name"
        raise ChartError(f"the path {'.'.join(steps)!r} leads nowhere: there is no {step!r} "
                         f"{f'in {walked!r}' if walked else 'at the top'} ({has})")
    return node


def _key(key: object, where: str) -> str:
    if isinstance(key, bool) or not isinstance(key, (str, int)):
        raise ChartError(f"{where}: a key must be text, not {_show(key)}")
    return str(key)


def _keyed(node: Mapping[Any, Any], where: str) -> dict[str, Any]:
    """An object by its keys as text; ``1`` and ``"1"`` are one key given twice."""
    out: dict[str, Any] = {}
    for raw, value in node.items():
        key = _key(raw, where)
        if key in out:
            raise ChartError(f"{where}: the key {key!r} is given twice")
        out[key] = value
    return out


def _path(path: str | Sequence[str]) -> str:
    return (path if isinstance(path, str) else ".".join(map(str, path))) or "the data"


def _text(value: object, what: str) -> str:
    """Text the data gives as a name. A number is taken as its digits."""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ChartError(f"{what} must be text, not {_show(value)}")
    return str(value)


#: Characters that show nothing and change nothing beside them: the soft hyphen, the
#: zero-width space, the marks of direction, the word joiner and the byte order mark. The
#: joiners U+200C and U+200D are not here, nor are tags: they change how letters, emoji
#: and flags are drawn, so names that differ in one look different.
_UNSEEN = dict.fromkeys((0xAD, 0x200B, 0x200E, 0x200F, 0x061C, 0x2060, 0xFEFF))


def _seen(text: str) -> str:
    """Text as a reader sees it: without `_UNSEEN`, spaces run together, and a macron in
    its one-character form."""
    return " ".join(unicodedata.normalize("NFC", text.translate(_UNSEEN)).split())


def _blank(text: str) -> bool:
    """Whether text shows nothing: a joiner with nothing to join does not either."""
    return not _seen(text).strip(" \u200c\u200d")


def _once(names: Iterable[str], what: str) -> None:
    seen: set[str] = set()
    for name in names:
        if _seen(name) in seen:
            raise ChartError(f"{what} {name!r} is given twice")
        seen.add(_seen(name))


def _number(value: object, what: str) -> Fraction:
    """A number as the exact decimal it was written as, so that sums are exact too."""
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ChartError(f"{what} is {_show(value)}, which is not a number")
    exact = Decimal(repr(value)) if isinstance(value, float) else value
    if isinstance(exact, Decimal):
        if not exact.is_finite():
            raise ChartError(f"{what} is {value}, which is not a finite number")
        if not exact:
            return Fraction(0)
        size = max(abs(int(exact.as_tuple().exponent)), abs(exact.adjusted()))
    else:
        size = exact.bit_length() * 3 // 10   # bits to digits
    if size > _DIGITS:
        raise ChartError(f"{what} is a number too long to write in full (the most is {_DIGITS:,} digits)")
    return Fraction(exact)


def _count(value: object, what: str) -> Fraction | None:
    """A count, or ``None`` for one that is not known."""
    if value is None:
        return None
    n = _number(value, what)
    if n < 0:
        raise ChartError(f"{what} is {_say(n)}, and a count cannot be under 0")
    return n


def _say(n: Fraction, comma: str = ",") -> str:
    """A number in full: no rounding, so nothing above 0 is ever written as 0."""
    places = 0
    while (n * 10 ** places).denominator != 1:
        places += 1
    whole, rest = divmod(abs(int(n * 10 ** places)), 10 ** places)
    return ("-" if n < 0 else "") + f"{whole:,}".replace(",", comma) + (f".{rest:0{places}d}" if places else "")


def _share(n: Fraction, total: Fraction) -> str:
    """``n`` of ``total`` in whole hundredths, saying 0% and 100% only of none and all."""
    if not total:
        return "–"
    near = math.floor(n * 100 / total + Fraction(1, 2))
    if near == 0 and n:
        return "&lt;1%"
    if near == 100 and n < total:
        return "&gt;99%"
    return f"{near}%"


# ── scales ───────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _Step:
    place: int
    label: str
    light: str
    dark: str


def _scale(entries: Sequence[Mapping[str, Any]] | None) -> dict[str, _Step] | None:
    """A scale by key, each colour moved just far enough to be seen on the page."""
    from . import DARK_BG, LIGHT_BG, reach
    if entries is None:
        return None
    if isinstance(entries, (str, Mapping)) or not isinstance(entries, Sequence) or not entries:
        raise ChartError("a scale is a list, in order, of {\"key\", \"label\", \"colour\"}")
    out: dict[str, _Step] = {}
    for place, entry in enumerate(entries):
        if not isinstance(entry, Mapping) or entry.get("key") is None:
            raise ChartError(f"entry {place + 1} of the scale has no key")
        key = _key(entry["key"], "the scale")
        if key in out:
            raise ChartError(f"the scale's key {key!r} is given twice")
        colour = entry.get("colour")
        pair = [colour, colour] if isinstance(colour, str) else colour
        if not isinstance(pair, (list, tuple)) or len(pair) != 2 or not all(isinstance(c, str) for c in pair):
            raise ChartError(f"the scale's {key!r} needs a colour, or a list of two: one for light and one for dark")
        try:
            light, dark = reach(pair[0], LIGHT_BG, 3.0), reach(pair[1], DARK_BG, 3.0)
        except ValueError as exc:
            raise ChartError(f"the scale's {key!r}: {exc}") from exc
        for other, step in out.items():
            if light.lower() == step.light.lower() or dark.lower() == step.dark.lower():
                raise ChartError(f"the scale's {key!r} and {other!r} come out as one colour on the page")
        label = entry.get("label")
        out[key] = _Step(place, key if label in (None, "") else _text(label, f"the scale's label for {key!r}"), light, dark)
    _once((s.label for s in out.values()), "the scale's label")
    return out


def _look(place: int, step: _Step | None) -> str:
    """The class and style of something filled: a scale's colour, or else a step
    of the brand's. The pattern goes with the place, so it is the same wherever
    the same scale is used."""
    pattern = f"pk-ch-fill pk-ch-p{place % _PATTERNS}"
    if step is None:
        return f'class="@ {pattern} pk-ch-s{place % _STEPS}"'
    return f'class="@ {pattern}" style="--pk-ch-l:{step.light};--pk-ch-d:{step.dark}"'


def _filled(cls: str, look: str, inner: str = "", style: str = "") -> str:
    look = look.replace("@", cls, 1)
    if style:
        look = f'{look[:-1]};{style}"' if " style=" in look else f'{look} style="{style}"'
    return f"<span {look}>{inner}</span>"


def _swatch(look: str) -> str:
    return _filled("pk-ch-sw", look.replace('class="', 'aria-hidden="true" class="', 1))


# ── parts ────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _Part:
    key: str
    label: str
    count: Fraction | None
    look: str


def _parts(tree: Any, path: str | Sequence[str], scale: dict[str, _Step] | None,
           order: Sequence[str] | None) -> list[_Part]:
    where = _path(path)
    node = value_at(tree, path)
    if not isinstance(node, Mapping):
        raise ChartError(f"{where}: parts are an object of {{key: count}}, not {_show(node)}")
    if not node:
        raise ChartError(f"{where}: there are no parts to draw")
    given: dict[str, tuple[str | None, Fraction | None]] = {}
    for key, value in _keyed(node, where).items():
        label = None
        if isinstance(value, Mapping):
            if other := [str(k) for k in value if k not in ("count", "label")]:
                raise ChartError(f"{where}: {key!r} holds {', '.join(other)}, and a part holds only a count and a label")
            if value.get("label") not in (None, ""):
                label = _text(value["label"], f"{where}: the label of {key!r}")
            value = value.get("count")
        given[key] = (label, _count(value, f"{where}: the count of {key!r}"))
    if scale is None:
        parts = [_Part(key, label or key, n, _look(i, None)) for i, (key, (label, n)) in enumerate(given.items())]
    else:
        for key in given:
            _in_scale(key, scale, where)
        # A part the scale has and the data does not is one whose count nobody gave.
        parts = [_Part(key, step.label, given.get(key, (None, None))[1], _look(step.place, step)) for key, step in scale.items()]
    _once((p.label for p in parts), f"{where}: the label")
    if order is not None:
        by_key = {p.key: p for p in parts}
        wanted = [str(k) for k in order]
        _once(wanted, "in the order, the key")
        if set(wanted) != set(by_key):
            odd = sorted(set(wanted) ^ set(by_key))
            raise ChartError(f"{where}: the order must name every part once; it differs on {', '.join(map(repr, odd))}")
        parts = [by_key[k] for k in wanted]
    return parts


def _in_scale(key: str, scale: Mapping[str, _Step], where: str) -> _Step:
    if key not in scale:
        raise ChartError(f"{where}: {key!r} is not in the scale, which has {', '.join(scale)}")
    return scale[key]


@dataclass(frozen=True)
class _Sum:
    """A sum of counts, some of which may not be known."""
    known: Fraction
    whole: bool

    def text(self, words: Mapping[str, str]) -> str:
        if self.whole:
            return _e(_say(self.known))
        return _e(words["at_least"].replace("{n}", _say(self.known)) if self.known else words["unknown"])


def _sum(counts: Iterable[Fraction | None]) -> _Sum:
    every = list(counts)
    return _Sum(sum((n for n in every if n is not None), Fraction(0)), None not in every)


def _unknown(words: Mapping[str, str]) -> str:
    return f'<span class="pk-ch-unk">{_e(words["unknown"])}</span>'


def _figure(kind: str, title: str, labelled_by: str, inner: str, note: str) -> str:
    """The figure around a chart, named by its title or by something on the page."""
    if bool(title) == bool(labelled_by):
        raise ChartError("a chart needs a title, or labelled_by (the id of the words on the page that name it), and not both")
    if labelled_by and not _IDENT.fullmatch(labelled_by):
        raise ChartError(f"labelled_by is an id, not {labelled_by!r}")
    named = f' aria-labelledby="{labelled_by}"' if labelled_by else ""
    return (f'<figure class="pk-ch pk-ch-{kind}"{named}>'
            + (f"<figcaption>{_e(title)}</figcaption>" if title else "") + inner
            + (f'<p class="pk-ch-note">{_e(note)}</p>' if note else "") + "</figure>")


def _drawn_bar(parts: Sequence[_Part], total: _Sum, words: Mapping[str, str]) -> tuple[str, dict[str, int]]:
    """A bar of the parts above 0 in proportion, and the number each has in it."""
    if not total.known:
        return f'<p class="pk-ch-empty">{_e(words["all_zero" if total.whole else "none_known"])}</p>', {}
    places: dict[str, int] = {}
    out = ""
    for p in parts:
        if not p.count:
            continue
        places[p.key] = len(places) + 1
        # The styles leave the number off a part too narrow for it on the screen it is read on.
        out += _filled("pk-ch-seg", p.look, f"<b>{places[p.key]}</b>", f"flex-grow:{float(p.count * 100 / total.known):.4f}")
    return f'<div class="pk-ch-bar" aria-hidden="true">{out}</div>', places


def _of(n: Fraction, total: _Sum, words: Mapping[str, str]) -> str:
    """A share where it stands alone, with no heading to say what it is a share of."""
    share = _share(n, total.known)
    return share if total.whole else _e(words["of_known"]).replace("{share}", share)


def _left_out(parts: Sequence[_Part], words: Mapping[str, str]) -> str:
    names = [p.label for p in parts if p.count is None]
    return f'<p class="pk-ch-left">{_e(words["left_out"].replace("{parts}", ", ".join(names)))}</p>' if names else ""


def stacked_bar(tree: Any, path: str | Sequence[str] = "", *, title: str = "", labelled_by: str = "",
                scale: Sequence[Mapping[str, Any]] | None = None, order: Sequence[str] | None = None,
                part: str = "", unit: str = "", note: str = "", words: Mapping[str, str] | None = None) -> str:
    """One bar divided between the parts, over a table of their counts and shares.

    **To draw this is to say that the parts make up a whole**, each thing counted in
    one of them, so it always has a total and shares. For parts that overlap, use
    `ranked_bars`. ``title``
    names the figure, or ``labelled_by`` gives the id of words on the page that do.
    ``part`` and ``unit`` head the columns of names and counts. ``scale`` gives the
    parts their order, labels and colours (its labels go before the data's), and a
    part it has that the data does not is shown as unknown, not as 0. ``order`` lists every
    key in the order to draw them. ``note`` goes under the figure."""
    said = _words(words)
    parts = _parts(tree, path, _scale(scale), order)
    total = _sum(p.count for p in parts)
    bar, places = _drawn_bar(parts, total, said)
    rows = ""
    for p in parts:
        at = f"{_swatch(p.look)}{places[p.key]}" if p.key in places else _e(said["not_drawn"])
        rows += (f'<tr><td class="pk-ch-at">{at}</td><th scope="row">{_e(p.label)}</th>'
                 + (f'<td class="num">{_unknown(said)}</td><td class="num">–</td>' if p.count is None else
                    f'<td class="num">{_say(p.count)}</td><td class="num">{_share(p.count, total.known)}</td>') + "</tr>")
    share = said["share" if total.whole else "share_known"]
    table = (f'<div class="pk-tablewrap"><table><thead><tr><th scope="col">{_e(said["in_bar"])}</th><th scope="col">{_e(part or said["part"])}</th>'
             f'<th scope="col" class="num">{_e(unit or said["count"])}</th><th scope="col" class="num">{_e(share)}</th></tr></thead>'
             f'<tbody>{rows}</tbody><tfoot><tr><td></td><th scope="row">{_e(said["total"])}</th>'
             f'<td class="num">{total.text(said)}</td><td class="num">{_share(total.known, total.known)}</td></tr></tfoot></table></div>')
    return _figure("stacked", title, labelled_by, bar + table + _left_out(parts, said), note)


def strip_bar(tree: Any, path: str | Sequence[str] = "", *, title: str = "", labelled_by: str = "",
              scale: Sequence[Mapping[str, Any]] | None = None, order: Sequence[str] | None = None,
              note: str = "", words: Mapping[str, str] | None = None) -> str:
    """`stacked_bar` in little: a thin bar, and its parts in a line of words under it.
    It says, as that does, that the parts make up a whole."""
    said = _words(words)
    parts = _parts(tree, path, _scale(scale), order)
    total = _sum(p.count for p in parts)
    bar, places = _drawn_bar(parts, total, said)
    items = ""
    for p in parts:
        at = f"{_swatch(p.look)}<b>{places[p.key]}</b> " if p.key in places else ""
        says = _unknown(said) if p.count is None else _say(p.count) + (f" ({_of(p.count, total, said)})" if total.known else "")
        items += f"<li>{at}{_e(p.label)}: {says}{'' if at else ', ' + _e(said['not_drawn'])}</li>"
    items += f'<li>{_e(said["total"])}: {total.text(said)}</li>'
    return _figure("strip", title, labelled_by, f'{bar}<ul class="pk-ch-line">{items}</ul>{_left_out(parts, said)}', note)


def ranked_bars(tree: Any, path: str | Sequence[str] = "", *, title: str = "", labelled_by: str = "",
                scale: Sequence[Mapping[str, Any]] | None = None, order: Sequence[str] | None = None,
                whole: bool = False, part: str = "", unit: str = "", note: str = "",
                words: Mapping[str, str] | None = None) -> str:
    """A table with a bar beside each count, largest first, unknown counts last.

    A bar's length is against the largest count. ``whole=True`` says that the parts
    make up a whole, each thing counted in one of them, and adds a total and shares.
    Without it neither is written, since a thing in two parts would be counted twice.
    ``order`` lists every key in an order of your own. The rest is as `stacked_bar`;
    without a scale the bars are one colour."""
    said, steps = _words(words), _scale(scale)
    parts = _parts(tree, path, steps, order)
    if steps is None:
        parts = [replace(p, look=_look(0, None)) for p in parts]
    if order is None:
        parts.sort(key=lambda p: (p.count is None, -(p.count or 0)))
    largest = max((p.count for p in parts if p.count is not None), default=Fraction(0))
    sums = _sum(p.count for p in parts)
    rows = ""
    for p in parts:
        bar = _filled("pk-ch-len", p.look, style=f"width:{float(p.count * 100 / largest):.4f}%") if p.count else ""
        says = _unknown(said) if p.count is None else _say(p.count)
        share = "–" if p.count is None else _share(p.count, sums.known)
        rows += (f'<tr><th scope="row">{_e(p.label)}</th><td><span class="pk-ch-pair"><span class="pk-ch-track" aria-hidden="true">'
                 f'{bar}</span><span class="pk-ch-n">{says}</span></span></td>' + (f'<td class="num">{share}</td>' if whole else "") + "</tr>")
    head = f'<th scope="col" class="num">{_e(said["share" if sums.whole else "share_known"])}</th>' if whole else ""
    foot = (f'<tfoot><tr><th scope="row">{_e(said["total"])}</th><td><span class="pk-ch-pair"><span class="pk-ch-track" '
            f'aria-hidden="true"></span><span class="pk-ch-n">{sums.text(said)}</span></span></td>'
            f'<td class="num">{_share(sums.known, sums.known)}</td></tr></tfoot>') if whole else ""
    table = (f'<div class="pk-tablewrap"><table><thead><tr><th scope="col">{_e(part or said["part"])}</th>'
             f'<th scope="col" class="num">{_e(unit or said["count"])}</th>'
             f'{head}</tr></thead><tbody>{rows}</tbody>{foot}</table></div>')
    return _figure("ranked", title, labelled_by, table + (_left_out(parts, said) if whole else ""), note)


def unit_chart(tree: Any, path: str | Sequence[str] = "", *, title: str = "", labelled_by: str = "",
               scale: Sequence[Mapping[str, Any]] | None = None, order: Sequence[str] | None = None,
               whole: bool = False, unit: str = "", note: str = "", words: Mapping[str, str] | None = None) -> str:
    """A mark for each thing counted, in rows of ten, under each part's name and count.

    For whole counts small enough to check by eye: a fraction is refused, and so
    are more than `UNIT_LIMIT` marks. ``unit`` says what is counted. ``whole`` is
    as in `ranked_bars` and the rest as in `stacked_bar`."""
    said = _words(words)
    parts = _parts(tree, path, _scale(scale), order)
    for p in parts:
        if p.count is not None and p.count.denominator != 1:
            raise ChartError(f"the count of {p.key!r} is {_say(p.count)}, and a chart of one mark each needs whole counts")
    sums = _sum(p.count for p in parts)
    if sums.known > UNIT_LIMIT:
        raise ChartError(f"{_say(sums.known)} marks are too many to count by eye (the most is {UNIT_LIMIT:,}); use ranked_bars")
    groups = ""
    for p in parts:
        if p.count is None:
            says = _unknown(said)
        else:
            says = _say(p.count) + (f" ({_of(p.count, sums, said)})" if whole and sums.known else "")
        marks = _filled("pk-ch-mark", p.look) * int(p.count or 0)
        groups += (f'<li><span class="pk-ch-name">{_e(p.label)}: <b>{says}</b></span>'
                   + (f'<span class="pk-ch-marks" aria-hidden="true">{marks}</span>' if marks else "") + "</li>")
    foot = " ".join([*([f"{_e(unit)}."] if unit else []), *([f'{_e(said["total"])}: {sums.text(said)}.'] if whole else []),
                     _e(said["one_mark"])])
    return _figure("units", title, labelled_by, f'<ul class="pk-ch-groups">{groups}</ul><p class="pk-ch-foot">{foot}</p>'
                   + (_left_out(parts, said) if whole else ""), note)


# ── crosstab ─────────────────────────────────────────────────────────────────

_TOTALS: dict[bool | str | None, tuple[bool, bool]] = {
    True: (True, True), "both": (True, True), "across": (True, False), "down": (False, True),
    False: (False, False), None: (False, False), "none": (False, False)}


def _heads(items: object, what: str) -> list[tuple[str, str]]:
    """``(key, label)`` for each of a list of ``{"key", "label"}``, or of plain names."""
    if isinstance(items, str) or not isinstance(items, Sequence):
        raise ChartError(f"{what}s must be a list, not {_show(items)}")
    out = []
    for i, item in enumerate(items, 1):
        given = item if isinstance(item, Mapping) else {"key": item}
        key = given.get("key") if given.get("key") is not None else given.get("label")
        if key is None:
            raise ChartError(f"{what} {i} has no key")
        name = _text(key, f"the key of {what} {i}")
        out.append((name, name if given.get("label") in (None, "") else _text(given["label"], f"the label of {what} {name!r}")))
    _once((k for k, _ in out), f"the {what}")
    _once((label for _, label in out), f"the {what} label")
    return out


def crosstab(tree: Any, path: str | Sequence[str] = "", *, title: str = "", labelled_by: str = "",
             totals: bool | str | None = None, scale: Sequence[Mapping[str, Any]] | None = None,
             table: str = "", row_key: str = "", col_key: str = "", note: str = "",
             words: Mapping[str, str] | None = None) -> str:
    """A table of counts by two things.

    The value at ``path`` is ``{"row_label", "cols": [{"key", "label"}], "rows":
    [{"key", "label", "cells": [count, ...], "total"}], "totals", "note"}``, a cell
    for each column in order. ``totals`` says which sums are counts of something,
    and only those are written: ``"across"`` (each row's, when a thing is in one
    column), ``"down"`` (each column's, when a thing is in one row), ``True`` for
    both and ``False`` for neither. **A crosstab that does not say has none.** A
    row's own ``total`` is checked against its cells and refused when they differ;
    where it is not to be written it is not read. The argument goes before the data's own.
    No other field of the data is read.

    ``scale`` colours the columns, which must be all of its steps and no others.

    ``table`` is the HTML of a `filter_table` on the same page, and turns each count
    above 0, and the name of its row, into a link that shows its rows there. (With scripting
    off the link goes to the table, which shows every row.) ``row_key`` and
    ``col_key``, or the data's own, name the fields of that table which hold this
    one's row and column keys, and both are needed. The crosstab is then held to the
    table: a count or a total that is not the number of its rows is refused, as is an
    unknown the table has rows for, and a row with a value there that has no column here.
    Rows of the table that no row here counts are looked for only by a column's total."""
    said, steps = _words(words), _scale(scale)
    where = _path(path)
    node = value_at(tree, path)
    if not isinstance(node, Mapping) or not node.get("cols") or not isinstance(node.get("rows"), (list, tuple)):
        raise ChartError(f"{where}: a crosstab is an object with cols and a list of rows")
    cols = _heads(node["cols"], "column")
    for row in node["rows"]:
        if not isinstance(row, Mapping):
            raise ChartError(f"{where}: a row must be an object, not {_show(row)}")
    rows = _heads(node["rows"], "row")
    asked = node.get("totals") if totals is None else totals
    if not isinstance(asked, (bool, str, type(None))) or asked not in _TOTALS:
        raise ChartError(f"{where}: totals is true, false, 'both', 'across', 'down' or 'none', not {_show(asked)}")
    across, down = _TOTALS[asked]
    counts: list[list[Fraction | None]] = []
    sums: list[_Sum] = []
    for (_, label), row in zip(rows, node["rows"], strict=True):
        cells = row.get("cells")
        if not isinstance(cells, (list, tuple)) or len(cells) != len(cols):
            has = f"{len(cells)} cells" if isinstance(cells, (list, tuple)) else "no list of cells"
            raise ChartError(f"{where}: the row {label!r} has {has} for {len(cols)} columns")
        counts.append([_count(n, f"{where}: {label!r}, {c!r}") for n, (_, c) in zip(cells, cols, strict=True)])
        sums.append(_row_sum(counts[-1], row.get("total") if across else None, f"{where}: the total of the row {label!r}"))
    if steps is not None and (gone := [k for k in steps if k not in dict(cols)]):
        raise ChartError(f"{where}: the scale has {gone[0]!r}, and no column does; give it one, of nulls if nobody counted")
    link = _Linked(table, row_key or str(node.get("row_key") or ""), col_key or str(node.get("col_key") or ""), where) if table else None
    if link:
        link.check([k for k, _ in cols], [k for k, _ in rows], counts, sums if across else None, down)

    head = f'<th scope="col">{_e(_text(node.get("row_label") or "", "row_label"))}</th>'
    for key, label in cols:
        step = _in_scale(key, steps, where) if steps is not None else None
        head += f'<th scope="col" class="num">{_swatch(_look(step.place, step)) if step else ""}{_e(label)}</th>'
    head += f'<th scope="col" class="num">{_e(said["total"])}</th>' if across else ""
    body = ""
    for (key, label), line, whole in zip(rows, counts, sums, strict=True):
        body += f'<tr><th scope="row">{link.to(key, None, label, _e(label)) if link else _e(label)}</th>'
        for (ckey, clabel), n in zip(cols, line, strict=True):
            says = _unknown(said) if n is None else link.to(key, ckey, f"{_say(n)}, {label}, {clabel}", _say(n)) if link else _say(n)
            body += f'<td class="num">{says}</td>'
        body += (f'<td class="num pk-ch-sum">{whole.text(said)}</td>' if across else "") + "</tr>"
    if not rows:
        body = f'<tr><td colspan="{len(cols) + 1 + across}">{_e(said["no_rows"])}</td></tr>'
    foot = ""
    if down and rows:
        foot = f'<tfoot><tr><th scope="row">{_e(said["total"])}</th>' + "".join(
            f'<td class="num">{_sum(line[i] for line in counts).text(said)}</td>' for i in range(len(cols)))
        if across:
            every = _Sum(sum((s.known for s in sums), Fraction(0)), all(s.whole for s in sums))
            foot += f'<td class="num pk-ch-sum">{every.text(said)}</td>'
        foot += "</tr></tfoot>"
    own = _text(node.get("note") or "", "note")
    return _figure("cross", title, labelled_by, f'<div class="pk-tablewrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody>{foot}'
                   "</table></div>" + (f'<p class="pk-ch-note">{_e(own)}</p>' if own else ""), note)


def _row_sum(cells: Sequence[Fraction | None], given: object, what: str) -> _Sum:
    """A row's total: its cells added up, or the one given where that agrees."""
    total, said = _sum(cells), _count(given, what)
    if said is None:
        return total
    if said != total.known if total.whole else said < total.known:
        raise ChartError(f"{what} is given as {_say(said)}, and its cells come to {_say(total.known)}")
    return _Sum(said, True)


class _Linked:
    """The `filter_table` a crosstab's counts lead to, as its own HTML has it."""

    def __init__(self, table: str, row_key: str, col_key: str, where: str) -> None:
        found = re.search(r'<div class="pk-ft" id="([\w-]+)" data-pk-ft="([^"]*)"', table)
        if not found:
            raise ChartError("table is the HTML that filter_table returned, with rows in it")
        self.ident, self.row_key, self.col_key, self.where = found[1], row_key, col_key, where
        keys = json.loads(_html.unescape(found[2]))["keys"]
        names = [k["key"] for k in keys]
        for name, key in (("row_key", row_key), ("col_key", col_key)):
            if not key:
                raise ChartError(f"{where}: linking to a table needs {name}, the field there that holds these {name[:3]} keys")
            if key not in names:
                raise ChartError(f"{where}: the table cannot be filtered by {key!r}, only by {', '.join(names) or 'nothing'}")
        at = [names.index(k) for k in (row_key, col_key)]
        ids = [keys[i].get("ids") or keys[i]["values"] for i in at]
        #: For each row there, the row keys and the column keys it goes under here.
        self.held: list[tuple[set[str], set[str]]] = []
        for line in re.findall(r'<tr data-pk-v="([\d |]+)">', table):
            fields = line.split("|")
            r, c = ({ids[n][int(v)] for v in fields[i].split()} for n, i in enumerate(at))
            self.held.append((r, c))

    def rows(self, row: str | None = None, col: str | None = None) -> int:
        return sum((row is None or row in r) and (col is None or col in c) for r, c in self.held)

    def check(self, cols: Sequence[str], rows: Sequence[str], counts: Sequence[Sequence[Fraction | None]],
              sums: Sequence[_Sum] | None, down: bool) -> None:
        """Refuses every number of the crosstab that is not the number of rows there."""
        def same(what: str, n: Fraction | None, there: int) -> None:
            if (n or 0) != there:
                raise ChartError(f"{self.where}: {what} is {'unknown' if n is None else _say(n)}, and the table has {there:,} such rows")
        for i, row in enumerate(rows):
            stray = sorted({v for r, c in self.held if row in r for v in c} - set(cols))
            if stray:
                raise ChartError(f"{self.where}: the table has rows of {row!r} with {self.col_key} {stray[0]!r}, which has no column")
            for col, n in zip(cols, counts[i], strict=True):
                same(f"the count of {row!r} and {col!r}", n, self.rows(row, col))
            if sums is not None:
                same(f"the total of {row!r}", sums[i].known, self.rows(row))
        if down:
            for j, col in enumerate(cols):
                same(f"the total of {col!r}", _sum(line[j] for line in counts).known, self.rows(col=col))
            if sums is not None:
                same("the total of everything", sum((s.known for s in sums), Fraction(0)), self.rows())

    def to(self, row: str, col: str | None, name: str, inner: str) -> str:
        """``inner`` as a link to the rows it counts, where there are any."""
        if not self.rows(row, col):
            return inner
        picks = [[self.row_key, row], *([[self.col_key, col]] if col is not None else [])]
        return (f'<a class="pk-ch-pick" href="#{self.ident}" data-pk-pick="{_e(json.dumps(picks, ensure_ascii=False))}" '
                f'aria-label="{_e(name)}">{inner}</a>')


# ── a table to filter ────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _Value:
    """One thing a row can be picked by: the words a reader sees, the key a crosstab
    names it by, and what kind of thing it is."""
    text: str
    key: str
    kind: str


def _cell(value: object, scale: Mapping[str, _Step] | None, where: str,
          words: Mapping[str, str]) -> tuple[str, list[_Value], Fraction | None]:
    """A cell's HTML, the values it can be picked by, and its number if it is one."""
    def state(name: str, kind: str) -> list[_Value]:
        return [_Value(words[name], words[name], kind)]
    if value is None:
        return f'<span class="pk-ft-unk">{_e(words["unknown"])}</span>', state("unknown", "a null"), None
    if isinstance(value, (list, tuple)):
        if not value:
            return _e(words["none"]), state("none", "an empty list"), None
        if any(v is None or isinstance(v, (list, tuple)) or (isinstance(v, str) and _blank(v)) for v in value):
            raise ChartError(f"{where}: a list in a cell holds text and numbers only, not {_show(value)}")
        every = [_cell(v, scale, where, words) for v in value]
        return "; ".join(html for html, _, _ in every), [v for _, vs, _ in every for v in vs], None
    if scale is not None:
        key = _text(value, where)
        step = _in_scale(key, scale, where)
        return _swatch(_look(step.place, step)) + _e(step.label), [_Value(step.label, key, "a step of the scale")], None
    if isinstance(value, bool):
        said = "yes" if value else "no"
        return _e(words[said]), state(said, "true" if value else "false"), None
    if isinstance(value, str):
        if _blank(value):
            return (f'<span class="pk-ft-blank"><span aria-hidden="true">–</span><span class="pk-ft-sr">{_e(words["blank"])}</span></span>',
                    state("blank", "empty text"), None)
        return _e(value), [_Value(value, value, "text")], None
    n = _number(value, where)
    return _say(n), [_Value(_say(n), _say(n, ""), "a number")], n


def _apart(values: Iterable[_Value], where: str) -> None:
    """Refuses two values of a field that a reader choosing between them would take for
    one, or that a crosstab names alike."""
    seen: dict[tuple[str, str], _Value] = {}
    for v in values:
        for by, name in (("text", v.text), ("key", v.key)):
            other = seen.setdefault((by, _seen(name)), v)
            if other == v:
                continue
            if other.kind == v.kind:
                raise ChartError(f"{where}: {getattr(other, by)!r} and {name!r} differ only in their spaces, in an invisible "
                                 "character such as a zero-width space or a soft hyphen, or in how a macron "
                                 "is written, and look the same to a reader; write them one way in the data")
            own = any(k not in ("text", "a number", "a step of the scale") for k in (other.kind, v.kind))
            alike = "look the same to a reader" if by == "text" else "are one name to a crosstab"
            raise ChartError(f"{where}: {name!r} stands for {other.kind} and for {v.kind}, which {alike}; change the data"
                             + (", or the word with words=" if own else ""))


def filter_table(tree: Any, path: str | Sequence[str] = "", *, ident: str, title: str = "", labelled_by: str = "",
                 scales: Mapping[str, Sequence[Mapping[str, Any]]] | None = None, also: Iterable[str] = (),
                 note: str = "", words: Mapping[str, str] | None = None) -> str:
    """A table whose rows a reader can filter, search and sort.

    The value at ``path`` is ``{"columns": [{"key", "label"}], "rows": [{key:
    value}], "facets": [{"key", "label", "values"}]}``. A cell holds text, a number,
    true or false, or a list of those. A null, or a field the row does not have, is written as
    unknown; an empty list as none; empty text as a dash. Two things that would
    look the same to a reader choosing between them, such as a null and the text
    "unknown", are refused in a field that rows can be picked by.
    No other field of a column or a facet is read.

    Each of ``facets`` is a field of the rows, a column or not, that gets a list to
    choose from. What is in the list comes from the rows, most common first. A facet's own
    ``values`` (``[{"value", "count"}]``) put them in an order, and are refused when
    they are not what the rows hold. ``also`` names more fields that a `crosstab`
    can link by. ``scales`` is ``{column: scale}`` for a column of a scale's keys.
    What else a row holds is not on the page.

    ``ident`` is the table's id on the page. The filters are written by the page's
    script; without it, and on paper, the whole table shows."""
    said = _words(words)
    where = _path(path)
    if not _IDENT.fullmatch(ident):
        raise ChartError(f"ident is letters, digits, hyphens and underscores, starting with a letter, not {ident!r}")
    if bool(title) == bool(labelled_by) or (labelled_by and not _IDENT.fullmatch(labelled_by)):
        raise ChartError("a table needs a title, or labelled_by (the id of the words on the page that name it), and not both")
    node = value_at(tree, path)
    if not isinstance(node, Mapping) or not node.get("columns") or not isinstance(node.get("rows"), (list, tuple)):
        raise ChartError(f"{where}: a table is an object with columns and a list of rows")
    cols, rows = _heads(node["columns"], "column"), node["rows"]
    facets = node.get("facets") or []
    picks = _heads(facets, "facet")
    named = [k for k, _ in cols]
    labels = {**dict(cols), **dict(picks)}
    named_facets = [k for k, _ in picks]
    more = [str(k) for k in also if str(k) not in named_facets]
    _once(more, "in also, the field")
    steps = {str(k): _scale(v) for k, v in (scales or {}).items()}
    lines: list[dict[str, Any]] = []
    for i, row in enumerate(rows, 1):
        if not isinstance(row, Mapping):
            raise ChartError(f"{where}: row {i} must be an object, not {_show(row)}")
        lines.append(_keyed(row, f"{where}: row {i}"))
    fields = list(dict.fromkeys([*named_facets, *more, *named]))
    if stray := [k for k in steps if k not in fields]:
        raise ChartError(f"{where}: there is a scale for {stray[0]!r}, which is not a column, a facet or in also")
    for key in fields:
        if lines and not any(key in line for line in lines):
            raise ChartError(f"{where}: no row has {key!r}")
    drawn = [{key: _cell(line.get(key), steps.get(key), f"{where}: row {i}, {key!r}", said) for key in fields}
             for i, line in enumerate(lines, 1)]

    keys: list[dict[str, Any]] = []
    places: dict[str, dict[_Value, int]] = {}
    for key in fields:
        at = {k: s.place for k, s in (steps.get(key) or {}).items()}
        counts: dict[_Value, int] = {}
        for cells in drawn:
            for v in dict.fromkeys(cells[key][1]):
                counts[v] = counts.get(v, 0) + 1
        what = f"{where}: {key!r}"
        order = sorted(counts, key=lambda v: (at.get(v.key, len(at)) if v.kind == "a step of the scale" else len(at), -counts[v], v.text))
        given = facets[named_facets.index(key)] if key in named_facets else None
        if isinstance(given, Mapping) and given.get("values") is not None:
            order = _given_values(given["values"], counts, steps.get(key), what, said)
        if key in named_facets or key in more:
            _apart(order, what)
            entry: dict[str, Any] = {"key": key, "label": labels.get(key, key), "values": [v.text for v in order]}
            if any(v.key != v.text for v in order):   # what a crosstab names it by
                entry["ids"] = [v.key for v in order]
            if key in named_facets:
                entry["counts"] = [counts.get(v, 0) for v in order]
            keys.append(entry)
            places[key] = {v: i for i, v in enumerate(order)}

    # A column of numbers is lined up and sorted as one, an unknown or a blank among
    # them or not. The script is given each number's rank, which no rounding can change.
    ranks: dict[str, dict[Fraction, int]] = {}
    numeric = set()
    for k in named:
        found = {n for c in drawn if (n := c[k][2]) is not None}
        ranks[k] = {n: i for i, n in enumerate(sorted(found))}
        if ranks[k] and all(c[k][2] is not None or c[k][1][0].kind in ("a null", "empty text") for c in drawn):
            numeric.add(k)
    head = "".join(f'<th scope="col" class="num">{_e(label)}</th>' if k in numeric else f'<th scope="col">{_e(label)}</th>'
                   for k, label in cols)
    body = ""
    for cells in drawn:
        held = "|".join(" ".join(str(places[k["key"]][v]) for v in dict.fromkeys(cells[k["key"]][1])) for k in keys)
        body += f'<tr data-pk-v="{held}">' if keys else "<tr>"
        for k in named:
            html, _, number = cells[k]
            attrs = ' class="num"' if k in numeric else ""
            attrs += f' data-pk-rank="{ranks[k][number]}"' if number is not None else ""
            body += f"<td{attrs}>{html}</td>"
        body += "</tr>"
    if not lines:
        body = f'<tr><td colspan="{len(cols)}">{_e(said["no_rows"])}</td></tr>'
    data = {"keys": keys, "words": {k: said[k] for k in ("rows_all", "rows_some", "search", "any", "clear")}}
    holds = f' data-pk-ft="{_e(json.dumps(data, ensure_ascii=False))}"' if lines else ""
    naming = f' aria-labelledby="{labelled_by}"' if labelled_by else ""
    return (f'<div class="pk-ft" id="{ident}"{holds}><div class="pk-tablewrap"><table data-pk-preview="all"{naming}>'
            + (f"<caption>{_e(title)}</caption>" if title else "")
            + f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"
            + (f'<p class="pk-ft-note">{_e(note)}</p>' if note else "") + "</div>")


def _given_values(given: object, counts: Mapping[_Value, int], scale: Mapping[str, _Step] | None, where: str,
                  words: Mapping[str, str]) -> list[_Value]:
    """A facet's own list of values, held to what the rows have."""
    if not isinstance(given, (list, tuple)):
        raise ChartError(f"{where}: values must be a list, not {_show(given)}")
    out = []
    for item in given:
        value, n = (item.get("value"), item.get("count")) if isinstance(item, Mapping) else (item, None)
        if isinstance(value, (list, tuple)) and value:
            raise ChartError(f"{where}: its values are given one by one, not as {_show(value)}")
        one = _cell(value, scale, where, words)[1][0]
        if n is not None and _count(n, f"{where}: the count of {one.text!r}") != counts.get(one, 0):
            raise ChartError(f"{where}: {one.text!r} is given as {_show(n)} rows, and {counts.get(one, 0):,} have it")
        out.append(one)
    _once((v.text for v in out), f"{where}: the value")
    if missing := [v.text for v in counts if v not in out]:
        raise ChartError(f"{where}: rows have {', '.join(map(repr, missing[:5]))}, which its values leave out")
    return out
