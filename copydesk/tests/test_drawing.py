"""The drawing directive: a list of what an inline SVG may hold.

The markup goes into a page as given, so the tests hold both sides: what is
refused, and that a browser reads what is accepted as the check did."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import browser
import pytest

from copydesk import authored as a
from copydesk import pagebuild as pb

HEAD = '<svg role="img" aria-label="x">'

ACCEPTED = {
    "two boxes": ('<svg viewBox="0 0 10 10" role="img" aria-label="Two beds,\n  one path.">\n'
                  '<rect class="bed" x="1" y="1" width="3" height="3"/>\n</svg>'),
    "the ordinary vocabulary": (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9" role="img" '
        "aria-label='Salt &amp; pepper'><title>A &lt;b&gt; title</title><defs><linearGradient id=\"g\">"
        '<stop offset="0" stop-color="#fff"/></linearGradient><marker id="m" refX="1" orient="auto">'
        '<path d="M0 0L1 1z"/></marker><clipPath id="c"><rect width="1" height="1"/></clipPath></defs>'
        '<g transform="translate(1 2)"><circle cx="1" cy="1" r="1" fill="url(#g)" stroke="rgb(0, 0, 0)"/>'
        '<text text-anchor="middle">a &lt; b<tspan dx="1">c</tspan></text></g></svg>'),
    "words in title and desc": f"{HEAD}<title>T</title><desc>Words, and more.</desc><rect/><circle r='1'/></svg>",
    "an empty title and desc": f"{HEAD}<title/><desc></desc><g><title>Bed</title><rect/></g></svg>",
    "links inside the drawing": (
        f'{HEAD}<marker id="m"/><pattern id="g"/><use href="#m"/><line marker-end="url(#m)"/>'
        "<path fill=\"url( '#g' )\"/></svg>"),
}

#: Each passes every other rule, and a browser puts what follows inside the svg.
SWALLOWS = {
    "an open element in desc": f'{HEAD}<desc><rect/></desc><circle r="1"/></svg>',
    "an open element in title": f'{HEAD}<title><path d="M0 0"/></title><circle r="1"/></svg>',
    "one further down": f'{HEAD}<g><desc>Words <use href="#a"/></desc></g><circle r="1"/></svg>',
}


def test_a_drawing_is_one_block_with_its_words():
    blocks = a.parse_authored_doc(f"# T\n\n```drawing\n{ACCEPTED['two boxes']}\n```\n\nAfter.\n")
    assert blocks[1] == ("drawing", 0, {"svg": ACCEPTED["two boxes"], "alt": "Two beds, one path.", "ids": []})
    assert [b[0] for b in blocks] == ["h", "drawing", "p"]


@pytest.mark.parametrize("body", ACCEPTED.values(), ids=list(ACCEPTED))
def test_what_is_accepted_keeps_its_bytes(body):
    assert a.parse_drawing(f"\n{body}\n")["svg"] == body


@pytest.mark.parametrize("body, why", [
    ("<p>not a drawing</p>", "one `<svg>` element"), (f"{HEAD}</svg> and words", "one `<svg>` element"),
    ('<svg aria-label="x"></svg>', 'role="img"'), ('<svg role="img"></svg>', "aria-label"),
    ('<svg role="img" aria-label=" "></svg>', "aria-label"),
    ('<svg role="img" aria-label="x" aria-hidden="true"></svg>', "aria-hidden"),
    ('<svg><g role="img" aria-label="x"><rect/></g></svg>', 'role="img"'),
    (f"{HEAD}</svg></figure><p>outside</p><figure><svg></svg>", "well-formed"),
    (f'<!DOCTYPE svg [<!ENTITY a "b">]>{HEAD}&a;</svg>', "one `<svg>` element")])
def test_a_drawing_is_one_named_svg(body, why):
    with pytest.raises(ValueError, match=f"a `drawing` .*{why}"):
        a.parse_drawing(body)


@pytest.mark.parametrize("inner", [
    # Script, handlers, and other languages.
    "<script>1</script>", "<SCRIPT>1</SCRIPT>", '<rect onclick="1"/>', '<rect ONCLICK="1"/>',
    '<g/onclick="1"><rect/></g>', '<g id="a"onclick="1"><rect/></g>', "<foreignObject/>", "<animate/>",
    '<use href="#m"><set attributeName="href" to="data:text/html,x"/></use>', '<iframe src="https://example.org/"/>',
    "<style>@import url(https://example.org/a.css);</style>", '<rect style="fill:red"/>',
    '<g xmlns="http://www.w3.org/1999/xhtml"/>', '<h:script xmlns:h="http://www.w3.org/1999/xhtml">1</h:script>',
    # Anything from outside the drawing.
    '<a href="https://example.org/">y</a>', "<image xlink:href='https://example.org/a.png'/>",
    '<use href="other.svg#m"/>', '<use xlink:href="data:image/svg+xml,x#m"/>',
    '<rect fill="url(https://example.org/a.svg#b)"/>', "<rect fill=\"URL( '//example.org/a' )\"/>",
    "<rect mask=\"image-set('https://example.org/a.png' 1x)\"/>", '<rect fill="u\\72l(https://example.org/a)"/>',
    # XML beyond elements, attributes and words.
    "<!--><script>1</script>-->", "<!-- words -->", "<![CDATA[<script>]]>", '<?xml-stylesheet href="a.css"?>',
    "<rect/", "<text>a & b</text>", "<text>a&nbsp;b</text>", "<svg></svg>"])
def test_what_is_not_on_the_list_is_refused(inner):
    with pytest.raises(ValueError, match="a `drawing`"):
        a.parse_drawing(f"{HEAD}{inner}</svg>")


def test_an_escape_is_refused_even_where_it_calls_nothing():
    """The case that only the backslash rule refuses: a colour's name, spelt
    with an escape, which no function's name gives away."""
    with pytest.raises(ValueError, match="may load something"):
        a.parse_drawing(f'{HEAD}<rect fill="\\72 ed"/></svg>')
    assert a.parse_drawing(f'{HEAD}<rect fill="red"/></svg>')


@pytest.mark.parametrize("body", SWALLOWS.values(), ids=list(SWALLOWS))
def test_a_title_and_a_desc_hold_words_only(body):
    ET.fromstring(body)              # well-formed, so only this rule is in play
    with pytest.raises(ValueError, match="which holds words only"):
        a.parse_drawing(body)


def test_a_drawing_lists_the_ids_it_declares_and_gives_each_once():
    assert a.parse_drawing(ACCEPTED["the ordinary vocabulary"])["ids"] == ["g", "m", "c"]
    with pytest.raises(ValueError, match="gives the id `bed` to two elements"):
        a.parse_drawing(f'{HEAD}<g id="bed"><rect id="bed"/></g></svg>')


@pytest.mark.parametrize("body", [
    '<svg role="img" aria-label="x" transform="scale(400)"><rect/></svg>',
    '<svg role="img" aria-label="x" overflow="visible"><rect width="9999" height="9999"/></svg>',
    f'{HEAD}<g overflow="visible"><rect/></g></svg>', f'{HEAD}<rect class="bed pk-watermark"/></svg>',
    '<svg class="pk-mark" role="img" aria-label="x"/>'.replace("/>", "></svg>"), f'{HEAD}<g class="pk"/></svg>',
    f'{HEAD}<g class="\tpg-item"/></svg>', f'{HEAD}<g class="bed toolbar"/></svg>'])
def test_a_drawing_may_not_reach_outside_its_own_box(body):
    with pytest.raises(ValueError, match="may not carry"):
        a.parse_drawing(body)


def test_a_class_of_the_drawings_own_is_kept():
    assert a.parse_drawing(f'{HEAD}<g class="bed pkg pgx my-pk-bed toolbars my-toolbar"/></svg>')


@pytest.mark.parametrize("inner", ['<use href="#other"/>', '<rect fill="url(#other)"/>',
                                   '<g marker-end="url(#other)"><path/></g>', '<g id="a"><use xlink:href="#b"/></g>'])
def test_a_drawing_points_only_at_what_it_holds(inner):
    """Another drawing's id would be copied past the count made for either."""
    with pytest.raises(ValueError, match="points at the id `(other|b)`, which nothing in it has"):
        a.parse_drawing(f"{HEAD}{inner}</svg>")


def marked(shape: str, group: str = "", pieces: int = 40) -> str:
    return (f'{HEAD}<marker id="m">{"<path/>" * pieces}</marker><g {group}>{shape}</g></svg>')


@pytest.mark.parametrize("shape", [
    '<polyline marker-mid="url(#m)" points="{}"/>', '<path marker-mid="url(#m)" d="M0 0L{}"/>',
    '<path marker-mid="url(#m)" d="M0 0{}"/>'])
def test_a_marker_is_counted_once_for_each_point_that_carries_it(shape):
    def made(points: int) -> str:
        return marked(shape.format(("h1" if "0{}" in shape else " 1,2") * points))

    assert a.parse_drawing(made(100))
    with pytest.raises(ValueError, match="is the most it may"):
        a.parse_drawing(made(300))
    # Set on a group it reaches the shapes inside; at a shape's end it is one more copy.
    grouped = marked(f'<polyline points="{"1,2 " * 300}"/>', 'marker-mid="url(#m)"')
    with pytest.raises(ValueError, match="is the most it may"):
        a.parse_drawing(grouped)
    assert a.parse_drawing(marked(f'<polyline marker-end="url(#m)" points="{"1,2 " * 300}"/>'))


def doubling(levels: int, group: str, ask: str) -> str:
    """A drawing in which each level asks for the one before it twice."""
    each = "".join(f'<{group} id="a{i}">{ask.format(i - 1) * 2}</{group}>' for i in range(1, levels + 1))
    return f'{HEAD}<defs><{group} id="a0"><rect/></{group}>{each}</defs>{ask.format(levels)}</svg>'


@pytest.mark.parametrize("group, ask", [
    ("g", '<use href="#a{0}"/>'), ("g", '<use xlink:href="#a{0}"/>'), ("mask", '<rect mask="url(#a{0})"/>'),
    ("pattern", "<rect fill=\"url( '#a{0}' )\"/>")])
def test_copies_of_copies_are_counted_as_often_as_they_would_be_drawn(group, ask):
    assert a.parse_drawing(doubling(6, group, ask))
    with pytest.raises(ValueError, match=r"comes to [\d,]+ elements .* 10,000 is the most"):
        a.parse_drawing(doubling(18, group, ask))
    with pytest.raises(ValueError, match="10,000 is the most"):
        a.parse_drawing(doubling(400, group, ask))


def test_a_drawing_that_asks_for_itself_is_refused():
    for body in ('<g id="a"><use href="#a"/></g>',
                 '<g id="a"><use href="#b"/></g><g id="b"><g id="c"><use href="#a"/></g></g>'):
        with pytest.raises(ValueError, match="draws itself"):
            a.parse_drawing(f"{HEAD}{body}</svg>")


def test_a_drawing_may_use_one_piece_many_times_and_nest_deep():
    many = '<use href="#tree"/>' * 500
    assert a.parse_drawing(f'{HEAD}<g id="tree"><path/><path/></g>{many}</svg>')
    chain = "".join(f'<g id="a{i}"><use href="#a{i + 1}"/></g>' for i in range(3000)) + '<g id="a3000"/>'
    assert a.parse_drawing(f"{HEAD}{'<g>' * 2000}{'</g>' * 2000}</svg>")
    with pytest.raises(ValueError, match="is the most it may"):
        a.parse_drawing(f"{HEAD}{chain}</svg>")


def drawn(colour: str, fill: str, more: str = "", root: str = "") -> str:
    return (f'<svg role="img" aria-label="A {colour} bed" viewBox="0 0 100 100" width="200" height="200"{root}>'
            f'<defs><linearGradient id="{fill}"><stop offset="0" stop-color="{colour}"/></linearGradient></defs>'
            f'<rect class="box" x="10" y="10" width="80" height="80" fill="url(#{fill})"/>{more}</svg>')


def page_of(*drawings: str) -> str:
    """The season's page as a page maker would put it together, a part to a section."""
    text = "# Season\n" + "".join(f"\n# Part {n}\n\n## Bed {n}\n\n```drawing\n{d}\n```\n"
                                  for n, d in enumerate(drawings, 1))
    parts = pb.build(a.parse_authored_doc(text)).parts
    return "<!DOCTYPE html><body>" + "".join(f'<section id="{p["id"]}">{p["html"]}</section>' for p in parts)


def test_a_browser_shows_two_drawings_and_their_headings_as_they_were_drawn():
    """Each box is painted, each heading is on top of its own place, and each
    part's id leads to the part. The same page is asked about with each fault put
    in by hand, past the check, so a test that could not see one would fail."""
    if not browser.installed():
        pytest.skip("no Chromium or Chrome is installed, so no browser was asked")
    good = page_of(drawn("red", "one"), drawn("blue", "two"))
    shared = good.replace('"two"', '"one"').replace("#two", "#one")
    named = good.replace('id="one"', 'id="part-2"').replace("#one", "#part-2")
    big = '<rect x="-900" y="-900" width="9999" height="9999"/>'
    over = good.replace("</svg>", f"{big}</svg>", 1).replace("<svg ", '<svg overflow="visible" ', 1)
    seen = browser.look([good, shared, named, over])
    # PageKit's stylesheet as well, and a class of its own put in past the check.
    kit = f"<style>{browser.pagekit_file('base.css')}{browser.pagekit_file('kit.css')}</style>"
    styled = good.replace("<body>", f'<body class="pk-prose">{kit}')
    worn = styled.replace("<svg ", '<svg class="pk-em-filled" ', 1)
    worn = worn.replace('width="200" height="200"', 'width="9999" height="9999"', 1)
    worn = worn.replace('x="10" y="10" width="80"', 'width="100"', 1)
    if isinstance(seen, str):
        pytest.skip(f"the installed browser gave no answer ({seen}), so nothing was checked in one")
    assert seen[0] == [[True, True, True]] * 2
    assert seen[1][1][0] is False, "the second box takes its fill from a drawing that is not shown"
    assert seen[2][1][2] is False, "the second part's id leads into the first part's drawing"
    assert seen[3][0][1] is False, "the drawing covers its heading"
    if len(kit) < 99:
        pytest.skip("PageKit is not beside this package, so its stylesheet was not tried")
    seen = browser.look([styled, worn])
    assert not isinstance(seen, str), seen
    assert seen[0] == [[True, True, True]] * 2
    assert seen[1][0][1] is False, "the class puts the drawing over its heading"


def test_a_browser_reads_every_accepted_drawing_as_the_check_did():
    """What follows a drawing stays outside it. The drawings refused for
    swallowing it are asked about too, so a test that could not see the fault
    would fail here."""
    if not browser.installed():
        pytest.skip("no Chromium or Chrome is installed, so no browser was asked")
    drawings = [*ACCEPTED.values(), *SWALLOWS.values()]
    read = browser.after_each(drawings)
    if isinstance(read, str):
        pytest.skip(f"the installed browser gave no answer ({read}), so nothing was checked in one")
    for (name, body), (outside, inside) in zip(ACCEPTED.items(), read, strict=False):
        assert outside, name
        assert inside == len(list(ET.fromstring(body).iter())) - 1, name
    assert [outside for outside, _ in read[len(ACCEPTED):]] == [False] * len(SWALLOWS)
