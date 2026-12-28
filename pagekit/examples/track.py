#!/usr/bin/env python3
"""Build examples/track.html: a page finished by each of the kit's last steps.

The subject is an invented walking track and the signs along it. Its drawing
names the signs in its labels, one of its sentences marks its own words as a
link to a sign, and its source carries a note to its makers, so the page shows
what `link_refs`, `link_marked` and `strip_comments` each do. The browser probe
runs it beside the other pages. Every name and distance is invented.

    python3 examples/track.py [-o OUT.html]

The page is built on demand and not kept in the repository (it is ignored).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
import pagekit  # noqa: E402

#: The signs a page can name: two in a list kept elsewhere, one set out on this page.
SIGNS = {
    "name": "Track sign", "pattern": r"\b(?:SIGN-\d+|FORD-[A-Z])\b", "in_drawings": True,
    "url": "https://www.example.org/track/signs#",
    "entries": {
        "SIGN-3": {"anchor": "sign-3", "title": "Mind the step", "text": "Loose stones for forty metres. Walk on the uphill side."},
        "SIGN-30": {"anchor": "sign-30", "title": "Lookout, five minutes", "text": "A side path to a bench. It is not on the way to the hut."},
        "FORD-A": {"doc": "track.html", "anchor": "the-ford", "title": "Cross only when the marker is dry"},
    },
}

#: A drawing whose labels are links is a group, not one picture: `role="img"`
#: would hide the links from a screen reader.
PROFILE = """<figure class="pk-figure"><p class="pk-finding">The climb is all in the first half.</p><div class="pk-canvas">
<svg viewBox="0 0 720 230" role="group" aria-labelledby="track-t"><title id="track-t">The track from the road to the hut, with its three signs</title>
<!-- drawn by hand; heights are not to scale -->
<path d="M20 190 L200 150 L380 60 L520 120 L700 110" fill="none" stroke="currentColor" stroke-width="3"/>
<g font-family="inherit" font-size="16" fill="currentColor">
<text x="20" y="215">Road</text><text x="668" y="98">Hut</text>
<text x="150" y="135">SIGN-3</text><text x="350" y="40">SIGN-30</text><text x="490" y="150">FORD-A</text>
</g></svg></div><figcaption>Point at a sign, or tab to it, to read it. Invented track.</figcaption></figure>"""

BODY = f"""
<h2>The way to the hut</h2>
<!-- check the distances again after the winter -->
<p>Allow three hours. The path climbs from the road, crosses
<a data-pk-ref="SIGN-3">a slope of loose stones</a>, and then follows the ridge.</p>
{PROFILE}
<h2>The ford</h2>
<p>A painted post stands in the stream. If its white band is wet, wait, or go back to the road.</p>
<h2>Turning back</h2>
<p>If the cloud is down at SIGN-30, the ridge will be windy. Go back the way you came.</p>
"""


def build() -> str:
    page = pagekit.page(
        "The ridge track and its signs", body=BODY,
        lead="A short invented page whose drawing explains itself.",
        byline="An invented walking group", meta=["Invented content"],
        description="A PageKit example page with invented content.",
        footer="An invented walking group · invented content for showing the template")
    page = pagekit.apply(page)      # gives each heading its id, which the ford's entry points at
    page = pagekit.link_refs(page, [SIGNS], "track.html")
    page = pagekit.link_marked(page, [SIGNS], "track.html")
    return pagekit.strip_comments(page)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", type=Path, default=HERE / "track.html")
    args = ap.parse_args()
    args.out.write_text(build(), encoding="utf-8")
    probs = pagekit.check(args.out.read_text(encoding="utf-8"))
    print(f"wrote {args.out}" + ("" if not probs else "; " + "; ".join(probs)))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
