"""Boxes in bands: where each goes, and a picture of them for a page's content.

`lay_out` is the one place that decides where a band and a box sit, and how tall
each is. The report page (`reportview`) places its picture of an estate with it, and
`box_picture` here draws any other. A band is a strip across the page, its boxes
stand three to a row, and a row is as tall as the words of its fullest box need:
nothing is ever cut short to fit.

`box_picture` draws the value at a path in a tree: ``bands``, ``edges``,
``legend`` and ``caveats``, the shape a report view gives its own picture. What a
box says of itself is the data's, and nothing here works it out. Relations are a
table under the picture and not lines over it, because a line says that two boxes
are joined and the table says how, and how anyone knows.

The styles are in ``diagrams.css``. All text given here is escaped.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from .counts import COUNT_WORDS, ChartError, _blank, _e, _figure, _in_scale, _once, _path, _scale, _show, _Step, _text, _words, value_at

#: The words `box_picture` writes itself, each replaceable with ``words=``.
BOX_WORDS: dict[str, str] = {
    "none": COUNT_WORDS["none"],
    "wide": "The picture is wider than this screen: scroll it sideways.",
    "table": "The same picture as a table",
    "band": "Band",
    "box": "Box",
    "about": "About it",
    "state": "State",
    "figure": "What it shows",
    "between": "Between",
    "meaning": "What it means",
    "known": "How we know",
}

# ── where everything goes, in the drawing's own units ────────────────────────

WIDTH, PAD, GAP, ACROSS = 900, 16, 14, 3
BOX_W = (WIDTH - 2 * PAD - (ACROSS - 1) * GAP) // ACROSS
BOX_H, BAND_HEAD, BAND_GAP = 108, 30, 12
#: How many characters a line of a box's name, and of the words under it, holds.
LABEL_CHARS, UNDER_CHARS = 30, 32
#: The first line's place in a box, and how far down each kind of line moves the next.
_TOP, _LABEL_LINE, _UNDER_LINE = 20, 18, 17
#: The same for a band's own words, which have the whole width.
_HEAD_CHARS, _NOTE_CHARS = 84, 125


def wrap(text: Any, width: int) -> list[str]:
    """``text`` in lines of at most ``width`` characters, broken between words. A word
    longer than that has a line of its own, whole."""
    lines: list[str] = []
    for word in str(text or "").split():
        if lines and len(lines[-1]) + 1 + len(word) <= width:
            lines[-1] += " " + word
        else:
            lines.append(word)
    return lines


def box_height(label: int, under: int, foot: int = 1) -> int:
    """The height a box needs for so many lines of name, of words under it, and at its foot."""
    return max(BOX_H, _TOP + _LABEL_LINE * max(label, 1) + _UNDER_LINE * (max(under, 1) + foot - 1) + 18)


def lay_out(picture: Mapping[str, Any], height: Callable[[Mapping[str, Any]], int],
            head: Callable[[Mapping[str, Any]], int] = lambda band: BAND_HEAD) -> dict[str, Any]:
    """The picture with a place for each band and box: bands down the page in the
    order given, boxes three to a row, each row as tall as its tallest box.

    ``height`` says how tall a box has to be, and ``head`` how much room a band's own
    words take above its boxes."""
    if not picture:
        return {}
    bands, y = [], PAD
    for band in picture.get("bands") or []:
        nodes, placed, top = band.get("nodes") or [], [], y + head(band)
        rows = [nodes[i:i + ACROSS] for i in range(0, len(nodes), ACROSS)] or [[]]
        for row in rows:
            tall = max(map(height, row), default=BOX_H)
            placed += [{**n, "x": PAD + i * (BOX_W + GAP), "y": top, "w": BOX_W, "h": tall} for i, n in enumerate(row)]
            top += tall + GAP
        tall = top - GAP + PAD - y
        bands.append({**band, "nodes": placed, "x": 0, "y": y, "w": WIDTH, "h": tall})
        y += tall + BAND_GAP
    return {**picture, "bands": bands, "width": WIDTH, "height": y - BAND_GAP + PAD}


# ── a picture for a page's content ───────────────────────────────────────────

_DASHES = {"": "", "dashed": ' stroke-dasharray="6 4"', "dotted": ' stroke-dasharray="2 3"'}


def _cut(text: str, width: int) -> list[str]:
    """`wrap`, with a word too long for a line cut across as many as it needs, so that
    no name runs out of its box."""
    words = [w[i:i + width] for w in text.split() for i in range(0, len(w), width)]
    return wrap(" ".join(words), width)


def _list(node: Mapping[str, Any], key: str, where: str) -> Sequence[Mapping[str, Any]]:
    held = node.get(key) or []
    if isinstance(held, (str, Mapping)) or not isinstance(held, Sequence):
        raise ChartError(f"{where}: {key} must be a list, not {_show(held)}")
    for item in held:
        if not isinstance(item, Mapping):
            raise ChartError(f"{where}: each of {key} must be an object, not {_show(item)}")
    return held


def _said(node: Mapping[str, Any], key: str, where: str) -> str:
    value = node.get(key)
    text = "" if value is None else _text(value, f"{where}: {key}")
    return " ".join(text.split()) if not _blank(text) else ""


def _read(node: Mapping[str, Any], steps: Mapping[str, _Step], empty: str, where: str) -> list[dict[str, Any]]:
    """The bands and boxes as they are drawn: checked, their words as lines."""
    bands: list[dict[str, Any]] = []
    for b, band in enumerate(_list(node, "bands", where), 1):
        label = _said(band, "label", f"{where}: band {b}")
        if not label:
            raise ChartError(f"{where}: band {b} has no label")
        if band.get("nodes") is None:
            raise ChartError(f"{where}: the band {label!r} has no nodes; give an empty list for a band with no boxes")
        note = _said(band, "note", f"{where}: the band {label!r}")
        boxes = []
        for i, box in enumerate(_list(band, "nodes", f"{where}: the band {label!r}"), 1):
            name = _said(box, "label", f"{where}: box {i} of {label!r}")
            if not name:
                raise ChartError(f"{where}: box {i} of {label!r} has no label")
            at = f"{where}: the box {name!r}"
            if box.get("state") is None:
                raise ChartError(f"{at} has no state; give one of {', '.join(steps)}")
            step = _in_scale(_text(box["state"], f"{at}: state"), steps, at)
            outline = _said(box, "outline", at)
            if outline not in _DASHES:
                raise ChartError(f"{at}: outline is 'dashed' or 'dotted', not {outline!r}")
            detail, more = _said(box, "detail", at), _said(box, "note", at)
            # A box nobody looked into says why before it says what it is.
            under = (more or detail) if step is steps.get(empty) else (detail or more)
            figure = _said(box, "figure", at) or step.label
            boxes.append({"id": _said(box, "id", at), "label": name, "state": step, "empty": step is steps.get(empty),
                          "outline": outline, "about": [t for t in dict.fromkeys((detail, more)) if t], "figure": figure,
                          "lines": _cut(name, LABEL_CHARS), "under": _cut(under, UNDER_CHARS), "foot": _cut(figure, UNDER_CHARS)})
        # Capitals with space between them: about 10 units each, and the note's letters 6.6.
        beside = len(label) * 10.2 + 14 + len(note) * 6.6 <= WIDTH - 36
        bands.append({"id": _said(band, "id", f"{where}: the band {label!r}"), "label": label, "nodes": boxes, "note": note,
                      "lines": _cut(label, _HEAD_CHARS), "beside": beside, "under": [] if beside else _cut(note, _NOTE_CHARS)})
    if not any(band["nodes"] for band in bands):
        raise ChartError(f"{where}: there are no boxes to draw")
    _once((i for band in bands for i in (band["id"], *(n["id"] for n in band["nodes"])) if i), f"{where}: the id")
    return bands


def _svg(laid: Mapping[str, Any]) -> str:
    def line(cls: str, x: int, y: int, inner: str) -> str:
        return f'<text class="{cls}" x="{x}" y="{y}">{inner}</text>'
    out = f'<svg class="pk-bx-svg" viewBox="0 0 {laid["width"]} {laid["height"]}" aria-hidden="true" focusable="false" data-pk-motion="off">'
    for band in laid["bands"]:
        x, y = band["x"] + 18, band["y"] + 19
        out += f'<rect class="pk-bx-band" x="{band["x"] + 4}" y="{band["y"]}" width="{band["w"] - 8}" height="{band["h"]}" rx="8"/>'
        for i, words in enumerate(band["lines"]):
            last = i == len(band["lines"]) - 1 and band["note"] and band["beside"]
            beside = f' <tspan class="pk-bx-note" dx="10">{_e(band["note"])}</tspan>' if last else ""
            out += line("pk-bx-head", x, y, f'<tspan class="pk-bx-name">{_e(words)}</tspan>{beside}')
            y += _UNDER_LINE
        for words in band["under"]:
            out += line("pk-bx-note", x, y, _e(words))
            y += _UNDER_LINE
        for box in band["nodes"]:
            step, x, y = box["state"], box["x"] + 10, box["y"] + _TOP
            out += (f'<rect class="pk-bx-box{" pk-bx-empty" if box["empty"] else ""} pk-dg-c" style="--pk-ch-l:{step.light};--pk-ch-d:{step.dark}" '
                    f'x="{box["x"]}" y="{box["y"]}" width="{box["w"]}" height="{box["h"]}" rx="6"{_DASHES[box["outline"]]}/>')
            for words in box["lines"]:
                out += line("pk-bx-label", x, y, _e(words))
                y += _LABEL_LINE
            for words in box["under"]:
                out += line("pk-bx-under", x, y, _e(words))
                y += _UNDER_LINE
            y = box["y"] + box["h"] - 9 - _UNDER_LINE * (len(box["foot"]) - 1)
            for words in box["foot"]:
                out += line("pk-bx-foot", x, y, _e(words))
                y += _UNDER_LINE
    return out + "</svg>"


def box_picture(tree: Any, path: str | Sequence[str] = "", *, scale: Sequence[Mapping[str, Any]], title: str = "",
                labelled_by: str = "", empty: str = "", note: str = "", words: Mapping[str, str] | None = None) -> str:
    """Boxes in bands, each box in the colour of its state.

    The value at ``path`` is ``{"bands": [{"id", "label", "note", "nodes": [{"id",
    "label", "detail", "note", "state", "figure", "outline"}]}], "edges": [{"frm",
    "to", "label", "how_known_label"}], "legend": [{"state", "label"}], "caveats":
    [text]}``. Bands go down the page and boxes three to a row, in the order given.
    Only a band's label and nodes, and a box's label and state, have to be there.

    ``scale`` is every state a box may be in, ``[{"key", "label", "colour"}]``, and is
    the picture's key; a state it does not have is refused. The data's ``legend`` gives
    a label to a step that has none. ``empty`` is the key of the state
    that means nobody looked: its boxes are an empty frame, and say their ``note``
    (why) before their ``detail`` (what it is). Every other box says its detail first.

    ``figure`` is the line at a box's foot, in bold, such as what was counted there.
    It should say in words what the colour says; without one the box has the name of its state. ``outline`` is
    ``"dashed"`` or ``"dotted"``, and the key does not explain it, so the box's words should.

    ``edges`` are a table under the picture. An end is the id of a band or a box, and
    is written by its label; one that is neither is written as it is given. ``caveats``
    and ``note`` go under that.

    The drawing is hidden from a screen reader, and a table holds every word of it,
    with the detail and the note of each box both. No field but these is read."""
    said = _words(words, BOX_WORDS)
    where = _path(path)
    node = value_at(tree, path)
    if not isinstance(node, Mapping):
        raise ChartError(f"{where}: a picture is an object with bands, not {_show(node)}")
    legend = {}
    for item in _list(node, "legend", where):
        if item.get("state") is None:
            raise ChartError(f"{where}: an entry of the legend has no state")
        legend[_text(item["state"], f"{where}: a state in the legend")] = item.get("label")
    steps = _scale([{"label": legend.get(str(s.get("key"))), **{k: v for k, v in s.items() if k != "label" or v not in (None, "")}}
                    if isinstance(s, Mapping) else s for s in scale]
                   if isinstance(scale, Sequence) and not isinstance(scale, str) else scale)
    if steps is None:
        raise ChartError("a picture of boxes needs a scale, the states a box may be in")
    for key in [*legend, *([empty] if empty else [])]:
        _in_scale(key, steps, where)
    bands = _read(node, steps, empty, where)
    laid = lay_out({"bands": bands}, lambda n: box_height(len(n["lines"]), len(n["under"]), len(n["foot"])),
                   lambda b: BAND_HEAD + _UNDER_LINE * (len(b["lines"]) + len(b["under"]) - 1))

    key = "".join(f'<li><span class="pk-dg-sw{" pk-bx-empty" if step is steps.get(empty) else ""} pk-dg-c" aria-hidden="true" '
                  f'style="--pk-ch-l:{step.light};--pk-ch-d:{step.dark}"></span>{_e(step.label)}</li>' for step in steps.values())
    rows = ""
    for band in bands:
        cells = [f'<th scope="row">{_e(n["label"])}</th><td>{"<br>".join(map(_e, n["about"]))}</td>'
                 f'<td>{_e(n["state"].label)}</td><td>{_e(n["figure"])}</td>' for n in band["nodes"]] or [f'<td colspan="4">{_e(said["none"])}</td>']
        about = f'<br><small>{_e(band["note"])}</small>' if band["note"] else ""
        rows += f'<tbody><tr><th scope="rowgroup" rowspan="{len(cells)}">{_e(band["label"])}{about}</th>{"</tr><tr>".join(cells)}</tr></tbody>'
    heads = "".join(f'<th scope="col">{_e(said[k])}</th>' for k in ("band", "box", "about", "state", "figure"))
    table = (f'<details class="pk-dg-table"><summary>{_e(said["table"])}</summary><div class="pk-tablewrap"><table><thead><tr>{heads}</tr></thead>'
             f"{rows}</table></div></details>")
    caveats = node.get("caveats") or []
    if isinstance(caveats, str) or not isinstance(caveats, Sequence):
        raise ChartError(f"{where}: caveats must be a list of text, not {_show(caveats)}")
    under = " ".join(_text(c, f"{where}: a caveat") for c in caveats)
    return _figure("boxes", title, labelled_by,
                   f'<p class="pk-dg-wide">{_e(said["wide"])}</p><div class="pk-dg-scroll">{_svg(laid)}</div>'
                   f'<ul class="pk-ch-line">{key}</ul>{table}{_edges(node, bands, said, where)}'
                   + (f'<p class="pk-ch-note">{_e(under)}</p>' if under else ""), note)


def _edges(node: Mapping[str, Any], bands: Sequence[Mapping[str, Any]], said: Mapping[str, str], where: str) -> str:
    names = {n["id"]: n["label"] for band in bands for n in (band, *band["nodes"]) if n["id"]}
    lines = []
    for i, edge in enumerate(_list(node, "edges", where), 1):
        ends = [_said(edge, k, f"{where}: edge {i}") for k in ("frm", "to")]
        if not all(ends):
            raise ChartError(f"{where}: edge {i} needs both of its ends, frm and to")
        lines.append((" → ".join(names.get(e, e) for e in ends), _said(edge, "label", f"{where}: edge {i}"),
                      _said(edge, "how_known_label", f"{where}: edge {i}")))
    if not lines:
        return ""
    known = any(line[2] for line in lines)
    heads = "".join(f'<th scope="col">{_e(said[k])}</th>' for k in ("between", "meaning", *(["known"] if known else [])))
    body = "".join(f'<tr><th scope="row">{_e(a)}</th><td>{_e(b)}</td>{f"<td>{_e(c)}</td>" if known else ""}</tr>' for a, b, c in lines)
    return f'<div class="pk-tablewrap"><table><thead><tr>{heads}</tr></thead><tbody>{body}</tbody></table></div>'
