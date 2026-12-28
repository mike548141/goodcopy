#!/usr/bin/env python3
"""Build examples/counts.html: every chart of counts, a crosstab and a table to filter.

The subject is an invented folk museum's summer of mending its collection of
kites, and every name and figure is made up. The data is one tree, as a JSON file
would hold it, and each piece is drawn from a path into it. It holds a count of
zero, one nobody took, and one far smaller than the rest, because those are what a
chart most easily gets wrong.

    python3 examples/counts.py [-o OUT.html]

The page is built on demand and not kept in the repository (it is ignored).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
import pagekit  # noqa: E402

#: How a kite flew on the test day, best first. Three steps of one scale.
FLIGHT = [
    {"key": "soared", "label": "Soared", "colour": "#1f6f8b"},
    {"key": "wobbled", "label": "Wobbled", "colour": "#c98a1b"},
    {"key": "grounded", "label": "Stayed on the grass", "colour": "#8c4a6b"},
]

#: (kite, shape, tail in metres, who mended it, flight). A tail nobody measured is None.
KITES: list[tuple[str, str, float | None, list[str], str]] = [
    ("Marigold", "Diamond", 2.5, ["Pia"], "soared"),
    ("Old Thunder", "Box", 0, ["Pia", "Tomas"], "wobbled"),
    ("Lantern", "Box", 0, ["Wren"], "soared"),
    ("Pickle", "Diamond", 3.25, [], "grounded"),
    ("Sunday Best", "Delta", 1.8, ["Tomas"], "soared"),
    ("The Heron", "Delta", None, ["Wren", "Pia"], "soared"),
    ("Biscuit", "Diamond", 2.5, ["Wren"], "wobbled"),
]

SHAPES = ("Box", "Delta", "Diamond", "Sled")


def tree() -> dict[str, Any]:
    """The museum's data. The crosstab is counted from the rows it stands beside."""
    def cells(shape: str) -> list[int]:
        return [sum(k[1] == shape and k[4] == step["key"] for k in KITES) for step in FLIGHT]
    return {
        "season": {
            "visitors": {"walked": {"count": 1184, "label": "Came on foot"}, "bus": {"count": 652, "label": "Came by bus"},
                         "boat": {"count": 3, "label": "Rowed over"}, "balloon": {"count": 0, "label": "Came by balloon"}},
            "materials": {"Ripstop nylon": 41.5, "Rice paper": 12.25, "Silk": 0, "Cotton": None, "Newspaper": 0.5},
            "workshops": {"Tails": 6, "Bridles": 4, "Painting": 9, "Reels": 0},
        },
        "flights": {step["key"]: sum(k[4] == step["key"] for k in KITES) for step in FLIGHT},
        "shape_by_flight": {
            "row_label": "Shape", "cols": [{"key": s["key"], "label": s["label"]} for s in FLIGHT],
            "rows": [{"key": s, "label": s, "cells": cells(s)} for s in SHAPES],
            "totals": True, "row_key": "shape", "col_key": "flight",
        },
        "kites": {
            "columns": [{"key": "name", "label": "Kite"}, {"key": "shape", "label": "Shape"}, {"key": "tail", "label": "Tail (m)"},
                        {"key": "menders", "label": "Mended by"}, {"key": "flight", "label": "On the day"}],
            "facets": [{"key": "shape", "label": "Shape"}, {"key": "menders", "label": "Mended by"}],
            "rows": [dict(zip(("name", "shape", "tail", "menders", "flight"), k, strict=True)) for k in KITES],
        },
    }


def body(data: dict[str, Any]) -> str:
    # Made first: the crosstab above it on the page links into it, and is checked against its rows.
    table = pagekit.filter_table(data, "kites", ident="kites", title="Every kite mended this summer",
                                 scales={"flight": FLIGHT}, also=["flight"])
    return "".join([
        "<h2>Who came</h2><p>The path along the shore was open all summer.</p>",
        pagekit.stacked_bar(data, "season.visitors", title="How visitors reached the museum", part="Way here", unit="Visitors"),
        "<h2>What the menders used</h2><p>Nobody measured the cotton before it was cut.</p>",
        pagekit.ranked_bars(data, "season.materials", title="Cloth and paper used", part="Material", unit="Square metres",
                            whole=True),
        "<h2>Workshops</h2>",
        pagekit.unit_chart(data, "season.workshops", title="Workshops that covered each subject", unit="Workshops",
                           note="Some covered more than one, so they are not added up."),
        "<h2>The test day</h2><p>Each mended kite had one try, in a light wind.</p>",
        pagekit.strip_bar(data, "flights", title="How the kites flew", scale=FLIGHT),
        pagekit.crosstab(data, "shape_by_flight", title="Flights by shape of kite", scale=FLIGHT, table=table),
        table,
    ])


def build() -> str:
    return pagekit.page(
        "A summer of kites", body=body(tree()), lead="What an invented folk museum mended, and how it flew.",
        byline="An invented museum", meta=["Invented content"], description="A PageKit example page with invented content.",
        footer="An invented museum · invented content for showing the template")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", type=Path, default=HERE / "counts.html")
    args = ap.parse_args()
    args.out.write_text(build(), encoding="utf-8")
    probs = pagekit.check(args.out.read_text(encoding="utf-8"))
    print(f"wrote {args.out}" + ("" if not probs else "; " + "; ".join(probs)))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
