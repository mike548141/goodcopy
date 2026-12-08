#!/usr/bin/env python3
"""Build examples/estate_table.html: an estate map that opens filling the
window, with a section and a long table under it.

The subject is an invented community radio station: a studio, a hut on a hill
and the streaming service it subscribes to. The map covers the rest of the
page until the reader goes back to it, and its lists (hidden while the
diagram shows) hold the page's first mention of a defined term, so the probe
has to leave the filled view before it filters the table, and pick a term
that can be seen. Every name, date and figure is invented.

    python3 examples/estate_table.py [-o OUT.html]

The page is built on demand and not kept in the repository (it is ignored).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
import pagekit  # noqa: E402

MODEL: dict = {
    "title": "How the station gets to air",
    "lede": "The studio, the hut on the hill and the streaming service, before and after the new desk.",
    "states": [{"id": "old", "short": "Old desk", "when": "2040", "label": "With the old desk"},
               {"id": "new", "short": "New desk", "when": "2041", "label": "With the new desk"}],
    "layers": [{"id": "kit", "label": "Equipment"}, {"id": "prog", "label": "Programmes"}],
    "geos": [{"id": "town", "label": "In town", "places": ["studio"]}, {"id": "hill", "label": "On the hill", "places": ["hut"]}],
    "places": [
        {"id": "studio", "label": "Studio", "sub": "Two rooms above the library", "icon": "site", "layers": {
            "kit": [{"id": "desk", "label": "Mixing desk", "sub": "Twelve channels", "icon": "engine", "in": ["old"], "sw": ["desk-old"]},
                    {"id": "desk-2", "label": "Digital desk", "sub": "Twenty channels", "icon": "engine", "in": ["new"], "sw": ["desk-new"]},
                    {"id": "playout", "label": "Playout computer", "sub": "Plays the overnight carousel", "icon": "server", "sw": ["playout"],
                     "children": [{"id": "library", "label": "Music library", "sub": "Nine thousand tracks", "icon": "storage"}]}],
            "prog": [{"id": "schedule", "label": "Schedule", "sub": "Who is on air, hour by hour", "icon": "app"}]}},
        {"id": "hut", "label": "Transmitter hut", "sub": "At the end of the ridge track", "icon": "site", "layers": {
            "kit": [{"id": "transmitter", "label": "Transmitter", "sub": "Half a kilowatt", "icon": "pipe", "sw": ["tx"]}]}},
        {"id": "stream", "label": "Streaming service", "sub": "For listeners out of range", "icon": "saas", "layers": {
            "prog": [{"id": "player", "label": "Web player", "sub": "Live, and the last week again", "icon": "saas"}]}},
    ],
    "about": "An invented radio station's equipment, to show a map with a table under it.",
    "software": {"desk-old": {"name": "Desk firmware", "version": "3", "eol": "2040-03-31"},
                 "desk-new": {"name": "Desk firmware", "version": "8", "eos": "2047-03-31"},
                 "playout": {"name": "Playout", "version": "12", "eos": "2042-01-31"},
                 "tx": {"name": "Transmitter controller", "version": "2"}},
    "thresholds": {"red": "2040-12-31", "amber": "2042-12-31"},
    "flows": [{"id": "night", "kind": "Flow", "label": "The overnight carousel goes out", "hops": [
        {"node": "schedule", "label": "The schedule hands over at midnight", "ev": "records"},
        {"node": "playout", "label": "The playout computer starts the carousel", "ev": "measured"},
        {"node": "transmitter", "label": "The hill carries it", "ev": "inferred"}]}],
    "integrations": [{"id": "live", "label": "Live sound to the web player", "from": {"node": "playout"}, "to": {"node": "player"},
                      "data": "The station's output", "ev": "records"}],
}

_WHO = ("Aroha", "Bram", "Chidi", "Dana", "Eero", "Farah", "Goran")
_WHAT = ("Breakfast", "Local news", "Garden hour", "Brass bands", "Pub quiz", "Harbour notices", "Late jazz", "Request show")
SHOWS = [(what, _WHO[(d * 3 + i) % len(_WHO)], day, 30 + 15 * ((d + i) % 5))
         for d, day in enumerate(("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")) for i, what in enumerate(_WHAT)]

TERMS = {"carousel": {"text": "A list of recorded items played in turn, over and over, with nobody at the desk.",
                      "source": "An invented station handbook", "source_url": "https://www.example.org/handbook/carousel"}}


def build() -> str:
    rows = "".join(f"<tr><td>{what}</td><td>{who}</td><td>{day}</td><td>{mins}</td></tr>" for what, who, day, mins in SHOWS)
    body = (pagekit.estatemap(MODEL, fill=True) + '<div class="pk-prose"><h2>The week on air</h2>'
            "<p>Forty programmes a week have somebody at the desk. The rest of the time the carousel plays.</p>"
            "<table><thead><tr><th>Programme</th><th>Presenter</th><th>Day</th><th>Minutes</th></tr></thead>"
            f"<tbody>{rows}</tbody></table><h2>Joining in</h2><p>New presenters sit in on two programmes first.</p></div>")
    return pagekit.link_terms(pagekit.page(
        MODEL["title"], body=body, prose=False, byline="An invented radio station", meta=["Invented content"],
        description="A PageKit example page with invented content.",
        footer="An invented radio station · invented content for showing the estate map"),
        {"name": "Term", "entries": TERMS}, "estate_table.html")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", type=Path, default=HERE / "estate_table.html")
    args = ap.parse_args()
    args.out.write_text(build(), encoding="utf-8")
    probs = pagekit.check(args.out.read_text(encoding="utf-8"))
    print(f"wrote {args.out}" + ("" if not probs else "; " + "; ".join(probs)))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
