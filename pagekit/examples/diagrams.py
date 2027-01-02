#!/usr/bin/env python3
"""Build examples/diagrams.html: two flow diagrams and a picture of boxes in bands.

The subject is an invented toy library and its autumn term, and every name and
number is made up. The first diagram has four stops, a toy whose shelf nobody wrote
down, and toys nobody looked over when they came back. In the second everything
passes through one desk, some flows start there and some end there.

    python3 examples/diagrams.py [-o OUT.html]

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

#: How a toy came back, and the toys nobody looked at.
BACK = [
    {"key": "whole", "label": "Came back whole", "colour": "#1f6f8b"},
    {"key": "worn", "label": "Came back worn", "colour": "#b5651d"},
    {"key": "unseen", "label": "Nobody looked", "colour": "#6b6b6b"},
]

#: (toy, given by, shelf, borrowed by, kept at, state). None is a shelf nobody wrote down.
TOYS: list[tuple[str, str, str | None, str, str, str]] = [
    ("Wooden ark", "Jumble sale", "Animals", "Families", "At home", "whole"),
    ("Tin rooster", "Jumble sale", "Animals", "Families", "At home", "worn"),
    ("Felt whale", "A knitting circle", "Animals", "Playgroup", "The hall", "whole"),
    ("Felt heron", "A knitting circle", "Animals", "Playgroup", "The hall", "whole"),
    ("Knitted eel", "A knitting circle", "Animals", "Families", "At home", "unseen"),
    ("Marble run", "Jumble sale", "Things that roll", "Families", "At home", "worn"),
    ("Hoop and stick", "Found in the loft", "Things that roll", "Playgroup", "The hall", "unseen"),
    ("Cable car", "Found in the loft", "Things that roll", "Families", "At home", "whole"),
    ("Spinning top", "Jumble sale", "Things that roll", "Playgroup", "The hall", "whole"),
    ("Kaleidoscope", "Found in the loft", None, "Families", "At home", "worn"),
    ("Shadow theatre", "A knitting circle", "Puzzles and plays", "Playgroup", "The hall", "whole"),
    ("Jigsaw of the moon", "Jumble sale", "Puzzles and plays", "Families", "At home", "unseen"),
    ("Jigsaw of a bog", "Jumble sale", "Puzzles and plays", "Families", "At home", "unseen"),
]


def tree() -> dict[str, Any]:
    """The library's data, as a JSON file would hold it."""
    return {
        "term": {
            "stops": [{"key": "from", "label": "Where it came from"}, {"key": "shelf", "label": "Its shelf"},
                      {"key": "who", "label": "Who borrowed it"}, {"key": "kept", "label": "Where they kept it"}],
            "columns": [{"key": "toy", "label": "Toy"}, {"key": "path", "label": "Its way round"}, {"key": "state", "label": "How it came back"}],
            "rows": [{"key": toy, "toy": toy, "path": list(way), "state": state} for toy, *way, state in TOYS],
            "total": len(TOYS),
        },
        "desk": {
            "stops": [{"key": "in", "label": "Brought by"}, {"key": "desk", "label": "The front desk"}, {"key": "out", "label": "Passed to"}],
            "rows": [*[{"path": ["Post", "The front desk", "The mender"]}] * 3, *[{"path": ["By hand", "The front desk"], "start": "in"}] * 6,
                     {"path": ["Post", "The front desk"], "start": "in"}, *[{"path": ["The front desk", "The shelves"], "start": "desk"}] * 4],
        },
        "rooms": {
            "bands": [
                {"id": "front", "label": "Front room", "note": "Open to anyone on a Saturday", "nodes": [
                    {"id": "low", "label": "Low shelves", "detail": "Animals, and things that roll",
                     "state": "whole", "figure": "31 counted, all there"},
                    {"id": "window", "label": "Window seat", "detail": "Puzzles, which lose a piece a year",
                     "state": "worn", "figure": "4 of 12 short of a piece"},
                ]},
                {"id": "back", "label": "Back room", "nodes": [
                    {"id": "bench", "label": "Mending bench", "detail": "Whatever came back worn", "state": "worn", "figure": "9 waiting"},
                    {"id": "loft", "label": "The loft, and whatever is in the boxes under its window", "detail": "Given years ago",
                     "note": "Nobody has been up since the ladder broke", "state": "unseen", "figure": "nobody has counted it"},
                ]},
            ],
            "edges": [{"frm": "low", "to": "bench", "label": "Worn toys go back to be mended", "how_known_label": "Written in the day book"},
                      {"frm": "loft", "to": "front", "label": "Finds are put out in spring", "how_known_label": "Someone remembers it"}],
            "caveats": ["The rooms are drawn in the order a visitor meets them."],
        },
    }


def body(data: dict[str, Any]) -> str:
    return "".join([
        "<h2>A term of borrowing</h2><p>Thirteen toys went out and came back.</p>",
        pagekit.flow_diagram(data, "term", title="Each toy, from where it came from to where it was kept", scale=BACK, empty="unseen", names="toy"),
        "<h2>The front desk</h2><p>Everything passes over it, and some of it stays.</p>",
        pagekit.flow_diagram(data, "desk", title="What crossed the desk in a week",
                             words={"flow": "{n} parcel", "flows": "{n} parcels", "count": "Parcels"}),
        "<h2>The rooms</h2><p>What the autumn count found.</p>",
        pagekit.box_picture(data, "rooms", title="The library's two rooms", scale=BACK, empty="unseen"),
    ])


def build() -> str:
    return pagekit.page(
        "A term at the toy library", body=body(tree()), lead="Where thirteen toys went, and what the count found.",
        byline="An invented toy library", meta=["Invented content"], description="A PageKit example page with invented content.",
        footer="An invented toy library · invented content for showing the template")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", type=Path, default=HERE / "diagrams.html")
    args = ap.parse_args()
    args.out.write_text(build(), encoding="utf-8")
    probs = pagekit.check(args.out.read_text(encoding="utf-8"))
    print(f"wrote {args.out}" + ("" if not probs else "; " + "; ".join(probs)))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
