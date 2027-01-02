"""Blocks into page parts: ids that hold, folds, items with a level, styles.

Every example is invented."""

from __future__ import annotations

import re
from html.parser import HTMLParser

import browser
import pytest
import timing

from copydesk import pagebuild as pb

LONG = "word " * 40


def season() -> list[tuple]:
    return [
        ("h", 1, "Season report"), ("p", 0, "The garden had a good year. Beds were dug in spring."),
        ("h", 2, "Summary"), ("p", 0, "Short."),
        ("h", 1, "Summary"), ("p", 0, "Loose words before any section."),
        ("h", 2, "Beds"), ("h", 3, "Summary"), ("table", ["Bed", "Notes"], [["A", LONG], ["B", "short"]]),
        ("h", 1, "Tools"), ("h", 2, "Sheds"), ("bullet", 0, "one"), ("bullet", 0, "two"), ("num", 0, "first"),
        ("fold", 0, {"title": "Method", "blocks": [("h", 4, "How"), ("bullet", 0, "x"), ("table", ["X"], [[LONG]])]}),
        ("quote", 0, "Said <so>"), ("code", 1, "a < b"), ("code", 1, "c"), ("code", 2, "d"),
        ("h", 4, "Label"), ("h", 5, "Lower"),
        ("drawing", 0, {"svg": "<svg></svg>", "alt": "x", "ids": []}), ("chart", 0, {"n": 3}), ("chart", 0, {"n": 4}),
    ]


def built(**hooks) -> pb.Built:
    return pb.build(season(), pb.Hooks(draw={"chart": lambda b, n: f"<i>{n}:{b[2]['n']}</i>"}, **hooks))


def test_a_part_takes_its_id_before_any_other_heading():
    page = built()
    assert [(p["id"], p["title"]) for p in page.parts] == [
        ("overview", "Overview"), ("summary", "Summary"), ("tools", "Tools")]
    assert '<h2 id="summary-2">Summary</h2>' in page.parts[0]["html"]
    assert '<h3 id="summary-3">Summary</h3>' in page.parts[1]["html"]
    assert (page.title, page.body) == ("Season report", "")


def test_loose_words_in_a_part_sit_under_an_overview():
    html = built().parts[1]["html"]
    assert html.index('<h2 id="overview-2">Overview</h2>') < html.index("Loose words")


def test_rows_of_a_table_with_a_long_cell_have_ids_counted_through_folds():
    page = built()
    assert '<tr id="t1r1">' in page.parts[1]["html"] and '<tr id="t1r2">' in page.parts[1]["html"]
    assert '<tr id="t2r1">' in page.parts[2]["html"]
    assert "<tr id=" not in pb.build([("h", 1, "T"), ("table", ["A"], [["x"]])]).body


def test_every_kind_is_drawn_in_its_place():
    html = built().parts[2]["html"].replace("\n", "")
    assert "<ul><li>one</li><li>two</li></ul><ol><li>first</li></ol>" in html
    assert ('<details class="pk-fold"><summary>Method</summary><div class="pk-fold-body"><h5>How</h5>'
            "<ul><li>x</li></ul><div") in html
    assert ("<blockquote>Said &lt;so&gt;</blockquote><pre><code>a &lt; bc</code></pre>"
            "<pre><code>d</code></pre>") in html
    assert '<h4>Label</h4><h5>Lower</h5><figure class="drawing"><svg></svg></figure>' in html
    assert html.endswith("<i>1:3</i><i>2:4</i>")
    assert built().kinds == {"p", "table", "fold", "quote", "code", "drawing", "chart"}


def test_a_long_code_block_does_not_take_the_square_of_its_length():
    def made(n: int) -> list[tuple]:
        return [("h", 1, "T"), *[("code", 1, "x" * 60)] * n]

    assert timing.growth(pb.build, made, 20000) < timing.MOST


def test_a_list_starts_at_its_own_number():
    blocks = [("h", 1, "T"), ("num", 3, "c"), ("num", 9, "d"), ("p", 0, "A note."), ("num", 4, "e"), ("p", 0, "x"),
              ("num", 1, "a"), ("p", 0, "x"), ("num", 0, "no number"), ("p", 0, "x"), ("bullet", 5, "y"),
              ("fold", 0, {"title": "x", "blocks": [("num", 7, "z"), ("code", 3, "a"), ("code", 3, "b")]})]
    html = pb.build(blocks).body.replace("\n", "|")
    assert '<ol start="3">|<li>c</li>|<li>d</li>|</ol>|<p>A note.</p>|<ol start="4">|<li>e</li>' in html
    assert html.count("<ol>") == 2 and "<ul>|<li>y" in html
    assert '<ol start="7">|<li>z</li>|</ol>|<pre><code>a|b</code></pre>' in html


# ── ids ──────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("words, made", [
    ("Q&A", "q-a"), ("Sam's plot", "sam-s-plot"), ("Résumé", "resume"), ("Whakarāpopototanga", "whakarapopototanga"),
    ("概要", "概要"), ("Обзор", "обзор"), ("हिन्दी में", "हिन्दी-में"), ("がく 2", "がく-2"), ("snake_case", "snake-case"),
    ("⚠️ Care", "care"), ("—", "section"), ("", "section")])
def test_an_id_is_the_words_of_a_heading_in_any_script(words, made):
    assert pb.slug(words) == made


def ids_of(html: str) -> list[str]:
    return re.findall(r'<(?:h\d|tr)[^>]* id="([^"]*)"', html)


@pytest.mark.parametrize("titles", [("Notes", "Notes", "Notes 2"), ("Notes 2", "Notes", "Notes"),
                                    ("Notes", "Notes 2", "Notes"), ("T1R1", "t1r1", "Notes")])
def test_no_two_ids_on_a_page_are_the_same(titles):
    blocks = [("h", 1, "T")]
    for t in titles:
        blocks += [("h", 1, t), ("h", 2, t), ("table", ["A"], [[LONG]])]
    page = pb.build(blocks)
    ids = [p["id"] for p in page.parts] + [i for p in page.parts for i in ids_of(p["html"])]
    assert len(ids) == 9 and len(set(ids)) == 9
    assert {"t1r1", "t2r1", "t3r1"} < set(ids)
    # Without the parts, whose titles' own ids would step past a clash.
    ids = ids_of(pb.build([("h", 1, "T"), *(("h", 2, t) for t in titles)]).body)
    assert len(ids) == 3 and len(set(ids)) == 3


def test_no_heading_takes_an_id_that_something_else_has():
    blocks = [("h", 1, "T"), ("h", 1, "Beds h"), ("h", 1, "Beds"), ("h", 2, "Beds 2 h"), ("h", 2, "PK main"),
              ("h", 3, "Pagekit CSS"), ("h", 3, "T1r1"), ("h", 3, "PageKit notes"), ("h", 1, "pk-panel")]
    page = pb.build(blocks)
    assert [p["id"] for p in page.parts] == ["beds-h", "beds-2", "section-pk-panel"]
    assert ids_of(page.parts[1]["html"]) == ["beds-2-h-2", "section-pk-main", "section-pagekit-css", "section-t1r1",
                                              "pagekit-notes"]
    with pytest.raises(ValueError, match="the id `beds-h`, and so has the heading 'Beds'"):
        pb.build([("h", 1, "T"), ("h", 1, "Beds"), ("drawing", 0, {"svg": "", "alt": "x", "ids": ["beds-h"]})])


def test_two_headings_called_pk_do_not_make_one_of_the_kits_ids():
    html = pb.build([("h", 1, "T"), ("h", 2, "PK"), ("h", 2, "PK")]).body
    assert ids_of(html) == ["section-pk", "section-pk-2"]


def test_the_ids_pagekit_gives_are_all_kept():
    """Read from PageKit's own source: what it writes with an id, and what its
    script names. Those two files give a page made of parts the ids that are
    PageKit's own. Its other modules write one their caller names, or none, and
    ``reportview`` makes pages of its own and takes no parts."""
    source = browser.pagekit_file("__init__.py")
    if not source:
        pytest.skip("PageKit is not beside this package, so its ids were not read")
    code = re.sub(r"(?m)^\s*#.*$", "", source)          # a comment gives nothing an id
    given = set(re.findall(r"""\bid=["']([a-z][\w-]*)""", code))
    given |= set(re.findall(r'^\w+_ID = "([^"]+)"', source, re.M))
    given |= set(re.findall(r'\.id = "([^"]+)"', browser.pagekit_file("kit.js")))
    assert {"pk-main", "pk-title", "pagekit-css", "pk-panel"} <= given
    assert [i for i in sorted(given) if not pb._KEPT_ID.match(i)] == []
    assert 'id="{esc(pid)}-h"' in source, "PageKit no longer names a part's title this way"


@pytest.mark.parametrize("made", ["", "a b", 'a"b', "a'b", "a<b", "a&b"])
def test_an_id_that_could_not_stand_in_a_page_is_refused(made):
    with pytest.raises(ValueError, match="the heading 'A' was given the id"):
        pb.build([("h", 1, "T"), ("h", 1, "A")], pb.Hooks(slug=lambda t: made))


def test_the_rule_that_makes_an_id_is_the_callers():
    seen: list[str] = []

    def rule(heading: str) -> str:
        seen.append(heading)
        return "x"

    page = pb.build([("h", 1, "T"), ("h", 2, "A *b* c"), ("h", 3, "A *b* c")], pb.Hooks(slug=rule))
    assert ids_of(page.body) == ["x", "x-2"] and seen == ["A *b* c"] * 2     # as its author wrote it
    assert ids_of(pb.build([("h", 1, "T"), ("h", 2, "A *b* c")]).body) == ["a-b-c"]


@pytest.mark.parametrize("ids, other, says", [
    (["beds"], ("h", 2, "Beds"), "the heading 'Beds'"), (["beds"], ("h", 3, "Beds"), "the heading 'Beds'"),
    (["t1r1"], ("table", ["A"], [[LONG]]), "a table row"), (["overview"], ("p", 0, "x"), "the heading 'Overview'"),
    (["arrow"], ("drawing", 0, {"svg": "<svg/>", "alt": "Earlier", "ids": ["arrow"]}), "the drawing 'Earlier'"),
    (["arrow"], ("drawing", 0, {"svg": "<svg><g id='arrow'/></svg>"}), "the drawing 'number 1'"),
    (["pk-main"], ("p", 0, "x"), "for PageKit"), (["pagekit-css"], ("p", 0, "x"), "for PageKit")])
def test_a_drawing_with_an_id_the_page_has_is_refused_naming_both(ids, other, says):
    mine = ("drawing", 0, {"svg": "<svg/>", "alt": "A bed", "ids": ids})
    with pytest.raises(ValueError, match=f"the drawing 'A bed' has an element with the id `{ids[0]}`.*{says}"):
        pb.build([("h", 1, "T"), other, mine])
    assert pb.build([("h", 1, "T"), other, ("drawing", 0, {"svg": "<svg/>", "alt": "A bed", "ids": ["own"]})])


def test_ids_are_compared_as_a_page_is_written():
    """PageKit writes an accent and its letter as one character, so two spellings
    of a word are one id there. An empty id is nobody's."""
    def drawing(name: str) -> tuple:
        return ("drawing", 0, {"svg": "<svg/>", "alt": name, "ids": [name]})

    with pytest.raises(ValueError, match="and so has the drawing"):
        pb.build([("h", 1, "T"), drawing("caf\u00e9"), drawing("cafe\u0301")])
    with pytest.raises(ValueError, match="and so has the heading 'Beds'"):
        pb.build([("h", 1, "T"), ("h", 2, "Beds"), drawing("caf\u00e9")], pb.Hooks(slug=lambda t: "cafe\u0301"))
    assert pb.build([("h", 1, "T"), drawing(""), drawing("")])


def test_a_kind_nobody_draws_is_refused_never_dropped():
    with pytest.raises(ValueError, match="'chart'"):
        pb.build(season())
    for held in (("drawing", 0, {"svg": ""}), ("chart", 0, {})):
        with pytest.raises(ValueError, match="a fold cannot hold"):
            pb.build([("h", 1, "T"), ("fold", 0, {"title": "x", "blocks": [held]})])


def test_a_document_opens_with_its_title():
    for blocks in ([], [("p", 0, "x")], [("h", 2, "x")]):
        with pytest.raises(ValueError, match="opens with its title"):
            pb.build(blocks)


def test_a_document_with_one_part_is_a_body():
    page = pb.build([("h", 1, "T"), ("h", 2, "A"), ("p", 0, "x")])
    assert (page.parts, page.body) == ([], '<h2 id="a">A</h2>\n<p>x</p>')
    page = pb.build([("h", 1, "T"), ("p", 0, "Opening."), ("h", 2, "A")])
    assert page.body.startswith('<h2 id="overview">Overview</h2>\n<p>Opening.</p>')


def test_a_document_that_opens_with_a_section_and_has_parts_gets_an_overview():
    page = pb.build([("h", 1, "T"), ("h", 2, "Summary"), ("p", 0, "x"), ("h", 1, "Next"), ("p", 0, "y")])
    assert [(p["id"], p["title"]) for p in page.parts] == [("overview", "Overview"), ("next", "Next")]
    assert page.parts[0]["html"].startswith('<h2 id="summary">')


def test_the_word_for_what_has_no_heading_is_the_callers():
    blocks = [("h", 1, "T"), ("p", 0, "x"), ("h", 1, "A"), ("p", 0, "y")]
    page = pb.build(blocks, overview="Aperçu")
    assert (page.parts[0]["id"], page.parts[0]["title"]) == ("apercu", "Aperçu")
    assert '<h2 id="apercu-2">Aperçu</h2>' in page.parts[1]["html"]


def test_titles_are_words_and_headings_are_inline_markup():
    blocks = [("h", 1, "A **big** `file_name`"), ("p", 0, "The *lead*."), ("h", 1, "Part **two**"),
              ("h", 2, "One *two*")]
    page = pb.build(blocks, pb.Hooks(inline=lambda s: f"[{pb.esc(s)}]"))
    assert (page.title, page.lead, page.parts[1]["title"]) == ("A big file_name", "The lead.", "Part two")
    assert '<h2 id="one-two">[One *two*]</h2>' in page.parts[1]["html"]


HOSTILE = "<img src=x onerror=alert(1)>\"'&</td></p></summary><script>1</script>"


class Tags(HTMLParser):
    """Every element, with its attributes, and all the text."""
    def __init__(self, html: str) -> None:
        super().__init__()
        self.found: list[tuple[str, dict]] = []
        self.words = ""
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list) -> None:
        self.found.append((tag, dict(attrs)))

    def handle_data(self, data: str) -> None:
        self.words += data


@pytest.mark.parametrize("parts", [1, 2])
@pytest.mark.parametrize("long", [True, False])
def test_every_field_that_reaches_the_page_is_escaped(parts, long):
    """One hostile string wherever an author or a caller's words can stand."""
    x = HOSTILE
    fold = {"title": f"fold {x}", "blocks": [("h", 4, x), ("p", 0, x), ("bullet", 0, x), ("num", 1, x),
                                             ("quote", 0, x), ("code", 1, x), ("table", [x], [[x]])]}
    blocks = [("h", 1, x), ("p", 0, x), ("h", 2, x), ("h", 3, x), ("h", 4, x), ("h", 5, x), ("bullet", 0, x),
              ("num", 2, x), ("quote", 0, x), ("code", 1, x), ("table", [x], [[x + LONG]]), ("fold", 0, fold)]
    if parts == 2:
        blocks += [("h", 1, x), ("p", 0, x)]
    page = pb.build(blocks, pb.Hooks(level=lambda t: x, level_filter=x, level_label=x, words=len),
                    fold_words=1 if long else 99, overview=x)
    read = Tags(page.body + "".join(p["html"] for p in page.parts))
    names = {t for t, _ in read.found}
    assert names <= {"h2", "h3", "h4", "h5", "p", "ul", "ol", "li", "blockquote", "pre", "code", "div", "table",
                     "thead", "tbody", "tr", "th", "td", "details", "summary"}
    assert {k for _, held in read.found for k in held} <= {
        "id", "class", "scope", "start", "open", "data-pk-levels", "data-pk-filter", "data-pk-filter-label"}
    # What was put in comes out whole, as words and as the values of attributes.
    assert read.words.count(x) >= 18
    for name in ("data-pk-levels", "data-pk-filter", "data-pk-filter-label"):
        assert x in {held[name] for _, held in read.found if name in held}


def test_inline_markup_goes_through_the_callers_hook_everywhere_but_code():
    hooks = pb.Hooks(inline=lambda s: f"[{s}]")
    fold = {"title": "f", "blocks": [("h", 4, "g"), ("p", 0, "h"), ("bullet", 0, "i")]}
    html = pb.build([("h", 1, "T"), ("p", 0, "a"), ("quote", 0, "b"), ("num", 1, "c"), ("table", ["d"], [["e"]]),
                     ("fold", 0, fold), ("h", 2, "j"), ("h", 3, "k"), ("h", 4, "l"), ("code", 1, "m")], hooks).body
    assert re.findall(r"\[(\w)\]", html) == list("abcdefghijkl") and "<code>m</code>" in html


def test_a_long_section_folds_its_subsections_and_says_their_length():
    html = built(words=lambda bs: 2000 if bs and bs[0][0] == "h" else 10,
                 reading_time=lambda n: f"{n} words").parts[1]["html"]
    assert '<details class="pk-fold pg-sub" open><summary><h3 id="summary-3">Summary</h3>' in html
    assert '<span class="pg-len">10 words</span>' in html
    assert html.count("<details") == html.count("</details>")


def test_a_bar_column_and_what_follows_a_table_are_the_callers():
    hooks = pb.Hooks(bar_column=lambda h: "Done" if h == "Done*" else None, bar=lambda c: f"[{c}]",
                     after_table=lambda rows: f"<!--{rows.count('<tr')}-->")
    html = pb.build([("h", 1, "T"), ("table", ["Bed", "Done*"], [["A", "50%"]])], hooks).body
    assert '<th scope="col">Bed</th><th scope="col">Done</th>' in html
    assert '<td>A</td><td class="pg-bar">50%[50%]</td>' in html and html.endswith("<!--1-->")


@pytest.mark.parametrize("fold", [True, False])
def test_items_with_a_level_sit_in_one_box_under_the_level_buttons(fold):
    blocks = [("h", 1, "Rules"), ("h", 2, "How to read them"), ("p", 0, "Read me."),
              ("h", 2, "Gates"), ("h", 3, "MUST: lock the gate"), ("p", 0, "x"),
              ("h", 3, "COULD: paint it"), ("p", 0, "y"),
              ("h", 2, "Paths"), ("h", 3, "SHOULD: sweep the path"), ("p", 0, "z")]
    choices = "must = Must, should = Should, could = Could"
    hooks = pb.Hooks(words=(lambda bs: 5000) if fold else None,
                     level=lambda t: t.split(":")[0].lower() if ":" in t else None,
                     level_filter=choices, level_label="Show rules by level")
    html = pb.build(blocks, hooks).body
    box = f'<div class="pg-levels" data-pk-filter="{choices}" data-pk-filter-label="Show rules by level">'
    assert html.count(box) == 1
    assert html.index("Read me.") < html.index(box) < html.index('<h2 id="gates">')
    item = '<details class="pk-fold pg-sub"' if fold else '<div class="pg-item"'
    assert [html.count(f'{item} data-pk-levels="{k}"') for k in ("must", "should", "could")] == [1, 1, 1]
    assert html.count("<div") == html.count("</div>")


def test_levels_do_nothing_until_the_filter_is_given():
    blocks = [("h", 1, "T"), ("h", 2, "A"), ("h", 3, "MUST: x"), ("p", 0, "y")]
    assert pb.build(blocks, pb.Hooks(level=lambda t: "must")).body == pb.build(blocks).body


def test_the_lead_ends_at_a_sentence_or_between_words():
    def lead(text: str) -> str:
        return pb.lead_of([("h", 1, "T"), ("p", 0, text)], lambda s: s)

    assert lead("Short.") == "Short." and pb.lead_of([], str) == ""
    assert lead("A sentence long enough to be counted here, surely. " * 6).endswith("surely.")
    assert lead("word " * 60).endswith("word…") and len(lead("word " * 60)) <= 240


@pytest.mark.parametrize("make", [lambda n: "/* a " * n, lambda n: ".a{b:c}/* d */" * n, lambda n: "{" * n],
                         ids=["comments never closed", "comments", "open braces"])
def test_a_long_stylesheet_does_not_take_the_square_of_its_length(make):
    assert timing.growth(lambda css: pb.sift_css(css, {"a"}), make, 30000) < timing.MOST


def test_a_comment_in_a_stylesheet_that_is_never_closed_runs_to_its_end():
    assert pb.css_rules("/* x */.a{b:c}/*/ y */.d{e:f} /* .g{h:i}") == [(".a", "b:c"), (".d", "e:f")]


def test_only_the_rules_a_page_uses_are_kept_with_their_colours_renamed():
    css = ("/* note */ .a{color:var(--text)} .a .b, .c{fill:var(--x)} .c{color:red} p{margin:0}"
           "@media (max-width:9px){.a{padding:0}.c{padding:1px}} @media print{.c{color:red}}"
           "@font-face{src:none} .a.d{top:0}")
    assert pb.sift_css(css, {"a", "b", "d"}, drop={"d"}, rename={"--text": "--ink"}) == (
        ".a{color:var(--ink)}\n.a .b{fill:var(--x)}\n@media (max-width:9px){\n.a{padding:0}\n}")
    assert pb.classes_on('<p class="a b"><i class="c">') == {"a", "b", "c"}
