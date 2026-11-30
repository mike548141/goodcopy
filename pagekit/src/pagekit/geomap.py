"""A map of places: coastlines, a dot for each place with its label set out to
one side, and the detail behind each dot shown when the reader points at it or
selects it (the ``map`` feature in kit.js and kit.css).

`geomap()` returns a ``<figure class="pk-map">`` for a page's content. The
coastline comes from the bundled atlas (`ATLAS`), so a page names only its
frame and its places. Where a frame spans two land masses with wide sea
between them, a gap draws that sea narrower than scale, so the land gets the
room.

With scripting off, or on paper, every place's detail shows as a list under
the map.
"""
from __future__ import annotations

import html as _html
import json
import math
from collections.abc import Iterable, Sequence
from functools import cache
from pathlib import Path
from typing import Any

#: Natural Earth's 1:50m countries, as TopoJSON, from the world-atlas
#: package, unchanged (NOTICE gives the version, the source and its terms).
ATLAS = Path(__file__).with_name("data") / "countries-50m.json"

Ring = list[tuple[float, float]]

_FS, _FS_SUB, _LINE, _GAP = 18, 16, 21, 12   # label sizes, line height, gap between labels
_REACH = 34                                    # dot to the near edge of its label


def _e(s: object) -> str:
    return _html.escape(str(s), quote=True)


@cache
def _atlas() -> tuple[tuple[str, tuple[tuple[tuple[float, float], ...], ...]], ...]:
    """Every country's outer rings as (id, rings), decoded once per process."""
    topo = json.loads(ATLAS.read_text(encoding="utf-8"))
    (sx, sy), (tx, ty) = topo["transform"]["scale"], topo["transform"]["translate"]
    arcs: list[list[tuple[float, float]]] = []
    for arc in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x += dx
            y += dy
            pts.append((x * sx + tx, y * sy + ty))
        arcs.append(pts)

    def ring(ids: list[int]) -> tuple[tuple[float, float], ...]:
        out: list[tuple[float, float]] = []
        for i in ids:
            seg = arcs[i] if i >= 0 else arcs[~i][::-1]
            out += seg if not out else seg[1:]
        return tuple(out)

    countries = []
    for g in topo["objects"]["countries"]["geometries"]:
        polys = g.get("arcs") or []
        if g.get("type") == "Polygon":
            polys = [polys]
        countries.append((str(g.get("id", "")), tuple(ring(p[0]) for p in polys if p)))
    return tuple(countries)


def land(countries: Iterable[str] | None = None) -> list[Ring]:
    """Outer coastline rings from the atlas: every country's, or only those
    whose numeric ISO country codes are named, as strings (``"036"``)."""
    want = None if countries is None else {str(c).zfill(3) for c in countries}
    return [list(r) for cid, rings in _atlas() if want is None or cid in want for r in rings]


def _text_width(text: str, size: float, bold: bool = False) -> float:
    """A label's width, estimated generously so labels never meet."""
    return len(text) * size * (0.58 if bold else 0.54)


def geomap(places: Sequence[dict], *, frame: dict, gaps: Sequence[dict] = (),
           coast: Sequence[Ring] | None = None, label: str = "Map", width: int = 1200,
           hint: str = "Point at or select a dot to see what is there.", ident: str = "pk-map") -> str:
    """One map, as a ``<figure class="pk-map">``.

    ``frame`` is ``{"lon": [west, east], "lat": [north, south]}`` in degrees;
    a frame across the antimeridian counts its east edge on past it rather
    than going negative. The map is ``width`` units wide and as tall as the
    frame makes it.

    ``places`` are dicts:

    - ``name`` (the label), ``lon``, ``lat``;
    - ``sub``: a second, quieter line under the name;
    - ``side``: ``"left"`` or ``"right"`` of the dot (default right). Labels on
      one side that would meet are spread apart and lined up;
    - ``detail``: HTML (already escaped) shown when the reader points at or
      selects the place, and listed under the map on paper;
    - ``kind``: ``"point"`` (the default: a dot, a label and its detail) or
      ``"city"`` (a small mark and its name, for bearings; no detail).

    ``gaps`` draw wide seas narrower than scale: each is ``{"west_of": lon,
    "close": degrees}``, and land west of ``west_of`` is drawn ``close``
    degrees further east. Each land mass moves whole (by its middle), and a
    pair of break marks sits in the sea that is left. The map's accessible
    name then says the distance across it is not to scale.

    ``coast`` is the coastline as rings of (lon, lat); by default, every
    country in the atlas that reaches the frame.
    """
    west, east = (float(v) for v in frame["lon"])
    north, south = (float(v) for v in frame["lat"])
    if not (east > west and north > south):
        raise ValueError("frame needs lon [west, east] with east > west and lat [north, south] with north > south")

    centre = (west + east) / 2

    def wrap(lon: float) -> float:
        """The same longitude, taken round the world to nearest the frame."""
        return lon + 360 * round((centre - lon) / 360)

    def shift(lon: float) -> float:
        return sum(float(g["close"]) for g in gaps if lon < float(g["west_of"]))

    x0 = west + shift(west)
    kx = width / (east + shift(east) - x0)
    ky = kx / math.cos(math.radians((north + south) / 2))
    height = (north - south) * ky

    def at(lon: float, lat: float, moved: float | None = None) -> tuple[float, float]:
        if moved is None:
            lon = wrap(lon)
        return ((lon + (shift(lon) if moved is None else moved) - x0) * kx, (north - lat) * ky)

    out: list[str] = []
    west_edge: dict[int, float] = {}
    east_edge: dict[int, float] = {}
    for ring in (land() if coast is None else coast):
        if len(ring) < 3:
            continue
        ring = _whole(ring)
        lons = [lo for lo, _ in ring]
        turn = wrap((min(lons) + max(lons)) / 2) - (min(lons) + max(lons)) / 2
        ring = [(lo + turn, la) for lo, la in ring]
        lons = [lo for lo, _ in ring]
        if max(lons) < west - 2 or min(lons) > east + 2 or max(la for _, la in ring) < south - 2 \
                or min(la for _, la in ring) > north + 2:
            continue
        mid = (min(lons) + max(lons)) / 2
        moved = shift(mid)
        pts = [at(lo, la, moved) for lo, la in ring]
        seen = [x for x, y in pts if 0 <= y <= height]
        for i, g in enumerate(gaps):
            if seen and mid < float(g["west_of"]):
                west_edge[i] = max(west_edge.get(i, -math.inf), max(seen))
            elif seen:
                east_edge[i] = min(east_edge.get(i, math.inf), min(seen))
        out.append('<path class="pk-map-land" d="M' + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + ' Z"/>')
    labels = _layout([p for p in places if p.get("kind", "point") == "point"], at)
    for i, _ in enumerate(gaps):
        if i in west_edge and i in east_edge and east_edge[i] > west_edge[i]:
            gx = (west_edge[i] + east_edge[i]) / 2
            out.append(f'<path class="pk-map-break" d="{_breaks(gx, height, labels)}"/>')
    vx0 = min([0.0] + [lb["x"] - lb["w"] - 8 for lb in labels if lb["side"] == "left"])
    vx1 = max([float(width)] + [lb["x"] + lb["w"] + 8 for lb in labels if lb["side"] == "right"])
    vy0 = min([0.0] + [lb["y"] - 6 for lb in labels])
    vy1 = max([height] + [lb["y"] + lb["h"] + 6 for lb in labels])

    items: list[str] = []
    for n, lb in enumerate(labels):
        p, side = lb["p"], lb["side"]
        anchor = "end" if side == "left" else "start"
        edge = lb["x"] + (6 if side == "left" else -6)
        mid_y = min(max(lb["my"], lb["y"] + 8), lb["y"] + lb["h"] - 6)   # level with the dot where it can be
        has = bool(p.get("detail"))
        rid = _e(f"{ident}-{n + 1}")
        attrs = (f' class="pk-map-pt" data-pk-place="{rid}" data-side="{side}" tabindex="0" role="button" '
                 f'aria-expanded="false" aria-controls="{rid}"') if has else ' class="pk-map-pt pk-map-plain"'
        box_x = lb["x"] - lb["w"] if side == "left" else lb["x"]
        bits = [f"<g{attrs}>",
             f'<path class="pk-map-lead" d="M{edge:.1f},{mid_y:.1f} L{lb["mx"]:.1f},{lb["my"]:.1f}"/>',
             f'<rect class="pk-map-hit" x="{box_x:.1f}" y="{lb["y"] - 3:.1f}" width="{lb["w"]:.1f}" height="{lb["h"] + 6:.1f}"/>',
             f'<circle class="pk-map-hit" cx="{lb["mx"]:.1f}" cy="{lb["my"]:.1f}" r="14"/>',
             f'<circle class="pk-map-dot" cx="{lb["mx"]:.1f}" cy="{lb["my"]:.1f}" r="7"/>',
             f'<text class="pk-map-name" x="{lb["x"]:.1f}" y="{lb["y"] + 16:.1f}" text-anchor="{anchor}">{_e(p["name"])}</text>']
        if p.get("sub"):
            bits.append(f'<text class="pk-map-sub" x="{lb["x"]:.1f}" y="{lb["y"] + 16 + _LINE:.1f}" '
                     f'text-anchor="{anchor}">{_e(p["sub"])}</text>')
        bits.append("</g>")
        out.append("".join(bits))
        if has:
            items.append(f'<li id="{rid}"><strong class="pk-map-title">{_e(p["name"])}</strong>{p["detail"]}</li>')
    for p in places:
        if p.get("kind") == "city":
            cx, cy = at(float(p["lon"]), float(p["lat"]))
            out.append(f'<g class="pk-map-city"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.5"/>'
                       f'<text x="{cx + 9:.1f}" y="{cy + 5:.1f}">{_e(p["name"])}</text></g>')

    name = label + (" (distances across the sea are not to scale)" if gaps else "")
    vb = f"{vx0:.0f} {vy0:.0f} {vx1 - vx0:.0f} {vy1 - vy0:.0f}"
    svg = (f'<svg viewBox="{vb}" role="img" aria-label="{_e(name)}" data-pk-motion="off">'
           f'<rect class="pk-map-sea" x="{vx0:.0f}" y="{vy0:.0f}" width="{vx1 - vx0:.0f}" height="{vy1 - vy0:.0f}"/>'
           + "".join(out) + "</svg>")
    tail = (f'<p class="pk-map-hint">{_e(hint)}</p><ul class="pk-map-list">{"".join(items)}</ul>' if items else "")
    return f'<figure class="pk-map" id="{_e(ident)}">{svg}{tail}</figure>'


def _breaks(gx: float, height: float, labels: list[dict]) -> str:
    """Two break marks (a pair of short waves) in a narrowed sea at ``gx``,
    at the heights nearest a third and two thirds down that no label covers."""
    def clear(y: float) -> bool:
        return not any((lb["x"] - lb["w"] if lb["side"] == "left" else lb["x"]) - 14 < gx
                       < (lb["x"] if lb["side"] == "left" else lb["x"] + lb["w"]) + 14
                       and lb["y"] - 16 < y < lb["y"] + lb["h"] + 16 for lb in labels)
    free = [y for y in (height * k / 40 for k in range(4, 37)) if clear(y)]
    picks: list[float] = []
    for want in (height / 3, height * 2 / 3):
        best = min((y for y in free if all(abs(y - q) > height / 6 for q in picks)), key=lambda y: abs(y - want), default=None)
        if best is not None:
            picks.append(best)
    return " ".join(f"M{gx + dx - 9:.1f},{y + 7:.1f} q4.5,-7 9,-7 t9,-7" for y in picks for dx in (-4, 4))


def _whole(ring: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    """A ring that crosses 180° made continuous: each point within 180° of the
    last, so the ring is one shape rather than two ends of the world."""
    out: list[tuple[float, float]] = []
    turn = 0.0
    for n, (lo, la) in enumerate(ring):
        if n:
            step = lo - ring[n - 1][0]
            turn += -360 if step > 180 else 360 if step < -180 else 0
        out.append((lo + turn, la))
    return out


def _layout(points: list[dict], at: Any) -> list[dict]:
    """Each point's label beside its dot, on its side; labels on one side that
    would meet are gathered into a column and spread evenly about their dots."""
    labels = []
    for p in points:
        mx, my = at(float(p["lon"]), float(p["lat"]))
        side = "left" if p.get("side") == "left" else "right"
        h = _LINE * (2 if p.get("sub") else 1)
        w = max(_text_width(str(p["name"]), _FS, True), _text_width(str(p.get("sub") or ""), _FS_SUB))
        labels.append({"p": p, "mx": mx, "my": my, "side": side, "w": w, "h": h,
                       "x": mx - _REACH if side == "left" else mx + _REACH, "y": my - h / 2})
    for side in ("left", "right"):
        cols = [[lb] for lb in sorted((lb for lb in labels if lb["side"] == side), key=lambda lb: lb["my"])]
        while True:
            for col in cols:
                x = min(lb["x"] for lb in col) if side == "left" else max(lb["x"] for lb in col)
                y = sum(lb["my"] for lb in col) / len(col) - (sum(lb["h"] for lb in col) + _GAP * (len(col) - 1)) / 2
                for lb in col:
                    lb["x"], lb["y"] = x, y
                    y += lb["h"] + _GAP
            for i in range(len(cols) - 1):
                a, b = cols[i], cols[i + 1]
                if b[0]["y"] < a[-1]["y"] + a[-1]["h"] + _GAP and _meet(a, b, side):
                    cols[i:i + 2] = [a + b]
                    break
            else:
                break
    return labels


def _meet(a: list[dict], b: list[dict], side: str) -> bool:
    def span(col: list[dict]) -> tuple[float, float]:
        if side == "left":
            return min(lb["x"] - lb["w"] for lb in col), max(lb["x"] for lb in col)
        return min(lb["x"] for lb in col), max(lb["x"] + lb["w"] for lb in col)
    (a0, a1), (b0, b1) = span(a), span(b)
    return a0 < b1 and b0 < a1
