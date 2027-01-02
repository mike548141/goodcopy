#!/usr/bin/env python3
"""pagekit: one template for every HTML deliverable, for any organisation.

Two ways in:

* ``page(...)`` builds a whole page: masthead, title, an optional set of
  *parts* (one shown at a time, chosen from a selector), the footer, the one
  base stylesheet and the reader features. Branding comes from a brand dict,
  so the same page can wear any organisation's colours, logo and names.
* ``apply(html)`` adds the reader features alone to a page made some other
  way, so older pages gain them without being rebuilt.

Either way a page carries the kit's core and only the optional features its
content uses (``FEATURES``, found by ``features_needed``).

``geomap(places, frame=...)`` draws a map of places for a page's content:
coastlines from the bundled atlas, a labelled dot per place, and each place's
detail shown when the reader points at it or selects it.

``estatemap(model)`` draws an estate map for a page's content: places as
columns, layers as rows, points in time to step through, flows and
integrations drawn over it, and each box's detail on demand
(``estatemap_page(model)`` makes a whole page of one).
``estatemap_sequence_page(model)`` makes a page of the same model's flows and
integrations, each drawn as a sequence, linked both ways with the map's page.
``prepare_estate`` gives the model as the page draws it, ``check_estate``
refuses one that would draw with something missing, ``estate_report`` lists
that and what would draw with less than was written, ``support_band`` gives
the mark a support date gets, ``estate_support`` who supports each box, and ``estate_data`` reads back the model a
built page carries (compressed, for the page's script).

``stacked_bar``, ``ranked_bars``, ``unit_chart`` and ``strip_bar`` draw counts,
``crosstab`` counts by two things, and ``filter_table`` rows a reader can filter,
each from a tree of data and a path into it (``counts``). ``flow_diagram`` draws
flows from stop to stop, one band to each (``flowdiagram``), and ``box_picture``
boxes in bands, each in the colour of its state (``boxes``), from the same.

``report_page(view)`` draws a report view, the file takestock writes for one
observation of an IT estate, as a page in three parts: a summary, the
architecture, and the inventory with the evidence under each row. ``report_chart``,
``report_key`` and ``report_fold`` draw for a section of the caller's own on it.

Steps for a finished page: ``link_refs``, ``link_marked``, ``link_sources`` and
``link_terms`` make identifiers, citations and terms explain themselves;
``restyle`` puts today's base styles on a page ``page()`` made earlier; and
``strip_comments`` takes out the notes its makers left in its source.

``check(html)`` reports anything that would stop a page travelling as one
file: an external script, style, font or picture, a missing or late character
set, a missing language, text that is not in composed Unicode form (macrons
written as a letter plus a combining mark), a page over the size limit.

Every page is one self-contained file. It is built to be opened directly, from
a mail attachment, and from SharePoint, OneDrive or Teams, whose viewers run a
page inside a locked-down frame (no storage, no pop-ups, no downloads, no
print dialog from script). The features degrade to "everything shown" when
scripting is off and on paper.

Standard library only, and nothing in this package names or describes any
organisation: branding and content always come from the caller.

    python3 -m pagekit apply PAGE.html [-o OUT.html] [--lang en-NZ]
    python3 -m pagekit check PAGE.html [PAGE.html ...]
"""

from __future__ import annotations

import argparse
import base64
import html as _html
import re
import sys
import unicodedata
from collections.abc import Iterable, Sequence
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from .boxes import BOX_WORDS as BOX_WORDS
from .boxes import box_picture as box_picture
from .counts import COUNT_WORDS as COUNT_WORDS
from .counts import ChartError as ChartError
from .counts import crosstab as crosstab
from .counts import filter_table as filter_table
from .counts import ranked_bars as ranked_bars
from .counts import read_tree as read_tree
from .counts import stacked_bar as stacked_bar
from .counts import strip_bar as strip_bar
from .counts import unit_chart as unit_chart
from .counts import value_at as value_at
from .estatemap import EstateModelError as EstateModelError
from .estatemap import check_estate as check_estate
from .estatemap import estate_data as estate_data
from .estatemap import estate_report as estate_report
from .estatemap import estate_support as estate_support
from .estatemap import estatemap as estatemap
from .estatemap import estatemap_page as estatemap_page
from .estatemap import estatemap_sequence as estatemap_sequence
from .estatemap import estatemap_sequence_page as estatemap_sequence_page
from .estatemap import prepare_estate as prepare_estate
from .estatemap import support_band as support_band
from .flowdiagram import FLOW_WORDS as FLOW_WORDS
from .flowdiagram import flow_diagram as flow_diagram
from .geomap import geomap as geomap
from .geomap import land as land
from .markup import OWN_LINK, attributes, outline, pieces, stands_alone, strip_css_comments, surroundings, tag_name, with_attribute
from .markup import VOID as _VOID_TAGS
from .markup import strip_comments as strip_comments
from .reportview import REPORT_SECTIONS as REPORT_SECTIONS
from .reportview import REPORT_WORDS as REPORT_WORDS
from .reportview import ReportViewError as ReportViewError
from .reportview import report_chart as report_chart
from .reportview import report_fold as report_fold
from .reportview import report_key as report_key
from .reportview import report_page as report_page

HERE = Path(__file__).resolve().parent
VERSION = "0.1.0"   # the package version; a test holds it to pyproject.toml

CSS_ID = "pagekit-css"
JS_ID = "pagekit-js"
BASE_ID = "pagekit-base"
TOKENS_ID = "pagekit-tokens"

#: A page larger than this is still one file, but mails and previews slowly.
SIZE_LIMIT = 4 * 1024 * 1024
LOGO_MEDIA = {".png": "image/png", ".svg": "image/svg+xml", ".jpg": "image/jpeg",
              ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
LOGO_MAX_BYTES = 512 * 1024


def esc(value: Any) -> str:
    return _html.escape(str(value), quote=True)


def nfc(text: str) -> str:
    """Composed Unicode, so a macron vowel is one character (ā, not a + ̄).

    The decomposed form renders as a misplaced mark in some fonts and breaks
    find-in-page and sorting; normalising costs nothing."""
    return unicodedata.normalize("NFC", text)


# ── colour ───────────────────────────────────────────────────────────────────

_HEX = re.compile(r"#(?:[0-9a-fA-F]{3}){1,2}")


def _rgb(colour: str) -> tuple[float, float, float]:
    if not _HEX.fullmatch(colour):
        raise ValueError(f"a colour is written #rgb or #rrggbb, not {colour!r}")
    h = colour[1:]
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _hex(rgb: Iterable[float]) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c))):02x}" for c in rgb)


def luminance(colour: str) -> float:
    def lin(c: float) -> float:
        s = c / 255
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in _rgb(colour))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    """The WCAG 2 contrast ratio between two colours, 1 to 21."""
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def mix(a: str, b: str, t: float) -> str:
    """``a`` moved a fraction ``t`` of the way to ``b``."""
    ra, rb = _rgb(a), _rgb(b)
    return _hex(x + (y - x) * t for x, y in zip(ra, rb, strict=True))


def reach(colour: str, bg: str, ratio: float) -> str:
    """``colour`` moved toward black or white, whichever the background is
    not, just far enough to meet ``ratio`` against ``bg``. Unchanged when it
    already does: the brand colour itself is kept wherever it can be."""
    if contrast(colour, bg) >= ratio:
        return colour
    target = "#000000" if luminance(bg) > 0.18 else "#ffffff"
    lo, hi = 0.0, 1.0
    for _ in range(24):
        mid = (lo + hi) / 2
        if contrast(mix(colour, target, mid), bg) >= ratio:
            hi = mid
        else:
            lo = mid
    return mix(colour, target, hi)


# ── brand ────────────────────────────────────────────────────────────────────

#: A neutral brand: what a page wears when the caller gives none.
NEUTRAL_BRAND: dict[str, Any] = {
    "name": "",
    "palette": {"primary": "#3d5a80", "secondary": "#293241",
                "accent": "#5f7f3a", "attention": "#a4461c",
                "neutral": "#585b60", "divider": "#c4c7cc"},
    "font": '-apple-system,BlinkMacSystemFont,"Segoe UI",Aptos,Calibri,Roboto,'
            '"Helvetica Neue",Arial,sans-serif',
}

LIGHT_BG, LIGHT_INK = "#ffffff", "#1d2125"
DARK_BG, DARK_INK = "#15181b", "#e7eaee"

#: Status colours: meaning, not brand. Each is a text colour on its own tint.
STATUS = {"ok": "#2f6f3e", "warn": "#8a5a00", "bad": "#a3262a",
          "info": "#2b5c8a", "unk": "#5d5f66"}


def tokens(brand: dict | None) -> dict[str, dict[str, str]]:
    """Every colour token for both schemes, derived from the brand.

    The brand's own colours are used as given wherever they meet the contrast
    they are used at; otherwise they are moved just far enough. Dark is
    derived from the same brand, never typed, so a different brand gets its
    own dark scheme."""
    b = brand or {}
    pal = {**NEUTRAL_BRAND["palette"], **(b.get("palette") or {})}
    out: dict[str, dict[str, str]] = {}
    for scheme, bg, ink in (("light", LIGHT_BG, LIGHT_INK), ("dark", DARK_BG, DARK_INK)):
        dark = scheme == "dark"
        surface = mix(bg, pal["primary"], 0.05 if not dark else 0.08)
        surface2 = mix(bg, pal["primary"], 0.10 if not dark else 0.14)
        t = {
            "bg": bg, "ink": ink, "surface": surface, "surface-2": surface2,
            "muted": reach(mix(ink, bg, 0.30), surface, 4.5),
            "line": mix(bg, pal["divider"] if not dark else ink, 0.55 if not dark else 0.22),
            "brand": reach(pal["primary"], bg, 3.0),
            "brand-text": reach(str(pal.get("primary_text") or pal["primary"]) if not dark
                                else pal["primary"], surface, 4.5),
            "brand-2": reach(pal["secondary"], bg, 3.0),
            "brand-2-text": reach(pal["secondary"], surface, 4.5),
            "accent": reach(pal["accent"], bg, 3.0),
            "accent-text": reach(pal["accent"], surface, 4.5),
            "attn": reach(pal["attention"], bg, 3.0),
            "attn-text": reach(pal["attention"], surface, 4.5),
        }
        # A solid brand fill that carries text: the brand, darkened only as far
        # as white text on it needs.
        t["brand-fill"] = reach(pal["primary"], "#ffffff", 4.5)
        t["brand-on"] = "#ffffff"
        for k, c in STATUS.items():
            tint = mix(bg, c, 0.12 if not dark else 0.22)
            t[f"{k}-bg"] = tint
            t[k] = reach(c if not dark else mix(c, "#ffffff", 0.45), tint, 4.5)
        out[scheme] = t
    return out


#: (text token, background token, minimum): every pairing the stylesheet uses.
TEXT_PAIRS = [("ink", "bg", 4.5), ("ink", "surface", 4.5), ("ink", "surface-2", 4.5),
              ("muted", "bg", 4.5), ("muted", "surface", 4.5),
              ("brand-text", "bg", 4.5), ("brand-text", "surface", 4.5),
              ("brand-2-text", "surface", 4.5), ("accent-text", "surface", 4.5),
              ("attn-text", "surface", 4.5), ("brand-on", "brand-fill", 4.5),
              ("brand", "bg", 3.0)] + [(k, f"{k}-bg", 4.5) for k in STATUS]


def contrast_failures(tok: dict[str, dict[str, str]]) -> list[str]:
    out = []
    for scheme, t in tok.items():
        for fg, bg, need in TEXT_PAIRS:
            r = contrast(t[fg], t[bg])
            if r < need:
                out.append(f"{scheme}: {fg} on {bg} is {r:.2f}:1, under {need}:1")
    return out


def tokens_css(brand: dict | None) -> str:
    tok = tokens(brand)
    font = (brand or {}).get("font") or NEUTRAL_BRAND["font"]
    if re.search(r"[;{}<>]", font):
        raise ValueError(f"font stack may not contain ; {{ }} < >: {font!r}")

    def block(t: dict[str, str]) -> str:
        return "".join(f"--{k}:{v};" for k, v in t.items())
    light, dark = block(tok["light"]), block(tok["dark"])
    return (f":root{{--font:{font};{light}color-scheme:light}}\n"
            f"@media (prefers-color-scheme: dark){{:root:not([data-theme=\"light\"]){{{dark}color-scheme:dark}}}}\n"
            f":root[data-theme=\"dark\"]{{{dark}color-scheme:dark}}\n")


def logo_uri(path: str | Path | None, base: Path | None = None) -> str | None:
    """A logo as a data URI, or None. A declared logo that cannot be used
    gives no logo, never a substitute mark, and says why on stderr."""
    if not path:
        return None
    p = Path(str(path)).expanduser()
    if base and not p.is_absolute():
        p = base / p
    media = LOGO_MEDIA.get(p.suffix.lower())
    try:
        blob = p.read_bytes() if media else b""
    except OSError as exc:
        print(f"pagekit: logo {p}: {exc.strerror or exc}; no logo", file=sys.stderr)
        return None
    if not media or not blob or len(blob) > LOGO_MAX_BYTES:
        print(f"pagekit: logo {p}: unsupported, empty or over "
              f"{LOGO_MAX_BYTES:,} bytes; no logo", file=sys.stderr)
        return None
    return f"data:{media};base64," + base64.b64encode(blob).decode("ascii")


# ── assets ───────────────────────────────────────────────────────────────────

def _read(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


def assets(features: Iterable[str] | None = None) -> tuple[str, str]:
    """The reader features' stylesheet and script, as text; the script
    without its comments, which are for whoever maintains the kit, while a
    page is for its reader (a comment ships to anyone who views the source).

    ``features`` names the optional features to carry (`FEATURES`), with the
    parts they share; the core always comes. ``None`` carries every one."""
    keep = set(FEATURES) | set(SHARED) if features is None else _with_needs(features)
    css = _select(_read("kit.css") + _read("counts.css") + _read("diagrams.css"), keep)
    js = _select(_read("kit.js"), keep)
    carried = " ".join(f for f in FEATURES if f in keep)
    if js.count(_KIT_SLOT) != 1:
        raise ValueError("kit.js must hold the KIT slot exactly once")
    return css, _strip_js_comments(js.replace(_KIT_SLOT, f'"{carried}"'))


# ── features: every page carries the core, and only the features it uses ────

#: The reader features a page carries only when it uses them, each with the
#: shared parts it needs. Everything else in the kit is the core, which every
#: page carries because it is what makes any page readable: the panel with its
#: search and contents, parts, links that land, light and dark, markings and
#: watermarks, print. A feature is found in the page's own markup while the
#: page is built (`features_needed`); nobody keeps a list per page.
FEATURES: dict[str, tuple[str, ...]] = {
    "tabs": (),
    "level-filter": (),
    "long-tables": ("cells",),
    "pinned-headings": (),
    "charts": (),
    "cards": ("pane",),
    "copy-out": ("cells", "pane", "clipboard"),
    "copy-blocks": ("clipboard",),
    "section-links": ("clipboard",),
    "map": (),
    "estate-map": (),
    "count-charts": (),
    "filter-table": ("cells",),
    "flow-diagram": (),
    "box-picture": (),
}
#: Features that are styles alone: they work the same with scripting off.
STYLES_ONLY = ("count-charts", "box-picture")
#: Parts that several features use: a table's cells read as text, the side
#: pane, and the copy command with its notice. Each comes in once, with
#: whichever feature needs it first, and never on its own.
SHARED = ("cells", "pane", "clipboard")
#: A page can name features its markup does not show (content its own script
#: adds after the build): ``<meta name="pk-features" content="tabs charts">``,
#: or ``content="all"``. Written by ``page(features=)`` and ``apply(features=)``.
FEATURES_META = "pk-features"

_KIT_SLOT = '"@PK-KIT@"'
_FENCE = re.compile(r"^/\* pk:feature ([a-z-]+) \*/\n(.*?)^/\* pk:end \1 \*/\n", re.S | re.M)


def _with_needs(features: Iterable[str]) -> set[str]:
    names = set(features)
    if "all" in names:
        return set(FEATURES) | set(SHARED)
    unknown = names - set(FEATURES)
    if unknown:
        raise ValueError(f"no such feature: {', '.join(sorted(unknown))} (known: {', '.join(FEATURES)})")
    return names | {n for f in names for n in FEATURES[f]}


def _select(text: str, keep: set[str]) -> str:
    """``text`` (kit.js or kit.css) with the fenced parts not in ``keep`` left out."""
    def one(m: re.Match) -> str:
        if m.group(1) not in FEATURES and m.group(1) not in SHARED:
            raise ValueError(f"a fence names no feature: {m.group(1)!r}")
        return m.group(2) if m.group(1) in keep else ""
    out = _FENCE.sub(one, text)
    if re.search(r"^/\* pk:(?:feature|end)\b", out, re.M):
        raise ValueError("a feature fence is unclosed, mismatched or nested")
    return out


#: What a copy button never sits in or on (kit.js COPY_OFF), what a section
#: link never goes on (LINK_OFF) and what a block's copy button skips
#: (BLOCKCOPY_OFF): each as (tag names, classes, attribute=value pairs).
_COPY_OFF = ({"button", "a"}, {"pk-panel", "pk-pane", "pk-float", "pk-copymenu"},
             {("data-pk-copy", "off"), ("data-pk", "off")})
_LINK_OFF = ({"header", "nav", "button", "a", "figure"},
             {"pk-panel", "pk-pane", "pk-float", "pk-copymenu", "pk-partnav", "pane", "toolbar"},
             {("data-pk-link", "off"), ("role", "dialog")})
_BLOCK_OFF = (_COPY_OFF[0] | {"figure", "table", "header", "nav"}, _COPY_OFF[1] | {"pane", "toolbar"},
              _COPY_OFF[2] | {("role", "dialog")})
_SCRIPT_TYPES = {"", "text/javascript", "module", "application/javascript", "application/ecmascript",
                 "text/ecmascript"}


class _Uses(HTMLParser):
    """Reads a page's markup for the features it uses. It errs towards a
    feature: what the kit would find in the browser is a subset of what this
    reports (the probe checks that in real engines)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found: set[str] = set()
        self.named: str | None = None
        self.own_script = False
        self.motion_off = False
        self.stack: list[tuple[str, dict[str, str], set[str], dict[str, Any]]] = []

    def _off(self, rule: tuple[set[str], set[str], set[tuple[str, str]]],
             tag: str, a: dict[str, str], cls: set[str]) -> bool:
        tags, classes, attrs = rule
        for t, at, c, _ in [*self.stack, (tag, a, cls, {})]:
            if t in tags or c & classes or any(at.get(k) == v for k, v in attrs):
                return True
        return False

    def _inside(self, tag: str) -> dict[str, Any] | None:
        for t, _, _, rec in reversed(self.stack):
            if t == tag:
                return rec
        return None

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._start(tag, attrs)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        rec = self._start(tag, attrs)
        if tag not in _VOID_TAGS:
            a = {k: v or "" for k, v in attrs}
            self.stack.append((tag, a, set(a.get("class", "").split()), rec))

    def _start(self, tag: str, attrs: list[tuple[str, str | None]]) -> dict[str, Any]:
        a = {k: v or "" for k, v in attrs}
        cls = set(a.get("class", "").split())
        rec: dict[str, Any] = {}
        if tag == "meta" and a.get("name") == FEATURES_META:
            self.named = a.get("content", "")
        elif tag == "html" and a.get("data-pk-motion") == "off":
            self.motion_off = True
        elif tag == "script":
            if a.get("id") == REFDATA_ID:
                self.found.add("cards")
            elif a.get("id") not in (JS_ID, PREPAINT_ID) and a.get("type", "").lower() in _SCRIPT_TYPES:
                self.own_script = True
        elif tag == "table":
            rec.update(kind="table", body=0, head=0, wide=False, fills=False, nested=bool(self._inside("table")),
                       skip=self._off(({"figure"}, set(), {("data-pk", "off")}), tag, a, cls),
                       copy_off=self._off(_COPY_OFF, tag, a, cls), preview=a.get("data-pk-preview", ""))
        elif tag == "tr" and (t := self._inside("table")) is not None:
            if self._inside_after("thead", "table"):
                t["head"] += 1
            elif not self._inside_after("tfoot", "table"):
                t["body"] += 1
            t["cells"] = 0
        elif tag in ("td", "th") and (t := self._inside("table")) is not None:
            t["cells"] = t.get("cells", 0) + 1
            t["wide"] = t["wide"] or t["cells"] >= 2
        elif tag == "svg":
            outer = self._inside("svg")
            if outer is None:
                w, h = a.get("width", ""), a.get("height", "")
                least = _diagram_size()
                small = w.isdigit() and h.isdigit() and (int(w) < least[0] or int(h) < least[1])
                vb = a.get("viewbox", "").replace(",", " ").split()
                rec.update(kind="svg", rects=0, lines=0, small=small,
                           box=len(vb) == 4 and all(_is_num(x) for x in vb) and float(vb[2]) > 0,
                           copy_off=self._off(_COPY_OFF, tag, a, cls),
                           still=self._off(({"button"}, {"pk-panel", "pk-float"}, {("data-pk-motion", "off")}),
                                           tag, a, cls))
        elif tag in ("rect", "line"):
            for t2, _, _, r in self.stack:
                if t2 == "svg" and r.get("kind") == "svg":
                    r["rects" if tag == "rect" else "lines"] += 1
        if "cbarfill" in cls and (t := self._inside("table")) is not None:
            if not self._off((set(), {"pk-float"}, {("data-pk-motion", "off")}), tag, a, cls):
                t["fills"] = True
        if tag in ("h2", "h3", "h4", "summary") and not self._off(_LINK_OFF, tag, a, cls):
            self.found.add("section-links")
        if (tag == "pre" or "pk-message" in cls or "data-pk-copy-label" in a) and not self._off(_BLOCK_OFF, tag, a, cls):
            self.found.add("copy-blocks")
        if tag == "a" and "pk-ref" in cls and a.get("data-pk-ref", "off") != "off":
            self.found.add("cards")
        if a.get("data-pk-filter", "off").strip() not in ("", "off"):
            self.found.add("level-filter")
        if tag == "figure" and "pk-map" in cls:
            self.found.add("map")
        if tag == "figure" and "pk-estate" in cls:
            self.found.add("estate-map")
        if cls & {"pk-ch", "pk-ch-fill"}:
            self.found.add("count-charts")
        for cls_, drawn in (("pk-ch-flow", "flow-diagram"), ("pk-ch-boxes", "box-picture")):
            if cls_ in cls:
                self.found.add(drawn)
        if "pk-ft" in cls:
            self.found.add("filter-table")
        if "pk-tabs" in cls:
            rec.update(kind="tabs", panes=0)
        if "pk-tab" in cls and self.stack and self.stack[-1][3].get("kind") == "tabs":
            self.stack[-1][3]["panes"] += 1
        return rec

    def _inside_after(self, inner: str, outer: str) -> bool:
        """Whether the nearest ``inner`` sits inside the nearest ``outer``."""
        for t, *_ in reversed(self.stack):
            if t == inner:
                return True
            if t == outer:
                return False
        return False

    def handle_endtag(self, tag: str) -> None:
        if not any(t == tag for t, *_ in self.stack):
            return
        while self.stack:
            t, _, _, rec = self.stack.pop()
            self._done(rec)
            if t == tag:
                return

    def close(self) -> None:
        super().close()
        while self.stack:
            self._done(self.stack.pop()[3])

    def _done(self, rec: dict[str, Any]) -> None:
        kind = rec.get("kind")
        if kind == "table":
            if not rec["skip"] and rec["body"] >= 6 and rec["preview"] != "all":
                self.found.add("long-tables")
            if not rec["skip"] and rec["head"]:
                self.found.add("pinned-headings")
            if not rec["copy_off"] and not rec["nested"] and rec["body"] + rec["head"] >= 2 and rec["wide"]:
                self.found.add("copy-out")
            if rec["fills"] and not self.motion_off:
                self.found.add("charts")
        elif kind == "svg":
            if not rec["copy_off"] and not rec["small"]:
                self.found.add("copy-out")
            if rec["box"] and rec["rects"] >= 3 and rec["lines"] and not rec["still"] and not self.motion_off:
                self.found.add("charts")
        elif kind == "tabs" and rec["panes"] >= 2:
            self.found.add("tabs")


def _diagram_size() -> tuple[int, int]:
    """The smallest width and height a drawing needs to earn a copy button,
    read from kit.js itself so the builder and the page cannot disagree."""
    m = re.search(r"return w >= (\d+) && h >= (\d+);", _read("kit.js"))
    if not m:
        raise ValueError("kit.js no longer says how big a drawing must be to copy")
    return int(m.group(1)), int(m.group(2))


def _is_num(x: str) -> bool:
    try:
        float(x)
    except ValueError:
        return False
    return True


def features_needed(html: str) -> list[str]:
    """The optional features ``html`` uses, in `FEATURES` order: what its
    markup holds (a long table, a tab set, a chart, a block to copy, a heading
    to link to, an identifier with a card), plus any it names in
    ``<meta name="pk-features">``. A page that runs a script of its own and
    names none gets every feature, because its script may add content the
    markup does not show; naming them (even none) turns that off."""
    p = _Uses()
    p.feed(_drop(_drop(_drop(html, "style", CSS_ID), "script", JS_ID), "script", PREPAINT_ID))
    p.close()
    found = set(p.found)
    if p.named is not None:
        found |= _with_needs(p.named.split()) & set(FEATURES)
    elif p.own_script:
        found = set(FEATURES)
    return [f for f in FEATURES if f in found]


def features_carried(html: str) -> list[str] | None:
    """The optional features the kit in ``html`` carries, or ``None`` when it
    carries no kit. A kit from before features were optional carries all."""
    m = re.search(r'<script id="pagekit-js">(.*?)</script>', html, re.S)
    if not m:
        return None
    k = re.search(r'\bvar KIT = "([^"]*)";', m.group(1))
    return list(FEATURES) if not k else [f for f in FEATURES if f in k.group(1).split()]


def _named_tag(features: Iterable[str] | str) -> str:
    """The ``pk-features`` meta naming ``features`` (each checked)."""
    names = [features] if isinstance(features, str) else list(features)
    _with_needs(names)
    return f'<meta name="{FEATURES_META}" content="{esc(" ".join(names))}">\n'


def _set_named(html: str, features: Iterable[str] | str | None) -> str:
    """``html`` naming ``features`` in its ``pk-features`` meta (replaced
    where it stands). ``None`` leaves the page as it is."""
    if features is None:
        return html
    tag = _named_tag(features)
    old = re.search(rf'<meta name="{FEATURES_META}" content="[^"]*">\n?', html)
    if old:
        return html[:old.start()] + tag + html[old.end():]
    at = (re.search(r'<script id="pagekit-prepaint">.*?</script>\n?', html, re.S)
          or re.search(r"<meta\s+charset=[^>]*>\n?", html, re.I))
    if at:
        return html[:at.end()] + tag + html[at.end():]
    hd = re.search(r"<head\b[^>]*>\n?", html, re.I)
    return html[:hd.end()] + tag + html[hd.end():] if hd else tag + html


def _fit(html: str, features: Iterable[str]) -> str:
    """``html`` with its kit (styles and script) rewritten to carry exactly
    ``features`` and what they need. A page without the kit is unchanged."""
    css, js = assets(features)
    html = re.sub(r'(<style id="pagekit-css">\n).*?(</style>)',
                  lambda m: m.group(1) + strip_css_comments(css) + m.group(2), html, count=1, flags=re.S)
    return re.sub(r'(<script id="pagekit-js">\n).*?(</script>)',
                  lambda m: m.group(1) + js + m.group(2), html, count=1, flags=re.S)


def refit(html: str, features: Iterable[str] | str | None = None) -> str:
    """``html`` whose kit carries what the page now uses: for a page changed
    after it was built (content added, say). ``features`` also names any its
    markup does not show, as in `page`. A page without the kit is unchanged.
    `link_refs`, `link_marked`, `link_sources` and `link_terms` do this
    themselves, and `restyle` renews the base styles."""
    html = _set_named(html, features)
    if features_carried(html) is None:
        return html
    return _fit(html, features_needed(html))


def _tokens_style(brand: dict | None) -> str:
    return f'<style id="{TOKENS_ID}">\n{tokens_css(brand)}</style>\n'


def _base_style() -> str:
    return f'<style id="{BASE_ID}">\n{strip_css_comments(_read("base.css"))}</style>\n'


def restyle(html: str, brand: dict | None = None) -> str:
    """A page `page` made earlier, wearing the base styles as they are today.

    `apply` renews the reader features on such a page and leaves the base
    styles of the day it was built, so a page kept as a file falls behind:
    ``apply(restyle(html))`` renews both. ``brand`` also gives it that brand's
    colours; without one it keeps the colours it has, and is refused if today's
    styles use a colour they lack. The styles go where the old ones were, or
    ahead of the page's own if it has lost them, so the page's own still win.
    The logo and names in the masthead are content, and stay. Idempotent; a
    page `page` did not make is returned unchanged."""
    read = list(pieces(html))
    if not any(kind == "open" and tag_name(p) == "header" and "pk-masthead" in attributes(p).get("class", "").split()
               for kind, p in read):
        return html
    colours, dropped = "", False
    kept: list[tuple[str, str]] = []
    place: int | None = None
    for kind, p in read:
        ident = attributes(p).get("id") if kind == "raw" and tag_name(p) == "style" else None
        if ident in (TOKENS_ID, BASE_ID):
            place = len(kept) if place is None else place
            colours = colours or (p + "\n" if ident == TOKENS_ID else "")
            dropped = True
            continue
        kept.append((kind, p[1:] if dropped and p.startswith("\n") else p))
        dropped = False
    at = next((i for i, (kind, p) in enumerate(kept)
               if (kind, tag_name(p)) in (("raw", "style"), ("close", "head"), ("open", "body"))), None)
    if at is None:
        raise ValueError("a page with a masthead but no style, </head> or <body> to put its styles before")
    if place is not None:
        at = min(at, place)
    else:       # ahead of what the kit writes before its own styles, too
        while at and (not kept[at - 1][1].strip() or attributes(kept[at - 1][1]).get("name") in ("protective-marking", "pk-skip")):
            at -= 1
        at += at < len(kept) and not kept[at][1].strip()
    if brand is None and colours:
        used, today = (set(re.findall(rx, css)) for rx, css in ((r"var\(\s*(--[\w-]+)", _base_style()), (r"(--[\w-]+)\s*:", tokens_css(None))))
        lacks = sorted((used & today) - set(re.findall(r"(--[\w-]+)\s*:", colours)))
        if lacks:
            raise ValueError(f"the page's own colours lack {', '.join(lacks)}, which today's styles use: give its brand")
    own = _tokens_style(brand) if brand is not None or not colours else colours
    return "".join([*(p for _, p in kept[:at]), own, _base_style(), *(p for _, p in kept[at:])])


def _strip_js_comments(js: str) -> str:
    """Block comments out. Safe for kit.js, which keeps no ``/*`` inside a
    string or a regular expression (a test holds that)."""
    js = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    return re.sub(r"\n\s*\n+", "\n", js)


#: Runs before first paint, so a reader who chose dark never sees a light flash.
#: Storage is unavailable in sandboxed previews, hence the try.
PREPAINT_ID = "pagekit-prepaint"
PREPAINT = ('(function(){try{var t=localStorage.getItem("pagekit-theme");'
            'if(t==="dark"||t==="light")document.documentElement.setAttribute("data-theme",t)}'
            'catch(e){}})();')


# ── apply: features onto any page ───────────────────────────────────────────

def _drop(html: str, tag: str, ident: str) -> str:
    return re.sub(rf'<{tag} id="{ident}">.*?</{tag}>\n?', "", html, flags=re.S)


def _set_lang(html: str, lang: str) -> str:
    m = re.search(r"<html\b[^>]*>", html, flags=re.I)
    if not m:
        return html
    tag = m.group(0)
    new = (re.sub(r'\blang="[^"]*"', f'lang="{lang}"', tag) if re.search(r"\blang=", tag)
           else tag[:-1].rstrip() + f' lang="{lang}">')
    return html[:m.start()] + new + html[m.end():]


_ATOMIC = re.compile(r"<(script|style|template)\b.*?</\1\s*>|<!--.*?-->", re.S | re.I)
_HEADING = re.compile(r"<(h[2-4])\b([^>]*)>(.*?)</\1\s*>", re.S | re.I)
_SUMMARY = re.compile(r"<(summary)\b([^>]*)>(.*?)</\1\s*>", re.S | re.I)


def anchor_headings(html: str) -> str:
    """Give every h2 to h4, and every fold title that holds no heading, an id
    made from its words, so a link can point at any section. An id the page
    already has is kept. Made from the words, not the position, so a link
    still lands after a section is added above it; it changes only if the
    heading's own words do. Idempotent."""
    taken = {*re.findall(r'\bid="([^"]+)"', html), *(attributes(tag).get("id", "") for kind, tag in pieces(html) if kind in ("open", "empty"))}
    keep: list[tuple[int, int]] = []

    def inside(at: int) -> bool:
        return any(a <= at < b for a, b in keep)

    def add(m: re.Match) -> str:
        tag, attrs, inner = m.group(1), m.group(2), m.group(3)
        if inside(m.start()) or re.search(r"\bid=", attrs) or (
                tag.lower() == "summary" and re.search(r"<h[1-6]\b", inner, re.I)):
            return m.group(0)
        words = _html.unescape(re.sub(r"<[^>]+>", " ", inner))
        base = slug(" ".join(words.split()))
        if base == "part" and not words.strip():
            return m.group(0)
        ident, n = base, 2
        while ident in taken:
            ident, n = f"{base}-{n}", n + 1
        taken.add(ident)
        return f'<{tag}{attrs} id="{ident}">{inner}</{tag}>'

    for pattern in (_HEADING, _SUMMARY):
        keep = [(m.start(), m.end()) for m in _ATOMIC.finditer(html)]
        html = pattern.sub(add, html)
    return html


_SECTION = re.compile(r"<section\b[^>]*>", re.I)


def mark_parts(html: str, cls: str) -> str:
    """Make every ``<section>`` carrying the class ``cls`` a part, so the page
    shows one at a time, chosen in the panel, with the rest a click away (and
    still reached by links, search, find-in-page and print). Each part's title
    is its first heading's words, leaving out a number the page shows beside
    it. Idempotent; a page with fewer than two such sections is left alone."""
    def classes(tag: str) -> list[str]:
        m = re.search(r'\bclass="([^"]*)"', tag)
        return m.group(1).split() if m else []

    found = [m for m in _SECTION.finditer(html) if cls in classes(m.group(0))]
    if len(found) < 2:
        return html
    out, at = [], 0
    for m in found:
        tag = m.group(0)
        names = re.search(r'\bclass="([^"]*)"', tag)
        assert names
        if "pk-part" not in names.group(1).split():
            tag = tag.replace(names.group(0), f'class="{names.group(1)} pk-part"', 1)
        if "data-pk-title" not in tag:
            h = re.search(r"<h2\b[^>]*>(.*?)</h2\s*>", html[m.end():], re.S | re.I)
            if h:
                words = re.sub(r'<span class="(?:num|pk-pn)">[^<]*</span>', " ", h.group(1))
                words = " ".join(_html.unescape(re.sub(r"<[^>]+>", " ", words)).split())
                tag = tag[:-1] + f' data-pk-title="{esc(words)}">'
        out.append(html[at:m.start()] + tag)
        at = m.end()
        # Its heading is the part's title: the panel lists the part by it and
        # focuses it when the part is chosen, so it is not listed again inside.
        h2 = re.match(r"\s*(?:<!--.*?-->\s*)*<h2\b([^>]*)>", html[at:], re.S | re.I)
        if h2 and "pk-part-title" not in h2.group(1):
            c = re.search(r'\bclass="([^"]*)"', h2.group(1))
            attrs = (h2.group(1).replace(c.group(0), f'class="{c.group(1)} pk-part-title"', 1) if c
                     else h2.group(1) + ' class="pk-part-title"')
            out.append(html[at:at + h2.start(1)] + attrs + ">")
            at += h2.end()
    return "".join(out) + html[at:]


def apply(html: str, lang: str | None = None, features: Iterable[str] | str | None = None) -> str:
    """``html`` with the reader features inlined: their CSS last in the head
    (so it builds on the page's own tokens) and their script last in the
    body. Idempotent. ``lang`` sets the page's language when given.

    The page carries the core and the features it uses (`features_needed`).
    ``features`` names more, for content added after the build, or ``"all"``;
    the names are kept in the page, so applying the kit again keeps them. A
    page that runs a script of its own and names none carries every feature."""
    html = nfc(html)
    html = _drop(_drop(_drop(html, "style", CSS_ID), "script", JS_ID), "script", PREPAINT_ID)
    if lang:
        html = _set_lang(html, lang)
    html = anchor_headings(html)
    html = _set_named(html, features)
    css, js = assets(features_needed(html))
    # A reader's light or dark choice is put back before first paint, so a
    # page never flashes the other scheme. It goes straight after the
    # character set, which must stay within the first 1,024 bytes.
    pre = f'<script id="{PREPAINT_ID}">{PREPAINT}</script>\n'
    cs = re.search(r"<meta\s+charset=[^>]*>\n?", html, flags=re.I)
    hd = re.search(r"<head\b[^>]*>\n?", html, flags=re.I)
    if cs:
        html = html[:cs.end()] + pre + html[cs.end():]
    elif hd:
        html = html[:hd.end()] + pre + html[hd.end():]
    style = f'<style id="{CSS_ID}">\n{strip_css_comments(css)}</style>\n'
    script = f'<script id="{JS_ID}">\n{js}</script>\n'
    # The styles go at the end of the head. A page may leave </head> out (HTML
    # allows it), so failing that they go just before <body>, then just after
    # <head> or <html>; never above <!doctype>, which would put the page into
    # the browser's old "quirks" layout.
    at = (re.search(r"</head\s*>", html, flags=re.I) or re.search(r"<body\b", html, flags=re.I))
    if at:
        html = html[:at.start()] + style + html[at.start():]
    else:
        after = re.search(r"<head\b[^>]*>|<html\b[^>]*>|<!doctype[^>]*>", html, flags=re.I)
        html = (html[:after.end()] + "\n" + style + html[after.end():]) if after else style + html
    ends = list(re.finditer(r"</body\s*>", html, flags=re.I))
    body = ends[-1] if ends else None
    html = (html[:body.start()] + script + html[body.start():]) if body else html + script
    return html


_SKIP = re.compile(r'<meta name="pk-skip" content="[^"]*">\n?')


def set_skip(html: str, selectors: str | None = None) -> str:
    """``html`` telling the kit which tables to leave alone, beyond those
    opted out with ``data-pk="off"`` and those inside a figure: ``selectors``
    is a CSS selector list (``table.layout, #summary``), written as
    ``<meta name="pk-skip">``. Meant for pages made another way, whose own
    markup cannot carry the opt-out. Idempotent; ``None`` or empty removes it."""
    want = (selectors or "").strip()
    tag = f'<meta name="pk-skip" content="{esc(want)}">\n' if want else ""
    # A tag already there is replaced where it stands, so this and `set_marks`
    # (which also writes just before the kit's styles) can run in any order,
    # any number of times, and leave the page as it was.
    old = _SKIP.search(html)
    if old:
        return html[:old.start()] + tag + _SKIP.sub("", html[old.end():])
    if not tag:
        return html
    # Before the kit's styles, which `apply` always puts last in the head,
    # so applying the kit again leaves the page exactly as it was.
    at = (re.search(r'<style id="pagekit-css">', html) or re.search(r"</head\s*>", html, flags=re.I)
          or re.search(r"<body\b", html, flags=re.I))
    return html[:at.start()] + tag + html[at.start():] if at else tag + html


# ── markings: a security classification and a watermark ─────────────────────

#: The New Zealand classifications, highest first, with the colour the
#: Protective Security Requirements give each marking ("How to protectively
#: mark information and equipment", protectivesecurity.govt.nz, read
#: November 2026): capitals, bold, at least body size, centred at the top and
#: bottom of every page. UNCLASSIFIED: "Marking is recommended".
CLASSIFICATIONS = (("TOP SECRET", "#ff0000"), ("SECRET", "#0000ff"), ("CONFIDENTIAL", "#00b050"),
                   ("RESTRICTED", "#000000"), ("SENSITIVE", "#000000"), ("IN-CONFIDENCE", "#000000"),
                   ("UNCLASSIFIED", "#000000"))
_MARKS = re.compile(r'<div class="pk-(?:mark|watermark)\b[^"]*" id="pk-(?:mark-top|mark-bottom|watermark)"[^>]*>[^<]*</div>\n?'
                    r'|<meta name="protective-marking" content="[^"]*">\n?'
                    r'|<style id="pk-mark-print">[^<]*</style>\n?')


#: What a protective marking is written in: capitals, digits, spaces, hyphens,
#: colons and slashes (an endorsement after ``//``).
_MARKING_CHARS = re.compile(r"[A-Z0-9][A-Z0-9 /:\-]*")


def classification_of(marking: str) -> tuple[str, str]:
    """The classification word in ``marking`` and its colour. An endorsement
    may sit before it (policy and privacy) or after it, after ``//``
    (national security); a marking with no classification word is refused,
    because the PSR say an endorsement is never used without one."""
    m = marking.upper()
    for word, colour in CLASSIFICATIONS:
        if re.search(rf"(?<![A-Z-]){re.escape(word)}(?![A-Z-])", m):
            if word == "SECRET" and "TOP SECRET" in m:
                continue
            return word, colour
    raise ValueError(f"{marking!r} names no New Zealand classification "
                     f"({', '.join(w for w, _ in CLASSIFICATIONS)})")


def set_marks(html: str, marking: str | None = None, watermark: str | None = None) -> str:
    """``html`` carrying a security classification marking and a watermark,
    each set per document and each optional. Idempotent; ``None`` or an empty
    value removes it.

    The marking is shown as the PSR set out for a document: in capitals, in
    bold, in its classification's colour, centred at the top and bottom of
    the screen and of every printed page. It is also written as
    ``<meta name="protective-marking">`` so a tool can find it. No recognised
    standard labels an HTML file the way Office and PDF files are labelled,
    so that tag is this kit's own convention. The watermark is a word (DRAFT,
    say) across the page, on screen and on paper."""
    html = _MARKS.sub("", html)
    marking = (marking or "").strip().upper()
    watermark = (watermark or "").strip()
    if marking and not _MARKING_CHARS.fullmatch(marking):
        # It is written into a stylesheet for the printed margins, where an
        # escape cannot make arbitrary text safe, so only marking characters pass.
        raise ValueError(f"a marking holds capitals, digits, spaces, hyphens, colons and slashes only: {marking!r}")
    if not marking and not watermark:
        return html
    top = bottom = tag = wm = ""
    if marking:
        _word, colour = classification_of(marking)
        top = (f'<div class="pk-mark pk-mark-top" id="pk-mark-top" data-pk-sticky role="note" '
               f'style="--pk-mark:{colour}">{esc(marking)}</div>\n')
        bottom = (f'<div class="pk-mark pk-mark-bottom" id="pk-mark-bottom" role="note" '
                  f'style="--pk-mark:{colour}">{esc(marking)}</div>\n')
        # On paper the marking goes in the page's own top and bottom margins,
        # where a browser prints running headers, so it never covers a line.
        quoted = marking.replace("\\", "\\\\").replace('"', '\\"')
        box = f'content: "{quoted}"; font: 700 12pt sans-serif; color: {colour};'
        tag = (f'<meta name="protective-marking" content="{esc(marking)}">\n'
               f'<style id="pk-mark-print">@media print {{ @page {{ margin: 16mm 14mm; @top-center {{ {box} }} '
               f'@bottom-center {{ {box} }} }} }}</style>\n')
    if watermark:
        wm = f'<div class="pk-watermark" id="pk-watermark" aria-hidden="true">{esc(watermark)}</div>\n'
    if tag:
        # Before the kit's styles, which `apply` always puts last in the head,
        # so applying the kit again leaves the page exactly as it was.
        at = (re.search(r'<style id="pagekit-css">', html) or re.search(r"</head\s*>", html, flags=re.I)
              or re.search(r"<body\b", html, flags=re.I))
        html = html[:at.start()] + tag + html[at.start():] if at else tag + html
    opened = re.search(r"<body\b[^>]*>\n?", html, flags=re.I)
    if opened:
        html = html[:opened.end()] + top + wm + html[opened.end():]
    else:
        html = top + wm + html
    if bottom:
        ends = [m.start() for m in (re.search(r'<script type="application/json" id="pk-refdata">', html),
                                    re.search(r'<script id="pagekit-js">', html)) if m]
        last = list(re.finditer(r"</body\s*>", html, flags=re.I))
        i = min(ends) if ends else (last[-1].start() if last else len(html))
        html = html[:i] + bottom + html[i:]
    return html


# ── the published date ───────────────────────────────────────────────────────

_PUBLISHED = re.compile(r"<time data-pk-published(?: datetime=\"[^\"]*\")?>[^<]*</time>")


def nz_date(d: Any) -> str:
    """``2026-11-23`` → ``23 November 2026``."""
    import datetime as _dt
    if isinstance(d, str):
        d = _dt.date.fromisoformat(d)
    return f"{d.day} {d:%B %Y}"


def set_published(html: str, date: Any) -> str:
    """Fill every published-date slot (``<time data-pk-published>``)."""
    import datetime as _dt
    iso = date if isinstance(date, str) else date.isoformat()
    _dt.date.fromisoformat(iso)
    return _PUBLISHED.sub(f'<time data-pk-published datetime="{iso}">{nz_date(iso)}</time>', html)


def published_of(html: str) -> str | None:
    m = re.search(r'<time data-pk-published datetime="(\d{4}-\d\d-\d\d)"', html)
    return m.group(1) if m else None


#: What ``page()`` writes around the words: the masthead, the parts panel, the
#: skip link and the part numbers. A page moved onto ``page()`` gains all of
#: them and says nothing new.
_FURNITURE = ("header.pk-masthead", "nav.pk-parts", "a.pk-skip", "span.pk-pn")


def _drop_furniture(t: str, selectors: Any) -> str:
    """Drop each element named ``tag.class`` (its first class), with what it
    holds. Meant for elements that never hold another of their own tag."""
    for sel in selectors:
        tag, _, cls = sel.partition(".")
        if not re.fullmatch(r"[a-z][a-z0-9]*", tag) or not re.fullmatch(r"[\w-]+", cls):
            raise ValueError(f"furniture is named tag.class, not {sel!r}")
        t = re.sub(rf'<{tag}\b[^>]*\bclass="{cls}(?:\s[^"]*)?"[^>]*>.*?</{tag}>', " ", t, flags=re.S)
    return t


def fingerprint(html: str, furniture: Any = ()) -> str:
    """A digest of the words a reader is given, blind to styling, scripts,
    controls, the page language, the masthead, the parts panel, the part
    numbers and the published date. Two versions with the same fingerprint say
    the same thing, so the later one keeps the earlier one's published date: a
    change of look is not a new edition, and nor is moving a page onto
    ``page()``.

    ``furniture`` names further elements to leave out, as ``tag.class``
    (``"header.banner"``): the masthead and contents of pages made another
    way, so a page moved from that way onto ``page()`` keeps its date."""
    import hashlib
    t = re.sub(r"<!--.*?-->", "", html, flags=re.S)
    for tag in ("script", "style", "button"):
        t = re.sub(rf"<{tag}\b[^>]*>.*?</{tag}>", " ", t, flags=re.S | re.I)
    t = _drop_furniture(t, (*_FURNITURE, *furniture))
    t = re.sub(r'<div class="docmeta">.*?</div>', " ", t, flags=re.S)
    # A marking or a watermark says how to handle the words, not what they say.
    t = _MARKS.sub(" ", t)
    # Labels only a screen reader hears name the page's furniture, not its
    # content: renaming a control column is not a new edition.
    t = re.sub(r'<span class="(?:sr-only|pk-sr)">[^<]*</span>', " ", t)
    t = _PUBLISHED.sub(" ", t)
    # Spacing is not content, and adding a link or a span around a word must
    # not split it into a new one, so all spacing is dropped before hashing.
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"\s+", "", _html.unescape(t))
    return hashlib.sha256(nfc(t).encode("utf-8")).hexdigest()


# ── reference links: identifiers that explain themselves ────────────────────

_NO_LINK = {"a", "script", "style", "title", "textarea", "code", "pre", "head", "svg", "button", "summary"}
REFDATA_ID = "pk-refdata"
#: Where a drawing's own words are, and the parts of one that are not shown where
#: they are written.
_LABELS = {"text", "tspan", "textpath"}
_UNSEEN = {"desc", "metadata", "defs", "symbol", "clippath", "mask", "pattern", "marker"}
_REFDATA = re.compile(r'<script type="application/json" id="pk-refdata">.*?</script>\n?', re.S)


def _ref_href(ref: dict, e: dict, here: str) -> tuple[str, bool]:
    """Where an identifier points, and whether that is outside this set of pages.

    An entry with ``doc`` (its document's path from the pages' common root) points
    into that document, or into this page when the page is that document; an
    entry without one points at ``ref["url"] + anchor``."""
    import posixpath
    from urllib.parse import quote
    anchor = e.get("anchor", "")
    doc = e.get("doc")
    if here and here in (e.get("also") or {}):
        return "#" + e["also"][here], False
    if doc:
        if doc == here:
            return "#" + anchor, False
        rel = posixpath.relpath(doc, posixpath.dirname(here) or ".")
        return quote(rel) + ("#" + anchor if anchor else ""), False
    return ref.get("url", "") + anchor, True


def _unsafe_url(url: str) -> bool:
    """A link with a scheme other than http or https. Browsers ignore spaces
    and control characters inside a scheme, so they are dropped first."""
    m = re.match(r"([a-zA-Z][a-zA-Z0-9+.-]*):", re.sub(r"[\x00-\x20]", "", url))
    return m is not None and m.group(1).lower() not in ("http", "https")


class _Where:
    """Where in a page a step is, as it reads the pieces in order: the elements
    it is in whose words are not to be linked (``held``), the open elements of a
    drawing, and whether a region marked ``data-pk-ref="off"`` holds it."""

    def __init__(self, held: Iterable[str] = (), messages: bool = False) -> None:
        self.held, self.messages = set(held), messages
        self.skip: list[str] = []
        self.drawing: list[str] = []
        self.off, self.depth = "", 0

    def step(self, kind: str, piece: str) -> None:
        if kind not in ("open", "close"):
            return
        tag = tag_name(piece)
        if kind == "close":
            if self.off and tag == self.off:
                self.depth -= 1
                self.off = self.off if self.depth else ""
            for stack in (self.skip, self.drawing):
                if tag in stack:
                    while stack.pop() != tag:
                        pass
            return
        at = attributes(piece)
        if self.off:
            self.depth += tag == self.off
        elif at.get("data-pk-ref") == "off" or (self.messages and "pk-message" in at.get("class", "").split()):
            self.off, self.depth = tag, 1
        if tag == "a" and not self.drawing and "a" in self.skip:
            del self.skip[len(self.skip) - 1 - self.skip[::-1].index("a")]      # one link ends another
        # <a id="x"/>, an old way to write a landing place, is no link and holds nothing.
        if tag in self.held and not (tag == "a" and piece.endswith("/>") and "href" not in at):
            self.skip.append(tag)
        if self.drawing or tag == "svg":
            self.drawing.append(tag)


def _differ(a: dict, b: dict) -> bool:
    """Whether two cards say different things; what each set is called aside."""
    return any(a.get(k) != b.get(k) for k in (a.keys() | b.keys()) - {"n"})


def _two_entries(ident: str, a: Any, b: Any) -> ValueError:
    return ValueError(f"{ident!r} has two different entries, one from {a!r} and one from {b!r}: a page carries one card for each identifier")


def _entry(refsets: Sequence[dict], ident: str, here: str) -> tuple[dict, dict, dict] | None:
    """The first refset that holds ``ident``, its entry there and its card (with
    the address), so all three always come from one place. Refused: an entry
    another refset gives differently, and an address that is not relative or
    http(s)."""
    found: list[tuple[dict, dict, dict]] = []
    for ref in refsets:
        e = (ref.get("entries") or {}).get(ident)
        if e:
            href, outside = _ref_href(ref, e, here)
            if _unsafe_url(href):
                raise ValueError(f"{ref.get('name')!r} {ident!r}: an address must be relative or http(s), not {href!r}")
            found.append((ref, e, _card(ref, e, href, outside)))
    for ref, _, card in found[1:]:
        if _differ(card, found[0][2]):
            raise _two_entries(ident, found[0][0]["name"], ref["name"])
    return found[0] if found else None


def _tip(ref: dict, ident: str, e: dict) -> str:
    """An entry in one line, for the link's title."""
    tip = f'{ref["name"]} {ident}'
    if e.get("level"):
        tip += f' ({e["level"].upper()})'
    line = e.get("title") or e.get("text") or ""
    if line:
        tip += ": " + (line if len(line) <= 280 else line[:277].rsplit(" ", 1)[0] + "…")
    return tip


def _card(ref: dict, e: dict, href: str, outside: bool) -> dict:
    """An entry as the page's data block carries it, for the kit's card and pane."""
    import json
    card = {k: v for k, v in (("n", ref["name"]), ("l", e.get("level", "")),
                              ("t", e.get("title", "")), ("s", e.get("text", "")),
                              ("f", e.get("fields") or []), ("m", e.get("meta", "")),
                              ("u", href), ("x", outside)) if v}
    return json.loads(json.dumps(card))     # as it reads back from a page


def link_refs(html: str, refsets: Sequence[dict], here: str = "") -> str:
    """Turn every identifier a ``refset`` knows into a link that explains itself.

    A refset is ``{"name", "pattern", "url"?, "in_code"?, "in_drawings"?,
    "entries": {id: entry}}``; an entry is ``{"anchor", "doc"?, "level"?, "title"?, "text"?,
    "fields"?: [[label, text], ...]}``. With ``doc`` the identifier links into
    that document (``here`` is this page's path from the same root), else to
    ``url + anchor``. Every linked identifier also carries its entry in a JSON
    block on the page, which the kit shows as a short card on hover and the
    whole entry in a side pane on click. Only identifiers in ``entries`` are
    linked, so a mistyped one stays plain text rather than linking nowhere.
    Text inside a link, a script or a heading's disclosure is left alone, and
    so is code unless the refset says ``in_code``. An inline drawing is left
    alone too unless it says ``in_drawings``, which links the identifiers in the
    drawing's labels (its ``text``) and nothing else in it.

    A match is linked only when nothing joins it into what could be another
    identifier (`markup.stands_alone` has the rule), so ``SIGN-3`` is not linked in
    ``SIGN-30``, ``SIGN-3<b>0</b>`` or ``SIGN-3.1``. Where the pattern can match two
    known identifiers from one place, the longer is taken.

    An identifier two refsets give different entries or addresses is refused, as
    is one whose entry differs from the card the page already has for it: when
    entries change, link the page as it was before it was linked, not the linked
    one. A refset's ``url``,
    and any address made from it, must be relative or ``http(s)``: any other
    scheme (``javascript:``, ``data:``) is refused. Idempotent."""
    for ref in refsets:
        if _unsafe_url(str(ref.get("url") or "")):
            raise ValueError(f"refset {ref.get('name')!r}: a url must be relative or http(s), not {ref.get('url')!r}")
    sets = []
    for ref in refsets:
        if ref.get("entries"):
            # Each identifier as the source may write it, and the lengths to try, longest first.
            names = {w: k for k in ref["entries"] for w in (_html.escape(k, quote=False), k)}
            sets.append((re.compile(ref["pattern"]), ref, names, sorted({len(w) for w in names}, reverse=True)))
    if not sets:
        return html
    used: dict[str, dict] = {}
    cards: dict[str, tuple[dict, dict, dict] | None] = {}
    known = {k for ref in refsets for k in ref.get("entries") or {}}
    out: list[str] = []
    where = _Where(_NO_LINK)
    read = list(pieces(html))
    for (kind, piece), around in zip(read, surroundings(read), strict=True):
        where.step(kind, piece)
        if kind != "text" or not piece.strip() or where.off:
            out.append(piece)
            continue
        label = bool(where.drawing) and where.drawing[-1] in _LABELS and not _UNSEEN.intersection(where.drawing)
        found: list[tuple[int, int, str]] = []
        for rx, ref, names, sizes in sets:
            if set(where.skip) - ({"code"} if ref.get("in_code") else set()) - ({"svg"} if label and ref.get("in_drawings") else set()):
                continue
            # Every set reads the page's own words, never a link another made.
            for m in rx.finditer(piece):
                a, end = m.span()
                longer = [a + n for n in sizes if end < a + n <= len(piece) and piece[a:a + n] in names and rx.fullmatch(piece, a, a + n)]
                for b in [*longer, end]:
                    word = piece[a:b]
                    ident = names.get(word) or _html.unescape(word)
                    if ident not in ref["entries"] or not stands_alone(piece, a, b, around, known, rx):
                        continue
                    if ident not in cards:
                        cards[ident] = _entry(refsets, ident, here)
                    hit = cards[ident]
                    if hit and not any(a < y and x < b for x, y, _ in found):
                        source, e, card = hit
                        used[ident] = card
                        extra = ' target="_blank" rel="noopener"' if card.get("x") else ""
                        found.append((a, b, f'<a class="pk-ref" href="{esc(card.get("u", ""))}" data-pk-ref="{esc(ident)}" '
                                            f'title="{esc(_tip(source, ident, e))}"{extra}>{word}</a>'))
                    break
        at = 0
        for a, b, link in sorted(found):
            out += [piece[at:a], link]
            at = b
        out.append(piece[at:])
    return _write_refdata("".join(out), used)


def link_marked(html: str, refsets: Sequence[dict], here: str = "", missing: list[str] | None = None) -> str:
    """Give each link the page marks with an identifier that identifier's card.

    For words that are not the identifier itself, or a link the page already
    makes: ``<a data-pk-ref="SIGN-3">the loose stones</a>``. The identifier is
    looked up whole in the ``entries`` of ``refsets`` (``pattern`` is not used;
    two different entries for it are refused, as in `link_refs`, and so is a page
    already linked from entries that have since changed). The link gets
    the entry's address unless it has an ``href`` of its own, which stays (an
    empty one counts as none and is filled), and the card and pane an identifier
    in the text gets. It is read wherever it stands, a drawing and a region
    marked ``data-pk-ref="off"`` included, because the mark is the page's own.

    A mark that finds nothing to point at is never passed over: with
    ``missing`` a list, each such identifier is added to it and its link left as
    it was; without, all of them are named in a ``ValueError``. An entry with no
    address counts as nothing to point at; the links `link_refs` itself made to
    show such an entry's card are left as they are. A mark on any element but a link is always a ``ValueError``.
    Idempotent."""
    known = _read_refdata(html)
    used: dict[str, dict] = {}
    lost: list[str] = []
    out: list[str] = []
    for kind, piece in pieces(html):
        at = attributes(piece) if kind in ("open", "empty") else {}
        ident = at.get("data-pk-ref", "off")
        if ident != "off":
            if tag_name(piece) != "a":
                raise ValueError(f"only a link can be marked with an identifier, not <{tag_name(piece)}>: {ident!r}")
            own = at.get("href") or at.get("xlink:href")
            hit = _entry(refsets, ident, here)
            address = hit[2].get("u") if hit else None
            # `link_refs` links an entry with no address too, for its card: such a link is made already.
            made = piece.startswith(f'{OWN_LINK}" href="" ') and ident in known and not address
            if not (own or address or made) or not (hit or ident in known):
                lost += [ident] if ident not in lost else []
                out.append(piece)
                continue
            if "pk-ref" not in at.get("class", "").split():
                piece = with_attribute(piece, "class", f'{at.get("class", "")} pk-ref'.strip())
            if hit:
                ref, e, card = hit
                used[ident] = card
                if address and not own:
                    new = {"href": address, "title": at.get("title") or _tip(ref, ident, e),
                           **({"target": "_blank", "rel": "noopener"} if card.get("x") else {})}
                    for name, value in new.items():
                        piece = with_attribute(piece, name, value)
        out.append(piece)
    if missing is not None:
        missing += lost
    elif lost:
        raise ValueError(f"marked for a link, with nothing to point at: {', '.join(map(repr, lost))}")
    return _write_refdata("".join(out), used) if used else "".join(out)


def _read_refdata(html: str) -> dict[str, dict]:
    """The entries in a page's identifier data block."""
    import json
    old = _REFDATA.search(html)
    try:
        return json.loads(old.group(0).split(">", 1)[1].rsplit("</script>", 1)[0].replace("<\\/", "</")) if old else {}
    except ValueError:
        return {}


def _write_refdata(html: str, used: dict[str, dict]) -> str:
    """``html`` with ``used`` merged into its identifier data block. A card that
    differs from the one links on the page already show is refused."""
    import json
    old = _read_refdata(html)
    for ident in sorted(used.keys() & old.keys()):
        if _differ(used[ident], old[ident]):
            raise _two_entries(ident, old[ident].get("n"), used[ident].get("n"))
    used = {**used, **old}
    html = _REFDATA.sub("", html)
    if used:
        blob = json.dumps(used, ensure_ascii=False, separators=(",", ":"), sort_keys=True).replace("</", "<\\/")
        # A browser that meets <!-- and then <script in a script reads on past its end.
        blob = blob.replace("<!--", "\\u003c!--")
        block = f'<script type="application/json" id="{REFDATA_ID}">{blob}</script>\n'
        # Before the kit's own script, which `apply` always puts last, so
        # applying the kit again leaves the page exactly as it was.
        i = html.find('<script id="pagekit-js">')
        if i < 0:
            i = html.rfind("</body>")
        html = html[:i] + block + html[i:] if i >= 0 else html + block
        # A page built before its identifiers were linked brings the cards in.
        carried = features_carried(html)
        if carried is not None and "cards" not in carried:
            html = _fit(html, [*carried, "cards"])
    return html


# ── sources: a citation shows its source ────────────────────────────────

_SOURCE_HEADINGS = {"sources", "references", "bibliography", "works cited"}


def _text(fragment: str) -> str:
    return " ".join(_html.unescape("".join(p if kind == "text" else " " for kind, p in pieces(fragment))).split())


def _source_regions(html: str, plain: str) -> list[tuple[int, int]]:
    """Where a page lists its sources: an element marked ``data-pk-sources``,
    or what follows an h2 or h3 titled Sources, References, Bibliography or
    Works cited (a number shown before the title is allowed), up to the next
    heading of the same or a higher level. ``plain`` is the page's `outline`."""
    regions = []
    for m in re.finditer(r"<([a-zA-Z][\w-]*)\b[^>]*\sdata-pk-sources(?=[\s=/>])[^>]*>", plain):
        tag, depth = m.group(1).lower(), 1
        for t in re.compile(rf"<(/?){tag}(?=[\s/>])[^>]*>", re.I).finditer(plain, m.end()):
            depth += -1 if t.group(1) else 1
            if not depth:
                regions.append((m.start(), t.end()))
                break
    for m in re.finditer(r"<(h[23])\b[^>]*>(.*?)</\1\s*>", plain, re.I | re.S):
        words = re.sub(r"^[\d.\s]+", "", _text(html[m.start(2):m.end(2)])).lower()
        if words in _SOURCE_HEADINGS:
            stop = r"<h2\b" if m.group(1).lower() == "h2" else r"<h[23]\b"
            nxt = re.compile(stop, re.I).search(plain, m.end())
            regions.append((m.end(), nxt.start() if nxt else len(html)))
    return regions


def link_sources(html: str, here: str = "", name: str = "Source") -> str:
    """Make every citation of a listed source a link to it, with a card.

    The page's own source list is read (see `_source_regions`): each table
    row or list item with an ``id`` whose first cell is a marker (a single
    token such as ``REF-12`` or ``[r-wind]``) becomes an entry: its next
    cell is the title, the rest its details under the table's own headings.
    Every mention of a marker elsewhere on the page then links to the row and
    shows a card naming the source, as identifiers do (`link_refs`). The list
    itself is marked ``data-pk-ref="off"`` so its rows do not link to
    themselves. Idempotent; a page with no source list is returned unchanged."""
    # Found in the page's outline, so nothing in a script, a comment or an
    # attribute is taken for a list, and read from the page itself.
    plain = outline(html)
    regions = _source_regions(html, plain)
    if not regions:
        return html

    def cells(tag: str, a: int, b: int) -> list[str]:
        rx = re.compile(rf"<{tag}(?=[\s/>])[^>]*>(.*?)</{tag}\s*>", re.I | re.S)
        return [_text(html[c.start(1):c.end(1)]) for c in rx.finditer(plain, a, b)]
    entries: dict[str, dict] = {}
    marks: set[int] = set()
    for start, end in regions:
        thead = re.compile(r"<thead\b.*?</thead\s*>", re.I | re.S).search(plain, start, end)
        heads = cells("th", *thead.span()) if thead else []
        for row in re.compile(r"<(tr|li)(?=[\s/>])[^>]*>(.*?)</\1\s*>", re.I | re.S).finditer(plain, start, end):
            rid = attributes(html[row.start():row.start(2)]).get("id")
            if not rid:
                continue
            if row.group(1).lower() == "tr":
                got = cells("t[dh]", *row.span(2))
            else:
                lead = re.compile(r"\s*<(code|b|strong)(?=[\s/>])[^>]*>(.*?)</\1\s*>(.*)", re.I | re.S).match(plain, *row.span(2))
                got = [_text(html[lead.start(n):lead.end(n)]) for n in (2, 3)] if lead else []
            if len(got) < 2 or not re.fullmatch(r"[^\s]{2,40}", got[0]) or got[0] in entries:
                continue
            fields = [[heads[i] if i < len(heads) and heads[i] else f"Column {i + 1}", c]
                      for i, c in enumerate(got[2:], 2) if c]
            details = " · ".join(c for c in got[2:] if c)
            entries[got[0]] = {"anchor": rid, "doc": here or "\0this page", "title": got[1],
                               "meta": details, "fields": fields}
        for lst in re.compile(r"<(table|ul|ol)(?=[\s/>])(?![^>]*data-pk-ref=)", re.I).finditer(plain, start, end):
            marks.add(lst.end())
    if not entries:
        return html
    for at in sorted(marks, reverse=True):
        html = html[:at] + ' data-pk-ref="off"' + html[at:]
    markers = sorted({w for k in entries for w in (k, _html.escape(k, quote=False))}, key=lambda w: (-len(w), w))
    pattern = r"(?<![\w\-\[])(?:" + "|".join(re.escape(k) for k in markers) + r")(?![\w\-\]])"
    html = link_refs(html, [{"name": name, "pattern": pattern, "in_code": True, "entries": entries}],
                     here or "\0this page")
    return _card_source_links(html, entries, name)


def _card_source_links(html: str, entries: dict[str, dict], name: str) -> str:
    """A link the page already makes to a listed source (``href="#row"``) gets
    the same card as a marker the kit linked. Scripts, styles and the source
    list itself are left alone."""
    by_anchor = {e["anchor"]: k for k, e in entries.items()}
    used: dict[str, dict] = {}
    out: list[str] = []
    where = _Where()
    for kind, piece in pieces(html):
        where.step(kind, piece)
        at = attributes(piece) if kind in ("open", "empty") and tag_name(piece) == "a" and not where.off else {}
        href = at.get("href", "")
        key = by_anchor.get(href[1:]) if href.startswith("#") else None
        if key and "data-pk-ref" not in at:
            e = entries[key]
            used[key] = {k: v for k, v in (("n", name), ("t", e["title"]), ("m", e["meta"]), ("f", e["fields"]),
                                           ("u", "#" + e["anchor"])) if v}
            piece = (with_attribute(piece, "class", f'{at["class"]} pk-ref') if "class" in at
                     else '<a class="pk-ref"' + piece[2:])
            piece = with_attribute(piece, "data-pk-ref", key)
        out.append(piece)
    return _write_refdata("".join(out), used) if used else "".join(out)


# ── defined terms: a word the reader may not know explains itself ───────────

_NO_TERM = _NO_LINK | {"h1", "h2", "h3", "h4", "h5", "h6", "th", "caption", "label", "dt", "dfn", "abbr"}


def _term_rx(term: str) -> str:
    """A term as a pattern: spaces match any run of spaces, and a word that
    is not an acronym may take a plural ending."""
    body = r"\s+".join(re.escape(w) for w in term.split())
    if not any(c.isupper() for c in term[1:]) and term[-1:].isalpha():
        body += r"(?:s|es)?"
    return body


def link_terms(html: str, glossary: dict, here: str = "") -> str:
    """Make the first mention of each defined term in every section a link
    that explains itself.

    ``glossary`` is ``{"name", "url"?, "entries": {term: entry}}``; an entry
    is ``{"text", "anchor"?, "doc"?, "also"?: [other spellings], "source"?,
    "source_url"?}``. A term written in capitals after its first letter (an
    acronym, a product name) matches as written; any other matches in any
    case, plural or not. The first mention in each section (from one h2, or
    one part, to the next) becomes a link with the same card and pane as an
    identifier (`link_refs`): the term, what it means, and where the meaning
    comes from. Headings, table headings, captions, links, code, a message
    block meant to be copied out (``pk-message``) and regions marked
    ``data-pk-ref="off"`` (a glossary's own list) are left alone.
    Idempotent: a page already carrying a term's link is left as it is."""
    entries = glossary.get("entries") or {}
    read = list(pieces(html))
    if not entries or any(kind == "open" and "pk-term" in p and "pk-term" in attributes(p).get("class", "").split() for kind, p in read):
        return html
    if _unsafe_url(str(glossary.get("url") or "")):
        raise ValueError(f"glossary {glossary.get('name')!r}: a url must be relative or http(s)")
    spell: dict[str, str] = {}
    alts = []
    for term, e in entries.items():
        for s in [term, *(e.get("also") or [])]:
            alts.append((s, term))
    alts.sort(key=lambda x: len(x[0]), reverse=True)
    groups = []
    for n, (s, term) in enumerate(alts):
        name = f"t{n}"
        spell[name] = term
        flags = "" if any(c.isupper() for c in s[1:]) else "(?i:"
        groups.append(f"(?P<{name}>{flags}{_term_rx(s)}{')' if flags else ''})")
    rx = re.compile(r"(?<![\w\-])(?:" + "|".join(groups) + r")(?![\w\-])")
    used: dict[str, dict] = {}
    seen: set[str] = set()
    out: list[str] = []
    where = _Where(_NO_TERM, messages=True)
    for (kind, piece), around in zip(read, surroundings(read), strict=True):
        where.step(kind, piece)
        if kind == "open" and (tag_name(piece) == "h2" or (tag_name(piece) == "section" and "pk-part" in piece)):
            seen.clear()
        if kind != "text" or not piece.strip() or where.off or where.skip:
            out.append(piece)
            continue

        def one(m: re.Match, piece: str = piece, around: tuple[str, str] = around) -> str:
            term = spell[m.lastgroup or ""]
            if term in seen or not stands_alone(piece, *m.span(), around):
                return m.group(0)
            e = entries[term]
            key = "term:" + term
            if e.get("doc") or e.get("anchor"):
                href, outside = _ref_href(glossary, e, here)
            else:
                href, outside = e.get("source_url") or glossary.get("url") or "", True
            if not href or _unsafe_url(href):
                return m.group(0)
            seen.add(term)
            used[key] = {k: v for k, v in (("n", glossary.get("name", "Term")), ("k", term),
                                             ("t", e.get("text", "")), ("m", e.get("source", "")),
                                             ("u", href), ("x", outside)) if v}
            tip = f"{term}: {e.get('text', '')}"
            extra = ' target="_blank" rel="noopener"' if outside else ""
            return (f'<a class="pk-ref pk-term" href="{esc(href)}" data-pk-ref="{esc(key)}" '
                    f'title="{esc(tip[:280])}"{extra}>{m.group(0)}</a>')
        out.append(rx.sub(one, piece))
    return _write_refdata("".join(out), used)

# ── page: a whole document ──────────────────────────────────────────────────

def slug(text: str) -> str:
    s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60] or "part"


def page(title: str, *, brand: dict | None = None, parts: Sequence[dict] | None = None,
         body: str = "", eyebrow: str = "", lead: str = "", audience: str = "",
         byline: str = "", meta: Sequence[str] = (), footer: str = "",
         lang: str = "en-NZ", logo: str | None = None, description: str = "",
         head_extra: str = "", body_extra: str = "", prose: bool = True,
         published: Any = None, marking: str = "", watermark: str = "",
         features: Iterable[str] | str | None = None) -> str:
    """One self-contained HTML document.

    ``parts`` is a list of ``{"id", "title", "summary", "html"}``; with two or
    more, the reader picks one part at a time from the selector, and with
    scripting off every part shows in order behind a plain contents list. A
    part may carry ``"group"``, a label that starts a group of parts running
    to the next part that carries one ("The story", "Reference"); the
    contents show each label above its parts, and numbering runs on.
    Without parts, ``body`` is the page's content. Content is HTML the caller
    has already escaped, and so are ``footer``, ``head_extra`` and
    ``body_extra``, which are written as given; every other argument is plain
    text and is escaped here. ``marking`` (a
    New Zealand classification, e.g. ``IN-CONFIDENCE``) and ``watermark``
    (e.g. ``DRAFT``) are set per document; see `set_marks`.

    The page carries the core and only the features its content uses
    (`features_needed`); ``features`` names more, for content added after
    the build, or ``"all"``. Identifiers, sources and terms linked later
    (`link_refs`, `link_sources`, `link_terms`) bring their feature with them,
    and `refit` brings a page's kit up to date after any other change."""
    b = brand or NEUTRAL_BRAND
    logo = logo if logo is not None else logo_uri(b.get("logo"))
    name, alt = b.get("name") or "", b.get("name_alt") or b.get("name_te_reo") or ""
    alt_lang = b.get("name_alt_lang") or ("mi" if b.get("name_te_reo") else "")

    mark = ""
    if logo:
        mark = f'<img class="pk-logo" src="{esc(logo)}" alt="{esc(name or "Logo")}">'
        if logo.startswith("data:"):
            mark += "<!-- secretscan:allow: an inline logo image, not a credential -->"
    names = ""
    if (name or alt) and (not logo or b.get("names_beside_logo")):
        names = '<span class="pk-org">' + (
            f'<span class="pk-org-alt" lang="{esc(alt_lang)}">{esc(alt)}</span>' if alt else "") + (
            f'<span class="pk-org-name">{esc(name)}</span>' if name and not logo else "") + "</span>"
    metas = "".join(f"<span>{esc(m)}</span>" for m in meta if m)
    if published:
        metas = "<span>Published <time data-pk-published></time></span>" + metas
    masthead = (
        '<header class="pk-masthead" role="banner"><div class="pk-wrap pk-mast">'
        f'<div class="pk-brand">{mark}{names}</div>'
        f'<div class="pk-docmeta">{f"<span>{esc(byline)}</span>" if byline else ""}{metas}</div>'
        '<button type="button" class="pk-theme" data-pk-theme hidden>'
        '<span class="pk-theme-l">Dark</span><span class="pk-theme-d">Light</span></button>'
        '</div></header>')
    hero = ('<div class="pk-hero"><div class="pk-wrap">'
            + (f'<p class="pk-eyebrow">{esc(eyebrow)}</p>' if eyebrow else "")
            + f'<h1 id="pk-title">{esc(title)}</h1>'
            + (f'<p class="pk-lead">{esc(lead)}</p>' if lead else "")
            + (f'<p class="pk-aud"><span class="pk-chip">{esc(audience)}</span></p>' if audience else "")
            + "</div></div>")

    main_cls = "pk-main pk-prose" if prose else "pk-main"
    if parts and len(parts) >= 2:
        seen: set[str] = set()
        items, sections = [], []
        # A part carrying a group label starts a list of its own, named by the
        # label; without any, the contents are the one list they always were.
        grouped = any((p.get("group") or "").strip() for p in parts)
        groups = 0
        # A part titled "Part 2 · Costs" keeps its own number; when any part
        # does, a part without one is shown unnumbered rather than out of step.
        own = [_OWN_NUMBER.match(p["title"]) for p in parts]
        for n, p in enumerate(parts, 1):
            pid = p.get("id") or "part-" + slug(p["title"])
            while pid in seen:
                pid += "-2"
            seen.add(pid)
            summ = p.get("summary") or ""
            m = own[n - 1]
            num = m.group(1) if m else ("" if any(own) else str(n))
            label = m.group(2) if m else p["title"]
            group = (p.get("group") or "").strip()
            if grouped and (group or n == 1):
                if n > 1:
                    items.append("</ol>")
                if group:
                    groups += 1
                    items.append(f'<p class="pk-parts-group" id="pk-pg-{groups}">{esc(group)}</p>'
                                 f'<ol aria-labelledby="pk-pg-{groups}">')
                else:
                    items.append("<ol>")
            items.append(
                f'<li><a href="#{esc(pid)}" data-pk-part="{esc(pid)}">'
                + (f'<span class="pk-pn">{esc(num)}</span>' if num else "")
                + f'<span class="pk-pt">{esc(label)}</span>'
                + (f'<span class="pk-ps">{esc(summ)}</span>' if summ else "") + "</a></li>")
            show_summary = p.get("show_summary", True)
            sections.append(
                f'<section class="pk-part" id="{esc(pid)}" aria-labelledby="{esc(pid)}-h" '
                f'data-pk-title="{esc(p["title"])}"'
                + (f' data-pk-group="{esc(group)}"' if group else "") + ">"
                f'<h2 class="pk-part-title" id="{esc(pid)}-h">'
                + ("" if m or not num else f'<span class="pk-pn">{num}</span> ')
                + f'{esc(p["title"])}</h2>'
                + (f'<p class="pk-part-summary">{esc(summ)}</p>' if summ and show_summary else "")
                + f'{p["html"]}</section>')
        selector = ('<nav class="pk-parts" aria-label="Parts of this document" data-pk-sticky>'
                    '<p class="pk-parts-label">In this document</p>'
                    + ("".join(items) + "</ol>" if grouped else f'<ol>{"".join(items)}</ol>') + "</nav>")
        content = ('<div class="pk-wrap pk-layout pk-has-parts">'
                   f'<aside class="pk-rail">{selector}</aside>'
                   f'<main id="pk-main" class="{main_cls}" tabindex="-1">{"".join(sections)}</main></div>')
    else:
        inner = body if not parts else parts[0]["html"]
        content = (f'<div class="pk-wrap pk-layout"><main id="pk-main" class="{main_cls}" '
                   f'tabindex="-1">{inner}</main></div>')

    foot = ('<footer class="pk-footer" role="contentinfo"><div class="pk-wrap">'
            + (footer or (esc(name) if name else "")) + "</div></footer>")
    desc = f'<meta name="description" content="{esc(description)}">' if description else ""
    if features is not None:
        desc += _named_tag(features)
    doc = (
        "<!DOCTYPE html>\n"
        f'<html lang="{esc(lang)}">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{esc(title)}</title>\n{desc}"
        f'<meta name="generator" content="pagekit {VERSION}">\n'
        f'<script id="{PREPAINT_ID}">{PREPAINT}</script>\n'
        f"{_tokens_style(b)}{_base_style()}"
        f'<style id="{CSS_ID}">\n</style>\n'
        f"{head_extra}</head>\n<body>\n"
        '<a class="pk-skip" href="#pk-main">Skip to the content</a>\n'
        f"{masthead}\n{hero}\n{content}\n{foot}\n{body_extra}"
        f'<script id="{JS_ID}">\n</script>\n</body>\n</html>\n')
    doc = _fit(doc, features_needed(doc))
    doc = nfc(doc)
    doc = set_marks(doc, marking, watermark)
    return set_published(doc, published) if published else doc


#: "Part 2 · Costs": a part title that carries its own number.
_OWN_NUMBER = re.compile(r"^Part\s+([0-9A-Z]+)\s*[·:.\-–—]\s*(.+)$", re.I)


# ── compose: existing pages as the parts of one file ────────────────────────

_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
         "source", "track", "wbr"}


def _remove(html: str, spec: str) -> str:
    """Remove every element matching ``spec`` (``tag``, ``tag.class`` or
    ``tag[attr=value]``), nesting respected. Meant for generated, well-formed
    markup, not arbitrary HTML."""
    m0 = re.match(r"^([a-z0-9]+)(?:\.([\w-]+))?(?:\[([\w-]+)=\"?([^\]\"]*)\"?\])?$", spec, re.I)
    if not m0:
        raise ValueError(f"cannot read the element to drop: {spec!r}")
    tag, cls, attr, val = m0.groups()
    opener = re.compile(rf"<{tag}\b[^>]*>", re.I)
    pos = 0
    while True:
        m = opener.search(html, pos)
        if not m:
            return html
        if (cls and not re.search(rf'\bclass="[^"]*\b{re.escape(cls)}\b[^"]*"', m.group(0))) or \
                (attr and not re.search(rf'\b{re.escape(attr)}="{re.escape(val)}"', m.group(0))):
            pos = m.end()
            continue
        if tag.lower() in _VOID:
            html = html[:m.start()] + html[m.end():]
            pos = m.start()
            continue
        depth, i = 1, m.end()
        tok = re.compile(rf"<(/?){tag}\b[^>]*>", re.I)
        while depth:
            t = tok.search(html, i)
            if not t:
                return html
            depth += -1 if t.group(1) else 1
            i = t.end()
        html = html[:m.start()] + html[i:]
        pos = m.start()


def _scope_css(css: str, scope: str) -> str:
    """``css`` made to apply inside ``scope`` only, with CSS @scope. The page
    level (``:root``, ``html``, ``body``) becomes the scope's own root, and
    rules that only work at page level (``@page``, ``@import``) are dropped."""
    # A licence notice is set aside whole: its words are not rules to edit.
    notices: list[str] = []
    css = strip_css_comments(css, notices)
    css = re.sub(r"@import[^;]*;", "", css)
    # Keyframes and font faces are page-level definitions: lift them out.
    lifted = []

    def lift(m: re.Match) -> str:
        lifted.append(m.group(0))
        return ""
    css = re.sub(r"@(?:-webkit-)?(?:keyframes|font-face)\b[^{]*\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", lift, css)
    css = re.sub(r"@page\b[^{]*\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", "", css)
    out, pos = [], 0
    for m in re.finditer(r"([^{};]+)\{", css):
        pre = m.group(1)
        if pre.strip().startswith("@") or re.match(r"\s*(from|to|\d+%)\s*$", pre):
            continue
        sels = re.sub(r"(^|[\s,>+~(])(?::root|html|body)(?=[\s,.:\[>+~)]|$)", r"\1:scope", pre)
        out.append(css[pos:m.start()] + sels + "{")
        pos = m.end()
    out.append(css[pos:])
    return "".join([*notices, *lifted]) + f"\n@scope ({scope}) {{\n{''.join(out)}\n}}\n"


def _prefix_ids(html: str, prefix: str) -> str:
    ids = set(re.findall(r'\bid="([^"]+)"', html))
    if not ids:
        return html

    def ref(m: re.Match) -> str:
        v = m.group(2)
        return m.group(1) + (prefix + v if v in ids else v) + '"'
    html = re.sub(r'(\bid=")([^"]+)"', ref, html)
    html = re.sub(r'(\bhref="#)([^"]+)"', ref, html)
    html = re.sub(r'(\b(?:for|aria-controls|aria-labelledby|aria-describedby|headers)=")([^"]+)"',
                  lambda m: m.group(1) + " ".join(prefix + v if v in ids else v
                                                  for v in m.group(2).split()) + '"', html)
    return html


def compose(title: str, pages: Sequence[dict], *, drop: Sequence[str] = ("a.skip", "header", "h1"),
            **kw: Any) -> str:
    """One pagekit page whose parts are existing, whole HTML pages.

    ``pages`` is a list of ``{"html", "title", "summary"?, "id"?, "drop"?}``. Each
    page keeps its own stylesheet, scoped to its part with CSS ``@scope`` so
    the pages cannot restyle one another, and its own scripts. Its masthead,
    skip link and title are dropped (``drop``: ``tag``, ``tag.class`` or
    ``tag[attr=value]``; a page's own ``drop`` replaces the default), because
    the composed page has one of each. A page with no script has its
    ids prefixed so two pages cannot collide; a page with a script keeps its
    ids, because its script may look them up. It is a bridge: pages composed
    this way read as they did, and move onto the one stylesheet later."""
    parts, scripts, styles = [], [], []
    for n, pg in enumerate(pages, 1):
        h = nfc(pg["html"])
        h = _drop(_drop(h, "style", CSS_ID), "script", JS_ID)
        sheet = "".join(re.findall(r"<style\b[^>]*>(.*?)</style>", h, flags=re.S | re.I))
        own = [m for m in re.findall(r"<script\b[^>]*>(.*?)</script>", h, flags=re.S | re.I) if m.strip()]
        body = re.search(r"<body\b[^>]*>(.*)</body>", h, flags=re.S | re.I)
        inner = body.group(1) if body else h
        inner = re.sub(r"<script\b[^>]*>.*?</script>", "", inner, flags=re.S | re.I)
        for d in pg.get("drop", drop):
            inner = _remove(inner, d)
        sid = f"pkc-{n}"
        if not own:
            inner = _prefix_ids(inner, f"p{n}-")
        styles.append(_scope_css(sheet, f"#{sid}"))
        scripts.extend(own)
        parts.append({"id": pg.get("id"), "title": pg["title"], "summary": pg.get("summary", ""),
                      "show_summary": False,
                      "html": f'<div class="pk-scoped" id="{sid}" data-pk-scoped>{inner}</div>'})
    head = f'<style id="pagekit-composed">\n{"".join(styles)}</style>\n'
    tail = "".join(f"<script>\n{s}\n</script>\n" for s in scripts)
    return page(title, parts=parts, prose=False, head_extra=head, body_extra=tail, **kw)


# ── check: will this page travel as one file? ───────────────────────────────

_EXTERNAL = [
    (re.compile(r"<script\b[^>]*\bsrc\s*=", re.I), "an external script"),
    (re.compile(r"<link\b[^>]*rel=[\"']?(?:stylesheet|preload|icon|modulepreload)[^>]*href=[\"']?(?!data:)", re.I),
     "a linked stylesheet, font or icon"),
    (re.compile(r"<(?:img|source|video|audio|iframe|embed|object)\b[^>]*\b(?:src|srcset|data)\s*=\s*[\"']?(?!data:|#|blob:)[^\s\"'>]", re.I),
     "an external picture or embedded object"),
    (re.compile(r"@import\b", re.I), "a stylesheet @import"),
    (re.compile(r"(?<![\w.$])url\(\s*[\"']?(?!data:|#|[\"']?\))"), "a CSS url() that is not inline"),
    (re.compile(r"<base\b[^>]*\bhref\s*=", re.I), "a base address"),
    (re.compile(r"<meta\b[^>]*http-equiv=[\"']?refresh[^>]*url\s*=", re.I), "a meta refresh to another address"),
    (re.compile(r"<link\b[^>]*rel=[\"']?(?:manifest|prefetch|dns-prefetch|preconnect|prerender)\b", re.I),
     "a link that reaches the network ahead of the reader"),
    (re.compile(r"<video\b[^>]*\bposter\s*=\s*[\"']?(?!data:)[^\s\"'>]", re.I), "an external video poster"),
    (re.compile(r"<image\b[^>]*\b(?:xlink:)?href\s*=\s*[\"']?(?!data:|#)[^\s\"'>]", re.I), "an SVG image from outside the file"),
    (re.compile(r"<form\b[^>]*\baction\s*=\s*[\"']?(?!#|[\"'\s>])", re.I), "a form that sends somewhere"),
    (re.compile(r"<a\b[^>]*\bping\s*=", re.I), "a link that pings an address"),
]


def check(html: str, *, limit: int = SIZE_LIMIT) -> list[str]:
    """Problems that would stop ``html`` travelling as one readable file."""
    out: list[str] = []
    head = html[:1024]
    if not re.search(r"<meta\s+charset=[\"']?utf-8", head, re.I):
        out.append("no <meta charset=\"utf-8\"> in the first 1,024 bytes "
                   "(macrons may show garbled when the file is opened from disk or mail)")
    if not re.search(r"<html\b[^>]*\blang=\"[a-z]{2,3}(-[A-Za-z]{2})?\"", html):
        out.append("the <html> element has no lang attribute")
    if unicodedata.normalize("NFC", html) != html:
        out.append("text is not in composed Unicode (NFC); a macron may be stored "
                   "as a letter plus a combining mark")
    body = re.sub(r"data:[^\"')\s]+", "data:", html)
    for rx, what in _EXTERNAL:
        m = rx.search(body)
        if m:
            out.append(f"{what}: {body[m.start():m.start() + 90]!r}")
    size = len(html.encode("utf-8"))
    if size > limit:
        out.append(f"{size:,} bytes is over the {limit:,}-byte limit")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pagekit", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("apply", help="inline the reader features into a page")
    a.add_argument("page", type=Path)
    a.add_argument("-o", "--out", type=Path, help="write here (default: in place)")
    a.add_argument("--lang", help="set the page language, e.g. en-NZ")
    c = sub.add_parser("check", help="report what stops a page travelling as one file")
    c.add_argument("pages", type=Path, nargs="+")
    args = ap.parse_args(argv)
    if args.cmd == "apply":
        text = args.page.read_text(encoding="utf-8")
        (args.out or args.page).write_text(apply(text, args.lang), encoding="utf-8")
        print(f"pagekit: applied to {args.out or args.page}")
        return 0
    bad = 0
    for p in args.pages:
        probs = check(p.read_text(encoding="utf-8"))
        bad += bool(probs)
        for msg in probs:
            print(f"{p}: {msg}")
    print(f"pagekit: {len(args.pages) - bad} of {len(args.pages)} page(s) travel as one file")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
