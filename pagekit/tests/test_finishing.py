"""The steps that work on a finished page: links on identifiers in drawings,
links the page marks itself, today's base styles, and the page without its
comments. Every page here is invented, and so are its walking track and signs.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

import pagekit as kit
from pagekit import markup

SIGNS = {
    "SIGN-3": {"anchor": "s3", "title": "Mind the step", "text": "Loose stones for forty metres."},
    "SIGN-30": {"anchor": "s30", "title": "Lookout, five minutes"},
    "FORD-A": {"anchor": "ford", "title": "Cross only when the marker is dry"},
}
REFS = {"name": "Track sign", "pattern": r"\b(?:SIGN-\d+|FORD-[A-Z])\b", "url": "https://signs.example/list#",
        "entries": SIGNS}
DRAWN = {**REFS, "in_drawings": True}

#: Text that must come out as it went in, wherever it sits.
HOSTILE = ['"><img src=x onerror=alert(1)>', "</script><script>alert(1)</script>", "<!-- <script>", "'\"&<>", "\\u003c</a>"]


def _data(html: str) -> dict:
    return json.loads(html.split('id="pk-refdata">', 1)[1].split("</script>", 1)[0].replace("<\\/", "</"))


class _Seen(HTMLParser):
    """A page as a parser reads it: its tags with their attributes, and the
    text of each kind of element, apart from the code under test."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict]] = []
        self.words: list[str] = []
        self.code: list[str] = []
        self.comments: list[str] = []
        self.at = ""
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        self.at = tag

    def handle_endtag(self, tag):
        self.at = ""

    def handle_data(self, data):
        (self.code if self.at in ("script", "style") else self.words).append(data)

    def handle_comment(self, data):
        self.comments.append(data)


def _links(html: str) -> list[dict]:
    return [a for t, a in _Seen(html).tags if t == "a" and "pk-ref" in (a.get("class") or "").split()]


# ── reading a page ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("html, kinds", [
    ("a < b <b>c</b>", ["text", "open", "text", "close"]),
    ('<p title="a > b">x</p>', ["open", "text", "close"]),
    ("<p title=it's>x</p><p>it's</p>", ["open", "text", "close", "open", "text", "close"]),
    ("<!--><b><!---><i><!-- a --!>x", ["comment", "open", "comment", "open", "comment", "text"]),
    ("<SCRIPT>'<!-- x -->'</SCRIPT >x", ["raw", "text"]),
    ("<script><!-- <script>'</script>' --></script>x", ["raw", "text"]),
    ("<script>a<!--b</script>x", ["raw", "text"]),
    ("<title>a <!-- b --></title>", ["raw"]),
    ("<svg><title>a<!-- b --></title><style/></svg><title><!--</title>",
     ["open", "open", "text", "comment", "close", "empty", "close", "raw"]),
    ("<svg><foreignObject><textarea><!--</textarea></foreignObject><![CDATA[<!-- -->]]></svg>",
     ["open", "open", "raw", "close", "other", "close"]),
    ("<!doctype html><?x?></ x></é>y", ["other", "other", "other", "other", "text"]),
    ("x<!-- never closed <b>", ["text", "other"]),
    ("x<a href='never closed>y</a>", ["text", "other"]),
    ("<style>p{}", ["raw"]),
    ("<br/><img src=a><a id=b /><svg/><svg><g/><a id=b /></svg><math><mi/><mtext><b/></mtext></math>",
     ["empty", "empty", "open", "empty", "open", "empty", "empty", "close", "open", "empty", "open", "open", "close", "close"]),
    ("<svg><style>a<!-- b --></style><script><!--</script>--></script></svg>",
     ["open", "open", "text", "comment", "close", "raw", "close"]),
])
def test_a_page_is_read_in_the_pieces_a_browser_reads(html, kinds):
    got = list(markup.pieces(html))
    assert [k for k, _ in got] == kinds
    assert "".join(p for _, p in got) == html


def test_a_page_of_openings_never_closed_is_read_in_one_pass():
    for bad in ('<a b="c" ' * 40_000, "<!--" * 60_000, "<a <" * 60_000, "&" * 200_000):
        assert "".join(p for _, p in markup.pieces(bad)) == bad
        assert kit.strip_comments(bad) == bad


def test_an_attribute_is_read_and_set_where_it_stands():
    tag = "<a DATA-x='1 > 0' class=one href=\"/a?b=1&amp;c\" href=second>"
    assert markup.attributes(tag) == {"data-x": "1 > 0", "class": "one", "href": "/a?b=1&c"}
    assert markup.with_attribute(tag, "class", 'o"ne') == tag.replace("class=one", 'class="o&quot;ne"')
    assert markup.with_attribute("<a href=x/>", "id", "b") == '<a href=x/ id="b">'
    assert markup.with_attribute('<a href="x" />', "id", "b") == '<a href="x" id="b"/>'


# ── identifiers in a drawing ─────────────────────────────────────────────────

MAP = ('<figure><svg viewBox="0 0 90 40" aria-label="SIGN-3"><title>Where SIGN-3 is</title><desc>FORD-A</desc>'
       '<defs><text id="d">SIGN-3</text></defs><style>.SIGN-3{fill:red}</style><!-- SIGN-3 -->'
       '<text class="SIGN-3">SIGN-3, then <tspan dy="4">FORD-A</tspan></text>'
       '<text><textPath href="#p">SIGN-30</textPath></text><g>SIGN-3</g>'
       '<a href="#k"><text>SIGN-3</text></a></svg></figure>')


def test_a_drawing_links_its_labels_only_when_the_refset_says_so():
    page = f"<p>SIGN-3</p>{MAP}"
    assert MAP in kit.link_refs(page, [REFS])
    out = kit.link_refs(page, [DRAWN])
    assert [a["data-pk-ref"] for a in _links(out)] == ["SIGN-3", "SIGN-3", "FORD-A", "SIGN-30"]
    plain = re.sub(r'<a class="pk-ref"[^>]*>(.*?)</a>', r"\1", out)
    assert re.sub(r'<script type="application/json".*?</script>\n', "", plain) == page, "nothing else moved"
    assert set(_data(out)) == {"SIGN-3", "FORD-A", "SIGN-30"}
    assert kit.link_refs(out, [DRAWN]) == out


def test_a_drawing_in_a_link_or_a_region_marked_off_stays_as_it_is():
    svg = "<svg><text>SIGN-3</text></svg>"
    for page in (f'<a href="#x">{svg}</a>', f'<div data-pk-ref="off">{svg}</div>', f"<button>{svg}</button>"):
        assert kit.link_refs(page, [DRAWN]) == page
    after = kit.link_refs(f"{svg}<p>SIGN-3</p>", [DRAWN])
    assert len(_links(after)) == 2, "and reading goes on after a drawing"


def test_linking_a_built_pages_drawing_brings_the_cards_in():
    page = kit.page("The track", body="<svg><text>SIGN-3</text></svg>")
    assert "cards" not in kit.features_carried(page)
    out = kit.link_refs(page, [DRAWN])
    assert "cards" in kit.features_carried(out) and kit.check(out) == []
    assert kit.link_refs(out, [DRAWN]) == out


# ── a link is whole, and changes only words ──────────────────────────────────

def test_an_identifier_is_never_taken_from_a_longer_one():
    loose = {**REFS, "pattern": r"SIGN-3|FORD-[A-Z]"}
    page = "<p>SIGN-30, SIGN-3, XSIGN-3, SIGN-3b, FORD-A.</p>"
    out = kit.link_refs(page, [loose])
    assert [a["data-pk-ref"] for a in _links(out)] == ["SIGN-3", "FORD-A"]


def test_a_number_inside_a_character_reference_is_not_an_identifier():
    ref = {"name": "Post", "pattern": r"\d+|amp|x[0-9A-F]+", "entries": {"39": {"anchor": "a"}, "amp": {"anchor": "b"}, "x27": {"anchor": "c"}}}
    page = "<p>it&#39;s &amp; it&#x27;s</p>"
    assert kit.link_refs(page, [ref]) == page
    assert len(_links(kit.link_refs("<p>39 &amp; amp</p>", [ref]))) == 2


def test_two_refsets_never_link_inside_each_others_links():
    """One set's entry can name another's identifier, in the address and the
    title of the link the first set made."""
    walks = {"name": "Walk", "pattern": r"\bWALK-\d\b", "url": "/walks/SIGN-3#",
             "entries": {"WALK-7": {"anchor": "SIGN-3", "title": "Starts at SIGN-3"}}}
    out = kit.link_refs("<p>WALK-7 passes SIGN-3</p>", [walks, REFS])
    assert [a["data-pk-ref"] for a in _links(out)] == ["WALK-7", "SIGN-3"]
    assert _links(out)[0]["title"] == "Walk WALK-7: Starts at SIGN-3"
    twice = kit.link_refs("<p>SIGN-3 <code>SIGN-3</code></p>", [REFS, {**REFS, "in_code": True}])
    assert len(_links(twice)) == 2, "one entry given twice is one entry"


def test_an_identifier_with_two_entries_is_refused_and_both_sets_are_named():
    """A page carries one card for each identifier, so a link could show the
    address of one entry and the card of the other."""
    other = {"name": "Boat ramp", "pattern": r"\bSIGN-\d\b", "in_code": True, "url": "/ramps#",
             "entries": {"SIGN-3": {"anchor": "r3", "title": "Slippery"}}}
    named = "'SIGN-3'.*'Track sign'.*'Boat ramp'"
    with pytest.raises(ValueError, match=named):
        kit.link_refs("<p>SIGN-3 <code>SIGN-3</code></p>", [REFS, other])
    with pytest.raises(ValueError, match=named):
        kit.link_marked('<a data-pk-ref="SIGN-3">x</a>', [REFS, other])
    linked = kit.link_refs("<p>SIGN-3</p>", [REFS])
    for step in (kit.link_refs, kit.link_marked):
        with pytest.raises(ValueError, match=named):
            step(linked + '<code>SIGN-3</code><a data-pk-ref="SIGN-3">x</a>', [other])
    assert len(_links(kit.link_refs("<p>FORD-A</p>", [REFS, other]))) == 1, "only an identifier the page uses"


def test_one_entry_under_two_names_is_one_entry():
    also = {**REFS, "name": "Hut book", "in_code": True}
    out = kit.link_marked(kit.link_refs("<p>SIGN-3 <code>SIGN-3</code></p>", [REFS, also]), [also])
    assert len(_links(out)) == 2 and _data(out)["SIGN-3"]["n"] == "Track sign"


def test_a_linked_page_whose_entry_has_changed_is_refused_and_the_page_before_it_is_not():
    page = '<p>SIGN-3 <a href="/x" data-pk-ref="SIGN-3">stones</a></p>'
    linked = kit.link_marked(kit.link_refs(page, [REFS]), [REFS])
    changed = {**REFS, "entries": {"SIGN-3": {**SIGNS["SIGN-3"], "title": "Step mended"}}}
    with pytest.raises(ValueError, match="SIGN-3"):
        kit.link_marked(linked, [changed])
    with pytest.raises(ValueError, match="SIGN-3"):
        kit.link_refs(linked + "<p>SIGN-3</p>", [changed])
    assert _data(kit.link_marked(kit.link_refs(page, [changed]), [changed]))["SIGN-3"]["t"] == "Step mended"


LOOSE = {**DRAWN, "pattern": "SIGN-[34]"}
LOOSE["entries"] = {**SIGNS, "SIGN-4": {"anchor": "s4", "title": "Gate"}}


@pytest.mark.parametrize("words", [
    "SIGN-30", "SIGN-3b", "SIGN-3_b", "SIGN-3\u0101", "XSIGN-3", "&#88;SIGN-3", "SIGN-3<!-- x -->b", "SIGN-3&#48;", "SIGN-3&#8203;0", "SIGN-3<wbr>0",
    "SIGN-3<script></script>0", "SIGN-3.1", "SIGN-3-4", "SIGN-3\u20114", "1.SIGN-3", "2-SIGN-3",
    "SIGN-3<b>0</b>", "<b>SIGN-3</b>0", "<b>SIGN-3</b><i></i><b>0</b>", "SIGN-3<i>.</i>1", "SIGN-3<b>-4</b>",
    "<svg><text><tspan>SIGN-3</tspan><tspan>0</tspan></text></svg>", "<svg><text>SIGN-3<![CDATA[0]]></text></svg>",
    '<svg><text y="4"><tspan x="1" y="4">SIGN-3</tspan><tspan x="9" y="4">0</tspan></text></svg>',
])
def test_an_identifier_joined_into_what_could_be_another_is_not_linked(words):
    page = f"<p>{words}</p>"
    assert kit.link_refs(page, [LOOSE]) == page


@pytest.mark.parametrize("words", [
    "Stop at SIGN-3.", "SIGN-3. Then", "SIGN-3.Then", "SIGN-3...", "(SIGN-3)", "SIGN-3 - 4 km", "SIGN-3-", "SIGN-3-related", "pre-SIGN-3",
    "SIGN-3<sup>2</sup>", "SIGN-3\u00b2", "SIGN-3<br>4", "SIGN-3</p><p>4", "&amp;SIGN-3&amp;", "\u898bSIGN-3\u3092",
    "<b>SIGN-3</b><span>Mind the step</span>", "<span>Stop</span><b>SIGN-3</b>", "<i>1.</i><b>SIGN-3</b>",
    '<span class="pk-chip">SIGN-3</span>4', '4<span class="pk-chip ok">SIGN-3</span><span class="pk-chip">4</span>',
    '<div class="pk-docmeta"><span>SIGN-3</span><span>4</span></div>', "<svg><text>SIGN-3</text><text>0</text></svg>",
    '<svg><text><tspan x="0" dy="16">SIGN-3</tspan><tspan x="0" dy="16">4 km</tspan></text></svg>',
    '<svg><text><tspan x="0" y="16">SIGN-3</tspan><tspan x="0" y="32">4 km</tspan></text></svg>',
])
def test_an_identifier_nothing_joins_is_linked(words):
    out = kit.link_refs(f"<p>{words}</p>", [LOOSE])
    assert [a["data-pk-ref"] for a in _links(out)] == ["SIGN-3"]
    assert kit.link_refs(out, [LOOSE]) == out


@pytest.mark.parametrize("words", [
    "SIGN-3-SIGN-4", "SIGN-3.SIGN-4", "SIGN-3\u2013SIGN-4",
    "<b>SIGN-3</b>-<b>SIGN-4</b>", "<b>SIGN-3</b>.SIGN-4", "<span>SIGN-3</span><span>SIGN-4</span>",
    '<span class="pk-chip">SIGN-3</span><span class="pk-chip">SIGN-4</span>',
])
def test_a_range_and_labels_side_by_side_link_both_ends(words):
    out = kit.link_refs(f"<p>{words}</p>", [LOOSE])
    assert [a["data-pk-ref"] for a in _links(out)] == ["SIGN-3", "SIGN-4"]
    assert kit.link_refs(out, [LOOSE]) == out


def test_a_full_stop_between_digits_is_a_decimal_point():
    numbers = {"name": "Post", "pattern": r"\d+", "entries": {"3": {"anchor": "a"}, "4": {"anchor": "b"}}}
    assert kit.link_refs("<p>3.4 km</p>", [numbers]) == "<p>3.4 km</p>"
    assert len(_links(kit.link_refs("<p>3-4</p>", [numbers]))) == 2


@pytest.mark.parametrize("words", [
    "SIGN-3", "SIGN-3 and SIGN-4", "SIGN-3-SIGN-4", "SIGN-3.SIGN-4", "SIGN-3.SIGN-4.SIGN-3", "SIGN-3.SIGN-4-SIGN-3",
    "SIGN-3.FORD-A.SIGN-4", "SIGN-3.1.SIGN-4", "SIGN-3.4.SIGN-4", "SIGN-3SIGN-4", "SIGN-3.x9.SIGN-4", "SIGN-30.SIGN-4",
    "SIGN-99.SIGN-4", "SIGN-3-east.SIGN-4", "SIGN-3-4-SIGN-3", "Hut 3.SIGN-4", "SIGN-3.Hut 3", "Hut 3.SIGN-4.Hut 3",
    "[r3].SIGN-4", "SIGN-3.1-2", "1-2.SIGN-4", "1-2.1-2", "FORD-A.1-2", "FORD-A<b>SIGN-3</b>.SIGN-4",
    "<b>SIGN-3</b><b>SIGN-4</b>.Hut 3", "SIGN-3&#46;SIGN-4",
])
def test_linking_twice_links_no_more_than_linking_once(words):
    names = [*SIGNS, "SIGN-4", "Hut 3", "[r3]", "1-2"]
    every = {**DRAWN, "pattern": r"SIGN-\d+|FORD-[A-Z]|Hut \d|\[r3\]|\d-\d", "entries": {n: {"anchor": "a", "title": n} for n in names}}
    for page in (f"<p>{words}</p>", f"<svg><text>{words}</text></svg>"):
        once = kit.link_refs(page, [every])
        assert kit.link_refs(once, [every]) == once


def test_labels_side_by_side_link_under_a_pattern_that_would_match_them_joined():
    wide = {**LOOSE, "pattern": r"[A-Z]+-[\w-]+"}
    assert len(_links(kit.link_refs("<p><b>SIGN-3</b><b>SIGN-4</b></p>", [wide]))) == 2


def test_a_longer_name_that_is_known_or_that_the_pattern_matches_is_not_cut():
    known = {**LOOSE, "entries": {**LOOSE["entries"], "SIGN-3-east": {"anchor": "e"}, "SIGN-3-SIGN-4": {"anchor": "r"}}}
    for page in ("<p>SIGN-3-east</p>", "<p>SIGN-3-<b>east</b></p>", "<p>SIGN-3-SIGN-4</p>"):
        assert kit.link_refs(page, [known]) == page
    ferries = {"name": "Ferry", "pattern": r"FERRY-[A-Z]+", "entries": {"FERRY-A": {"anchor": "a"}}}
    assert kit.link_refs("<p>FERRY-A<b>B</b></p>", [ferries]) == "<p>FERRY-A<b>B</b></p>"
    assert len(_links(kit.link_refs("<p>FERRY-A<b>bay</b></p>", [ferries]))) == 1
    numbered = {"name": "Rule", "pattern": r"\d\.\d\.\d", "entries": {"1.2.3": {"anchor": "a"}}}
    assert kit.link_refs("<p>4<b>1.2.3</b></p>", [numbered]) == "<p>4<b>1.2.3</b></p>"


def test_every_label_the_kit_writes_and_draws_as_a_box_ends_a_word():
    """Those its script makes are not on a page when a step reads it."""
    here = Path(kit.__file__).parent
    css = "\n".join(markup.strip_css_comments((here / f).read_text(encoding="utf-8"))
                    for f in ("base.css", "kit.css", "counts.css", "diagrams.css"))
    boxed = set(re.findall(r"(?m)^\.(pk-[\w-]+)\s*\{[^}]*display:\s*inline-(?:block|flex)", css))
    source = "".join(p.read_text(encoding="utf-8") for p in here.glob("*.py") if p.name != "markup.py")
    written = boxed & set(re.findall(r"pk-[a-z][a-z0-9-]*", source))
    assert {"pk-chip", "pk-ch-sw"} <= written | {"pk-chip"} and written <= markup.BOXES


def test_the_longer_of_two_known_identifiers_is_taken():
    out = kit.link_refs("<p>SIGN-30 and SIGN-3</p>", [{**REFS, "pattern": "SIGN-3|SIGN-30"}])
    assert [a["data-pk-ref"] for a in _links(out)] == ["SIGN-30", "SIGN-3"]


@pytest.mark.parametrize("held", ['<a href="x"/>see SIGN-3</a>', "<code/>SIGN-3</code>", '<div data-pk-ref="off"/>SIGN-3</div>'])
def test_a_slash_closes_nothing_in_html(held):
    out = kit.link_refs(f"<p>{held} SIGN-30</p>", [REFS])
    assert held in out and [a["data-pk-ref"] for a in _links(out)] == ["SIGN-30"]


def test_a_landing_place_written_the_old_way_holds_back_no_link():
    assert len(_links(kit.link_refs('<p><a id="x"/>SIGN-3</p><p>FORD-A</p>', [REFS]))) == 2


def test_sources_are_read_from_the_page_and_never_from_a_script_or_an_attribute():
    held = ("<script>var a = '<h2>Sources</h2><table><tr id=\"x\"><td>GN-1</td><td>Not a source</td></tr></table>';</script>"
            "<!-- <h2>Sources</h2><ul><li id=\"y\"><b>GN-1</b> Nor this</li></ul> -->"
            '<p title="<ul data-pk-sources><li id=z><b>GN-1</b> Nor this</li></ul>">x</p>')
    assert kit.link_sources(f"<p>GN-1</p>{held}") == f"<p>GN-1</p>{held}"
    listed = ('<h2>Sources</h2><table title="a > b"><script>"<table>"</script>'
              '<tr id="s1" title="1 > 0"><td>GN-1</td><td>A note on gates<!-- not checked --></td></tr></table>')
    out = kit.link_sources(f"<p>GN-1</p>{held}{listed}")
    assert held in out and '<script>"<table>"</script>' in out
    assert [a["href"] for a in _links(out)] == ["#s1"] and _data(out)["GN-1"]["t"] == "A note on gates"
    assert kit.link_sources(out) == out


def test_a_term_is_never_taken_from_a_character_reference():
    words = {"name": "Word", "entries": {w: {"text": "A word.", "source_url": "https://signs.example"} for w in ("amp", "copy", "rain")}}
    page = "<p>R&amp;D &copy; 2 &copy 3, rain<!-- x -->bow</p>"
    assert kit.link_terms(page, words) == page
    assert len(_links(kit.link_terms("<p>An amp &amp; a copy</p>", words))) == 2


@pytest.mark.parametrize("held", [
    "<script>var a = '<p>SIGN-3</p>';</script>", "<SCRIPT>var a = 'SIGN-3';</SCRIPT>", "<style>.a::after{content:'SIGN-3'}</style>",
    "<pre>SIGN-3</pre>", "<code>SIGN-3</code>", '<b title="1 > SIGN-3">x</b>', "<b title='SIGN-3 > 1'>x</b>",
    "<!-- SIGN-3 -->", "<textarea>SIGN-3</textarea>", "<script><!-- <script></script>SIGN-3 --></script>",
])
def test_no_step_changes_a_script_a_style_a_code_block_or_an_attribute(held):
    page = f"<p>SIGN-3</p>{held}<p>FORD-A</p>"
    terms = {"name": "Word", "entries": {"SIGN-3": {"text": "A sign.", "source_url": "https://signs.example"}}}
    for out in (kit.link_refs(page, [DRAWN]), kit.link_terms(page, terms), kit.link_marked(page, [REFS])):
        assert held in out
    linked = kit.link_refs(page, [DRAWN])
    assert [a["data-pk-ref"] for a in _links(linked)] == ["SIGN-3", "FORD-A"], "and the words after it still link"


@pytest.mark.parametrize("bad", HOSTILE)
def test_hostile_text_in_an_entry_an_identifier_or_an_address_stays_text(bad):
    entry = {"anchor": bad, "title": bad, "text": bad, "level": bad, "fields": [[bad, bad]], "meta": bad}
    refs = [{"name": bad, "pattern": "SIGN-3", "url": "/list#", "in_drawings": True, "entries": {"SIGN-3": entry, bad: entry}}]
    page = f'<p>SIGN-3</p><svg><text>SIGN-3</text></svg><a data-pk-ref="{kit.esc(bad)}">it</a>'
    out = kit.link_marked(kit.link_refs(page, refs), refs)
    seen = _Seen(out)
    assert [t for t, _ in seen.tags] == ["p", "a", "svg", "text", "a", "a", "script"]
    assert [a["data-pk-ref"] for a in _links(out)] == ["SIGN-3", "SIGN-3", bad]
    assert {a["href"] for a in _links(out)} == {"/list#" + bad}
    assert _data(out)[bad]["t"] == bad and _data(out)[bad]["f"] == [[bad, bad]]
    kinds = [k for k, _ in markup.pieces(out + "<p>after</p>")]
    assert kinds[-3:] == ["open", "text", "close"], "the data block ends where it is meant to"
    assert kit.link_marked(kit.link_refs(out, refs), refs) == out


def test_an_address_that_would_run_is_refused_wherever_it_comes_from():
    refs = [{**REFS, "url": "", "entries": {"SIGN-3": {"anchor": " java\tscript:alert(1)"}}}]
    for step in (lambda: kit.link_refs("<p>SIGN-3</p>", refs), lambda: kit.link_marked('<a data-pk-ref="SIGN-3">x</a>', refs)):
        with pytest.raises(ValueError, match="SIGN-3"):
            step()


# ── links the page marks ─────────────────────────────────────────────────────

def test_a_marked_link_gets_its_address_and_its_card():
    page = '<p>Past <a data-pk-ref="SIGN-3">the loose stones</a>, <a class="big" href="#own" data-pk-ref="FORD-A">cross</a>.</p>'
    out = kit.link_marked(page, [REFS])
    first, second = _links(out)
    assert first["href"] == "https://signs.example/list#s3" and first["rel"] == "noopener"
    assert first["title"] == "Track sign SIGN-3: Mind the step"
    assert second == {"class": "big pk-ref", "href": "#own", "data-pk-ref": "FORD-A"}, "its own address stays"
    assert set(_data(out)) == {"SIGN-3", "FORD-A"}
    assert "the loose stones</a>" in out
    assert kit.link_marked(out, [REFS]) == out
    assert kit.link_refs(out, [REFS]) == out


def test_a_marked_identifier_with_nothing_to_point_at_is_reported_and_never_guessed():
    page = '<a data-pk-ref="SIGN-300">x</a> <a data-pk-ref="SIGN-">y</a> <a data-pk-ref="SIGN-30">z</a> <a data-pk-ref="SIGN-300">x</a>'
    with pytest.raises(ValueError, match="'SIGN-300', 'SIGN-'$"):
        kit.link_marked(page, [REFS])
    missing: list[str] = []
    out = kit.link_marked(page, [REFS], missing=missing)
    assert missing == ["SIGN-300", "SIGN-"]
    assert '<a data-pk-ref="SIGN-300">x</a>' in out and list(_data(out)) == ["SIGN-30"]
    # An entry that says where nothing is has nothing to point at either.
    nowhere = {"name": "Sign", "entries": {"SIGN-3": {"title": "Lost"}}}
    with pytest.raises(ValueError, match="SIGN-3"):
        kit.link_marked('<a data-pk-ref="SIGN-3">x</a>', [nowhere])
    assert _data(kit.link_marked('<a href="/here" data-pk-ref="SIGN-3">x</a>', [nowhere]))["SIGN-3"]["t"] == "Lost"


def test_a_mark_on_anything_but_a_link_is_refused_and_an_empty_address_is_filled():
    for missing in (None, []):
        with pytest.raises(ValueError, match="<span>.*SIGN-3"):
            kit.link_marked('<span data-pk-ref="SIGN-3">x</span>', [REFS], missing=missing)
    held = '<div data-pk-ref="off">x</div>'
    assert kit.link_marked(held, [REFS]) == held
    assert _links(kit.link_marked('<a href="" data-pk-ref="SIGN-3">x</a>', [REFS]))[0]["href"] == "https://signs.example/list#s3"


def test_an_identifier_linked_for_its_card_alone_is_not_reported_as_lost():
    """`link_refs` links an entry that has no address, for its card."""
    nowhere = {"name": "Sign", "pattern": r"SIGN-\d", "entries": {"SIGN-3": {"title": "Mind the step"}}}
    out = kit.link_refs("<p>SIGN-3</p>", [nowhere])
    assert len(_links(out)) == 1 and kit.link_marked(out, [nowhere]) == out
    with pytest.raises(ValueError, match="SIGN-3"):
        kit.link_marked(out + '<a data-pk-ref="SIGN-3">x</a>', [nowhere])
    for blank in ('<a href="" data-pk-ref="SIGN-3">x</a>', '<a class="pk-ref" data-pk-ref="SIGN-3" href="">x</a>'):
        with pytest.raises(ValueError, match="SIGN-3"):
            kit.link_marked(out + blank, [nowhere])
        missing: list[str] = []
        assert kit.link_marked(blank + out, [nowhere], missing=missing) == blank + out and missing == ["SIGN-3"]


def test_marked_links_live_beside_the_links_other_steps_made():
    page = ('<p>Rain gauge, SIGN-3 and R-1.</p><a data-pk-ref="SIGN-3">stones</a><h2>Sources</h2>'
            '<table><tr id="r1"><td>R-1</td><td>A rain log</td></tr></table>')
    terms = {"name": "Word", "entries": {"Rain gauge": {"text": "It holds rain.", "source_url": "https://signs.example/rain"}}}
    linked = kit.link_terms(kit.link_sources(kit.link_refs(page, [REFS]), "track.html"), terms)
    out = kit.link_marked(linked, [REFS])
    assert set(_data(out)) == {"SIGN-3", "R-1", "term:Rain gauge"}
    assert all(a["href"] for a in _links(out)) and kit.link_marked(out, [REFS]) == out


# ── today's base styles ──────────────────────────────────────────────────────

BRAND = {"name": "Example Track", "palette": {"primary": "#7a3b69"}}


def _aged(page: str) -> str:
    """The page as an older kit would have left it."""
    return re.sub(r'(<style id="pagekit-base">\n).*?(</style>)', r"\1.old{color:red}\2", page, flags=re.S)


def test_a_page_built_earlier_wears_todays_base_styles_and_its_own_colours():
    page = kit.page("The track", brand=BRAND, body="<p>x</p>", head_extra="<style>.mine{}</style>")
    assert _aged(page) != page and kit.restyle(_aged(page)) == page
    assert kit.restyle(page) == page
    other = {**BRAND, "palette": {"primary": "#205f8a"}}
    assert kit.restyle(_aged(page), other) == kit.page("The track", brand=other, body="<p>x</p>", head_extra="<style>.mine{}</style>")


def test_styles_a_page_has_lost_go_back_ahead_of_its_own():
    page = kit.page("The track", brand=BRAND, body="<p>x</p>")
    bare = re.sub(r'<style id="pagekit-(?:tokens|base)">.*?</style>\n', "", page, flags=re.S)
    assert "pagekit-base" not in bare and kit.restyle(bare, BRAND) == page
    said = bare.replace("<title>The track</title>", "<title>About <style> and </head></title>")
    out = kit.restyle(said, BRAND)
    assert "<title>About <style> and </head></title>" in out and kit.restyle(out, BRAND) == out
    with pytest.raises(ValueError):
        kit.restyle('<header class="pk-masthead"></header>')


def test_a_page_whose_colours_lack_one_todays_styles_use_is_refused():
    page = _aged(kit.page("The track", brand=BRAND, body="<p>x</p>"))
    older = re.sub(r"--surface-2:[^;]*;", "", page)
    assert older != page
    with pytest.raises(ValueError, match="--surface-2"):
        kit.restyle(older)
    assert "--surface-2:" in kit.restyle(older, BRAND)


def test_the_styles_go_back_ahead_of_a_marking_and_not_inside_it():
    page = kit.page("The track", brand=BRAND, body="<p>x</p>", marking="UNCLASSIFIED")
    assert kit.restyle(_aged(page)) == page
    bare = re.sub(r'<style id="pagekit-(?:tokens|base)">.*?</style>\n', "", page, flags=re.S)
    assert kit.restyle(bare, BRAND) == page


def test_a_page_the_builder_did_not_make_is_not_restyled():
    for page in ("<html><head></head><body><p>x</p></body></html>",
                 "<html><head></head><body><pre>&lt;header class=\"pk-masthead\"></pre>"
                 "<script>var a = '<header class=\"pk-masthead\">';</script></body></html>"):
        assert kit.restyle(page, BRAND) == page
    held = "<script>var a = '<style id=\"pagekit-base\">b</style>';</script>"
    assert held in kit.restyle(kit.page("The track", body=held))


# ── a page without its comments ──────────────────────────────────────────────

@pytest.mark.parametrize("html, want", [
    ("a<!-- note -->b", "ab"),
    ("<svg><!-- a --><text>d</text></svg>", "<svg><text>d</text></svg>"),
    ("<table><!-- a --><tr><td>1</td></tr></table>", "<table><tr><td>1</td></tr></table>"),
    ("<pre><!-- a --><!-- b -->\nfirst</pre>", "<pre>\n\nfirst</pre>"),
    ("<p>a <<!-- x -->b> &am<!-- y -->p; R&amp;D<!-- z -->s</p>", "<p>a <<!---->b> &am<!---->p; R&amp;Ds</p>"),
    ("<style>/* a */p{color:red/* b */}/*! licence */</style>", "<style>p{color:red}/*! licence */</style>"),
    ("<svg><style>/* a */.b{}</style></svg>", "<svg><style>.b{}</style></svg>"),
])
def test_comments_go_and_what_shows_does_not_change(html, want):
    assert kit.strip_comments(html) == want
    assert kit.strip_comments(want) == want
    assert "".join(_Seen(want).words).split() == "".join(_Seen(html).words).split()


@pytest.mark.parametrize("html, want", [
    ("<svg><title>b<!-- c --></title><text>d</text></svg>", "<svg><title>b</title><text>d</text></svg>"),
    ("<svg><style>.a{}<!-- a --></style></svg>", "<svg><style>.a{}</style></svg>"),
    ("<svg><style><![CDATA[/* a */.a>b{}]]></style></svg>", "<svg><style>.a>b{}</style></svg>"),
    ("<svg><style>.a::after{content:&quot;/* b */&quot;}</style></svg>",) * 2,
    ("<svg><style>.a{content:'&lt;&amp;'}/* b */</style></svg>", "<svg><style>.a{content:'&lt;&amp;'}</style></svg>"),
    ("<style><!-- .a{} --></style>",) * 2,
    ("<svg><style>/* a */<!--[if mso]>.a{}<![endif]--></style></svg>",) * 2,
    ("<!-- a --><svg><text>x<textarea><!-- b --></textarea>",
     "<svg><text>x<textarea><!-- b --></textarea>"),
    ("<svg><!-- a --><svg></svg><style>/* b */</style>",) * 2,
])
def test_a_style_or_a_title_in_a_drawing_is_read_as_the_markup_it_is(html, want):
    """Python's own parser reads it as text, so the cases are written out."""
    assert kit.strip_comments(html) == want and kit.strip_comments(want) == want


def test_a_licence_notice_in_a_composed_page_costs_no_rule():
    notice = "/*! MIT. No @import used; body{} */"
    page = f"<html><head><style>{notice} body{{color:red;margin:0}}</style></head><body><p>x</p></body></html>"
    out = kit.compose("Two", [{"html": page, "title": "One"}, {"html": "<p>y</p>", "title": "Two"}])
    assert notice in out and ":scope{color:red;margin:0}" in out


def test_the_short_and_odd_ends_of_a_comment_end_it_as_in_a_browser():
    """Python's own parser does not read these, so they are not held against it."""
    assert kit.strip_comments("b<!--> c<!--->d<!-- e --!>f") == "b cdf"


@pytest.mark.parametrize("html", [
    "<script>var a = '<!-- b -->'; /* c */ // d\n</script>", "<title>a <!-- b --></title>", "<textarea><!-- a --></textarea>",
    '<p title="<!-- a -->" style="color:red/* b */">x</p>', "<pre>&lt;!-- a --&gt;</pre>", "<svg><text><![CDATA[<!-- a -->]]></text></svg>",
    "<!--[if mso]><table><tr><td><![endif]-->x<!--[if mso]></td></tr></table><![endif]-->", "<!--[if !mso]><!-->x<!--<![endif]-->",
    '<style type="text/x-notes">/* a */</style>', "x<!-- never closed", "<style>p{}/* never closed</style>", "<!doctype html><p>x",
])
def test_what_only_looks_like_a_note_or_is_read_by_a_program_is_kept(html):
    assert kit.strip_comments(html) == html


@pytest.mark.parametrize("css, want", [
    ('a{content:"/* b */"}/* c */', 'a{content:"/* b */"}'),
    ("a{content:'it\\'s /* b */'}", "a{content:'it\\'s /* b */'}"),
    ("a{background:url(//b.example/*.png)}/* c */d{}", "a{background:url(//b.example/*.png)}d{}"),
    (".a\\/*b{}/* c */", ".a\\/*b{}"),
    ("a{b:'open\n}/* it's */c{}", "a{b:'open\n}c{}"),
    ("a/* b */c{}d/*e*//*f*/ g{}h/*i*//*j*/k{}", "a/**/c{}d g{}h/**/k{}"),
])
def test_a_style_loses_its_comments_and_keeps_every_rule(css, want):
    assert markup.strip_css_comments(css) == want
    assert markup.strip_css_comments(want) == want


def test_a_built_page_loses_its_comments_once_and_its_kit_stays_as_it_was():
    page = kit.apply(kit.link_refs(kit.page("The track", brand=BRAND, body=f"<!-- a note --><p>SIGN-3</p>{MAP}"), [DRAWN]))
    out = kit.strip_comments(page)
    seen = _Seen(out)
    assert seen.comments == [] and _Seen(page).comments != []
    assert seen.tags == _Seen(page).tags and "".join(seen.words) == "".join(_Seen(page).words)
    assert re.findall(r"<script.*?</script>", out, re.S) == re.findall(r"<script.*?</script>", page, re.S)
    assert kit.strip_comments(out) == out and kit.apply(out) == out and kit.restyle(out) == out


def test_the_track_page_holds_what_the_probe_needs(tmp_path):
    """A label linked to this page, one linked away, a marked link, no comment."""
    dest = tmp_path / "track.html"
    made = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "examples/track.py"), "-o", str(dest)],
                          capture_output=True, text=True)
    assert made.returncode == 0, made.stdout + made.stderr
    text = dest.read_text(encoding="utf-8")
    drawn = _links(text[text.index("<svg viewBox=\"0 0 720 230\""):text.index("</figure>")])
    assert [a["href"].startswith("#") for a in drawn] == [False, False, True]
    assert 'data-pk-ref="SIGN-3"' in text and ">a slope of loose stones</a>" in text
    assert drawn[2]["href"] == "#the-ford" and 'id="the-ford"' in text
    assert _Seen(text).comments == []


def test_identifiers_in_a_filter_table_link_and_its_data_and_script_stay():
    """A table to filter carries its choices in an attribute, where the same
    identifiers stand; only its cells are words."""
    rows = [{"sign": s, "near": near, "km": km} for s, near, km in (
        ("SIGN-3", ["FORD-A", "SIGN-30"], 1), ("SIGN-30", ["SIGN-3"], 4), ("SIGN-300", [], 9), ("FORD-A", ["a > b"], None))]
    tree = {"columns": [{"key": "sign", "label": "Sign"}, {"key": "near", "label": "Near"}, {"key": "km", "label": "km"}],
            "rows": rows, "facets": [{"key": "sign", "label": "Sign"}, {"key": "near", "label": "Near"}]}
    page = kit.page("The signs", body="<!-- a note -->" + kit.filter_table(tree, ident="signs", title="Every sign")
                    + kit.ranked_bars({"p": {"SIGN-3": 4, "SIGN-30": 12}}, "p", title="Seen"))
    out = kit.strip_comments(kit.link_refs(page, [REFS]))
    assert [a["data-pk-ref"] for a in _links(out)] == ["SIGN-3", "FORD-A", "SIGN-30", "SIGN-30", "SIGN-3", "FORD-A", "SIGN-30", "SIGN-3"]
    held = [re.findall(rx, h, re.S) for h in (page, out) for rx in (r' data-pk-ft="[^"]*"', r'<tr data-pk-v="[^"]*">', r' data-pk-rank="[^"]*"')]
    assert held[:3] == held[3:] and all(held[:3])
    whole = kit._fit(page, kit.features_carried(out) or [])
    assert re.findall(r'<script id="pagekit-js">.*?</script>', out, re.S) == re.findall(r'<script id="pagekit-js">.*?</script>', whole, re.S)
    assert "filter-table" in kit.features_carried(out) and "cards" in kit.features_carried(out)
    assert _Seen(out).comments == [] and kit.check(out) == [] and kit.link_refs(out, [REFS]) == out
