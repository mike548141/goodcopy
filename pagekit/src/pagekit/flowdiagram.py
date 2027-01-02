"""A flow diagram: what goes where, and through what, one band to a flow.

`flow_diagram` draws rows, each with a ``path`` of two or more stops and a ``state``.
Stops stand in columns. Every flow is one band of the same width from stop to stop,
and the bands that share two stops and a state lie together as one ribbon, so a
ribbon is as wide as the number of flows in it and width means nothing else.

**Every row given is drawn, or the call is refused.** A stop nobody knows is drawn as
unknown, not left out. A row that cannot be drawn as it is (a state the scale does
not have, one stop alone, a path that runs past the last column) stops the page with
its number. Once the drawing is laid out its bands are counted against the rows, and
the total written under it is that count.

Nothing rests on colour. The key counts each state, a table under the drawing has
every path and state with its number, and the drawing itself is hidden from a screen
reader until the page's script has made its boxes and ribbons into controls: pointing
at one says what it is, and selecting one picks its flows out from end to end and
lists them (the kit's ``flow-diagram`` feature). Without scripting, and on paper, the
drawing, the key and the table are all there.

The styles are in ``diagrams.css``. All text given here is escaped.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .boxes import _cut
from .counts import (
    COUNT_WORDS,
    ChartError,
    _blank,
    _count,
    _e,
    _figure,
    _heads,
    _in_scale,
    _keyed,
    _number,
    _once,
    _path,
    _say,
    _scale,
    _seen,
    _show,
    _text,
    _words,
    value_at,
)

#: The words `flow_diagram` writes itself, each replaceable with ``words=``.
FLOW_WORDS: dict[str, str] = {
    **{k: COUNT_WORDS[k] for k in ("unknown", "none", "blank", "yes", "no", "total")},
    "flow": "{n} flow",
    "flows": "{n} flows",
    "width": "Each band is one flow, so a ribbon is as wide as the number of flows in it. Width says nothing about how much a flow carries.",
    "wide": "The diagram is wider than this screen: scroll it sideways.",
    "table": "The same diagram as a table",
    "path": "Path",
    "state": "State",
    "count": "Flows",
    "at_stop": "{name} ({stop})",
    "between": "{a} to {b}",
    "hint": "Select a box, a ribbon or a state in the key to list its flows.",
    "keys": "Tab reaches the first box. The arrow keys move between the boxes and then the ribbons, Enter lists the flows of one, "
            "and Escape clears the list.",
    "select": "Select it to list them.",
    "more": "and {n} more",
    "listed": "{n} in a list",
    "clear": "Clear the selection",
}

#: The most flows one diagram draws. Past it a band is too thin to follow.
FLOW_LIMIT = 1000

# ── sizes, in the drawing's own units, which are pixels on the page ──────────

_WIDTH, _PAD = 976, 6
_NODE, _BESIDE = 14, 8              # a box's width, and the room between it and its name
_LINE, _CHAR, _BOLD = 19, 7.6, 8.4  # a line of 16 px type, and a letter of it, with a little over
_OUTER = 18                         # the letters in a line of a name outside the first and last columns
_GAP_LEAST, _GAP_MOST = 10, 30      # between one box's room and the next one's
_APART, _APART_NAMED = 152, 179     # the least between two columns: bare, and with names in it
_TALLEST = 500                      # how tall the busiest box may be before its bands are made thinner


@dataclass
class _Node:
    """A box: one stop, in one column, and the flows that reach it."""
    col: int
    label: str
    flows: list[int] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    x: float = 0
    y: float = 0
    h: float = 0
    room: float = 0


@dataclass
class _Flow:
    start: int
    stops: list[str]
    state: str | None


@dataclass
class _Ribbon:
    a: _Node
    b: _Node
    state: str | None
    flows: list[int] = field(default_factory=list)
    #: Where each flow's band leaves ``a`` and reaches ``b``, in the order of ``flows``.
    leaves: list[float] = field(default_factory=list)
    lands: list[float] = field(default_factory=list)


def _flows(rows: Sequence[Any], cols: Sequence[tuple[str, str]], steps: Mapping[str, Any] | None, where: str,
           words: Mapping[str, str]) -> list[_Flow]:
    """The rows as flows, each refused by its number when it cannot be drawn whole."""
    at, out, keys = [k for k, _ in cols], [], []
    for i, row in enumerate(rows, 1):
        what = f"{where}: row {i}"
        if not isinstance(row, Mapping):
            raise ChartError(f"{what} must be an object, not {_show(row)}")
        path = row.get("path")
        if not isinstance(path, (list, tuple)) or len(path) < 2:
            raise ChartError(f"{what}: a path is a list of two or more stops, not {_show(path)}")
        start = row.get("start")
        if start is not None and start not in at:
            raise ChartError(f"{what} starts at {_show(start)}, and the stops are {', '.join(at)}")
        first = at.index(start) if start is not None else 0
        if first + len(path) > len(cols):
            raise ChartError(f"{what} has {len(path)} stops from {at[first]!r} on, and there are {len(cols) - first} columns there")
        stops = []
        for stop, key in zip(path, at[first:], strict=False):
            if isinstance(stop, (list, tuple)):
                raise ChartError(f"{what}: a flow is in one place at {key!r}, not in {_show(stop)}; give the combination a name of its own")
            name = words["unknown"] if stop is None else _text(stop, f"{what}: its stop at {key!r}")
            if _blank(name):
                raise ChartError(f"{what}: its stop at {key!r} is blank; give null for one nobody knows")
            stops.append(name)
        state = row.get("state")
        if steps is None:
            if state is not None:
                raise ChartError(f"{what} has the state {_show(state)}, and there is no scale to draw it by")
        elif state is None:
            raise ChartError(f"{what} has no state; give one of {', '.join(steps)}")
        else:
            state = _text(state, f"{what}: its state")
            _in_scale(state, steps, what)
        # A misspelt "start" would move the flow to the first column and say nothing. Only a
        # path shorter than the columns can start anywhere else, so that one has to say.
        if start is None and len(path) < len(cols):
            raise ChartError(f"{what} has {len(path)} stops for {len(cols)} columns; give the key of the one it starts at as its start")
        if row.get("key") is not None:
            keys.append(_text(row["key"], f"{what}: its key"))
        out.append(_Flow(first, stops, state))
    _once(keys, f"{where}: the key")
    return out


def _nodes(flows: Sequence[_Flow], rows: Sequence[Mapping[str, Any]], stops: Sequence[Mapping[str, Any]], cols: Sequence[tuple[str, str]],
           where: str, words: Mapping[str, str]) -> list[list[_Node]]:
    """Each column's boxes from the top down: most flows first and the unknown last,
    or in the order its stop gives."""
    columns: list[list[_Node]] = []
    for c, (key, _) in enumerate(cols):
        found: dict[str, _Node] = {}
        as_written: dict[str, object] = {}
        for i, flow in enumerate(flows):
            if not flow.start <= c < flow.start + len(flow.stops):
                continue
            label, raw = flow.stops[c - flow.start], rows[i]["path"][c - flow.start]
            same = as_written.setdefault(_seen(label), raw)
            if same != raw or type(same) is not type(raw):
                raise ChartError(f"{where}: at the stop {key!r}, {_show(same)} and {_show(raw)} look the same to a reader; "
                                 "write them one way in the data")
            found.setdefault(label, _Node(c, label)).flows.append(i)
        unknown = [n for n, raw in ((n, as_written[_seen(n)]) for n in found) if raw is None]
        order = sorted(found, key=lambda n: (n in unknown, -len(found[n].flows), n))
        given = stops[c].get("order") if isinstance(stops[c], Mapping) else None
        if given is not None:
            if isinstance(given, str) or not isinstance(given, Sequence):
                raise ChartError(f"{where}: the order at {key!r} must be a list, not {_show(given)}")
            order = [words["unknown"] if n is None else _text(n, f"{where}: a name in the order at {key!r}") for n in given]
            _once(order, f"{where}: in the order at {key!r}, the name")
            if odd := sorted(set(order) ^ set(found)):
                raise ChartError(f"{where}: the order at {key!r} must name every box there once; it differs on {', '.join(map(repr, odd))}")
        columns.append([found[n] for n in order])
    if empty := [key for (key, _), nodes in zip(cols, columns, strict=True) if not nodes]:
        raise ChartError(f"{where}: no row reaches the stop {empty[0]!r}")
    return columns


def _ribbons(flows: Sequence[_Flow], columns: Sequence[Sequence[_Node]], ranks: Mapping[str | None, int]) -> list[_Ribbon]:
    by_name = [{n.label: n for n in col} for col in columns]
    found: dict[tuple[int, str, str, str | None], _Ribbon] = {}
    for i, f in enumerate(flows):
        for step, (a, b) in enumerate(zip(f.stops, f.stops[1:], strict=False), f.start):
            found.setdefault((step, a, b, f.state), _Ribbon(by_name[step][a], by_name[step + 1][b], f.state)).flows.append(i)
    place = {id(n): i for col in columns for i, n in enumerate(col)}
    return sorted(found.values(), key=lambda r: (r.a.col, place[id(r.a)], place[id(r.b)], ranks[r.state]))


@dataclass
class _Laid:
    width: float
    height: float
    unit: float
    xs: list[float]
    heads: list[list[str]]
    #: For each column, which side of its boxes their names go: -1, 1, or 0 for none.
    side: list[int]


def _lay_out(columns: Sequence[Sequence[_Node]], ribbons: Sequence[_Ribbon], flows: Sequence[_Flow], ranks: Mapping[str | None, int],
             cols: Sequence[tuple[str, str]], words: Mapping[str, str]) -> _Laid:
    """A place for every box, band and heading."""
    last = len(columns) - 1
    # A column whose one box takes every flow is named by its heading, which leaves the
    # room on both sides of it for the names of its neighbours.
    hubs = [c for c in range(1, last) if len(columns[c]) == 1 and len(columns[c][0].flows) == len(flows)]
    side = [-1 if c == 0 else 1 if c == last else 0 if c in hubs else -1 if any(h < c for h in hubs) else 1 for c in range(last + 1)]
    named = {c if s > 0 else c - 1 for c, s in enumerate(side) if s and 0 < c < last}
    least = [_APART_NAMED if g in named else _APART for g in range(last)]
    outside = _PAD + int(_OUTER * _CHAR) + _BESIDE
    width = max(_WIDTH, 2 * outside + _NODE + sum(least))
    grow = (width - 2 * outside - _NODE) / sum(least)
    xs = [outside + grow * sum(least[:c]) for c in range(last + 1)]

    sides: dict[int, tuple[list[tuple[_Ribbon, int]], list[tuple[_Ribbon, int]]]] = {id(n): ([], []) for col in columns for n in col}
    for r in ribbons:
        r.leaves, r.lands = [0.0] * len(r.flows), [0.0] * len(r.flows)
        for i in range(len(r.flows)):
            sides[id(r.b)][0].append((r, i))
            sides[id(r.a)][1].append((r, i))
    # Flows that start or end at a box are on one side of it only, so it is as tall as its busier side.
    most = max(max(map(len, sides[id(n)])) for col in columns for n in col)
    unit: float = max(2, min(14, _TALLEST // most))
    for c, col in enumerate(columns):
        gap = c if side[c] > 0 else c - 1
        letters = _OUTER if c in (0, last) else max(8, int((grow * least[gap] - _NODE - 2 * _BESIDE) / _CHAR))
        for n in col:
            n.x, n.h = xs[c], max(map(len, sides[id(n)])) * unit
            # Broken into lines with its number at the end, so that neither runs past the room there is.
            n.lines = _cut(f"{n.label} {len(n.flows):,}", letters) if side[c] else []
            n.room = max(n.h, len(n.lines) * _LINE)

    heads = []
    for c, (_, label) in enumerate(cols):
        wide = int(_OUTER * _CHAR) + _BESIDE + _NODE if c in (0, last) else grow * (least[c - 1] + least[c]) / 2 - _BESIDE
        only = columns[c][0].label if c in hubs and _seen(columns[c][0].label) != _seen(label) else ""
        heads.append([*_cut(label, int(wide / _BOLD)), *_cut(only, int(wide / _BOLD))])
    top = 8 + _LINE * (max(map(len, heads)) + 1)
    inner = max(sum(n.room for n in col) + _GAP_LEAST * (len(col) - 1) for col in columns)
    for col in columns:
        used = sum(n.room for n in col)
        gap_y = min(_GAP_MOST, (inner - used) / (len(col) - 1)) if len(col) > 1 else 0
        y = top + (inner - used - gap_y * (len(col) - 1)) / 2
        for n in col:
            n.y = y + (n.room - n.h) / 2
            y += n.room + gap_y

    # On each side of a box its bands lie in the order of the boxes at their other ends,
    # then by state, then as the rows are given, so that none crosses another inside a ribbon.
    for col in columns:
        for n in col:
            for which, stack in enumerate(sides[id(n)]):
                stack.sort(key=lambda b, far="b" if which else "a": (getattr(b[0], far).y, ranks[b[0].state], b[0].flows[b[1]]))  # type: ignore[misc]
                y = n.y + (n.h - len(stack) * unit) / 2
                for r, i in stack:
                    (r.leaves if which else r.lands)[i] = y
                    y += unit
    return _Laid(width, top + inner + _PAD + 4, unit, xs, heads, side)


def _all_drawn(ribbons: Sequence[_Ribbon], flows: Sequence[_Flow], unit: float, where: str) -> int:
    """How many flows the drawing has, counted from its bands. Refuses a drawing with
    one missing, drawn twice or broken, or a ribbon wider or narrower than its flows."""
    steps: Counter[tuple[int, int]] = Counter()
    for r in ribbons:
        for i, flow in enumerate(r.flows):
            steps[flow, r.a.col] += 1
            if abs(r.leaves[i] - r.leaves[0] - i * unit) > .01 or abs(r.lands[i] - r.lands[0] - i * unit) > .01:
                raise ChartError(f"{where}: the ribbon from {r.a.label!r} to {r.b.label!r} would be drawn in pieces")
    want = Counter({(i, c): 1 for i, f in enumerate(flows) for c in range(f.start, f.start + len(f.stops) - 1)})
    if steps != want:
        odd = sorted({i + 1 for i, _ in (steps - want) + (want - steps)})
        raise ChartError(f"{where}: {len(odd)} of {len(flows)} rows would not be drawn whole, the first of them row {odd[0]}")
    return len({i for i, _ in steps})


# ── what is written on the page ──────────────────────────────────────────────

def _n(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".")


def _band(x0: float, y0: float, x1: float, y1: float, h: float) -> str:
    """A band ``h`` high from the left end to the right one, as a path."""
    mid = (x0 + x1) / 2
    return (f"M{_n(x0)},{_n(y0)}C{_n(mid)},{_n(y0)} {_n(mid)},{_n(y1)} {_n(x1)},{_n(y1)}V{_n(y1 + h)}"
            f"C{_n(mid)},{_n(y1 + h)} {_n(mid)},{_n(y0 + h)} {_n(x0)},{_n(y0 + h)}Z")


def _many(n: int, words: Mapping[str, str]) -> str:
    return words["flow" if n == 1 else "flows"].replace("{n}", f"{n:,}")


def _put(text: str, **fields: str) -> str:
    """A word with its fields filled in one pass, so that no value is read for a field."""
    return re.sub(r"\{(\w+)\}", lambda m: fields[m[1]], text)


def _svg(laid: _Laid, columns: Sequence[Sequence[_Node]], ribbons: Sequence[_Ribbon], cols: Sequence[tuple[str, str]],
         looks: Mapping[str | None, str], words: Mapping[str, str]) -> str:
    out = (f'<svg class="pk-fl-svg" viewBox="0 0 {_n(laid.width)} {_n(laid.height)}" width="{_n(laid.width)}" height="{_n(laid.height)}" '
           'aria-hidden="true" focusable="false" data-pk-motion="off" data-pk-ref="off">\n<g class="pk-fl-heads">')
    last = len(cols) - 1
    for c, lines in enumerate(laid.heads):
        x, anchor = (laid.xs[c] + _NODE, "end") if c == 0 else (laid.xs[c], "start") if c == last else (laid.xs[c] + _NODE / 2, "middle")
        for i, line in enumerate([*lines, _many(sum(len(n.flows) for n in columns[c]), words)]):
            named = ' class="pk-fl-head"' if i < len(lines) else ""
            out += f'<text{named} x="{_n(x)}" y="{18 + _LINE * i}" text-anchor="{anchor}">{_e(line)}</text>'
    out += "</g>\n<g>"
    for r in ribbons:
        name = _put(words["between"], a=r.a.label, b=r.b.label)
        out += (f'<path class="pk-fl-r {looks[r.state]} d="{_band(r.a.x + _NODE, r.leaves[0], r.b.x, r.lands[0], len(r.flows) * laid.unit)}" '
                f'data-pk-f="{" ".join(map(str, r.flows))}" data-pk-name="{_e(name)}"/>\n')
    out += "</g>\n"
    for state, look in looks.items():
        bands = "".join(f'<path class="pk-fl-b" d="{_band(r.a.x + _NODE, r.leaves[i], r.b.x, r.lands[i], laid.unit)}" data-pk-f="{flow}"/>\n'
                        for r in ribbons if r.state == state for i, flow in enumerate(r.flows))
        out += f'<g class="{look}>{bands}</g>\n' if bands else ""
    out += "<g>"
    for col in columns:
        for n in col:
            stop = cols[n.col][1]
            name = n.label if _seen(stop) == _seen(n.label) else _put(words["at_stop"], name=n.label, stop=stop)
            out += (f'<g class="pk-fl-n" data-pk-f="{" ".join(map(str, n.flows))}" data-pk-name="{_e(name)}">'
                    f'<rect x="{_n(n.x)}" y="{_n(n.y)}" width="{_NODE}" height="{_n(n.h)}" rx="2"/>')
            right = laid.side[n.col] > 0
            x, y = n.x + _NODE + _BESIDE if right else n.x - _BESIDE, n.y + n.h / 2 - len(n.lines) * _LINE / 2 + _LINE * .72
            for i, line in enumerate(n.lines):
                if i == len(n.lines) - 1:   # the number ends the last line
                    line, _, number = line.rpartition(" ")
                    text = f'{_e(line)}{" " if line else ""}<tspan class="pk-fl-count">{number}</tspan>'
                else:
                    text = _e(line)
                out += f'<text x="{_n(x)}" y="{_n(y)}" text-anchor="{"start" if right else "end"}">{text}</text>'
                y += _LINE
            out += "</g>\n"
    return out + "</g></svg>"


def _plain(value: object, where: str, words: Mapping[str, str]) -> str | list[str]:
    """What a row holds as the text of its cell in the list, or the texts of a list."""
    if value is None:
        return words["unknown"]
    if isinstance(value, (list, tuple)):
        if any(v is None or isinstance(v, (list, tuple, Mapping)) for v in value):
            raise ChartError(f"{where}: a list in a cell holds text and numbers only, not {_show(value)}")
        return [str(_plain(v, where, words)) for v in value] or words["none"]
    if isinstance(value, bool):
        return words["yes" if value else "no"]
    if isinstance(value, str):
        return "–" if _blank(value) else value
    return _say(_number(value, where))


def flow_diagram(tree: Any, path: str | Sequence[str] = "", *, title: str = "", labelled_by: str = "",
                 scale: Sequence[Mapping[str, Any]] | None = None, empty: str = "", names: str = "", note: str = "",
                 words: Mapping[str, str] | None = None) -> str:
    """Flows from stop to stop, each row one band, drawn whole or refused.

    The value at ``path`` is ``{"stops": [{"key", "label", "order"}], "rows": [{"path":
    [name, ...], "state", "start", "key"}], "columns": [{"key", "label"}], "total"}``.

    ``stops`` are the columns, left to right, two or more. A row's ``path`` names the box
    it is at in each, one after the other. One that misses columns at either end has to
    give, as its ``start``, the key of the column it starts at. A null is a stop nobody
    knows, and has a box that says so. Boxes of one name in two columns are two boxes.
    A box's place is by its number of flows, or by its stop's ``order``, which then
    names every box there.

    ``scale`` is every state a flow may be in, ``[{"key", "label", "colour"}]``, in the
    order they lie in a box, and is the key; every row then needs a state it has.
    ``empty`` is the key of the state that means nobody looked: its flows are an empty frame.

    A reader who selects a box, a ribbon or a state has its flows listed.
    ``columns`` are the fields of a row the list shows (``path`` and ``state`` are two
    of them), and without it the list has those two; the state is always there.
    ``names`` is one of those fields, the one that says whose flow it is: it is listed for each path in the
    table as well. Anything else in ``columns`` is only in that list, which needs
    the page's script, so give the rows a `filter_table` too where it matters.

    A row may have a ``key``, and one given twice is refused; a ``total`` in the data that
    is not the number of rows is refused too. The total under the drawing is counted
    from what is drawn. The most one diagram takes is `FLOW_LIMIT` rows. Fields of a
    row that nothing names are neither read nor checked, so the rows can be those of a `filter_table`."""
    said, steps = _words(words, FLOW_WORDS), _scale(scale)
    where = _path(path)
    node = value_at(tree, path)
    if not isinstance(node, Mapping) or not isinstance(node.get("rows"), (list, tuple)):
        raise ChartError(f"{where}: a flow diagram is an object with stops and a list of rows")
    rows, stops = node["rows"], node.get("stops") or []
    cols = _heads(stops, "stop")
    if len(cols) < 2:
        raise ChartError(f"{where}: a flow diagram needs two stops or more, and there are {len(cols)}")
    if not 0 < len(rows) <= FLOW_LIMIT:
        raise ChartError(f"{where}: there are {len(rows):,} rows to draw, and a diagram takes from 1 to {FLOW_LIMIT:,}")
    total = _count(node.get("total"), f"{where}: the total")
    if total is not None and total != len(rows):
        raise ChartError(f"{where}: the total is given as {_say(total)}, and there are {len(rows):,} rows")
    if empty:
        _in_scale(empty, steps or {}, where)
    flows = _flows(rows, cols, steps, where, said)
    columns = _nodes(flows, rows, stops, cols, where, said)
    ranks: dict[str | None, int] = {k: s.place for k, s in (steps or {}).items()} or {None: 0}
    ribbons = _ribbons(flows, columns, ranks)
    laid = _lay_out(columns, ribbons, flows, ranks, cols, said)
    drawn = _all_drawn(ribbons, flows, laid.unit, where)

    shown = _heads(node.get("columns") or [{"key": "path", "label": said["path"]}], "column")
    if "state" not in dict(shown) and steps:
        shown.append(("state", said["state"]))
    fields = [_keyed(row, f"{where}: row {i}") for i, row in enumerate(rows, 1)]
    for key, _ in [*shown, *([(names, "")] if names else [])]:
        if not any(key in f for f in fields):
            raise ChartError(f"{where}: no row has {key!r}")
    whole = [" → ".join(f.stops) for f in flows]

    def cell(i: int, key: str) -> str | list[str]:
        if key == "path":
            return whole[i]
        state = flows[i].state
        if key == "state" and steps and state is not None:
            return steps[state].label
        return _plain(fields[i].get(key), f"{where}: row {i + 1}, {key!r}", said)

    whose = [cell(i, names) if names else "" for i in range(len(flows))]
    looks: dict[str | None, str] = {
        k: f'pk-dg-c{" pk-fl-empty" if k == empty else ""}" style="--pk-ch-l:{s.light};--pk-ch-d:{s.dark}"' for k, s in (steps or {}).items()
    } or {None: 'pk-dg-c" style="--pk-ch-l:var(--brand);--pk-ch-d:var(--brand)"'}

    # The key, the total and the table are counted from the ribbons that are drawn.
    held = Counter(flows[i].state for i in {i for r in ribbons for i in r.flows})
    key = "".join(f'<li data-pk-state="{s.place}"><span class="pk-dg-sw {looks[k]} aria-hidden="true"></span>{_e(s.label)}: <b>{held[k]:,}</b></li>'
                  for k, s in (steps or {}).items()) + f'<li>{_e(said["total"])}: <b>{drawn:,}</b></li>'
    groups: dict[tuple[int, str, str | None], list[int]] = {}
    for i, f in enumerate(flows):
        groups.setdefault((f.start, whole[i], f.state), []).append(i)
    body = ""
    for (_, way, state), held_by in sorted(groups.items(), key=lambda g: (g[0][0], -len(g[1]), g[0][1], ranks[g[0][2]])):
        every = dict.fromkeys(n for i in held_by for n in ([whose[i]] if isinstance(whose[i], str) else whose[i]))
        body += (f'<tr><th scope="row">{_e(way)}</th>' + (f"<td>{_e(steps[state].label)}</td>" if steps and state is not None else "")
                 + (f'<td>{_e("; ".join(sorted(map(str, every))))}</td>' if names else "") + f'<td class="num">{len(held_by):,}</td></tr>')
    heads = [said["path"], *([said["state"]] if steps else []), *([dict(shown).get(names, names)] if names else [])]
    table = (f'<details class="pk-dg-table"><summary>{_e(said["table"])}</summary><div class="pk-tablewrap"><table><thead><tr>'
             + "".join(f'<th scope="col">{_e(h)}</th>' for h in heads) + f'<th scope="col" class="num">{_e(said["count"])}</th></tr></thead>'
             f'<tbody>{body}</tbody><tfoot><tr><th scope="row" colspan="{len(heads)}">{_e(said["total"])}</th>'
             f'<td class="num">{sum(map(len, groups.values())):,}</td></tr></tfoot></table></div></details>')
    data = json.dumps({"columns": [label for _, label in shown], "states": [s.label for s in (steps or {}).values()],
                       "words": {k: said[k] for k in ("flow", "flows", "hint", "keys", "select", "more", "listed", "clear")}}, ensure_ascii=False)
    # One flow to a line, so that a change to one is a change to one line of the page.
    lines = ",\n".join(json.dumps({"c": [cell(i, k) for k, _ in shown], "s": ranks[f.state], "n": whose[i]}, ensure_ascii=False)
                       for i, f in enumerate(flows))
    packed = f'{data[:-1]}, "flows": [\n{lines}\n]}}'.replace("<", "\\u003c")
    return _figure("flow", title, labelled_by,
                   f'<ul class="pk-ch-line pk-fl-key">{key}</ul><p class="pk-fl-width">{_e(said["width"])}</p>'
                   f'<p class="pk-dg-wide{"" if laid.width <= _WIDTH else " pk-dg-wider"}">{_e(said["wide"])}</p>'
                   f'<div class="pk-dg-scroll">{_svg(laid, columns, ribbons, cols, looks, said)}</div>'
                   f'<script type="application/json" class="pk-fl-data">{packed}</script>{table}', note)
