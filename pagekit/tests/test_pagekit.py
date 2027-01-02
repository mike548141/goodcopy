"""PageKit's own seams: where `apply` puts the kit, what a built page carries,
and that every feature's server-side half does what the page's script expects.

The browser half is exercised by `tools/probe.py` in real engines.
"""

from __future__ import annotations

import datetime as dt
import inspect
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import pagekit as kit

ROOT = Path(__file__).resolve().parents[1]

PAGE = ("<!doctype html><html><head><title>t</title></head><body>"
        "<table><thead><tr><th>a</th></tr></thead><tbody><tr><td>1</td></tr>"
        "</tbody></table><script>var x='</body>';</script></body></html>")

#: A brand for the contrast check that is not the neutral one.
SAMPLE_BRAND = {"name": "Example Trust",
                "palette": {"primary": "#2a7f62", "secondary": "#1f3a5f", "accent": "#c2862b",
                            "attention": "#b0413e", "neutral": "#5a5d63", "divider": "#c3c7cc"}}


def test_apply_places_css_in_head_and_script_last_in_body():
    out = kit.apply(PAGE)
    assert out.index('<style id="pagekit-css">') < out.index("</head>")
    assert out.index('<script id="pagekit-js">') > out.index("var x=")
    assert out.rstrip().endswith("</body></html>")


def test_apply_is_idempotent():
    once = kit.apply(PAGE)
    assert kit.apply(once) == once
    assert once.count('id="pagekit-js"') == 1


def test_apply_without_a_closing_head_keeps_the_doctype_first():
    """HTML lets a page leave </head> out. The styles must then go before
    <body>, never above <!doctype>, which would put the page in quirks mode."""
    page = ('<!doctype html>\n<html lang="en-NZ">\n<head>\n<meta charset="utf-8">\n<title>t</title>\n'
            '<body><p>x</p></body></html>')
    out = kit.apply(page)
    assert out.startswith("<!doctype html>")
    assert out.index("<meta charset") < out.index('<style id="pagekit-css">') < out.index("<body>")
    assert kit.check(out) == []


def test_apply_without_head_or_body_still_carries_the_kit():
    out = kit.apply("<p>fragment</p>")
    assert 'id="pagekit-css"' in out and 'id="pagekit-js"' in out


def test_every_colour_pairing_meets_contrast_for_the_neutral_and_a_sample_brand():
    """Both schemes are derived from the brand, so any brand gets its own dark
    scheme, and every text pairing is checked, not hoped."""
    assert kit.contrast_failures(kit.tokens(None)) == []
    assert kit.contrast_failures(kit.tokens(SAMPLE_BRAND)) == []


def test_a_built_page_travels_as_one_file():
    html = kit.page("Title", brand={"name": "Org", "name_te_reo": "Te Rōpū"},
                    parts=[{"title": "One", "html": "<p>a</p>"},
                           {"title": "Two", "html": "<p>b</p>"}])
    assert kit.check(html) == []
    assert html.index('<meta charset="utf-8">') < 200
    assert 'lang="en-NZ"' in html and 'lang="mi"' in html
    assert html.count('<section class="pk-part" id=') == 2 and 'data-pk-part="part-one"' in html


def test_macrons_are_stored_composed():
    """A macron typed as a letter plus a combining mark is stored as one
    character, so it renders, searches and sorts as the same word."""
    decomposed = "Māori"
    assert "Māori" in kit.page("t", body=f"<p>{decomposed}</p>")
    assert "Māori" in kit.apply(f"<p>{decomposed}</p>")
    assert any("NFC" in m for m in kit.check(f'<meta charset="utf-8"><html lang="en-NZ">{decomposed}'))


def test_check_names_what_stops_a_page_travelling():
    bad = ('<html><head><script src="https://cdn.example/x.js"></script>'
           '<link rel="stylesheet" href="site.css"><style>@import url(a.css)</style></head>'
           '<body><img src="logo.png"></body></html>')
    found = " | ".join(kit.check(bad))
    for what in ("charset", "lang", "external script", "linked stylesheet", "external picture", "@import"):
        assert what in found, what
    ok = '<meta charset="utf-8"><html lang="en-NZ"><img src="data:image/png;base64,AAAA"><svg><use href="#a"/></svg>'
    assert kit.check(ok) == []


def test_compose_scopes_each_page_to_its_part():
    a = ('<html><head><style>:root{--x:1}body{color:red}h2{margin:0}</style></head><body>'
         '<header class="m">MASTHEAD-A</header><a class="skip" href="#c">SKIPLINK-A</a><h1>A</h1>'
         '<h2 id="c">A part</h2><a href="#c">to c</a></body></html>')
    b = '<html><head><style>body{color:blue}</style></head><body><h2 id="c">B</h2></body></html>'
    html = kit.compose("Both", [{"html": a, "title": "A"}, {"html": b, "title": "B"}])
    assert "@scope (#pkc-1) {" in html and "@scope (#pkc-2) {" in html
    assert ":scope{--x:1}" in html and ":scope{color:red}" in html
    assert "MASTHEAD-A" not in html and "SKIPLINK-A" not in html and "<h1>A</h1>" not in html
    assert 'id="p1-c"' in html and 'href="#p1-c"' in html and 'id="p2-c"' in html
    assert kit.check(html) == []


def test_the_sample_page_builds_and_passes_the_check(tmp_path):
    dest = tmp_path / "sample.html"
    out = subprocess.run([sys.executable, str(ROOT / "examples/sample.py"), "-o", str(dest)],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    text = dest.read_text(encoding="utf-8")
    assert "pk-part" in text and "Te Rōpū Tauira" in text
    # The committed copy is the one people open: it must be current.
    assert (ROOT / "examples/sample.html").read_text(encoding="utf-8") == text


def test_a_page_says_when_it_was_published():
    slot = '<div class="docmeta"><b>Report</b><br>Published <time data-pk-published></time></div>'
    out = kit.set_published(slot, "2025-03-19")
    assert '<time data-pk-published datetime="2025-03-19">19 March 2025</time>' in out
    assert kit.published_of(out) == "2025-03-19"
    assert kit.set_published(out, "2025-03-20").count("20 March 2025") == 1


def test_a_change_of_look_is_not_a_new_edition():
    """The published date moves only when the words a reader reads move."""
    a = ('<html lang="en"><head><style>p{color:red}</style></head><body>'
         '<p>Control 1.2.C.01 applies.</p><button>More</button></body></html>')
    b = ('<html lang="en-NZ"><head><style>p{color:blue}</style></head><body>'
         '<p>Control <a href="x">1.2.C.01</a> applies.</p><button>Show more</button></body></html>')
    c = a.replace("applies", "does not apply")
    assert kit.fingerprint(a) == kit.fingerprint(b)
    assert kit.fingerprint(a) != kit.fingerprint(c)


def test_moving_a_page_onto_the_builder_is_not_a_new_edition():
    """The builder's masthead, parts panel, skip link and part numbers are
    furniture; so is another way's masthead and contents, when named."""
    words = "<p>The beds were dug in spring.</p>"
    parts = [{"title": "Spring", "html": words}, {"title": "Summer", "html": "<p>Then summer.</p>"}]
    a = kit.page("Season report", parts=parts, meta=["Draft"], byline="A. Gardener")
    b = kit.page("Season report", parts=parts, meta=["Final", "For members"], byline="B. Gardener")
    assert kit.fingerprint(a) == kit.fingerprint(b)
    changed = [dict(parts[0], html="<p>The beds were dug in autumn.</p>"), parts[1]]
    assert kit.fingerprint(kit.page("Season report", parts=changed)) != kit.fingerprint(a)
    older = ('<a class="skip" href="#m">Skip</a><header class="banner"><b>Garden club</b></header>'
             '<nav class="toc"><a href="#s">Spring</a></nav><h2>Spring</h2>' + words)
    newer = kit.page("Season report", body="<h2>Spring</h2>" + words)
    newer = newer[newer.index('<main'):newer.index('</main>')]
    old_way = ("a.skip", "header.banner", "nav.toc")
    assert kit.fingerprint(older, old_way) == kit.fingerprint(newer, old_way)
    assert kit.fingerprint(older) != kit.fingerprint(newer)
    with pytest.raises(ValueError):
        kit.fingerprint(older, ("header .banner",))


def test_identifiers_link_to_their_source_and_only_known_ones():
    refs = [{"name": "STD", "pattern": r"\b\d+\.\d+\.C\.\d{2}\b", "url": "https://std.example/doc#",
             "entries": {"1.2.C.01": {"anchor": "P-7", "level": "Must", "text": "Do the thing."}}}]
    html = '<p>See 1.2.C.01 and 9.9.C.99.</p><code>1.2.C.01</code><a href="#x">1.2.C.01</a>'
    out = kit.link_refs(html, refs)
    assert out.count('href="https://std.example/doc#P-7"') == 1
    assert 'title="STD 1.2.C.01 (MUST): Do the thing."' in out
    assert "9.9.C.99" in out and "<code>1.2.C.01</code>" in out
    assert kit.link_refs(out, refs) == out


def test_identifiers_link_to_their_document_and_carry_their_entry():
    """An identifier links into the document holding its entry, carries a
    synopsis for the hover card and its whole entry for the side pane."""
    rs = [{"name": "Requirement", "pattern": r"\bREQ-\d+\b", "in_code": True,
           "entries": {"REQ-7": {"anchor": "keep-records", "doc": "guide/Handbook.html",
                                    "also": {"guide/Handbook.html": "keep-records",
                                             "guide/Questions.html": "keep-records"},
                                    "level": "MUST", "title": "Do it",
                                    "fields": [["Description", "Says </script> plainly"]]}}}]
    page = ('<html><body><p>See REQ-7 and <code>REQ-7</code>; REQ-999 is unknown.</p>'
            '<script>var x = "<a>";</script><p>After the script, REQ-7.</p>'
            '<script id="pagekit-js">/* kit */</script></body></html>')
    away = kit.link_refs(page, rs, "notes/Elsewhere.html")
    assert away.count('data-pk-ref="REQ-7"') == 3, "in prose, in code, and after a script"
    assert 'href="../guide/Handbook.html#keep-records"' in away
    assert "REQ-999" in away and 'data-pk-ref="REQ-999"' not in away
    blob = away.split('id="pk-refdata">', 1)[1].split("</script>", 1)[0]
    data = json.loads(blob.replace("<\\/", "</"))
    assert data["REQ-7"]["l"] == "MUST" and data["REQ-7"]["t"] == "Do it"
    assert away.index('id="pk-refdata"') < away.index('id="pagekit-js"'), "data before the kit's script"
    assert kit.link_refs(away, rs, "notes/Elsewhere.html") == away, "idempotent"
    home = kit.link_refs(page, rs, "guide/Questions.html")
    assert 'href="#keep-records"' in home, "a page holding the entry links to itself"


def test_the_theme_is_restored_before_first_paint_and_the_charset_stays_first():
    out = kit.apply('<!doctype html><html><head><meta charset="utf-8"><title>t</title></head><body></body></html>',
                    "en-NZ")
    assert out.index('<meta charset="utf-8">') < out.index('id="pagekit-prepaint"') < out.index("<title>")
    assert kit.check(out) == []
    assert kit.apply(out).count('id="pagekit-prepaint"') == 1


def test_the_kits_own_comments_never_reach_a_page():
    """The kit's comments are for its maintainers; a page goes to readers, who
    can view its source."""
    js_src = (ROOT / "src/pagekit/kit.js").read_text(encoding="utf-8")
    code = re.sub(r"/\*.*?\*/", "", js_src, flags=re.S)
    assert "/*" not in code and "*/" not in code, "kit.js holds a comment marker inside code"
    out = kit.apply("<html><head></head><body><p>x</p></body></html>", "en-NZ")
    assert "/*" not in out


def test_a_marking_and_a_watermark_are_set_per_document():
    """The marking follows the Protective Security Requirements' rule for a
    document: capitals, bold, its classification's colour, top and bottom of
    every page. Both are per-document settings."""
    base = kit.apply('<!doctype html><html><head><meta charset="utf-8"><title>t</title></head>'
                     '<body><p>Words.</p></body></html>', "en-NZ")
    marked = kit.set_marks(base, "in-confidence", "DRAFT")
    assert marked.count(">IN-CONFIDENCE</div>") == 2, "top and bottom, in capitals"
    assert '<meta name="protective-marking" content="IN-CONFIDENCE">' in marked
    assert '@top-center' in marked and '@bottom-center' in marked, "on every printed page"
    assert ">DRAFT</div>" in marked
    assert kit.set_marks(marked, "IN-CONFIDENCE", "DRAFT") == marked, "idempotent"
    assert kit.apply(marked, "en-NZ") == marked, "the kit re-applied leaves the marks alone"
    assert kit.set_marks(marked) == base, "an empty value removes both"
    assert kit.fingerprint(marked) == kit.fingerprint(base), "a marking is not a new edition"
    assert kit.classification_of("SECRET//ORCON")[0] == "SECRET"
    assert kit.classification_of("TOP SECRET")[1] == "#ff0000"
    with pytest.raises(ValueError):
        kit.set_marks(base, "PRIVATE")


def test_a_page_names_the_tables_the_kit_leaves_alone():
    base = kit.apply('<!doctype html><html><head><meta charset="utf-8"><title>t</title></head>'
                     '<body><p>x</p></body></html>', "en-NZ")
    out = kit.set_skip(base, 'table.layout, #summary, a[title="x"]')
    assert '<meta name="pk-skip" content="table.layout, #summary, a[title=&quot;x&quot;]">' in out
    assert out.index('name="pk-skip"') < out.index('id="pagekit-css"')
    assert kit.set_skip(out, 'table.layout, #summary, a[title="x"]') == out, "idempotent"
    assert kit.apply(out, "en-NZ") == out, "the kit re-applied leaves it alone"
    assert kit.set_skip(out, "") == base, "empty removes it"
    assert kit.fingerprint(out) == kit.fingerprint(base)
    # Marks and the skip setting both sit just before the kit's styles: either
    # order, re-applied, leaves the page as it was.
    # The skip setting is replaced where it stands, so re-applying it after
    # marks were added (both sit just before the kit's styles) moves nothing.
    marked = kit.set_marks(out, "IN-CONFIDENCE", "DRAFT")
    assert kit.set_skip(kit.apply(marked, "en-NZ"), 'table.layout, #summary, a[title="x"]') == marked


def test_every_section_gets_an_id_from_its_words_and_keeps_its_own():
    page = ('<h2>The gaps</h2><script>var s="<h2>not a heading</h2>"</script>'
            '<h3 id="kept">Kept</h3><h3>The gaps</h3>'
            '<details><summary>How it was <b>built</b></summary></details>'
            '<details><summary><h3>Inner</h3></summary></details><h4>Ōtepoti &amp; more</h4>')
    out = kit.anchor_headings(page)
    assert '<h2 id="the-gaps">' in out and '<h3 id="the-gaps-2">' in out  # unique
    assert '<h3 id="kept">' in out and 'id="kept" id=' not in out          # its own id kept
    assert '<summary id="how-it-was-built">' in out                        # a fold title
    assert '<summary><h3 id="inner">' in out                               # the heading, not its fold
    assert '<h4 id="otepoti-more">' in out                                 # macrons fold to letters
    assert '"<h2>not a heading</h2>"' in out                               # script untouched
    assert kit.anchor_headings(out) == out


@pytest.mark.parametrize("written", ['id="beds"', "id='beds'", 'id = "beds"', "id\n=\n'beds'", "id=beds", 'ID="beds"'])
def test_a_heading_steps_past_an_id_however_it_is_written(written):
    page = f'<svg><linearGradient {written} /><rect fill="url(#beds)"/></svg><h4>Beds</h4><summary>Beds</summary>'
    out = kit.anchor_headings(page)
    assert '<h4 id="beds-2">' in out and '<summary id="beds-3">' in out
    # Only an element's own: not another attribute's, a script's or the words'.
    for other in ("<p data-id='beds'>x</p>", "<script>at.id = 'beds'</script>", "<p>id = 'beds'</p>", "<!-- <i id='beds'> -->"):
        assert '<h4 id="beds">' in kit.anchor_headings(f"{other}<h4>Beds</h4>")


def test_a_page_made_another_way_becomes_parts_by_its_section_class():
    page = ('<section class="part" id="s01">\n<h2><span class="num">01</span>What we offer &amp; why</h2></section>'
            '<section class="part" id="s02"><h2 class="x">Two</h2></section><section id="o"><h2>Not a part</h2></section>')
    out = kit.mark_parts(page, "part")
    assert out.count("pk-part\"") == 2 and 'id="o"><h2>Not a part' in out
    assert 'data-pk-title="What we offer &amp; why"' in out          # the number left out
    assert '<h2 class="pk-part-title"><span class="num">01' in out and '<h2 class="x pk-part-title">' in out
    assert kit.mark_parts(out, "part") == out
    assert kit.mark_parts('<section class="part"><h2>Only one</h2></section>', "part").count("pk-part") == 0


def test_a_marking_that_could_break_out_of_its_stylesheet_is_refused():
    base = kit.apply('<!doctype html><html><head><meta charset="utf-8"><title>t</title></head><body></body></html>')
    for bad in ('SENSITIVE</style><img src=x>', 'SENSITIVE"', "IN-CONFIDENCE; color: red"):
        with pytest.raises(ValueError):
            kit.set_marks(base, bad)
    assert ">SENSITIVE//ORCON</div>" in kit.set_marks(base, "SENSITIVE//ORCON")


def test_the_logo_address_is_escaped():
    html = kit.page("T", logo='x" onerror="alert(1)')
    assert 'onerror="alert(1)"' not in html and "&quot; onerror=" in html


def test_a_refset_url_must_be_relative_or_web():
    page = "<p>See 1.2.C.01.</p>"
    entries = {"1.2.C.01": {"anchor": "a"}}
    for bad in ("javascript:alert(1)", " JavaScript:alert(1)", "java\tscript:x", "data:text/html,x"):
        with pytest.raises(ValueError):
            kit.link_refs(page, [{"name": "S", "pattern": r"\b1\.2\.C\.01\b", "url": bad, "entries": entries}])
    for ok in ("https://std.example/doc#", "http://std.example/", "doc.html#", "#", ""):
        kit.link_refs(page, [{"name": "S", "pattern": r"\b1\.2\.C\.01\b", "url": ok, "entries": entries}])


def test_check_finds_more_ways_a_page_reaches_out():
    found = " | ".join(kit.check(
        '<meta charset="utf-8"><html lang="en"><head><base href="https://cdn.example/">'
        '<meta http-equiv="refresh" content="0;url=https://elsewhere.example/">'
        '<link rel="preconnect" href="https://cdn.example"></head><body>'
        '<video poster="https://cdn.example/p.png"></video><svg><image href="https://cdn.example/i.png"/></svg>'
        '<form action="https://forms.example/"></form><a href="#x" ping="https://track.example/">x</a></body></html>'))
    for what in ("base address", "meta refresh", "network ahead", "video poster", "SVG image", "form", "pings"):
        assert what in found, what
    assert kit.check('<meta charset="utf-8"><html lang="en"><svg><image href="data:image/png;base64,AA"/>'
                     '<use href="#a"/></svg><form action="#"></form></html>') == []


def test_the_generator_version_is_the_package_version():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{kit.VERSION}"' in text


SOURCES_PAGE = (
    '<p>As REF-12 and [r-wind] show, and REF-12 again; REF-120 is not one.</p>'
    '<h3 id="references">References</h3><p>Every work cited.</p>'
    '<table><thead><tr><th>Key</th><th>Work</th><th>Author</th><th>Accessed</th></tr></thead><tbody>'
    '<tr id="ref-12"><td>REF-12</td><td>A field guide</td><td>A society</td><td>2025-01-02</td></tr>'
    '<tr id="ref-w"><td><code>[r-wind]</code></td><td><a href="https://e.example/">A note on wind</a></td><td>A trust</td><td></td></tr>'
    '</tbody></table><h3>Next</h3><p>REF-12 later.</p>')


def test_a_cited_source_links_to_its_row_and_carries_who_and_when():
    out = kit.link_sources(SOURCES_PAGE, "a/p.html")
    assert out.count('href="#ref-12"') == 3 and out.count('href="#ref-w"') == 1
    assert "REF-120" in out and 'data-pk-ref="REF-120"' not in out, "a longer id is not a citation"
    assert '<table data-pk-ref="off">' in out, "the list does not link to itself"
    blob = json.loads(out.split('id="pk-refdata">', 1)[1].split("</script>", 1)[0].replace("<\\/", "</"))
    assert blob["REF-12"]["t"] == "A field guide" and blob["REF-12"]["m"] == "A society · 2025-01-02"
    assert blob["REF-12"]["n"] == "Source" and not blob["REF-12"].get("x")
    assert kit.link_sources(out, "a/p.html") == out, "idempotent"
    assert kit.fingerprint(out) == kit.fingerprint(SOURCES_PAGE), "a citation link is not a new edition"


def test_sources_marked_by_attribute_or_list_and_none_left_alone():
    page = ('<p>As [r1] shows.</p><ul data-pk-sources><li id="r-1"><code>[r1]</code> A book, 2024</li></ul>')
    out = kit.link_sources(page)
    assert 'href="#r-1"' in out and 'data-pk-ref="[r1]"' in out
    plain = "<p>No sources here: REF-1.</p>"
    assert kit.link_sources(plain) == plain


def test_a_region_marked_off_is_never_linked():
    refs = [{"name": "STD", "pattern": r"\b1\.2\.C\.01\b", "url": "https://std.example/doc#",
             "entries": {"1.2.C.01": {"anchor": "P-7"}}}]
    page = '<p>1.2.C.01</p><table data-pk-ref="off"><tr><td><table><tr><td>1.2.C.01</td></tr></table>1.2.C.01</td></tr></table><p>1.2.C.01</p>'
    out = kit.link_refs(page, refs)
    assert out.count('data-pk-ref="1.2.C.01"') == 2, "outside the region only, nested tables included"


def test_a_link_the_page_already_makes_to_a_source_gets_its_card():
    page = ('<p>As <a href="#ref-12" title="A field guide">the guide</a> says.</p><h3>References</h3>'
            '<table><thead><tr><th>Key</th><th>Work</th><th>Author</th></tr></thead><tbody>'
            '<tr id="ref-12"><td>REF-12</td><td>A field guide</td><td>A society</td></tr></tbody></table>')
    out = kit.link_sources(page, "p.html")
    assert '<a class="pk-ref" href="#ref-12" title="A field guide" data-pk-ref="REF-12">the guide</a>' in out
    blob = json.loads(out.split('id="pk-refdata">', 1)[1].split("</script>", 1)[0].replace("<\\/", "</"))
    assert blob["REF-12"]["m"] == "A society"
    assert kit.link_sources(out, "p.html") == out



def test_kit_js_never_defines_a_function_twice():
    # kit.js is one scope: a second definition silently replaces the first.
    names = re.findall(r"^\s*function (\w+)\(", (ROOT / "src/pagekit/kit.js").read_text(encoding="utf-8"), re.M)
    twice = sorted({n for n in names if names.count(n) > 1})
    assert not twice, f"defined more than once in kit.js: {twice}"


def test_tabs_show_every_pane_without_the_script_and_on_paper():
    # Tabs are marked up as plain sections, so a page without scripting shows
    # every pane under its heading; on paper the stylesheet shows them all.
    sample = (ROOT / "examples/sample.html").read_text(encoding="utf-8")
    group = re.search(r'<div class="pk-tabs"[^>]*>(.*?)</div>\s*<h3', sample, re.S)
    assert group, "the sample shows tabs"
    panes = re.findall(r'<section class="pk-tab"[^>]*>\s*<h4\b', group.group(1))
    assert len(panes) >= 2 and "hidden" not in group.group(0)
    css = (ROOT / "src/pagekit/kit.css").read_text(encoding="utf-8")
    assert re.search(r"@media print\s*\{[^}]*\.pk-tablist[^}]*display:\s*none", css)
    assert re.search(r"\.pk-tab\[hidden\][^{]*\{[^}]*display:\s*block !important", css)


GLOSSARY = {"name": "Term", "entries": {
    "Raised bed": {"text": "A bed built up above the ground", "doc": "words.html", "anchor": "raised-bed"},
    "Mulch": {"text": "A layer laid over soil", "doc": "words.html", "anchor": "mulch", "also": ["mulched"]},
    "GPS": {"text": "A satellite position", "source_url": "https://www.example.org/gps", "source": "Example Atlas"},
    "Compost": {"text": "Rotted plant matter", "source_url": "javascript:alert(1)"}}}


def _terms(html: str) -> list[tuple[str, str]]:
    return re.findall(r'<a class="pk-ref pk-term" href="([^"]*)" data-pk-ref="term:([^"]+)"', html)


def test_a_defined_term_links_once_per_section_with_its_meaning():
    page = ("<html><body><h2>Raised bed</h2><p>Two raised beds, then a raised bed and some mulch.</p>"
            "<p>Mulched again.</p><h2>Later</h2><p>One more raised   bed.</p></body></html>")
    out = kit.link_terms(page, GLOSSARY, "pages/a.html")
    assert _terms(out) == [("../words.html#raised-bed", "Raised bed"), ("../words.html#mulch", "Mulch"),
                           ("../words.html#raised-bed", "Raised bed")]
    assert ">raised beds</a>" in out and "<h2>Raised bed</h2>" in out, "the reader's own spelling, headings left alone"
    data = json.loads(re.search(r'id="pk-refdata">(.*?)</script>', out).group(1))
    assert data["term:Mulch"]["k"] == "Mulch" and data["term:Mulch"]["t"] == "A layer laid over soil"
    assert kit.link_terms(out, GLOSSARY, "pages/a.html") == out
    assert kit.fingerprint(out) == kit.fingerprint(page), "linking a term changes no word"


def test_an_acronym_matches_only_as_written_and_a_bad_address_links_nowhere():
    page = "<html><body><p>gps is not GPS. Compost <code>GPS</code> <a href='#x'>GPS</a></p></body></html>"
    out = kit.link_terms(page, GLOSSARY, "a.html")
    assert _terms(out) == [("https://www.example.org/gps", "GPS")]
    assert "gps is not" in out and "Compost <code>" in out


def test_terms_leave_a_glossary_list_a_message_and_headings_alone():
    page = ('<html><body><h3>Mulch</h3><dl data-pk-ref="off"><dt>Mulch</dt><dd>A raised bed of mulch</dd></dl>'
            '<div class="pk-message"><p>Bring mulch.</p></div><table><thead><tr><th>Mulch</th></tr></thead>'
            "<tbody><tr><td>mulch</td></tr></tbody></table></body></html>")
    out = kit.link_terms(page, GLOSSARY, "words.html")
    assert _terms(out) == [("#mulch", "Mulch")], "only the table cell, linked in-page on the glossary's own page"


def test_a_part_titled_with_its_own_number_keeps_it():
    """"Part 0 · Soil" is numbered 0, not by its place; a part with no number
    of its own, beside such parts, goes unnumbered."""
    parts = [{"title": "Overview", "html": "<p>a</p>"},
             {"title": "Part 0 · Soil", "html": "<p>b</p>"},
             {"title": "Part 1 · Seeds", "html": "<p>c</p>"}]
    out = kit.page("Season report", parts=parts)
    nav = out[out.index('<nav class="pk-parts"'):out.index("</nav>", out.index('<nav class="pk-parts"'))]
    assert '<span class="pk-pn">0</span><span class="pk-pt">Soil</span>' in nav
    assert '<span class="pk-pn">1</span><span class="pk-pt">Seeds</span>' in nav
    assert '<a href="#part-overview" data-pk-part="part-overview"><span class="pk-pt">Overview</span>' in nav
    assert '<h2 class="pk-part-title" id="part-part-0-soil-h">Part 0 · Soil</h2>' in out
    plain = kit.page("Season report", parts=[{"title": "Soil", "html": "x"}, {"title": "Seeds", "html": "y"}])
    assert '<span class="pk-pn">2</span><span class="pk-pt">Seeds</span>' in plain



#: Classes the script puts on <html> itself, never on an element inside it.
ROOT_CLASSES = ("pk-js", "pk-one", "pk-all", "pk-later", "pk-paneled", "pk-slim", "pk-drawer", "pk-paneopen")


def test_no_rule_looks_for_a_page_class_inside_another_element():
    """The script puts pk-js, pk-one and the rest on <html>, so a rule that
    looks for one inside another element never matches: `.pk-js .pk-one
    .pk-part` left the margins of eleven hidden parts above part 12."""
    css = re.sub(r"/\*.*?\*/", "", (ROOT / "src/pagekit/kit.css").read_text(encoding="utf-8"), flags=re.S)
    selectors = [x.strip() for block in re.findall(r"([^{}]+)\{[^{}]*\}", css) for x in block.split(",")]
    roots = "|".join(c.replace("-", "\\-") for c in ROOT_CLASSES)
    bad = [x for x in selectors if re.search(rf"\S\s+[^\s]*\.(?:{roots})\b", x)]
    assert not bad, f"rules that can never match: {bad}"
    assert re.search(r"\.pk-js\.pk-one \.pk-part \+ \.pk-part \{ margin-top: 0; \}", css)
    assert re.search(r"\.pk-part \+ \.pk-part \{ margin-top: 3rem; \}", css), "every part shown keeps its spacing"
    assert re.search(r"@media print \{[^@]*\.pk-part \+ \.pk-part \{ break-before: page; margin-top: 0; \}", css)


def _body(html: str) -> str:
    """A built page's own markup, without the kit's stylesheet and script."""
    return html.split("<body>", 1)[1].split(f'<script id="{kit.JS_ID}">', 1)[0]


def _nav(html: str) -> str:
    at = html.index('<nav class="pk-parts"')
    return html[at:html.index("</nav>", at)]


def test_part_groups_label_the_contents_and_numbering_runs_on():
    parts = [{"title": "Why", "html": "<p>a</p>", "group": "The story"},
             {"title": "What changes", "html": "<p>b</p>"},
             {"title": "Costs", "html": "<p>c</p>", "group": "The detail"},
             {"title": "Terms", "html": "<p>d</p>", "group": "Reference"}]
    out = kit.page("Plan", parts=parts)
    nav = _nav(out)
    assert nav.count('class="pk-parts-group"') == 3 and nav.count("<ol") == 3 and nav.count("</ol>") == 3
    assert ('<p class="pk-parts-group" id="pk-pg-2">The detail</p><ol aria-labelledby="pk-pg-2">'
            '<li><a href="#part-costs" data-pk-part="part-costs"><span class="pk-pn">3</span>') in nav
    assert re.search(r'<section class="pk-part" id="part-costs"[^>]* data-pk-group="The detail">', out)
    assert 'id="part-what-changes" aria-labelledby="part-what-changes-h" data-pk-title="What changes">' in out
    late = kit.page("Plan", parts=[{"title": "Start", "html": "x"}, {"title": "Notes", "html": "y", "group": "Reference"}])
    assert re.search(r'<ol><li><a href="#part-start".*?</ol><p class="pk-parts-group"', _nav(late)), \
        "a part before the first label sits in an unlabelled list"


def test_a_page_without_part_groups_is_built_as_before():
    out = kit.page("Plan", parts=[{"title": "Why", "html": "<p>a</p>"}, {"title": "How", "html": "<p>b</p>"}])
    assert "pk-parts-group" not in _body(out) and "data-pk-group" not in _body(out)
    assert re.fullmatch(r'<nav class="pk-parts"[^>]*><p class="pk-parts-label">In this document</p><ol><li>.*</li></ol>',
                        _nav(out))
    blank = kit.page("Plan", parts=[{"title": "Why", "html": "<p>a</p>", "group": " "}, {"title": "How", "html": "<p>b</p>"}])
    assert blank == out, "a blank label is no label"


def test_the_title_block_past_the_first_part_is_the_title_alone_on_screen_only():
    css = (ROOT / "src/pagekit/kit.css").read_text(encoding="utf-8")
    js = (ROOT / "src/pagekit/kit.js").read_text(encoding="utf-8")
    screen = re.search(r"@media screen \{\n  \.pk-js\.pk-one\.pk-later \.pk-hero \{.*?\n\}", css, re.S)
    assert screen and ".pk-later .pk-hero h1" in screen.group(0), "the one-line title is for the screen only"
    assert re.search(r"@media print \{[^@]*\.pk-heroaway\[hidden\] \{ display: block !important", css)
    assert re.search(r"\.pk-heroaway\[hidden=\"until-found\"\] \{ margin: 0 !important", css), \
        "what is hidden until found leaves no margin behind"
    assert re.search(r"function showAll\(\) \{\n(?:  .*\n)*?  heroFor\(false\);", js), "every part shown, the block is whole"
    built = kit.page("Plan", eyebrow="Kicker", lead="Lead.", parts=[{"title": "A", "html": "x"}, {"title": "B", "html": "y"}])
    assert _body(built).count("<h1") == 1 and "pk-heroaway" not in _body(built), "the script acts, not the build"


def test_items_shown_by_level_all_show_without_the_script_and_on_paper():
    css = (ROOT / "src/pagekit/kit.css").read_text(encoding="utf-8")
    js = (ROOT / "src/pagekit/kit.js").read_text(encoding="utf-8")
    assert re.search(r"@media screen \{ \.pk-lvl-out[^}]*display: none !important; \}", css), \
        "an item not shown is hidden on screen only, so paper shows every item"
    assert "display: none" not in re.sub(r"@media screen \{[^}]*\}", "", _chunks(ROOT / "src/pagekit/kit.css")["level-filter"]
                                         ).replace(".pk-levelbar { display: none", "")
    assert js.count('tr.classList.contains("pk-filtered") || tr.classList.contains("pk-lvl-out")') == 2, \
        "a copied table leaves out the rows not shown"
    out = kit.page("Needs", body='<ol data-pk-filter="must, should"><li data-pk-levels="must">Lock</li>'
                                 '<li data-pk-levels="should could">Bench</li></ol>')
    assert "level-filter" in kit.features_carried(out) and "pk-lvl-out" not in _body(out)


# ── pages carry the core and only the features they use ──────────────────────

_FENCE = re.compile(r"^/\* pk:feature ([a-z-]+) \*/\n(.*?)^/\* pk:end \1 \*/\n", re.S | re.M)


def _chunks(path: Path) -> dict[str, str]:
    src = path.read_text(encoding="utf-8")
    out = {"core": _FENCE.sub("", src)}
    for m in _FENCE.finditer(src):
        out[m.group(1)] = out.get(m.group(1), "") + m.group(2)
    return out


def _code(js: str) -> str:
    """Script with its comments, strings and regular expressions blanked."""
    js = re.sub(r"/\*.*?\*/", " ", js, flags=re.S)
    js = re.sub(r"'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"", '""', js)
    return re.sub(r"(?<=[(,=:!&|?{};])\s*/(?![/*])(?:\\.|\[[^\]]*\]|[^/\\\n])+/[gimsuy]*", " RX", js)


def _declared(js: str) -> set[str]:
    """The names a part of kit.js declares at the top of the kit's scope."""
    out = set(re.findall(r"^function ([\w$]+)\(", js, re.M))
    for m in re.finditer(r"^var (.*?);\s*$", js, re.M):
        depth, cur, names = 0, "", []
        for ch in m.group(1):
            depth += (ch in "([{") - (ch in ")]}")
            if ch == "," and not depth:
                names.append(cur)
                cur = ""
            else:
                cur += ch
        names.append(cur)
        out |= {n.split("=")[0].strip() for n in names}
    return out


def test_every_fence_names_a_feature_or_a_shared_part():
    known = set(kit.FEATURES) | set(kit.SHARED)
    for name in ("kit.js", "kit.css"):
        text = (ROOT / "src/pagekit" / name).read_text(encoding="utf-8")
        opened = re.findall(r"^/\* pk:feature ([a-z-]+) \*/$", text, re.M)
        closed = re.findall(r"^/\* pk:end ([a-z-]+) \*/$", text, re.M)
        assert opened == closed and set(opened) <= known, f"{name}: fences {opened} / {closed}"
        assert not re.search(r"^/\* pk:", _FENCE.sub("", text), re.M), f"{name}: a fence is nested or unmatched"
    js = _chunks(ROOT / "src/pagekit/kit.js")
    assert set(js) == ({"core"} | known) - set(kit.STYLES_ONLY), "every other feature and shared part has its script"
    for f, needs in kit.FEATURES.items():
        assert set(needs) <= set(kit.SHARED), f"{f} needs only shared parts"


def test_no_part_of_the_kit_uses_a_name_from_a_feature_it_does_not_need():
    """Left out of a page, a feature's names do not exist there: the core and
    every other feature must reach it only through on() and fire()."""
    chunks = {k: _code(v) for k, v in _chunks(ROOT / "src/pagekit/kit.js").items()}
    declared = {k: _declared(v) for k, v in chunks.items()}
    for k, js in chunks.items():
        mine = {k} | (kit._with_needs([k]) if k in kit.FEATURES else set())
        allowed = declared["core"].union(*(declared[n] for n in mine))
        others = set().union(*(v for n, v in declared.items() if n not in mine and n != "core"))
        used = set(re.findall(r"(?<![\w$.])([A-Za-z_$][\w$]*)\b(?!\s*:(?!:))", js))
        bad = sorted((used & others) - allowed)
        assert not bad, f"{k} uses {bad}, declared only in a feature it does not need"


def test_assets_carry_everything_by_default_and_only_what_is_asked_for_otherwise():
    css, js = kit.assets()
    assert "@PK-KIT@" not in js and f'var KIT = "{" ".join(kit.FEATURES)}";' in js
    assert "function initTabs(" in js and ".pk-tablist" in css
    css0, js0 = kit.assets([])
    assert 'var KIT = "";' in js0 and "function initTabs(" not in js0 and ".pk-tablist" not in css0
    assert "function buildPanel(" in js0 and ".pk-panel" in css0, "the core always comes"
    css1, js1 = kit.assets(["section-links"])
    assert "function copyAs(" in js1 and "function initLinks(" in js1, "a feature brings the parts it needs"
    assert "function paneShow(" not in js1 and ".pk-panehead" not in css1
    with pytest.raises(ValueError):
        kit.assets(["no-such-feature"])


@pytest.mark.parametrize("feature", list(kit.FEATURES))
def test_every_feature_alone_is_well_formed_script(feature, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("no node here to parse the script; the probe runs it in real engines")
    for names in ([], [feature]):
        f = tmp_path / "kit.js"
        f.write_text(kit.assets(names)[1], encoding="utf-8")
        out = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
        assert out.returncode == 0, out.stderr


#: Invented markup for each feature, and markup that looks like it but is not.
USES = {
    "tabs": ('<div class="pk-tabs"><section class="pk-tab"><h3>A</h3></section>'
             '<section class="pk-tab"><h3>B</h3></section></div>',
             '<div class="pk-tabs"><section class="pk-tab"><p>one pane</p></section></div>'),
    "level-filter": ('<ul class="pk-cards" data-pk-filter="must = Must have, could"><li class="pk-card" '
                     'data-pk-levels="must">A</li></ul>',
                     '<ul data-pk-filter="off"><li data-pk-levels="must">A</li></ul><p data-pk-find="off">B</p>'),
    "long-tables": ("<table><tbody>" + "<tr><td>1</td></tr>" * 6 + "</tbody></table>",
                    "<figure><table><tbody>" + "<tr><td>1</td></tr>" * 9 + "</tbody></table></figure>"),
    "pinned-headings": ("<table><thead><tr><th>a</th></tr></thead><tbody><tr><td>1</td></tr></tbody></table>",
                        '<table data-pk="off"><thead><tr><th>a</th></tr></thead></table>'),
    "charts": ('<svg viewBox="0 0 80 40"><line x1="0" y1="38" x2="80" y2="38"/><rect x="1" y="2" width="3" '
               'height="4"/><rect x="5" y="6" width="7" height="8"/><rect x="9" y="1" width="2" height="3"/></svg>',
               '<figure data-pk-motion="off"><svg viewBox="0 0 80 40"><line x1="0" y1="1" x2="9" y2="1"/>'
               '<rect/><rect/><rect/></svg></figure>'),
    "cards": ('<p><a class="pk-ref" href="#r1" data-pk-ref="R-1">R-1</a></p>',
              '<div data-pk-ref="off"><p>R-1</p></div>'),
    "copy-out": ("<table><tr><td>a</td><td>b</td></tr><tr><td>c</td><td>d</td></tr></table>",
                 '<p><a href="#x"><svg width="16" height="16" viewBox="0 0 16 16"></svg></a></p>'),
    "copy-blocks": ("<pre>make check</pre>", "<figure><pre>a drawing in text</pre></figure>"),
    "section-links": ("<h3>Soil</h3>", "<header><h2>Masthead</h2></header><h1>Title</h1>"),
    "map": ('<figure class="pk-map"><svg viewBox="0 0 9 9"></svg></figure>', '<div class="pk-map"><p>a note</p></div>'),
    "estate-map": ('<figure class="pk-estate"><figcaption>An estate</figcaption></figure>',
                   '<div class="pk-estate"><p>a note</p></div>'),
    "count-charts": ('<figure class="pk-ch pk-ch-strip"><p>12</p></figure>', '<figure class="pk-chart"><p>12</p></figure>'),
    "filter-table": ('<div class="pk-ft" id="t"><p>rows</p></div>', '<div class="pk-ftx"><p>rows</p></div>'),
    "flow-diagram": ('<figure class="pk-ch pk-ch-flow"><p>12</p></figure>', '<figure class="pk-ch-flows"><p>12</p></figure>'),
    "box-picture": ('<figure class="pk-ch pk-ch-boxes"><p>12</p></figure>', '<figure class="pk-ch-box"><p>12</p></figure>'),
}


@pytest.mark.parametrize("feature", list(USES))
def test_a_feature_is_found_in_the_markup_and_only_there(feature):
    yes, no = USES[feature]
    wrap = "<!doctype html><html><head></head><body>{}</body></html>".format
    assert feature in kit.features_needed(wrap(yes)), f"{feature} not found in {yes}"
    assert feature not in kit.features_needed(wrap(no)), f"{feature} found in {no}"


def test_an_icon_among_a_pages_content_takes_its_size_only_from_the_kit():
    js, css = kit._read("kit.js"), kit._read("kit.css")
    optional = re.findall(r"/\* pk:feature [\w-]+ \*/(.*?)/\* pk:end", js, flags=re.S)
    icons = [m for part in optional for m in re.findall(r"= '<svg[^>]*>", part)]
    assert len(icons) >= 2 and all('class="pk-svg"' in m for m in icons), icons
    optional = re.findall(r"/\* pk:feature [\w-]+ \*/(.*?)/\* pk:end", css, flags=re.S)
    sized = [m.group(1).strip() for part in optional for m in re.finditer(r"([^{}]*\bsvg) \{([^}]*)\}", part)
             if re.search(r"(?<![\w-])(width|height):", m.group(2))]
    assert [x.split("\n")[-1] for x in sized] == [".pk-map > svg"], "a drawing, not an icon"


def test_a_page_carries_only_the_features_its_content_uses():
    small = kit.page("A walk", body="<h2>Start</h2><p>At the wharf.</p><h2>Finish</h2><p>At the point.</p>")
    assert kit.features_carried(small) == ["section-links"]
    assert "function initTabs(" not in small and "function initCopy(" not in small
    assert "function buildPanel(" in small and kit.check(small) == []
    every = kit.page("Everything", body="".join(y for y, _ in USES.values()))
    assert kit.features_carried(every) == list(kit.FEATURES), "a page using every feature carries every feature"
    assert len(small) < len(every) - 30_000


def test_a_page_can_name_features_its_markup_does_not_show_and_keeps_them():
    out = kit.page("A walk", body="<p>Filled in later.</p>", features=["tabs"])
    assert '<meta name="pk-features" content="tabs">' in out
    assert kit.features_carried(out) == ["tabs"]
    again = kit.apply(out)
    assert kit.features_carried(again) == ["tabs"] and kit.apply(again) == again, "re-applying keeps the names"
    assert kit.features_carried(kit.page("All", body="<p>x</p>", features="all")) == list(kit.FEATURES)
    with pytest.raises(ValueError):
        kit.page("A walk", body="<p>x</p>", features=["sparkles"])


def test_a_page_running_its_own_script_carries_everything_unless_it_names_its_features():
    own = "<!doctype html><html><head></head><body><p>x</p><script>document.title = 'y';</script></body></html>"
    assert kit.features_carried(kit.apply(own)) == list(kit.FEATURES)
    named = kit.apply(own, features=())
    assert kit.features_carried(named) == [] and '<meta name="pk-features" content="">' in named
    data = '<html><body><script type="application/json" id="x">{}</script><p>x</p></body></html>'
    assert kit.features_carried(kit.apply(data)) == [], "a data block is not a script"


def test_linking_identifiers_after_the_build_brings_the_cards_in():
    built = kit.page("Rules", body="<p>See REF-1 for the rule.</p>")
    assert "cards" not in kit.features_carried(built)
    ref = {"name": "Rule", "pattern": r"REF-\d+", "url": "https://example.org/r#",
           "entries": {"REF-1": {"anchor": "r1", "title": "Keep gates shut"}}}
    out = kit.link_refs(built, [ref])
    assert "cards" in kit.features_carried(out) and "function openPane(" in out
    assert kit.link_refs(out, [ref]) == out


def test_refit_brings_a_changed_page_up_to_date():
    built = kit.page("Rules", body="<p>None yet.</p>")
    grown = built.replace("<p>None yet.</p>", "<pre>make check</pre>")
    assert "copy-blocks" not in kit.features_carried(grown)
    out = kit.refit(grown)
    assert "copy-blocks" in kit.features_carried(out) and kit.refit(out) == out
    assert kit.refit("<html><body><pre>x</pre></body></html>") == "<html><body><pre>x</pre></body></html>"


def test_the_small_page_builds_and_carries_only_some_features(tmp_path):
    dest = tmp_path / "small.html"
    out = subprocess.run([sys.executable, str(ROOT / "examples/small.py"), "-o", str(dest)],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    text = dest.read_text(encoding="utf-8")
    carried = kit.features_carried(text)
    assert carried and set(carried) < set(kit.FEATURES), "the probe's page with only some features"


def test_the_table_term_page_keeps_the_shape_the_probe_needs(tmp_path):
    """A defined term in the first table, and no tabs or copy blocks that would
    move the probe's mouse after it clicks the term."""
    dest = tmp_path / "table_term.html"
    out = subprocess.run([sys.executable, str(ROOT / "examples/table_term.py"), "-o", str(dest)],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    text = dest.read_text(encoding="utf-8")
    carried = kit.features_carried(text)
    assert {"cards", "copy-out"} <= set(carried) and not {"tabs", "copy-blocks"} & set(carried)
    first = re.search(r"<table\b.*?</table>", text, re.S)
    assert first and 'class="pk-ref pk-term"' in first.group(0)


# ── maps ────────────────────────────────────────────────────────────────────

#: Two invented islands either side of a wide sea, as (lon, lat) rings.
WEST_ISLAND = [(10.0, -40.0), (12.0, -40.0), (12.0, -42.0), (10.0, -42.0)]
EAST_ISLAND = [(30.0, -40.0), (32.0, -40.0), (32.0, -42.0), (30.0, -42.0)]
PLACES = [
    {"name": "Harbour", "sub": "Where boats tie up", "lon": 31.0, "lat": -40.5, "side": "left", "detail": "<p>Twelve moorings.</p>"},
    {"name": "Hill", "lon": 31.2, "lat": -40.6, "side": "left", "detail": "<p>A lookout.</p>"},
    {"name": "Point", "lon": 31.1, "lat": -40.7, "side": "left", "detail": "<p>A light.</p>"},
    {"name": "Bay", "lon": 11.0, "lat": -41.0, "side": "right", "detail": "<p>A beach.</p>"},
    {"name": "Town", "kind": "city", "lon": 10.5, "lat": -41.5},
]
FRAME = {"lon": [9.0, 33.0], "lat": [-39.0, -43.0]}
WIDTH = inspect.signature(kit.geomap).parameters["width"].default


def _labels(fig: str) -> list[tuple[float, float, str]]:
    return [(float(x), float(y), t) for x, y, t in
            re.findall(r'<text class="pk-map-name" x="([-\d.]+)" y="([-\d.]+)"[^>]*>([^<]*)</text>', fig)]


def test_a_map_draws_a_dot_label_and_detail_per_place():
    fig = kit.geomap(PLACES, frame=FRAME, coast=[WEST_ISLAND, EAST_ISLAND],
                     ident="m")
    assert fig.startswith('<figure class="pk-map" id="m">') and fig.endswith("</figure>")
    assert fig.count('class="pk-map-dot"') == 4 and fig.count('class="pk-map-land"') == 2
    ids = re.findall(r'aria-controls="([^"]+)"', fig)
    assert ids == ["m-1", "m-2", "m-3", "m-4"] and all(f'<li id="{i}">' in fig for i in ids)
    assert '<g class="pk-map-city">' in fig and "Town" in fig and "Town" not in fig.split('<ul class="pk-map-list">')[1]
    assert "<h" not in fig, "a detail's title is not a heading, so it gets no section link"


def test_labels_beside_each_other_are_spread_apart_and_lined_up():
    fig = kit.geomap(PLACES, frame=FRAME, coast=[WEST_ISLAND, EAST_ISLAND])
    left = sorted(lb for lb in _labels(fig) if lb[2] in ("Harbour", "Hill", "Point"))
    assert len({x for x, _, _ in left}) == 1, "one column"
    ys = sorted(y for _, y, _ in left)
    assert all(b - a >= 19 for a, b in zip(ys, ys[1:], strict=False)), f"labels meet: {ys}"


def test_a_gap_draws_the_sea_narrower_and_moves_each_land_mass_whole():
    frame = FRAME
    plain = kit.geomap(PLACES[3:4], frame=frame, coast=[WEST_ISLAND, EAST_ISLAND])
    gap = kit.geomap(PLACES[3:4], frame=frame, coast=[WEST_ISLAND, EAST_ISLAND], gaps=[{"west_of": 20.0, "close": 12.0}])
    first_x = [float(m) for m in re.findall(r'class="pk-map-land" d="M([-\d.]+),', gap)]
    unit = WIDTH / (33.0 - (9.0 + 12.0))
    assert abs(first_x[0] - (10.0 + 12.0 - 21.0) * unit) < 0.2, "the west island moved east by the gap"
    assert abs(first_x[1] - (30.0 - 21.0) * unit) < 0.2, "the east island stayed"
    assert 'class="pk-map-break"' in gap and 'class="pk-map-break"' not in plain
    assert "not to scale" in gap and "not to scale" not in plain


def test_a_map_refuses_a_frame_the_wrong_way_round():
    with pytest.raises(ValueError):
        kit.geomap([], frame={"lon": [33.0, 9.0], "lat": [-39.0, -43.0]}, coast=[])
    with pytest.raises(ValueError):
        kit.geomap([], frame={"lon": [9.0, 33.0], "lat": [-43.0, -39.0]}, coast=[])


def test_a_map_escapes_what_it_is_given_as_text():
    fig = kit.geomap([{"name": "<b>&</b>", "sub": '"x"', "lon": 11.0, "lat": -41.0}],
                     frame=FRAME, coast=[], label="<i>")
    assert "<b>" not in fig and "&lt;b&gt;&amp;&lt;/b&gt;" in fig and "&quot;x&quot;" in fig and "<i>" not in fig
    assert "pk-map-list" not in fig, "with no detail there is nothing to list, hint or open"


def test_the_bundled_atlas_holds_coastlines_by_country():
    rings = kit.land(["554"])
    assert len(rings) > 10 and all(-180 <= lo <= 180 and -90 <= la <= 90 for r in rings for lo, la in r)
    assert len(kit.land()) > len(rings)
    assert kit.land(["999"]) == []


def test_a_page_with_a_map_carries_the_map_feature_and_only_then():
    fig = kit.geomap(PLACES[:1], frame=FRAME, coast=[EAST_ISLAND])
    with_map = kit.page("Places", body=fig)
    assert "map" in kit.features_carried(with_map) and "function initMaps(" in with_map and ".pk-map-on" in with_map
    without = kit.page("Places", body="<p>No map.</p>")
    assert "function initMaps(" not in without and ".pk-map-on" not in without
    assert "charts" not in kit.features_carried(with_map), "a map is not a chart"


def test_a_map_across_the_antimeridian_keeps_each_coast_whole_and_draws_nothing_from_the_far_side():
    ring = [(178.15, -40.5), (-178.85, -40.5), (-178.85, -42.5), (178.15, -42.5)]   # across the antimeridian
    far = [(-60.0, -30.0), (-40.0, -30.0), (-40.0, -45.0), (-60.0, -45.0)]           # the other side of the world
    fig = kit.geomap([{"name": "East", "lon": -177.45, "lat": -41.0}], frame={"lon": [171.35, 187.35], "lat": [-38.0, -44.0]},
                     coast=[ring, far])
    unit = WIDTH / 16
    assert fig.count('class="pk-map-land"') == 1
    xs = [float(x) for x in re.findall(r"[ML]([-\d.]+),", fig.split('class="pk-map-land" d="')[1].split('"')[0])]
    assert max(xs) - min(xs) == pytest.approx(3 * unit, abs=0.5), "three degrees wide, not the world"
    dot = float(re.search(r'class="pk-map-dot" cx="([-\d.]+)"', fig).group(1))
    assert dot == pytest.approx((-177.45 + 360 - 171.35) * unit, abs=0.5)


# ── estate maps ─────────────────────────────────────────────────────────────

def _estate(**more):
    """A small invented estate: two rooms, three points in time, one flow."""
    model = {
        "title": "Workshop estate",
        "states": [{"id": "now", "label": "Now"}, {"id": "mid", "label": "Midway"}, {"id": "end", "label": "Finished"}],
        "layers": [{"id": "room", "label": "Rooms"}, {"id": "host", "label": "Servers"},
                   {"id": "app", "label": "Applications"}, {"id": "api", "label": "Interfaces", "within": "app"}],
        "geos": [{"id": "town", "label": "Town", "places": ["east", "west"]}],
        "places": [
            {"id": "east", "label": "East room",
             "layers": {"host": [{"id": "srv", "label": "Server", "sw": ["os-a", "os-z"],
                                  "children": [{"id": "vm", "label": "Guest", "in": ["now", "mid", "end"]},
                                               {"id": "old", "label": "Old guest", "in": ["now", "end"]}],
                                  "in": ["now", "mid"]},
                                 {"id": "agent", "label": "Agent",
                                  "perPlace": {"east": {"sub": "east copy"}, "west": {"sub": "west copy"}}}],
                        "app": [{"id": "shop", "label": "Shop", "src": ["Survey"]}],
                        "api": [{"id": "shop-api", "label": "Shop API"}]},
             "ground": [{"id": "door", "label": "Door"}]},
            {"id": "west", "label": "West room",
             "layers": {"host": [{"id": "srv", "label": "Server"}]}},
        ],
        "software": {"os-a": {"name": "Base OS", "version": "9", "eol": "2031-06-30"}},
        "provenance": {"p1": {"title": "Survey of the rooms", "ev": "measured", "when": "2030-02-01"}},
        "who_runs": {"shop": {"by": "supplier", "who": "Example Hosting"}},
        "flows": [{"id": "order", "kind": "Journey", "label": "An order",
                   "hops": [{"node": "shop", "label": "Order taken"},
                            {"node": "srv", "label": "Stored", "sub": [{"node": "vm", "label": "Written"}]}]}],
        "integrations": [{"id": "feed", "label": "Stock feed", "from": {"node": "shop"}, "via": ["shop-api"],
                          "to": {"node": "west/agent"}, "data": "stock levels", "ev": "records",
                          "source": {"title": "Interface list", "date": "2030-01"}},
                         {"id": "back", "label": "Returns", "from": {"node": "west/agent"}, "to": {"node": "shop"},
                          "source": {"title": "Interface list", "date": "2030-01"}}],
    }
    model.update(more)
    return model


def _ids(pm):
    from pagekit.estatemap import _boxes
    return [b["id"] for place in pm["places"] for b in _boxes(place)]


def test_prepare_copies_a_per_place_box_into_each_place_named():
    pm = kit.prepare_estate(_estate())
    east, west = pm["places"]
    east_host = next(c for c in east["children"] if c["id"] == "east:host")
    west_host = next(c for c in west["children"] if c["id"] == "west:host")
    assert [b["id"] for b in east_host["children"]] == ["srv", "east/agent"], "the listing place keeps its position"
    assert [b["id"] for b in west_host["children"]] == ["srv~2", "west/agent"], "another place gets it at the end"
    assert west_host["children"][1]["sub"] == "west copy" and "perPlace" not in west_host["children"][1]


def test_prepare_folds_a_within_layer_inside_its_host_and_puts_ground_boxes_last():
    pm = kit.prepare_estate(_estate())
    east = pm["places"][0]
    assert [c["id"] for c in east["children"]] == ["east:host", "east:app", "door"]
    app = east["children"][1]
    assert app["kind"] == "layer" and app["children"][0]["id"] == "east:api", "the upper layer first"
    assert [c["id"] for c in app["children"]] == ["east:api", "shop"]
    assert east["children"][2]["ground"] is True


def test_prepare_keeps_a_box_within_its_parents_states_and_drops_every_state():
    pm = kit.prepare_estate(_estate())
    index = {b["id"]: b for b in _boxes_of(pm)}
    assert index["srv"]["in"] == ["now", "mid"]
    assert index["vm"]["in"] == ["now", "mid"], "a child never outlives its parent"
    assert index["old"]["in"] == ["now"]
    assert "in" not in index["shop"], "a box in every state carries no list"
    every = kit.prepare_estate(_estate(places=[{"id": "p", "layers": {"host": [{"id": "x", "in": ["end", "now", "mid"]}]}}]))
    assert "in" not in _boxes_of(every)[-1]


def _boxes_of(pm):
    from pagekit.estatemap import _boxes
    return [b for place in pm["places"] for b in _boxes(place)]


def test_prepare_makes_every_id_unique():
    ids = _ids(kit.prepare_estate(_estate()))
    assert len(ids) == len(set(ids)) and "srv~2" in ids
    three = kit.prepare_estate(_estate(places=[{"id": "p", "layers": {"host": [{"id": "x"}, {"id": "x"}, {"id": "x"}]}}]))
    assert [b["id"] for b in _boxes_of(three) if b["id"].startswith("x")] == ["x", "x~2", "x~3"]


def test_prepare_turns_integrations_into_flows_that_cite_their_source():
    from pagekit.estatemap import DEFAULT_TEXT
    pm = kit.prepare_estate(_estate())
    feed = next(f for f in pm["flows"] if f["id"] == "int:feed")
    assert feed["integ"] is True and feed["kind"] == DEFAULT_TEXT["integrationKind"]
    assert [h["node"] for h in feed["hops"]] == ["shop", "shop-api", "west/agent"]
    assert feed["hops"][1]["label"] == "Through: Shop API", "a via hop is labelled with its box's own label"
    assert [h.get("data") for h in feed["hops"]] == [None, "stock levels", "stock levels"], "every hop after the first carries what it moves"
    assert not any("detail" in h for h in feed["hops"]), "and its detail does not say it again"
    assert "stock levels" in feed["summary"]
    assert feed["hops"][0]["prov"] == ["int-source-1"]
    assert pm["provenance"]["int-source-1"] == {"title": "Interface list", "ev": "records", "when": "2030-01"}


def _cited_at(*given):
    """What a model says of one written-out source, by integration: each given
    the integration's ``ev`` and the source's own."""
    model = _estate(integrations=[
        {"id": f"i{n}", "from": {"node": "shop"}, "to": {"node": "vm"}, "data": "x", **({"ev": ev} if ev else {}),
         "source": {"title": "Cable list", "date": "2030-01", **({"ev": own} if own else {})}} for n, (ev, own) in enumerate(given)])
    pm = kit.prepare_estate(model)
    said = [line for line in kit.estate_report(model)["warnings"] if "Cable list" in line]
    return [(f["ev"], [pm["provenance"][p]["ev"] for p in f["hops"][0]["prov"]]) for f in pm["flows"] if f.get("integ")], said


def test_a_source_written_out_has_its_own_strength_or_its_citer_s_and_never_another_citer_s():
    each, said = _cited_at(("measured", None), ("records", None), ("inferred", None), ("records", None))
    assert each == [("measured", ["measured"]), ("records", ["records"]), ("inferred", ["inferred"]), ("records", ["records"])]
    assert said == ["source Cable list · 2030-01: cited as measured and as records and as inferred, and taken as each: "
                    "give it an ev of its own"]
    each, said = _cited_at(("measured", "records"), ("records", "records"), (None, "records"))
    assert each == [("measured", ["records"]), ("records", ["records"]), ("records", ["records"])], "none of its own: its source's"
    assert said == []
    assert _cited_at(("records", None), ("records", None))[1] == [], "one strength: nothing to say"
    pm = kit.prepare_estate(_estate(supported_by={"shop": [
        {"name": "Desk", "kind": "us", "source": {"title": "Cable list", "ev": "inferred"}}]}))
    by = pm["support_answers"][next(b for b in _boxes_of(pm) if b["id"] == "shop")["sup"]][0]
    assert by["ev"] == "inferred" and pm["provenance"][by["prov"][0]]["ev"] == "inferred", "a supporter's source too"
    assert "integration feed, its source: evidence 'sure' is not one of measured" in _asks(integrations__0__source__ev="sure")[1]


def test_a_per_place_box_inside_an_environment_goes_to_that_environment_in_each_place():
    section = {"id": "east-prod", "kind": "env", "env": "prod", "label": "Production",
               "children": [{"id": "agent", "label": "Agent", "perPlace": {"east": {}, "west": {"sub": "west copy"},
                                                                           "north": {}}}]}
    model = _estate(places=[
        {"id": "east", "layers": {"host": [section]}},
        {"id": "west", "layers": {"host": [{"id": "west-prod", "kind": "env", "env": "prod", "children": [{"id": "db"}]}]}},
        {"id": "north", "layers": {"host": [{"id": "north-test", "kind": "env", "env": "test", "children": [{"id": "t"}]}]}},
    ], flows=[], integrations=[])
    pm = kit.prepare_estate(model)
    host = {p["id"]: p["children"][0]["children"] for p in pm["places"]}
    assert [(s["id"], [b["id"] for b in s["children"]]) for s in host["east"]] == [("east-prod", ["east/agent"])]
    assert [(s["id"], [b["id"] for b in s["children"]]) for s in host["west"]] == [("west-prod", ["db", "west/agent"])], \
        "into the place's own section for that environment"
    assert host["west"][0]["children"][1]["sub"] == "west copy"
    assert [(s["id"], s["env"], [b["id"] for b in s["children"]]) for s in host["north"]] == [
        ("north-test", "test", ["t"]), ("north/east-prod", "prod", ["north/agent"])], "a section is made where there is none"
    assert host["north"][1]["label"] == "Production"


def test_an_integration_whose_end_is_not_drawn_is_left_out_and_reported(capsys):
    model = _estate()
    model["integrations"].append({"id": "far", "label": "To a partner", "from": {"node": "shop"}, "to": {"node": "partner"}})
    model["integrations"].append({"id": "loose", "label": "Unplaced", "from": {"name": "A register row"}, "to": {"node": "shop"}})
    pm = kit.prepare_estate(model)
    assert [f["id"] for f in pm["flows"] if f.get("integ")] == ["int:feed", "int:back"]
    assert pm["skipped"] == [
        {"id": "far", "why": "no box for its end: to partner", "label": "To a partner",
         "from": {"name": "Shop", "drawn": True}, "to": {"name": "partner", "drawn": False}},
        {"id": "loose", "why": "no box for its end: from not given", "label": "Unplaced",
         "from": {"name": "A register row", "drawn": False}, "to": {"name": "Shop", "drawn": True}}]
    assert kit.check_estate(model) == ["os-z"], "left out, not refused"
    kit.estatemap(model)
    err = capsys.readouterr().err
    assert "integration far not drawn: no box for its end: to partner" in err
    assert "integration loose not drawn" in err


def test_an_integration_drops_a_via_that_is_one_of_its_ends_and_can_label_vias_plainly():
    model = _estate(text={"integThrough": ""})
    model["integrations"][0]["via"] = ["shop", "shop-api", "west/agent", "shop-api"]
    model["integrations"][0].update(how="a nightly file", when="each night")
    feed = next(f for f in kit.prepare_estate(model)["flows"] if f["id"] == "int:feed")
    assert [h["node"] for h in feed["hops"]] == ["shop", "shop-api", "west/agent"]
    assert feed["hops"][1]["label"] == "Shop API"
    assert feed["hops"][2]["detail"] == "a nightly file; each night"
    model["integrations"][0]["to"]["detail"] = "Lands in the agent's inbox"
    feed = next(f for f in kit.prepare_estate(model)["flows"] if f["id"] == "int:feed")
    assert feed["hops"][2]["detail"] == "Lands in the agent's inbox", "an end's own detail wins"


def test_the_lists_carry_open_questions_and_how_a_step_was_seen():
    model = _estate()
    model["places"][0]["layers"]["app"][0]["open_q"] = ["Which supplier hosts it."]
    model["flows"][0]["hops"][0]["seen"] = "Its address answered a scan"
    lists = kit.estatemap(model).split('<div class="pk-em-list">')[1]
    assert "To confirm: Which supplier hosts it." in lists
    assert "(Seen: Its address answered a scan)" in lists


def test_every_icon_the_sample_names_has_a_drawing_of_its_own():
    sys.path.insert(0, str(ROOT / "examples"))
    try:
        import estate
    finally:
        sys.path.pop(0)
    script = (ROOT / "src/pagekit/kit.js").read_text(encoding="utf-8")
    table = script[script.index("var EM_ICONS = {"):script.index("};", script.index("var EM_ICONS = {"))]
    drawn = set(re.findall(r"^\s+([a-z]+): '", table, re.M)) | set(re.findall(r"EM_ICONS\.([a-z]+) =", script))
    named = {b.get("icon") for b in _boxes_of(kit.prepare_estate(estate.MODEL)) if b.get("icon")}
    assert {"ns", "engine", "people", "group"} <= named
    assert named <= drawn, sorted(named - drawn)


def test_prepare_stamps_provenance_from_sources_and_attaches_who_runs():
    pm = kit.prepare_estate(_estate(), src_prov={"Survey": "p1"})
    index = {b["id"]: b for b in _boxes_of(pm)}
    assert index["shop"]["prov"] == ["p1"]
    assert index["shop"]["run"] == {"by": "supplier", "who": "Example Hosting"}
    by_call = kit.prepare_estate(_estate(), src_prov=lambda s: ["p1"] if s == "Survey" else None)
    assert {b["id"]: b for b in _boxes_of(by_call)}["shop"]["prov"] == ["p1"]
    assert "prov" not in {b["id"]: b for b in _boxes_of(kit.prepare_estate(_estate()))}["shop"]


def test_prepare_leaves_the_callers_model_alone_and_is_idempotent():
    model = _estate()
    before = json.dumps(model, sort_keys=True)
    pm = kit.prepare_estate(model)
    assert json.dumps(model, sort_keys=True) == before
    assert kit.prepare_estate(pm) == pm


def test_a_point_in_time_can_be_named_by_a_number():
    def years(one):
        model = _estate(states=[{"id": one(2030)}, {"id": one(2031)}])
        host = model["places"][0]["layers"]["host"][0]
        host.update({"in": [one(2030)], "children": [{"id": "vm", "label": "Guest", "chg": {one(2030): "Moved"}}]})
        model["flows"][0]["in"] = [one(2030)]
        model["integrations"][0]["in_states"] = [one(2031)]
        model["integrations"][1].update(in_states=[one(2031)], to={"name": "A partner"})
        return model
    assert kit.estatemap(years(int)) == kit.estatemap(years(str))
    pm = kit.prepare_estate(years(int))
    assert pm["places"][0]["children"][0]["children"][0]["in"] == ["2030"] and [f.get("in") for f in pm["flows"]] == [["2030"], ["2031"]]


def test_a_model_prepared_first_is_refused_and_reported_for_the_same_faults():
    model = _estate()
    model["places"][1]["in"] = ["soon"]
    model["places"][1]["layers"]["hosts"] = [{"id": "x", "labl": "Lost"}]
    said = kit.estate_report(model)
    assert len(said["errors"]) == 2 and any("'labl'" in w for w in said["warnings"])
    pm = kit.prepare_estate(model)
    for again in (pm, kit.prepare_estate(pm)):
        assert kit.estate_report(again) == said
        for build in (kit.check_estate, kit.estatemap, kit.estatemap_sequence):
            with pytest.raises(kit.EstateModelError, match="soon"):
                build(again)
    fig = kit.estatemap(kit.prepare_estate(_estate()))
    assert fig == kit.estatemap(_estate())
    back = kit.estate_data(fig)
    assert back["_prepared"] is True, "a page carries that it was checked, not what was found"
    assert kit.estatemap(back) == fig, "and what it carries builds the same page"


def test_check_returns_software_with_no_lifecycle_entry():
    assert kit.check_estate(_estate()) == ["os-z"]


@pytest.mark.parametrize(("change", "named"), [
    (lambda m: m["flows"][0]["hops"].append({"node": "nowhere"}), "flow order: hop 3 names no box: nowhere"),
    (lambda m: m["flows"][0]["hops"][1]["sub"].append({"node": "ghost"}), "flow order: hop 2.2 names no box: ghost"),
    (lambda m: m["integrations"][0]["via"].append("lost"), "integration feed: hop 3 names no box: lost"),
    (lambda m: m["flows"][0]["hops"][0].update(prov=["p9"]), "flow order: hop 1 cites provenance with no entry: p9"),
    (lambda m: m["places"][1]["layers"]["host"][0].update(prov=["p8"]), "box srv~2: cites provenance with no entry: p8"),
    (lambda m: m["who_runs"].update(gone={"by": "us"}), "who_runs names no box: gone"),
])
def test_check_refuses_a_model_that_names_what_is_not_there(change, named):
    model = _estate()
    change(model)
    with pytest.raises(kit.EstateModelError) as got:
        kit.check_estate(model)
    assert named in str(got.value).splitlines()
    with pytest.raises(kit.EstateModelError):
        kit.estatemap(model)


def test_check_lists_every_offence_at_once_and_sees_provenance_from_sources():
    model = _estate()
    model["flows"][0]["hops"].append({"node": "a"})
    model["who_runs"]["b"] = {"by": "us"}
    with pytest.raises(kit.EstateModelError) as got:
        kit.check_estate(model)
    assert len(str(got.value).splitlines()) == 2
    with pytest.raises(kit.EstateModelError, match="box shop: cites provenance with no entry: p7"):
        kit.check_estate(_estate(), src_prov={"Survey": "p7"})


def test_an_estate_map_embeds_its_model_so_nothing_in_it_can_close_the_script():
    fig = kit.estatemap(_estate(title="A </script><script>alert(1)</script> & \u2028 <!--"), ident="e")
    data = fig.split('<script type="application/gzip" class="pk-em-data">')[1].split("</script>")[0]
    assert re.fullmatch(r"[A-Za-z0-9+/=\n]+", data), "base64 only"
    assert kit.estate_data(fig)["title"] == "A </script><script>alert(1)</script> & \u2028 <!--"
    assert fig.count("</script>") == 1
    assert "<script>alert" not in fig


def test_an_estate_map_carries_its_model_compressed_and_the_same_every_time():
    from pagekit.estatemap import DATA_LINE
    model = _estate()
    fig = kit.estatemap(model, ident="e")
    assert kit.estate_data(fig) == json.loads(json.dumps({**kit.prepare_estate(model), "_prepared": True}, ensure_ascii=False))
    assert kit.estatemap(model, ident="e") == fig, "no time in the gzip header, so a re-render is byte-for-byte"
    data = fig.split('class="pk-em-data">')[1].split("</script>")[0].strip().split("\n")
    assert max(len(line) for line in data) <= DATA_LINE < 32, "no line a secret scanner reads as one key"
    assert kit.estate_data("<p>none</p>") is None and kit.estate_data(fig, "sequence") is None


def test_an_estate_figure_says_in_the_model_s_words_when_its_data_cannot_be_opened():
    from pagekit.estatemap import DEFAULT_TEXT
    assert f'data-em-fail="{DEFAULT_TEXT["cannotOpen"]}"' in kit.estatemap(_estate())
    words = {"cannotOpen": "Use a newer browser & the lists"}
    for fig in (kit.estatemap(_estate(text=words)), kit.estatemap_sequence(_estate(text=words))):
        assert 'data-em-fail="Use a newer browser &amp; the lists"' in fig
    assert "data-em-fail" not in kit.estatemap(_estate(text={"cannotOpen": ""}))


def test_the_script_opens_the_model_as_python_wrote_it():
    """kit.js's own emData, run in node (which has DecompressionStream as
    the browsers do), gives back the model the figure was built from."""
    node = shutil.which("node")
    if not node:
        pytest.skip("no node here; the probe opens it in real engines")
    js = (ROOT / "src/pagekit/kit.js").read_text(encoding="utf-8")
    fn = re.search(r"^function emData\(script\) \{\n.*?^\}\n", js, re.S | re.M)
    assert fn, "emData is where the script opens the model"
    model = _estate(title="Ā \u2028 </script> & ✓")
    fig = kit.estatemap(model, ident="e")
    block = fig.split('class="pk-em-data">')[1].split("</script>")[0]
    code = (fn.group(0) + "emData({ textContent: " + json.dumps(block) + " })"
            ".then(function (d) { process.stdout.write(JSON.stringify(d)); }, function (e) { console.error(e); process.exit(3); });")
    out = subprocess.run([node, "-e", code], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == kit.estate_data(fig)
    gone = subprocess.run([node, "-e", "delete globalThis.DecompressionStream;" + code], capture_output=True, text=True)
    assert gone.returncode == 3 and "DecompressionStream" in gone.stderr, "no DecompressionStream: refused, so the figure keeps its lists"


def test_a_boxs_own_support_is_counted_apart_from_what_is_inside_it():
    """kit.js's own emTally, run in node: the i takes "own", the arrow on it
    "inside" (only what is there at the point in time shown), headings both."""
    node = shutil.which("node")
    if not node:
        pytest.skip("no node here; the probe reads the marks in real engines")
    js = (ROOT / "src/pagekit/kit.js").read_text(encoding="utf-8")
    need = [re.search(rf"^{head}(?:[^\n]*[;}}]\n|.*?^\}}\n)", js, re.S | re.M) for head in
            (r"var EM_SEV = ", r"function emKids\(", r"function emLives\(", r"function emDayNum\(",
             r"function emSwBand\(", r"function emTally\(")]
    assert all(need)
    code = "".join(m.group(0) for m in need if m) + """
      var E = { v: { at: "now" }, cut: { red: emDayNum("2031-06-30"), amber: emDayNum("2033-06-30") },
        D: { software: { old: { eol: "2031-01-31" }, soon: { eos: "2032-09-30" }, fine: { eol: "2036-11-13" } } } };
      var box = { id: "a", sw: ["soon"], children: [{ id: "b", sw: ["fine"], children: [{ id: "c", sw: ["old"] }] },
        { id: "d", "in": ["later"], sw: ["old"] }] };
      var plain = { id: "p", children: [{ id: "q", sw: ["soon"] }, { id: "r", "in": ["later"], sw: ["old"] }] };
      process.stdout.write(JSON.stringify([box, plain].map(function (n) {
        return ["own", "inside", undefined].map(function (part) { var t = emTally(E, n, part); return [t.band, t.red, t.amber, t.ok]; }); })));"""
    out = subprocess.run([node, "-e", code], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [
        [["amber", 0, 1, 0], ["red", 1, 0, 1], ["red", 1, 1, 1]],
        [["none", 0, 0, 0], ["amber", 0, 1, 0], ["amber", 0, 1, 0]]]


def test_an_estate_map_fills_its_words_from_defaults_and_takes_the_models():
    from pagekit.estatemap import DEFAULT_TEXT
    pm = kit.prepare_estate(_estate())
    assert pm["text"] == DEFAULT_TEXT and pm["thresholds"]["red"] == "today"
    ours = kit.prepare_estate(_estate(text={"flows": "Journeys", "evidence": {"measured": "Seen"}},
                                      thresholds={"redWindowMonths": 6}))
    assert ours["text"]["flows"] == "Journeys" and ours["text"]["listHint"] == DEFAULT_TEXT["listHint"]
    assert ours["text"]["evidence"]["measured"] == "Seen"
    assert ours["text"]["evidence"]["records"] == DEFAULT_TEXT["evidence"]["records"]
    assert ours["thresholds"]["redWindowMonths"] == 6 and ours["thresholds"]["red"] == "today"
    fig = kit.estatemap(_estate(text={"listHint": "Every box, listed"}))
    assert '<p class="pk-em-lhead">Every box, listed</p>' in fig


def test_an_estate_map_lists_every_box_and_flow_for_scripting_off_and_print():
    fig = kit.estatemap(_estate(), ident="e")
    lists = fig.split('<div class="pk-em-list">')[1].split('<script type="application/gzip"')[0]
    pm = kit.prepare_estate(_estate())
    boxes = [b for b in _boxes_of(pm) if b.get("kind") != "layer"]
    for b in boxes:
        assert f'<strong>{b.get("label") or b["id"]}</strong>' in lists, b["id"]
    assert lists.count("<strong>") >= len(boxes)
    assert lists.index("<strong>East room</strong>") < lists.index("<strong>West room</strong>")
    assert "Base OS 9" in lists and "30 Jun 2031" in lists
    assert "An order" in lists and ('<ol><li>Written<span class="pk-em-lmeta">What is sent is not recorded.</span>'
                                    '<span class="pk-em-lmeta">How we know: not known</span></li></ol>') in lists
    assert "Stock feed" in lists
    assert "data-em-id" not in lists, "the script reads the model, never the lists"


def _listed(lists, label):
    """What the lists say of one box, up to its first box inside or its end."""
    at = lists.index(f"<strong>{label}</strong>")
    return re.split(r"<ul>|</li>", lists[at:], maxsplit=1)[0]


def test_the_lists_give_a_box_its_points_in_time_only_where_they_differ_from_the_box_it_sits_in():
    lists = kit.estatemap(_estate()).split('<div class="pk-em-list">')[1]
    assert "Exists at: Now, Midway" in _listed(lists, "Server")
    assert "Exists at" not in _listed(lists, "Guest"), "the same as the server it sits in"
    assert "Exists at: Now<" in _listed(lists, "Old guest"), "its own within the server's"
    assert "Exists at" not in _listed(lists, "Shop"), "every point in time, as the room"
    note = '<p class="pk-em-lnote">A box exists at the same points in time as the one it sits in, unless it says otherwise.</p>'
    assert note in lists
    assert lists.index(note) < lists.index('<ul class="pk-em-lplaces">')
    plain = _estate()
    plain["places"][0]["layers"]["host"][0].pop("in")
    for b in plain["places"][0]["layers"]["host"][0]["children"]:
        b.pop("in")
    assert "pk-em-lnote" not in kit.estatemap(plain), "nothing left out, so no note"
    assert "pk-em-lnote" not in kit.estatemap(_estate(text={"listInStates": ""}))
    worded = kit.estatemap(_estate(text={"listInStates": "Unless it says, a box is there when its parent is."}))
    assert '<p class="pk-em-lnote">Unless it says, a box is there when its parent is.</p>' in worded


def test_a_long_map_s_lists_are_marked_so_and_name_their_places_for_paper():
    from pagekit.estatemap import LIST_OPEN
    few, many = ([{"id": f"b{i}", "label": f"Box {i}"} for i in range(n)] for n in (LIST_OPEN, LIST_OPEN + 1))
    for boxes, long in ((few, False), (many, True)):
        model = _estate(places=[{"id": "east <1>", "layers": {"host": boxes}}, {"id": "west"}], flows=[], integrations=[], who_runs={})
        fig = kit.estatemap(model)
        assert (" data-em-long" in fig.split(">")[0]) == long, "places and layers are not boxes"
        assert sorted(re.findall(r'data-em-place="([^"]*)"', fig)) == ["east &lt;1&gt;", "west"]


def test_paper_shows_what_is_inside_a_box_only_where_the_drawing_has_it_open():
    tree = """(function () { var n = { p: { id: "p", kind: "place" }, l: { id: "l", kind: "layer", layer: "shelf" }, g: { id: "g", made: true },
        a: { id: "a" }, b: { id: "b" }, d: { id: "d", ground: true }, e: { id: "e", kind: "env", env: "live" } };
        n.p.children = [n.l, n.d]; n.l.children = [n.g, n.b]; n.l.listed = [n.a, n.b]; n.g.children = [n.a];
        n.a.children = [{ id: "a1" }, { id: "a2" }]; n.b.children = [n.e]; n.e.children = [{ id: "e1" }];
        var E = { byId: n, parent: { l: "p", d: "p", g: "l", b: "l", a: "g", e: "b" }, v: { open: {}, rows: {}, envs: {}, query: "" } };"""
    ask = tree + """ function say() { return [[n.p, n.l], [n.p, n.d], [n.l, n.a], [n.l, n.b], [n.b, n.e], [n.e, { id: "e1" }]].map(function (x) {
            return emPaperOpen(E, x[0], x[1]) ? "o" : "-"; }).join(""); }
        var out = [say()]; E.v.rows.shelf = true; out.push(say());
        E.v.open = { g: true, p: true, b: true }; out.push(say()); E.v.envs.live = true; out.push(say());
        return out.concat([emHowMany(n.a), emHowMany(n.l), emHowMany(n.p)]); })()"""
    names = ["emKids", "emOpen", "emShowsInside", "emGroundOpen", "emGroundFound", "emPaperOpen", "emListed", "emHowMany"]
    assert _in_node(names, ask) == ["o-----", "o--o--", "ooooo-", "oooooo", 3, 5, 7], (
        "a place's layers always; a grouped box where its group is open")


def test_a_drawn_line_runs_under_the_words_it_crosses_and_its_count_over_them():
    css = (ROOT / "src/pagekit/kit.css").read_text(encoding="utf-8")
    order = {name: int(re.search(re.escape(name) + r" \{[^}]*z-index: (\d+)", css).group(1))
             for name in (".pk-em-flowlayer", ".pk-em-integlayer", ".pk-em-integlayer.pk-em-counts", ".pk-em-stepdot", ".pk-em-rowlab")}
    raised = re.search(r"\.pk-em-lined :is\(([^)]*)\) \{ position: relative; z-index: (\d+);", css)
    assert raised and {".pk-em-nh", ".pk-em-sh", ".pk-em-host", ".pk-em-geo"} <= set(raised.group(1).split(", "))
    rimmed = re.search(r"\.pk-em-lined :is\(([^)]*)\) \{\s*text-shadow: 2px", css)
    assert rimmed and set(rimmed.group(1).split(", ")) < set(raised.group(1).split(", ")), "whatever has a rim is over the line"
    words = int(raised.group(2))
    assert max(order[".pk-em-flowlayer"], order[".pk-em-integlayer"]) < words < order[".pk-em-rowlab"], "over the lines, under the fixed labels"
    assert min(order[".pk-em-integlayer.pk-em-counts"], order[".pk-em-stepdot"]) >= words
    stub = """(function () { var lined = [], drawn; function emUnmark() {} function emLegendDim() {} function emMarkPath() {}
        function emOverlay() { drawn = true; } function emDrawWires(E) { drawn = drawn || E.v.wires; } var EM_FLOW_VIEWS = {};
        [["f", false], [null, true], [null, false]].forEach(function (want) { drawn = false;
          emShowFlowNow({ v: { flow: want[0], wires: want[1] }, flows: { f: {} }, grid: { querySelector: function () { return drawn ? {} : null; },
            classList: { toggle: function (name, on) { if (name === "pk-em-lined") lined.push(on); } } } }); });
        EMIT; return lined; })()"""
    js = (ROOT / "src/pagekit/kit.js").read_text(encoding="utf-8")
    show = re.search(r"^function emShowFlowNow\b.*?^\}\n", js, re.S | re.M)
    assert show and _in_node([], stub.replace("EMIT;", show.group(0))) == [True, True, False], "a flow, the integrations, neither"


def _grouped(**spec):
    apps = [{"id": "a", "label": "Alpha"}, {"id": "b", "label": "Beta", "minor": True},
            {"id": "c", "label": "Gamma"}, {"id": "d", "label": "Delta", "minor": True}]
    groupings = {"app": {"purpose": {"label": "Purpose", **spec,
                                     "groups": [{"id": "g", "label": "Group", "members": ["b", "a", "d", "c"]},
                                                {"id": "h", "label": "Other", "members": ["d", "b"]}]}}}
    model = _estate(places=[{"id": "east", "label": "East room", "layers": {"app": apps}, "groupings": groupings}],
                    flows=[], integrations=[], who_runs={})
    layer = kit.prepare_estate(model)["places"][0]["children"][0]
    return [g["members"] for g in layer["groupings"]["purpose"]["groups"]]


def test_a_grouping_lists_its_members_as_given_unless_told_to_put_the_minor_ones_last():
    assert _grouped() == [["b", "a", "d", "c"], ["d", "b"]], "as the model lists them"
    assert _grouped(minorLast=False) == [["b", "a", "d", "c"], ["d", "b"]]
    assert _grouped(minorLast=True) == [["a", "c", "b", "d"], ["d", "b"]], \
        "the minor ones after the rest, each part in the model's order"


def test_a_grouping_puts_a_per_place_minor_member_last_by_its_copy():
    apps = [{"id": "x", "label": "Extra", "minor": True, "perPlace": {"east": {}}}, {"id": "y", "label": "Main"}]
    groupings = {"app": {"use": {"minorLast": True, "groups": [{"id": "g", "label": "G", "members": ["x", "y"]}]}}}
    model = _estate(places=[{"id": "east", "label": "East room", "layers": {"app": apps}, "groupings": groupings}],
                    flows=[], integrations=[], who_runs={})
    layer = kit.prepare_estate(model)["places"][0]["children"][0]
    assert layer["groupings"]["use"]["groups"][0]["members"] == ["y", "east/x"]


def test_an_estate_map_shows_an_as_of_line_only_when_the_model_has_one():
    assert "pk-em-asof" not in kit.estatemap(_estate())
    assert '<span class="pk-em-asof">As of March 2030</span>' in kit.estatemap(_estate(asof="As of March 2030"))


def test_an_estate_map_keeps_only_a_colour_that_names_a_token():
    pm = kit.prepare_estate(_estate(envs=[{"id": "a", "c": "accent"}, {"id": "b", "c": "red;background:url(x)"}]))
    assert pm["envs"][0]["c"] == "accent" and "c" not in pm["envs"][1]


def test_a_page_with_an_estate_map_carries_the_feature_and_only_then():
    with_map = kit.page("Estate", body=kit.estatemap(_estate()))
    assert "estate-map" in kit.features_carried(with_map)
    assert "function estateMap(" in with_map and ".pk-em-app" in with_map and kit.check(with_map) == []
    without = kit.page("Estate", body="<p>No diagram.</p>")
    assert "function estateMap(" not in without and ".pk-em-app" not in without


def test_an_estate_map_page_opens_filling_the_window():
    out = kit.estatemap_page(_estate(lede="What runs where."))
    assert 'data-pk-fill="on"' in out and "<title>Workshop estate" in out
    assert 'content="What runs where."' in out
    assert 'data-pk-fill' not in kit.estatemap(_estate())


def test_the_estate_page_builds_and_passes_both_checks(tmp_path):
    dest = tmp_path / "estate.html"
    out = subprocess.run([sys.executable, str(ROOT / "examples/estate.py"), "-o", str(dest)],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    text = dest.read_text(encoding="utf-8")
    assert "estate-map" in kit.features_carried(text)
    assert '<span class="pk-em-asof">' not in text, "the sample has no as-of line"
    seq = (tmp_path / "estate-sequence.html").read_text(encoding="utf-8")
    assert kit.check(seq) == [] and "estate-map" in kit.features_carried(seq)
    assert 'data-em-seq="estate-sequence.html"' in text and 'data-em-map="estate.html"' in seq


# ── an estate map's flows as sequences, on a page of their own ─────────────

def _seq_data(fig):
    return kit.estate_data(fig, "sequence")


def test_a_sequence_page_carries_the_flows_and_only_the_boxes_their_steps_name():
    model = _estate(changes=[{"when": "2030-02", "what": "Shop moved", "ids": ["door", "shop"]},
                             {"when": "2030-03", "what": "Door fixed", "ids": ["door"]}], lede="What we run.")
    model["states"][0].update(when="2030", summary="As it stands.")
    model["places"][0]["layers"]["app"][0]["sub"] = "Till and stockroom"
    model["flows"][0]["hops"][0]["prov"] = ["p1"]
    model["provenance"]["p2"] = {"title": "Not cited by any step"}
    data = _seq_data(kit.estatemap_sequence(model, ident="s"))
    assert [f["id"] for f in data["flows"]] == ["order", "int:feed", "int:back"]
    assert set(data["boxes"]) == {"shop", "srv", "vm", "shop-api", "west/agent"}
    assert data["boxes"]["vm"] == {"label": "Guest", "in": ["now", "mid"], "place": "East room"}, "its own states within its parent's"
    assert "p1" in data["provenance"] and "p2" not in data["provenance"]
    assert sorted((p["title"], p.get("ev", "unknown")) for k, p in data["provenance"].items() if k != "p1") == [
        ("Interface list", "records"), ("Interface list", "unknown")], "one list, cited as records and with no strength given"
    assert [(c["what"], c["ids"]) for c in data["changes"]] == [("Shop moved", ["shop"])], "and of a change, the boxes the page has"
    assert "places" not in data and "software" not in data and "who_runs" not in data
    assert "sub" not in data["boxes"]["shop"] and "lede" not in data, "nothing the page never shows of a box or the map"
    assert data["states"][0] == {"id": "now", "label": "Now", "when": "2030"}


def test_a_sequence_page_embeds_its_model_so_nothing_in_it_can_close_the_script():
    fig = kit.estatemap_sequence(_estate(title="A </script><script>alert(1)</script> & \u2028 <!--"), ident="s")
    data = fig.split('<script type="application/gzip" class="pk-es-data">')[1].split("</script>")[0]
    assert re.fullmatch(r"[A-Za-z0-9+/=\n]+", data), "base64 only"
    assert _seq_data(fig)["title"] == "A </script><script>alert(1)</script> & \u2028 <!--"
    assert fig.count("</script>") == 1 and "<script>alert" not in fig


def test_a_sequence_page_lists_every_flow_s_steps_for_scripting_off():
    fig = kit.estatemap_sequence(_estate(), ident="s")
    lists = fig.split('<div class="pk-em-list">')[1].split('<script type="application/gzip"')[0]
    assert lists.index("Journey: An order") < lists.index("Stock feed") < lists.index("Returns"), "flows, then integrations"
    assert '<p class="pk-em-lhead">Flows (1)</p>' in lists and '<p class="pk-em-lhead">Integrations (2)</p>' in lists
    assert "Stored <span" in lists and "(Shop → Server)" in lists and "Written" in lists
    assert "<a " not in lists, "no map to link to"


def _seq_lists(model, **args):
    return kit.estatemap_sequence(model, ident="s", **args).split('<div class="pk-em-list">')[1].split("<script")[0]


def _flow_lists(lists, ident):
    """One flow's part of the sequence page's lists."""
    return lists.split(f'<li data-em-flow="{ident}">')[1].split("<li data-em-flow=")[0]


def test_the_sequence_lists_give_each_step_its_own_words_order_route_and_evidence():
    model = _estate()
    model["flows"][0]["hops"] = [
        {"node": "shop", "label": "Order <b>taken</b> & kept", "ev": "measured"},
        {"node": "srv", "label": "Stored", "ev": "inferred",
         "sub": [{"node": "shop-api", "label": "Checked", "ev": "records"}, {"node": "vm", "label": "Written", "ev": "unknown"}]},
        {"node": "door", "label": "Sent out", "ev": "records"}]
    lists = _flow_lists(_seq_lists(model), "order")
    assert "Order &lt;b&gt;taken&lt;/b&gt; &amp; kept" in lists and "<b>" not in lists
    rows = re.findall(r"<li>([^<]*) <span class=\"pk-em-lsub\">\(([^)]*)\)</span>.*?How we know: ([^<]*)<", lists)
    assert rows == [
        ("Order &lt;b&gt;taken&lt;/b&gt; &amp; kept", "Shop", "read by a tool"),
        ("Stored", "Shop → Server", "inferred, needs confirming"),
        ("Checked", "Shop → Shop API", "from documents"),
        ("Written", "Shop API → Guest", "not known"),
        ("Sent out", "Server → Door", "from documents")]


def _map_steps(model):
    """The steps of the first flow in the map's lists."""
    return kit.estatemap(model).split("Journey: An order")[1].split("<strong>")[0]


def test_the_map_s_lists_say_how_we_know_each_step_and_each_step_inside_one():
    model = _estate()
    model["flows"][0]["hops"] = [
        {"node": "shop", "label": "Taken", "ev": "measured"},
        {"node": "srv", "label": "Stored", "ev": "inferred",
         "sub": [{"node": "shop-api", "label": "Checked", "ev": "records", "detail": "Twice", "seen": "In a log"},
                 {"node": "vm", "label": "Written"}]},
        {"node": "door", "label": "Sent out", "ev": "records"}]
    steps = re.findall(r"<li>(Taken|Stored|Checked|Written|Sent out)(.*?)How we know: ([^<]*)<", _map_steps(model))
    assert [(words, ev) for words, _, ev in steps] == [
        ("Taken", "read by a tool"), ("Stored", "inferred, needs confirming"), ("Checked", "from documents"),
        ("Written", "not known"), ("Sent out", "from documents")]
    assert "Twice" in steps[2][1] and "(Seen: In a log)" in steps[2][1]


def test_a_step_in_no_known_order_has_no_number_in_either_page_s_lists():
    model = _estate()
    model["flows"][0].update(order="unknown", hops=[{"node": "shop", "label": "Taken"}, {"node": "srv", "label": "Stored"},
                                                     {"node": "vm", "label": "Written"}, {"node": "door", "label": "Sent out"}])
    for steps in (_map_steps(model), re.sub(r"</?a[^>]*>", "", _flow_lists(_seq_lists(model, map_href="m.html"), "order"))):
        found = re.findall(r"<li([^>]*)>(Taken|Stored|Written|Sent out)(.*?)</li>", steps)
        assert [(words, at.strip()) for at, words, _ in found] == [
            ("Taken", ""), ("Stored", 'class="pk-em-lloose"'), ("Written", 'class="pk-em-lloose"'), ("Sent out", 'value="2"')]
        assert ["order not recorded" in rest for *_, rest in found] == [False, True, True, False]
    assert '.pk-em-lloose { list-style-type: "–' in (ROOT / "src/pagekit/kit.css").read_text(encoding="utf-8")


def test_a_step_with_no_words_of_its_own_is_named_by_its_box_wherever_it_is_listed():
    model = _estate(envs=[{"id": "live", "label": "Live service"}])
    model["places"][0]["layers"]["app"].append({"id": "east-live", "kind": "env", "env": "live", "children": [{"id": "till", "label": "Till"}]})
    model["flows"][0]["hops"] = [{"node": "shop"}, {"node": "east-live"}, {"node": "vm"}]
    assert re.findall(r"<li>([^<]+)<", _map_steps(model)) == ["Shop", "Live service", "Guest"]
    assert re.findall(r"<li>([^<]+) <", _flow_lists(_seq_lists(model), "order")) == ["Shop", "Live service", "Guest"]
    model["integrations"] = [{"id": "a", "from": {"node": "east-live"}, "via": ["east-live", "east:host"], "to": {"node": "shop"}},
                             {"id": "b", "from": {"node": "east-live"}, "via": ["vm", {"node": "till"}], "to": {"node": "east:app"}},
                             {"id": "c", "from": {"node": "east-live"}, "to": {"name": "A partner"}}]
    pm = kit.prepare_estate(model)
    assert [[h["label"] for h in f["hops"]] for f in pm["flows"][1:]] == [
        ["Live service", "Through: Servers", "Shop"], ["Live service", "Through: Guest", "Through: Till", "Applications"]]
    assert pm["skipped"][0]["from"] == {"name": "Live service", "drawn": True}
    got = _in_node(["emName", "emHopItem"], """(function () { var said = [];
        globalThis.emSent = function () { return null; }; globalThis.emLives = function () { return true; }; globalThis.emEv = String;
        globalThis.emWord = globalThis.emMeter = function () { return ""; }; globalThis.emMk = function () {};
        globalThis.emBtn = function (cls, a) { said.push(a.text); };
        var E = { v: {}, envs: { live: { label: "Live service" } },
                  byId: { vm: { id: "vm", label: "Guest" }, e: { id: "e", kind: "env", env: "live" } } };
        [{ node: "vm" }, { node: "e" }, { node: "vm", label: "Written" }, { node: "lost" }].forEach(function (hop) { emHopItem(E, { hop: hop }); });
        return said; })()""")
    assert got == ["Guest", "Live service", "Written", "lost"]


def test_an_integration_with_no_evidence_given_is_never_called_measured():
    pm = kit.prepare_estate(_estate())
    back = next(f for f in pm["flows"] if f["id"] == "int:back")
    assert back["ev"] == "unknown" and {h["ev"] for h in back["hops"]} == {"unknown"}
    lists = _flow_lists(_seq_lists(_estate()), "int:back")
    assert "How we know: not known" in lists and "from documents" not in lists


def test_a_step_takes_its_own_evidence_then_the_best_of_the_sources_it_cites():
    model = _estate(provenance={"p1": {"title": "Survey", "ev": "measured"}, "p2": {"title": "Plan", "ev": "inferred"}, "p3": {"title": "Note"}})
    model["flows"][0]["hops"] = [{"node": "shop", "ev": "records", "prov": ["p1"]}, {"node": "srv", "prov": ["p2", "p1"]},
                                 {"node": "vm", "prov": ["p3"]}, {"node": "door", "sub": [{"node": "shop", "prov": ["p2"]}]}]
    hops = kit.prepare_estate(model)["flows"][0]["hops"]
    assert [h["ev"] for h in hops] == ["records", "measured", "unknown", "unknown"] and hops[3]["sub"][0]["ev"] == "inferred"


def test_an_integration_s_ends_and_middle_steps_can_each_carry_their_own_evidence():
    model = _estate()
    model["integrations"][0].update({"from": {"node": "shop", "ev": "measured"},
                                     "via": [{"node": "shop-api", "name": "The gate", "ev": "inferred"}, "srv"]})
    hops = next(f for f in kit.prepare_estate(model)["flows"] if f["id"] == "int:feed")["hops"]
    assert [(h["node"], h["ev"]) for h in hops] == [("shop", "measured"), ("shop-api", "inferred"), ("srv", "records"), ("west/agent", "records")]
    assert hops[1]["label"] == "Through: The gate"


def test_every_step_after_the_first_says_what_is_sent_to_it_or_that_it_is_not_recorded():
    model = _estate()
    model["flows"][0]["hops"] = [
        {"node": "shop", "label": "Taken"},
        {"node": "srv", "label": "Stored", "data": "the <order>",
         "sub": [{"node": "shop-api", "label": "Checked"}, {"node": "vm", "label": "Written", "data": "one line each"}]},
        {"node": "door", "label": "Sent out"}]
    sent = ["", "Sent: the &lt;order&gt;", "What is sent is not recorded.", "Sent: one line each", "What is sent is not recorded."]
    for lists in (_flow_lists(_seq_lists(model), "order"), kit.estatemap(model).split("Journey: An order")[1].split("<strong>")[0]):
        steps = re.findall(r"<li>(?:Taken|Stored|Checked|Written|Sent out)(.*?)(?=<li>|</ol>)", lists)
        assert [next(iter(re.findall(r">((?:Sent:|What is sent)[^<]*)<", x)), "") for x in steps] == sent


def test_an_integration_s_steps_carry_its_data_unless_they_have_their_own():
    model = _estate()
    model["integrations"][0].update(via=[{"node": "shop-api", "data": "a request"}, "srv"], order="unknown")
    model["integrations"][1]["to"]["data"] = "what came back"
    flows = {f["id"]: f for f in kit.prepare_estate(model)["flows"]}
    assert [h.get("data") for h in flows["int:feed"]["hops"]] == [None, "a request", "stock levels", "stock levels"]
    assert [h.get("data") for h in flows["int:back"]["hops"]] == [None, "what came back"]
    lists = _flow_lists(_seq_lists(model), "int:feed")
    assert lists.count("Sent: stock levels") == 2, "a step in no known order is passed through, so it says what passes"


def test_the_report_names_each_step_that_does_not_say_what_is_sent(capsys):
    _, warnings = _asks()
    line = "what is sent is not recorded at 3 steps, and the page says so: flow order step 2, flow order step 2.1, integration back step 2"
    assert line in warnings
    kit.estatemap_sequence(_estate())
    assert line in capsys.readouterr().err
    _, warnings = _asks(flows__0__hops__0__data="an order")
    assert "flow order: step 1 starts the path, so what is sent to it is never shown: an order" in warnings
    _, warnings = _asks(flows__0__hops__1__data="an order", flows__0__hops__1__sub__0__data="a line", integrations__1__data="returns")
    assert "what is sent" not in warnings


def test_the_report_names_the_steps_that_say_an_integration_s_own_data_by_default():
    line = "an integration's own data is said at 1 step it passes through, which gives none of its own: feed step 2"
    assert line in _asks()[1]
    _, warnings = _asks(integrations__0__via=["shop-api", {"node": "srv", "data": "a request"}, "door"],
                        integrations__1__via=["vm"])
    assert "said at 2 steps it passes through, which give none of their own: feed step 2, feed step 4\n" in warnings + "\n", (
        "not the step with data of its own, nor one of an integration that gives no data")
    assert "passes through, which" not in _asks(integrations__0__via=[{"node": "shop-api", "data": "stock levels"}])[1]


def test_an_integration_s_ends_and_middle_steps_can_cite_sources_of_their_own():
    model = _estate()
    model["integrations"][0].update(via=[{"node": "shop-api", "ev": "measured", "prov": ["p1"]}])
    pm = kit.prepare_estate(model)
    hops = next(f for f in pm["flows"] if f["id"] == "int:feed")["hops"]
    assert [h["prov"] for h in hops] == [["int-source-1"], ["p1", "int-source-1"], ["int-source-1"]]
    assert "p1" in _seq_data(kit.estatemap_sequence(model))["provenance"]
    assert "integration feed: hop 2 cites provenance with no entry: p9" in _asks(
        integrations__0__via=[{"node": "shop-api", "prov": ["p9"]}])[0]


def test_an_integration_can_go_both_ways_or_say_its_direction_or_order_is_not_known():
    model = _estate()
    model["integrations"][0].update(direction="both", order="unknown", planned=True)
    model["integrations"][1]["direction"] = "unknown"
    flows = {f["id"]: f for f in kit.prepare_estate(model)["flows"]}
    feed, back, plain = flows["int:feed"], flows["int:back"], flows["order"]
    assert (feed["direction"], feed["planned"], [bool(h.get("loose")) for h in feed["hops"]]) == ("both", True, [False, True, False])
    assert feed["summary"] == "Data: stock levels. It goes both ways. The order it passes through things in is not recorded."
    assert back["direction"] == "unknown" and back["summary"] == "Which way it goes is not recorded."
    assert "direction" not in plain and not any("loose" in h for h in plain["hops"]), "one way, in the order given, unless it says"
    lists = _seq_lists(model)
    assert "(Shop ↔ Agent)" in _flow_lists(lists, "int:feed") and "(Shop API; order not recorded)" in _flow_lists(lists, "int:feed")
    assert "(Agent — Shop)" in _flow_lists(lists, "int:back") and "→" not in _flow_lists(lists, "int:back")


def test_an_integration_not_drawn_is_listed_on_both_pages_with_what_is_known_of_it():
    model = _estate()
    model["integrations"].append({"id": "far", "label": "To a <partner>", "from": {"node": "shop"}, "to": {"name": "A partner"},
                                  "data": "orders", "direction": "both", "in_states": ["mid"], "planned": True})
    row = ('<li><strong>To a &lt;partner&gt;</strong> <span class="pk-em-ltag">Planned</span>'
           ' <span class="pk-em-lsub">(Shop ↔ A partner (no box))</span>'
           '<span class="pk-em-lmeta">Data: orders. It goes both ways.</span><span class="pk-em-lmeta">Exists at: Midway</span></li>')
    for fig, kind in ((kit.estatemap(model), "map"), (kit.estatemap_sequence(model), "sequence")):
        assert "Integrations not drawn (1)" in fig and row in fig, kind
        assert [g["id"] for g in kit.estate_data(fig, kind)["skipped"]] == ["far"], "the script has it too"
    assert "Integrations not drawn" not in kit.estatemap(_estate())


def _asks(**change):
    """estate_report's errors and warnings for the small estate, changed."""
    model = _estate()
    for path, value in change.items():
        at = model
        *up, last = path.split("__")
        for k in up:
            at = at[int(k) if k.isdigit() else k]
        at[int(last) if last.isdigit() else last] = value
    got = kit.estate_report(model)
    return "\n".join(got["errors"]), "\n".join(got["warnings"])


@pytest.mark.parametrize(("change", "said"), [
    ({"places__0__layers__host__0__in": ["now", "midd"]}, "box srv: exists at a point in time the model does not have: midd"),
    ({"places__1__in": ["soon"]}, "place west: exists at a point in time the model does not have: soon"),
    ({"places__1__layers": {"hosts": [{"id": "x"}]}}, "place west: its 1 boxes under 'hosts' have no layer of that id to be drawn in"),
    ({"places__0__layers__host__1__perPlace": {"north": {}}}, "box agent: perPlace names no place: north"),
    ({"places__0__layers__host__0__children__0__perPlace": {"west": {}}}, "box vm: perPlace is read only on a box directly in a layer"),
    ({"places__1__layers": {}, "places__1__ground": [{"id": "gate"}], "places__0__layers__host__1__perPlace": {"east": {}}},
     "place west: has ground boxes and no box in a layer"),
    ({"places__0__band": "top"}, "place east: a band across the top has no card"),
    ({"layers__3__within": "apps"}, "layer api: sits within a layer the model does not have: apps"),
    ({"layers__2__within": "api"}, "layer app: sits within itself: app in api in app"),
    ({"states__1__id": "now"}, "two states have the id now"),
    ({"layers__1__id": "app"}, "two layers have the id app"),
    ({"integrations__1__id": "feed"}, "two integrations have the id feed, so only one could be chosen"),
    ({"flows__0__in": ["then"]}, "flow order: exists at a point in time the model does not have: then"),
    ({"integrations__0__in_states": ["then"]}, "integration feed: exists at a point in time the model does not have: then"),
    ({"integrations__0__via": ["nowhere"]}, "integration feed: hop 2 names no box: nowhere"),
    ({"flows__0__hops__1__sub__0__node": "nowhere"}, "flow order: hop 2.1 names no box: nowhere"),
    ({"places__0__layers__app__0__prov": ["p9"]}, "box shop: cites provenance with no entry: p9"),
    ({"who_runs": {"shopp": {"by": "us"}}}, "who_runs names no box: shopp"),
    ({"thresholds": {"amber": "soon"}}, "thresholds: amber is not a date: soon"),
    ({"software__os-a__score": float("nan")}, "not a number: software.os-a.score"),
    ({"flows__0__hops__1__data": ["a", "b"]}, "flow order, hop to srv: what is sent must be words: ['a', 'b']"),
    ({"integrations__0__to__data": {"a": 1}}, "integration feed: what is sent must be words: {'a': 1}"),
    ({"places__0__layers__host__0__children__1__in": ["end"]}, "box old: exists at end, and what it sits in only at now, mid, so it is never drawn"),
    ({"places__1__in": ["end"], "places__1__layers__host__0__in": ["mid", "now"]}, "box srv~2: exists at now, mid, and what it sits in only at end"),
])
def test_a_model_that_would_draw_with_something_missing_is_refused(change, said):
    errors, _ = _asks(**change)
    assert said in errors
    assert _asks()[0] == "", "the estate itself is sound"


def test_only_the_outermost_box_at_none_of_its_parent_s_points_in_time_is_named():
    errors, warnings = _asks(places__0__layers__host__0__children__1={"id": "old", "in": ["end"], "children": [{"id": "in-old", "in": ["end"]}]})
    assert errors == "box old: exists at end, and what it sits in only at now, mid, so it is never drawn"
    assert "never drawn" not in warnings, "refused, so not warned of as well"
    errors, warnings = _asks(places__0__layers__host__0__children__1={"id": "old", "in": [], "children": [{"id": "in-old", "in": ["end"]}]})
    assert [w for w in warnings.split("\n") if "never drawn" in w] == [
        "box old: exists at no point in time that what it sits in does, so it is never drawn"]
    assert errors == "", "a box said to exist at no point in time is left out on purpose, and what is inside it goes with it"


def test_check_estate_raises_with_every_error_and_a_page_is_not_built():
    model = _estate(who_runs={"shopp": {"by": "us"}})
    model["places"][1]["in"] = ["soon"]
    for build in (kit.check_estate, kit.estatemap, kit.estatemap_sequence):
        with pytest.raises(kit.EstateModelError) as got:
            build(model)
        assert len(str(got.value).split("\n")) == 2, "each one named, on a line of its own"


@pytest.mark.parametrize(("change", "said"), [
    ({"places__0__layers__app__0__labl": "Shop"}, "the map does not read 'labl' on a box (1 carries it)"),
    ({"places__0__layers__app__0__alt": "x"}, "box shop: its alt names no box: x"),
    ({"places__0__layers__app__0__envTag": "prod"}, "box shop: its envTag names no environment: prod"),
    ({"places__0__layers__app__0__zone": "dmz"}, "box shop: its place has no zone dmz"),
    ({"places__0__layers__app__0__chg": {"then": "x"}}, "box shop: changes at a point in time the model does not have: then"),
    ({"places__0__layers__host__0__children__1__in": []}, "box old: exists at no point in time that what it sits in does"),
    ({"geos": [{"id": "a", "places": ["east", "south"]}, {"id": "b", "places": ["east"]}]}, "geography a: names no place: south"),
    ({"geos": [{"id": "a", "places": ["east"]}, {"id": "b", "places": ["east", "west"]}]},
     "place east: in two of the model's geos, a and b; drawn in the first"),
    ({"software__os-a__eol": "mid 2031"}, "software os-a: its eol is not a date, so it is read as not known: mid 2031"),
    ({"integrations__0__ev": "certain"}, "integration feed: evidence 'certain' is not one of measured, records, inferred, unknown"),
    ({"integrations__0__direction": "back"}, "integration feed: direction 'back' is not one of one, both, unknown"),
    ({"who_runs__shop__by": "them"}, "who_runs shop: by 'them' is not one of us, supplier, shared"),
    ({"changes": [{"when": "2030-05", "what": "x", "ids": ["gone"]}]}, "change 2030-05: names no box: gone"),
    ({"places__0__groupings": {"app": {"use": {"groups": [{"id": "g", "members": ["shop", "barn"]}]}}}},
     "place east: grouping use, group g names no box of that layer: barn"),
])
def test_what_would_draw_with_less_than_was_written_is_reported_and_drawn(change, said, capsys):
    errors, warnings = _asks(**change)
    assert said in warnings and errors == ""
    assert "labl" not in _asks(places__0__layers__app__0___labl="Shop")[1], "a key with an underscore is the author's own"


def test_the_report_names_boxes_of_one_id_and_a_path_through_what_is_not_there(capsys):
    _, warnings = _asks()
    assert "2 boxes have the id srv: what names it reaches the first, and the rest are drawn as srv~2" in warnings
    assert "flow order: at end its path passes through what is not there then: step 2 (srv), 2.1 (vm)" in warnings
    kit.estatemap(_estate())
    err = capsys.readouterr().err
    assert all(f"pagekit: estate map: {line}" in err for line in warnings.split("\n"))


def test_a_renamed_box_never_takes_an_id_the_model_uses():
    boxes = [{"id": "a"}, {"id": "a"}, {"id": "a~2"}, {"id": "a"}, {"id": 7}, {"id": "7"}]
    pm = kit.prepare_estate(_estate(places=[{"id": "east", "layers": {"app": boxes}}], flows=[], integrations=[], who_runs={}))
    ids = [c["id"] for c in pm["places"][0]["children"][0]["children"]]
    assert ids == ["a", "a~3", "a~2", "a~4", "7", "7~2"] and len(set(ids)) == len(ids)


def test_a_layer_within_a_layer_within_a_layer_folds_into_both_wherever_the_boxes_are():
    layers = [{"id": "app"}, {"id": "api", "within": "app"}, {"id": "job", "within": "api"}]
    def shape(n):
        return [n["id"], *[shape(c) for c in n.get("children") or []]]
    def tree(**given):
        model = _estate(layers=layers, places=[{"id": "p", "layers": given}], flows=[], integrations=[], who_runs={})
        return shape(kit.prepare_estate(model)["places"][0])
    assert tree(app=[{"id": "a"}], api=[{"id": "b"}], job=[{"id": "c"}]) == ["p", ["p:app", ["p:api", ["p:job", ["c"]], ["b"]], ["a"]]]
    assert tree(job=[{"id": "c"}]) == ["p", ["p:app", ["p:api", ["p:job", ["c"]]]]], "the layers between are made"


def test_a_copy_s_alt_follows_the_box_copied_beside_it():
    host = {"id": "h", "perPlace": {"east": {}, "west": {}}, "children": [{"id": "g", "alt": "app1"}, {"id": "g2", "alt": "g"}]}
    app = {"id": "app1", "perPlace": {"east": {}, "west": {}}}
    model = _estate(places=[{"id": "east", "layers": {"host": [host], "app": [app]}}, {"id": "west"}], flows=[], integrations=[], who_runs={})
    alts = {b["id"]: b["alt"] for b in _boxes_of(kit.prepare_estate(model)) if b.get("alt")}
    assert alts == {"east/g": "east/app1", "east/g2": "east/g", "west/g": "west/app1", "west/g2": "west/g"}


def test_the_lists_open_for_a_small_map_and_fold_for_a_large_one():
    from pagekit.estatemap import LIST_OPEN
    assert "<details open><summary><strong>East room</strong>" in kit.estatemap(_estate())
    many = _estate()
    many["places"][1]["layers"]["app"] = [{"id": f"b{i}"} for i in range(LIST_OPEN)]
    lists = kit.estatemap(many).split('<div class="pk-em-list">')[1]
    assert "<details><summary><strong>East room</strong>" in lists and "<details open>" not in lists


def test_the_lists_open_with_what_the_map_says_of_itself_and_keep_what_is_to_be_confirmed():
    model = _estate(about="What it covers.", limits=["No phones."], sources=["A survey."])
    model["places"][0]["layers"]["app"][0]["open_q"] = ["Which version?"]
    lists = kit.estatemap(model).split('<div class="pk-em-list">')[1]
    heads = [lists.index(x) for x in ("What it covers.", "No phones.", "A survey.", "Every box in the diagram")]
    assert heads == sorted(heads)
    assert "To confirm: Which version?" in _listed(lists, "Shop")


SUPPORT = [   # an entry, then its mark with a red date of 2031-06-30 and an amber one of 2033-06-30
    ({"eol": "2031-01-31"}, "red"), ({"eos": "2031-01-31"}, "red"), ({"eol": "2031-06-30"}, "red"), ({"eol": "2031-07-01"}, "amber"),
    ({"eos": "2029-01-01", "eol": "2036-01-01"}, "ok"), ({"eos": "2036-01-01", "eol": "2029-01-01"}, "red"),
    ({"eol": "2031-01-31", "ext": "2034-01-31"}, "ext"), ({"eol": "2031-01-31", "ext": "2031-06-30"}, "red"),
    ({"eol": "2031-01-31", "extOffer": "2034-01-31"}, "red"), ({"eol": "2032-01-31", "ext": "2034-01-31"}, "amber"),
    ({"eol": "2036-01-01", "extOffer": "2039-01-01"}, "ok"), ({"ext": "2034-01-31"}, "unknown"), ({}, "unknown"), (None, "unknown"),
    ({"eol": "2033"}, "amber"), ({"eol": "2033-07"}, "ok"), ({"eol": "soon"}, "unknown"), ({"eol": "2031-02-30"}, "unknown"),
    ({"eol": "2031-1-5"}, "red"), ({"eol": "31-01-2031"}, "unknown"), ({"eol": "soon", "eos": "2036-01-01"}, "unknown"),
    ({"eol": "2031-01-31", "ext": "a year"}, "red"), ({"eol": 2036}, "ok")]


def test_the_mark_a_support_date_gets_is_the_same_in_the_page_and_in_python():
    th = {"red": "2031-06-30", "amber": "2033-06-30"}
    assert [kit.support_band(e, th) for e, _ in SUPPORT] == [band for _, band in SUPPORT]
    got = _in_node(["emDayNum", "emSwBand"], f"""(function () {{ var all = {json.dumps([e for e, _ in SUPPORT])};
        var E = {{ D: {{ software: all }}, cut: {{ red: emDayNum("{th['red']}"), amber: emDayNum("{th['amber']}") }} }};
        return all.map(function (_, i) {{ return emSwBand(E, i); }}); }})()""")
    assert got == [band for _, band in SUPPORT]


def test_the_red_date_moves_with_the_reading_day_unless_it_is_given():
    day = dt.date(2030, 1, 31)
    assert kit.support_band({"eol": "2031-01-31"}, today=day) == "red", "twelve months on"
    assert kit.support_band({"eol": "2031-02-01"}, today=day) == "amber"
    assert kit.support_band({"eol": "2033-01-31"}, today=day) == "ok", "two years past the red date"
    assert kit.support_band({"eol": "2030-02-28"}, {"redWindowMonths": 0}, today=day) == "amber"
    with pytest.raises(kit.EstateModelError):
        kit.support_band({"eol": "2030-02-28"}, {"red": "soon"})


def _supported(**more):
    desk = [{"tier": "Tier 1", "name": "Desk", "kind": "us"}, {"tier": "Tier 2", "name": "Fixers", "kind": "supplier", "prov": ["p1"]}]
    return _estate(**{"support_answers": {"usual": desk, "who-knows": "unknown"},
                      "supported_by": {"srv": "usual", "shop": "who-knows", "door": "none"}, **more})


def test_a_box_has_its_own_support_and_passes_none_of_it_down():
    got = kit.estate_support(_supported())
    assert set(got) == {"srv", "shop", "door"}, "nothing for the boxes inside them"
    assert got["srv"]["kind"] == "us" and [(s["tier"], s["name"], s.get("ev")) for s in got["srv"]["by"]] == [
        ("Tier 1", "Desk", None), ("Tier 2", "Fixers", "measured")], "in tier order, the evidence that of the source cited"
    assert got["shop"] == {"kind": "unknown", "by": []} and got["door"] == {"kind": "none", "by": []}
    assert kit.estate_support(kit.prepare_estate(_supported())) == got and kit.estate_support(_estate()) == {}


def test_the_script_passes_no_support_down_and_colours_by_the_first_tier():
    got = _in_node(["emOwner", "emSupport", "emRunClass", "emRunWord"], """(function () {
        var E = { byId: { a: { id: "a", run: { by: "us" } }, b: { id: "b", sup: "x" }, c: { id: "c" }, d: { id: "d", sup: "unknown" } },
                  parent: { b: "a", c: "b", d: "b" }, answers: { x: [{ name: "P", kind: "supplier" }, { name: "Q", kind: "maker" }] } };
        return ["b", "c", "d"].map(function (id) { var n = E.byId[id], cls = [];
            emRunClass(E, n, cls); return [(emSupport(E, n) || {}).kind || "", cls.join()]; });
    })()""")
    assert got == [["supplier", "pk-em-run-supplier"], ["", "pk-em-run-us"], ["unknown", "pk-em-run-unknown"]]


def test_a_box_s_own_answer_goes_before_the_model_s_entry_for_it():
    model = _supported()
    model["places"][0]["layers"]["app"][0]["supported_by"] = [{"name": "Shopkeepers"}]
    assert kit.estate_support(model)["shop"] == {"kind": "", "by": [{"name": "Shopkeepers"}]}


def test_the_same_thing_drawn_elsewhere_has_the_support_of_the_thing():
    model = _supported(supported_by={"shop": "usual"})
    model["places"][0]["layers"]["host"][0]["children"][0]["alt"] = "shop"
    assert kit.estate_support(model)["vm"] == kit.estate_support(model)["shop"], "the copy names the thing"
    model["supported_by"] = {"vm": "usual"}
    assert kit.estate_support(model)["shop"]["kind"] == "us", "the thing is named by its copy"
    model["supported_by"] = {"vm": "usual", "shop": "unknown"}
    assert kit.estate_support(model)["shop"]["kind"] == "unknown", "its own answer first"


def test_an_answer_is_carried_once_however_many_boxes_give_it():
    boxes = [{"id": f"b{i}", "supported_by": "usual" if i % 2 else [{"name": "Crew", "kind": "us", "source": {"title": "A list", "date": "2030-01"}}]}
             for i in range(40)]
    model = _supported(places=[{"id": "east", "layers": {"app": boxes}}], supported_by={}, flows=[], integrations=[], who_runs={})
    pm = kit.prepare_estate(model)
    assert list(pm["support_answers"]) == ["answer-1", "usual"] and "supported_by" not in pm
    assert {b["sup"] for b in _boxes_of(pm) if b.get("sup")} == {"answer-1", "usual"} and not any("supported_by" in b for b in _boxes_of(pm))
    cited = pm["support_answers"]["answer-1"][0]["prov"]
    assert [pm["provenance"][p] for p in cited] == [{"title": "A list", "when": "2030-01"}]
    assert json.dumps(kit.estate_data(kit.estatemap(model))).count("Crew") == 1


def test_the_lists_say_who_supports_a_box():
    lists = kit.estatemap(_supported()).split('<div class="pk-em-list">')[1]
    assert "Supported by: Tier 1: Desk (our team); Tier 2: Fixers (supplier)" in _listed(lists, "Server")
    assert "Support not known" in _listed(lists, "Shop") and "Nothing to support" in _listed(lists, "Door")
    assert "upport" not in _listed(lists, "Guest"), "nothing from the server it sits in"
    assert "Who supports what" not in lists


def test_the_lists_write_an_answer_many_boxes_give_once_and_number_it():
    from pagekit.estatemap import SUPPORT_OFTEN
    model = _supported(flows=[], integrations=[], who_runs={}, supported_by={})
    model["places"] = [{"id": "east", "layers": {"app": [{"id": f"b{i}", "supported_by": "usual"} for i in range(SUPPORT_OFTEN + 1)]}}]
    lists = kit.estatemap(model).split('<div class="pk-em-list">')[1]
    assert lists.count("Fixers") == 1 and lists.index("<li><strong>Support 1</strong> Supported by: Tier 1: Desk") < lists.index("Every box")
    assert "<i>Support 1</i>" in _listed(lists, "b3")


def test_an_entry_for_who_runs_one_box_only_does_not_pass_down():
    tree = ('{ a: { id: "a", run: { by: "us" } }, b: { id: "b", run: { by: "supplier", only: true } }, c: { id: "c" } }')
    got = _in_node(["emOwner"], f"""(function () {{ var E = {{ byId: {tree}, parent: {{ b: "a", c: "b" }} }};
        return ["a", "b", "c"].map(function (id) {{ return emOwner(E, E.byId[id]).by; }}); }})()""")
    assert got == ["us", "supplier", "us"]
    pm = kit.prepare_estate(_estate(who_runs={"east": {"by": "us", "only": True}}))
    assert pm["places"][0]["run"] == {"by": "us", "only": True}


@pytest.mark.parametrize(("more", "error", "warning"), [
    ({"supported_by": {"shopp": "usual"}}, "supported_by names no box: shopp", ""),
    ({"supported_by": {"shop": "usuall"}}, "supported_by shop: names no answer in support_answers: 'usuall'", "given by no box: usual, who-knows"),
    ({"supported_by": {"shop": []}}, "supported_by shop: gives no supporter: list them, or write unknown or none", ""),
    ({"supported_by": {"shop": [{"name": " ", "kind": "us"}]}}, "supported_by shop: a supporter has no name", ""),
    ({"support_answers": {"none": "unknown"}, "supported_by": {}}, "none is a word of its own", ""),
    ({"supported_by": {"shop": [{"name": "A", "kind": "us", "prov": ["p9"]}]}}, "support answer answer-1: cites provenance with no entry: p9", ""),
    ({"supported_by": {"shop": [{"tier": "One", "name": "A", "kind": "us"}, {"tier": "One", "name": "B", "kind": "us"}]}}, "",
     "supported_by shop: two supporters are both One"),
    ({"supported_by": {"shop": [{"name": "A"}]}}, "", "supported_by shop, A: kind 'not given' is not one of us, supplier, maker"),
])
def test_support_that_cannot_be_shown_is_refused_and_what_looks_wrong_is_reported(more, error, warning):
    got = kit.estate_report(_supported(**more))
    assert (any(error in e for e in got["errors"]) if error else not got["errors"]) and (not warning or any(warning in w for w in got["warnings"]))
    assert not kit.estate_report(_supported())["errors"]


def test_a_key_that_is_a_word_of_the_script_s_own_is_only_a_key():
    got = _in_node(["emDict", "emOf"], "['constructor', '__proto__', 'a'].map(function (k) { "
                                       "return [emDict({ a: 1 })[k] === undefined, emOf({ a: 1 }, k) === undefined]; })")
    assert got == [[True, True], [True, True], [False, False]]


#: The parts of kit.js an evidence meter is made of, with the button it makes given back as what is said of it.
_METER = ["EM_EVIDENCE", "emOf", "emEv", "emLevel", "emWord", "emEvWord", "emDayNum", "emDay", "emMeter"]


def _hints(prov, asked):
    """The hint of a meter for each (strength, sources cited, words on whose they are)."""
    words = {"evidence": {"measured": "seen", "records": "in papers", "unknown": "not known"}, "months": "Jan Feb", "howWeKnow": "How"}
    return _in_node(_METER, f"""(function () {{ globalThis.emBars = function () {{ return []; }};
        globalThis.emBtn = function (cls, a) {{ return a.title; }};
        var E = {{ T: {json.dumps(words)}, prov: {json.dumps(prov)}, meters: [] }};
        return {json.dumps(asked)}.map(function (q) {{ return emMeter(E, q[0], q[1], "b", "", q[2]); }}); }})()""")


def test_a_meter_s_hint_names_a_source_only_of_the_strength_it_shows():
    prov = {"scan": {"title": "A scan", "ev": "measured", "when": "2030-02"}, "scan-2": {"title": "A later scan", "ev": "measured"},
            "plan": {"title": "A plan", "ev": "records"}, "note": {"title": "A note"}}
    assert _hints(prov, [["measured", ["plan", "scan", "scan-2"], None], ["records", ["scan", "plan"], None]]) == [
        "seen · Feb 2030 · A scan", "in papers · A plan"], "the first of that strength"
    assert _hints(prov, [["measured", ["plan"], None], ["records", ["scan"], None], ["measured", [], None]]) == [
        "seen", "in papers", "seen"], "none of it: the word alone"
    assert _hints(prov, [["unknown", ["note"], "recorded for Rack"]]) == ["not known · A note · recorded for Rack"]


def test_a_box_with_no_source_takes_the_nearest_around_it_and_is_told_whose_it_is():
    tree = """{ byId: { p: { id: "p", prov: ["plan"] }, c: { id: "c", prov: ["scan"] }, n: { id: "n" }, w: { id: "w" },
                  o: { id: "o", prov: ["note"] }, x: { id: "x", prov: [] } },
        parent: { c: "p", n: "c", w: "n", o: "c", x: "p" } }"""
    got = _in_node(["emProvFor"], f"""(function () {{ var E = {tree}; return ["w", "c", "o", "x", "p"].map(function (id) {{
        var s = emProvFor(E, E.byId[id]); return [s.ids, s.from && s.from.id]; }}); }})()""")
    assert got == [[["scan"], "c"], [["scan"], None], [["note"], None], [["plan"], "p"], [["plan"], None]]


def test_a_source_that_does_not_say_its_strength_is_not_known_and_can_still_be_opened():
    ask = """[["a"], ["a", "b"], ["b", "c"], []].map(function (ids) {
        return emBestEvidence({ prov: { a: {}, b: { ev: "inferred" }, c: { ev: "odd" } } }, ids); })"""
    assert _in_node(["EM_EVIDENCE", "emOf", "emEv", "emLevel", "emBestEvidence"], ask) == ["unknown", "inferred", "inferred", None]


def test_only_a_known_word_for_who_runs_or_supports_a_box_reaches_a_class_name():
    ask = """["us", "maker", "none", "them", "x y", "", undefined].map(function (by) { var cls = [];
        emRunClass({ byId: {}, parent: {}, answers: {} }, { id: "b", run: { by: by } }, cls); return cls.join(); })"""
    assert _in_node(["emOwner", "emSupport", "emRunClass", "emRunWord"], ask) == ["pk-em-run-us", "pk-em-run-maker", "pk-em-run-none", "", "", "", ""]


def _in_node(names, code):
    """What ``code`` gives (as JSON) when run in node after the named
    functions of kit.js itself."""
    node = shutil.which("node")
    if not node:
        pytest.skip("no node here; the probe runs the script in real engines")
    js = (ROOT / "src/pagekit/kit.js").read_text(encoding="utf-8")
    need = [re.search(rf"^(?:function|var) {name}\b(?:[^\n]*[;}}]\n|.*?^\}};?\n)", js, re.S | re.M) for name in names]
    assert all(need), [n for n, m in zip(names, need, strict=True) if not m]
    out = subprocess.run([node, "-e", "".join(m.group(0) for m in need if m) + f"process.stdout.write(JSON.stringify({code}));"],
                         capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


PLAIN = ["map.html", "../maps/map.html?v=2", "https://example.org/map.html", "HTTP://example.org/", "a%20map.html", "maps/a:b.html",
         "k\u00e4rte.html", "./x:y", "?v=2", "/maps/"]
#: What both refuse: a #, white space and control characters, then other schemes.
NOT_PLAIN = [a[:at] + c + a[at:] for c in (*map(chr, range(0x21)), *map(chr, range(0x7F, 0xA1)), *"#\u1680\u2000\u2028\u2029\u202f\u205f\u3000\ufeff")
             for a, at in (("map.html", 0), ("map.html", 3), ("map.html", 8), ("other:x", 0), ("other:x", 3))]
NOT_PLAIN += ["other:x", "OTHER:x", "data:text/plain,x", "file:map.html", "blob:x", "a+b-c.d:x", "httpx:x", "https2:x"]


def test_both_checks_of_the_other_page_s_address_allow_and_refuse_the_same():
    from pagekit.estatemap import _link_base

    def python(b):
        try:
            return _link_base(b, "map_href") or ""
        except ValueError:
            return ""
    given = PLAIN + NOT_PLAIN
    want = PLAIN + [""] * len(NOT_PLAIN)
    assert [python(b) for b in given] == want
    ask = f"{json.dumps(given)}.map(function (b) {{ return esLinkBase({{ getAttribute: function () {{ return b; }} }}, 'data-em-map'); }})"
    assert _in_node(["esLinkBase"], ask) == want
    kinds = _in_node(["esLinkBase"], f"{json.dumps(PLAIN)}.map(function (b) {{ return new URL(b, 'https://example.org/a/').protocol; }})")
    assert set(kinds) == {"http:", "https:"}, "as a browser reads what both allow"


def test_the_estate_table_page_opens_filled_with_its_first_term_in_the_lists(tmp_path):
    dest = tmp_path / "estate_table.html"
    out = subprocess.run([sys.executable, str(ROOT / "examples/estate_table.py"), "-o", str(dest)], capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    text = dest.read_text(encoding="utf-8")
    terms = [m.start() for m in re.finditer(r'class="pk-ref pk-term"', text)]
    figure_ends = text.index("</figure>")
    assert 'data-pk-fill="on"' in text and terms[0] < figure_ends < terms[1], "a term in the lists, then one in the page"
    assert text.index("<table>", figure_ends)


def test_a_sequence_page_links_each_step_to_its_box_on_the_map():
    fig = kit.estatemap_sequence(_estate(), ident="s", map_href="map.html")
    assert 'data-em-map="map.html"' in fig
    lists = fig.split('<div class="pk-em-list">')[1]
    assert '<a href="map.html#s=now&amp;f=order&amp;n=shop">Order taken</a>' in lists
    assert '<a href="map.html#s=now&amp;f=int%3Afeed&amp;n=west%2Fagent">' in lists


def test_a_link_to_the_map_opens_where_the_flow_and_its_box_both_exist():
    from pagekit.estatemap import _first_state
    states = [{"id": "now"}, {"id": "mid"}, {"id": "end"}]
    assert _first_state(states, {"in": ["mid", "end"]}) == "mid"
    assert _first_state(states, {"in": ["mid", "end"]}, {"in": ["now", "end"]}) == "end"
    assert _first_state(states, {"in": ["mid"]}, {"in": ["now"]}) == "mid", "the flow's own, when they never meet"
    assert _first_state(states, {}) == "now"


def test_an_estate_map_links_each_flow_to_its_sequence_only_when_told_where():
    fig = kit.estatemap(_estate(), ident="e", sequence_href="flows.html")
    assert 'data-em-seq="flows.html"' in fig
    assert '<a class="pk-em-lseq" href="flows.html#s=now&amp;f=order">Show it as a sequence</a>' in fig
    plain = kit.estatemap(_estate(), ident="e")
    assert "data-em-seq" not in plain and "pk-em-lseq" not in plain


@pytest.mark.parametrize("bad", ["javascript:alert(1)", "data:text/html,x", "map.html#top", "a map.html", "map\n.html"])
def test_a_link_between_the_pages_must_be_a_plain_address(bad):
    with pytest.raises(ValueError):
        kit.estatemap_sequence(_estate(), map_href=bad)
    with pytest.raises(ValueError):
        kit.estatemap(_estate(), sequence_href=bad)


def test_a_link_between_the_pages_may_be_relative_or_web():
    for good in ("../maps/map.html", "https://example.org/map.html", "map.html?v=2"):
        assert f'data-em-map="{good}"' in kit.estatemap_sequence(_estate(), map_href=good)


def test_a_sequence_page_opens_filling_the_window_and_carries_the_feature():
    out = kit.estatemap_sequence_page(_estate(lede="What runs where."), map_href="map.html")
    assert 'data-pk-fill="on"' in out and "<title>Workshop estate: Flows and integrations, step by step" in out
    assert 'content="What runs where."' in out and kit.check(out) == []
    assert "estate-map" in kit.features_carried(out) and "function estateSequence(" in out and ".pk-es-col" in out
    words = kit.estatemap_sequence_page(_estate(text={"seqTitle": "Journeys"}))
    assert "<title>Workshop estate: Journeys" in words
