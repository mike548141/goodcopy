"""The Markdown reader: what each construct becomes, and what is refused.

Every example is invented: a community garden's papers."""

from __future__ import annotations

import tracemalloc

import pytest
import timing

from copydesk import authored as a

TABLE = "| Plot | Picked |\n|---|---|\n| North | 12 |\n"


def kinds(text: str, **kw) -> list[str]:
    return [b[0] for b in a.parse_authored_doc(text, **kw)]


# ── the plain constructs ─────────────────────────────────────────────────────

def test_a_wrapped_paragraph_is_one_paragraph():
    assert a.parse_authored_doc("The beds were dug\nin early spring,\nby hand.\n") == [
        ("p", 0, "The beds were dug in early spring, by hand.")]


def test_lists_quotations_rules_and_headings():
    text = ("# Season\n\n- one\n  and more\n* two\n\n1. first\n2. second\n\n> said\n> aloud\n\n---\n"
            "####### Deep\n#\n")
    assert a.parse_authored_doc(text) == [
        ("h", 1, "Season"), ("bullet", 0, "one and more"), ("bullet", 0, "two"), ("num", 1, "first"),
        ("num", 2, "second"), ("quote", 0, "said aloud"), ("h", 6, "Deep")]


def test_a_table_keeps_its_header_and_loses_its_separator():
    assert a.parse_authored_doc("Before.\n" + TABLE + "After.\n") == [
        ("p", 0, "Before."), ("table", ["Plot", "Picked"], [["North", "12"]]), ("p", 0, "After.")]


def test_a_sentence_with_a_pipe_in_it_is_not_a_table():
    assert kinds("Run the list | sort command.\n") == ["p"]
    assert a.is_table_row("| a |") and not a.is_table_row("|")


def test_an_empty_quotation_line_before_a_table_leaves_nothing_behind():
    assert kinds(">\n|---|---|\nWords.\n") == ["p"]


def test_a_code_block_is_its_own_text_line_by_line():
    text = "```python\nx = 1  # not a heading\n\n- not a list\n```\n"
    assert a.parse_authored_doc(text) == [
        ("code", 1, "x = 1  # not a heading"), ("code", 1, ""), ("code", 1, "- not a list")]


def test_a_code_block_left_open_keeps_its_lines():
    assert a.parse_authored_doc("# T\n\n```\none\ntwo\n")[1:] == [
        ("code", 1, "one"), ("code", 1, "two"), ("code", 1, "")]


def test_a_code_line_says_which_block_of_the_document_it_is_in():
    text = "```\na\nb\n```\n```\nc\n```\n\nWords.\n\n```\nd\n```\n"
    assert [b[1] for b in a.parse_authored_doc(text) if b[0] == "code"] == [1, 1, 2, 3]
    # A caller's reader that hands on a code block of its own does not start again.
    fences = {**a.FENCES, "shown": lambda body, parse: parse(f"```\n{body}\n```")}
    blocks = a.parse_authored_doc("```\na\n```\n\n```shown\nb\n```\n\n```\nc\n```\n", fences)
    assert (blocks[0][1], blocks[1][2], blocks[2][1]) == (1, [("code", 2, "b")], 3)


def test_a_numbered_item_keeps_the_number_its_author_gave_it():
    text = "3. third\n\nA note.\n\n4. fourth\n   and more\n12. twelfth\n" + "9" * 5000 + ". far\n"
    assert [b[1] for b in a.parse_authored_doc(text) if b[0] == "num"] == [3, 4, 12, 999999999]


def test_only_the_row_under_the_header_is_a_separator():
    [(_, head, rows)] = a.parse_authored_doc("| Plot | Picked |\n|---|---|\n| North | 12 |\n| - | - |\n| --- | --- |\n")
    assert (head, rows) == (["Plot", "Picked"], [["North", "12"], ["-", "-"], ["---", "---"]])


def test_a_byte_order_mark_is_no_part_of_the_text():
    assert a.parse_authored_doc("\ufeff# T\n") == [("h", 1, "T")]
    assert kinds("\ufeff```fold\ntitle: More\n\nWords.\n```\n") == ["fold"]


@pytest.mark.parametrize("text, blocks", [
    ("- a\n  - b", [("bullet", 0, "a"), ("bullet", 0, "b")]), ("+ a", [("p", 0, "+ a")]), ("1) a", [("p", 0, "1) a")]),
    ("***", [("p", 0, "***")]), ("Words\n===", [("p", 0, "Words ===")]), ("Words\n---", [("p", 0, "Words")]),
    ("#42 is done", [("h", 1, "42 is done")]), ("~~~\nx\n~~~", [("p", 0, "~~~ x ~~~")]),
    ("```\na\n```python\nb", [("code", 1, "a"), ("p", 0, "b")]), ("> a\n>\n> b", [("quote", 0, "a b")]),
    ("| `a | b` |\n|---|", [("table", ["`a", "b`"], [])]), ("| a \\| b |", [("table", ["a \\", "b"], [])]),
    ("```make``` builds it.\nMore.\n\nAfter.", [("p", 0, "```make``` builds it. More."), ("p", 0, "After.")]),
    ("````<!-- x -->```` is how.\nMore.", [("p", 0, "````<!-- x -->```` is how. More.")]),
    ("```<!-- x``` is how.\n\nEnd it with `-->`.", [("p", 0, "```<!-- x``` is how."), ("p", 0, "End it with `-->`.")]),
    ("```py <!-- a note\nover `x` lines -->\na\n```", [("code", 1, "a")]),
    ("```py <!-- see `x` -->\na\n```x``` y\nb", [("code", 1, "a"), ("p", 0, "b")]),
    ("Words\n[x]: u\n[x]: v\n[a][x]", [("p", 0, "Words [a](v)")]),
    ("<b>x</b>", [("p", 0, "<b>x</b>")]), ("\\*x\\* _y_", [("p", 0, "\\*x\\* _y_")])])
def test_where_it_differs_from_other_markdown_the_readme_is_right(text, blocks):
    assert a.parse_authored_doc(text) == blocks


# ── comments ─────────────────────────────────────────────────────────────────

def test_a_comment_never_reaches_the_reader():
    assert a.parse_authored_doc("# T\n\n<!-- a note\nto self -->\nWords.<!-- x -->\n") == [
        ("h", 1, "T"), ("p", 0, "Words.")]


@pytest.mark.parametrize("text", [
    "<!-- outer <!-- inner --> still outer -->\n", "<!-- never closed\n", "a stray --> mark\n",
    "```fold\ntitle: x\n\na stray -->\n```\n", "``<!-- x -->`py\nWords.\n",
    "a stray <!<!-- x -->-- one\n", "stray -<!-- x -->-> one\n",
    "stray <<!-- x -->!<!-- y -->-- one\n"])
def test_a_comment_that_did_not_close_where_it_seemed_to_is_refused_with_its_line(text):
    line = 3 + text.count("\n", 0, text.index("stray") if "stray" in text else 0)
    with pytest.raises(ValueError, match=f"comment did not close .* on line {line}, "):
        a.parse_authored_doc(f"# T\n\n{text}")


@pytest.mark.parametrize("text, blocks", [
    ("Write `<!--` to open one and `-->` to close it.", [("p", 0, "Write `<!--` to open one and `-->` to close it.")]),
    ("Write ``a ` <!-- b -->`` so.<!-- gone -->", [("p", 0, "Write ``a ` <!-- b -->`` so.")]),
    ("```html\n<p>hi</p> <!-- a note -->\n```", [("code", 1, "<p>hi</p> <!-- a note -->")]),
    ("```\nwhile (n --> 0) {}\n```", [("code", 1, "while (n --> 0) {}")]),
    ("```\n<!-- opened\n```\nWords.", [("code", 1, "<!-- opened"), ("p", 0, "Words.")]),
    ("One ` mark. <!-- a note -->", [("p", 0, "One ` mark.")]),
    ("Words <!-- one --> and <!-- two\nlines --> more.", [("p", 0, "Words  and  more.")]),
    ("A `span that\nwraps` here. <!-- a note -->", [("p", 0, "A `span that wraps` here.")]),
    ("Run `make`. <!-- or `make\ncheck` --> Then look.", [("p", 0, "Run `make`.  Then look.")])])
def test_a_comment_shown_as_code_is_that_codes_text(text, blocks):
    assert a.parse_authored_doc(text + "\n") == blocks


LATER = "\n\n" + "```fold\ntitle: M\n\nWords.\n```\n\nA paragraph.\n\nClose with `-->` at last."


@pytest.mark.parametrize("text, line", [
    ("A wrapped `<!-- one\ntwo -->` span.", 3), ("Write `<!-- to\nopen` one." + LATER, 3),
    ("Write `<!-- to\nopen` one.\n\nWords between. <!-- a note -->", 3), ("One ` mark. <!-- a note\nover lines -->", 3),
    # The mark further on in the span than its first line.
    ("Open one with `the mark\n<!-- and` close it later." + LATER, 4), ("Use `a\nb\nc <!-- and` so." + LATER, 5),
    ("- Use `a\n  <!-- and` so." + LATER, 4), ("> Use `a\n> <!-- and` so." + LATER, 4),
    ("Use ``a\n<!-- and`` so." + LATER, 4),
    ("Use `a <!-- x --> b\nc <!-- and` so." + LATER, 4), ("Use `a <!-- x --> c\n<!-- and` so." + LATER, 4),
    # One that ends on its line, in the span or across either end of it.
    ("Use `a\n<!-- b -->` so.", 4), ("Use `a <!-- b --> c\nd` so.", 3), ("Use `a\n<!-- b --> c\nd` so.", 4),
    ("Use `the\n<!-- x` and --> here.", 4),
    # An opening mark typed as it is, and the end it finds is one that is shown.
    ("Words <!-- open." + LATER, 3), ("Words <!-- open.\n\nClose with `a\n--> b` at last.", 3),
    ("Words <!-- open.\n\nClose `a --> b\nc` at last.", 3), ("Words <!-- a ` b\nand `-->` at last.", 3),
    # A note, and a line that reads the same way as the one above.
    ("Words. <!-- see `make\ncheck` for it --> And `code`.", 3)])
def test_a_comments_mark_shown_in_a_code_span_is_refused_with_its_line(text, line):
    """It would be taken for a real one, and the words up to the next end with it."""
    with pytest.raises(ValueError, match=f"an HTML comment begins on line {line} and a backtick"):
        a.parse_authored_doc(f"# T\n\n{text}\n")


@pytest.mark.parametrize("text, kept", [
    ("A `span that\nwraps` here.\n<!-- a note\nover lines -->", ["A `span that wraps` here."]),
    ("One ` mark.\n\nNext. <!-- a\nnote -->", ["One ` mark.", "Next."]), ("- a ` b\n- c <!-- d\ne -->", ["a ` b", "c"]),
    ("# A ` mark\n<!-- a\nnote -->\nWords.", ["A ` mark", "Words."]), ("1. a ` b\n2. c <!-- d\ne -->", ["a ` b", "c"]),
    ("a ` b\n---\nc <!-- d\ne -->", ["a ` b", "c"]), ("a ` b\n> c <!-- d\ne -->", ["a ` b", "c"]),
    ("a ` b\n<!-- x --># C <!-- d\ne -->", ["a ` b", "C"]),
    ("One ` mark.\nMore. <!-- a note -->", ["One ` mark. More."]),
    ("Use `a <!-- a note -->\nb` so.", ["Use `a b` so."]), ("Use `a\nb <!-- a note -->\nc` so.", ["Use `a b c` so."]),
    ("<!-- a lone ` here\nover lines -->\nUse `code` here.", ["Use `code` here."]),
    ("Words. <!-- see `make\ncheck` for it --> And more.", ["Words.  And more."])])
def test_a_note_beside_code_that_is_closed_is_taken_out(text, kept):
    assert [b[2] for b in a.parse_authored_doc(text + "\n")] == kept
    assert a.parse_authored_doc("| a ` | b |\n| c | d | <!-- x\ny -->\n") == [("table", ["a `", "b"], [["c", "d"]])]


def test_a_reference_link_in_a_code_span_that_wraps_is_that_codes_text():
    text = "Write `[w][0] and\nmore [w][0]` for [this][0].\n\n[0]: https://example.org/z\n"
    assert a.parse_authored_doc(text) == [
        ("p", 0, "Write `[w][0] and more [w][0]` for [this](https://example.org/z).")]


@pytest.mark.parametrize("opens, closes", [
    ("```", "<!-- c -->```"), ("```", "  <!-- c --> <!-- d -->  ``` <!-- e -->"), ("```", "``` <!-- c -->"),
    ("<!-- c -->```", "```"), (" <!-- c --> ``` <!-- d -->", "<!-- e --> ```"), ("<!-- over\nlines -->```", "```")])
@pytest.mark.parametrize("name, body, block", [
    ("", "code <!-- shown -->", ("code", 1, "code <!-- shown -->")),
    ("fold", "title: T\n\nIn.", ("fold", 0, {"title": "T", "blocks": [("p", 0, "In.")]}))])
def test_a_comment_before_or_after_a_fences_marks_changes_nothing(opens, closes, name, body, block):
    text = f"{opens.replace('```', '```' + name)}\n{body}\n{closes}\nAfter.\n"
    assert a.parse_authored_doc(text) == [block, ("p", 0, "After.")]


def test_a_directives_body_loses_its_comments():
    [fold] = a.parse_authored_doc("```fold\ntitle: x <!-- y -->\n\nIn. <!-- z -->`<!-- shown -->`\n```\n")
    assert fold[2] == {"title": "x", "blocks": [("p", 0, "In. `<!-- shown -->`")]}


def test_the_two_text_passes_are_there_for_a_caller_who_wants_one():
    assert a.strip_comments("a<!-- b\nc -->d\n```\n<!-- e -->\n```") == "ad\n```\n<!-- e -->\n```"
    text = "[a][x] `[b][x]` <!-- [c][x] -->\n\n[x]: https://example.org/x\n"
    assert a.resolve_reference_links(text).startswith("[a](https://example.org/x) `[b][x]` <!-- [c](")


# ── inline markup ────────────────────────────────────────────────────────────

def test_markup_nests_and_code_is_literal():
    assert a.runs("**a `token` in *it* now**") == [
        ("a ", True, False), ("token", True, False), (" in ", True, False), ("it", True, True), (" now", True, False)]
    assert a.runs("`**as typed**`") == [("**as typed**", False, False)]
    assert a.plain("**Must** see `x` in *June*") == "Must see x in June"


def test_a_web_link_prints_its_address_and_another_keeps_its_words():
    assert a.runs("see [the notes](https://example.org/n) and [here](notes.md)") == [
        ("see ", False, False), ("the notes", False, False), (" (https://example.org/n)", False, False),
        (" and ", False, False), ("here", False, False)]


def test_a_links_title_is_no_part_of_its_address():
    assert a.runs('[notes](https://example.org/n "Our notes")', links=True) == [
        ("notes", False, False, "https://example.org/n")]


def test_a_link_can_be_kept_for_a_writer_that_makes_it_clickable():
    assert a.runs("**[notes](https://example.org/n)** [x](y.md)", links=True) == [
        ("notes", True, False, "https://example.org/n"), (" ", False, False, None),
        ("x", False, False, None)]


# ── reference links ──────────────────────────────────────────────────────────

def test_a_reference_link_becomes_an_inline_one_and_its_definition_goes():
    text = ("See [the planting\nguide][guide] and [Rainfall][].\n\n"
            '[Guide]: https://example.org/g "Planting"\n'
            "[rainfall]: <https://example.org/r> <!-- a note -->\n[unused]: https://example.org/u\n")
    assert a.parse_authored_doc(text) == [
        ("p", 0, "See [the planting guide](https://example.org/g) and [Rainfall](https://example.org/r).")]


def test_a_reference_link_in_code_is_that_codes_text():
    text = "```\nv = d[key][0]\n```\n\nWrite `[words][0]` for [this][0].\n\n[0]: https://example.org/z\n"
    assert a.parse_authored_doc(text) == [
        ("code", 1, "v = d[key][0]"), ("p", 0, "Write `[words][0]` for [this](https://example.org/z).")]


@pytest.mark.parametrize("text, now", [
    ("[a [b][x]", "[a [b](u)"), ("a][x][x]", "a][x](u)"), ("[][x]", "[][x]"), ("[a\n- b][x]", "[a\n- b][x]"),
    ("[a\n\nb][x]", "[a\n\nb][x]"), ("[a] [b][x]", "[a] [b](u)"), ("[a[\nb][x]", "[a[ b](u)"),
    ("[one][x][two][x]", "[one](u)[two](u)"), ("[x][]\n[X][]", "[x](u)\n[X](u)")])
def test_where_a_reference_links_words_begin(text, now):
    assert a.resolve_reference_links(f"{text}\n\n[x]: u") == f"{now}\n"


def test_a_label_nobody_defined_is_left_for_its_author_to_see():
    text = "See [the guide][gudie].\n\n[guide]: https://example.org/g\n"
    assert a.parse_authored_doc(text) == [("p", 0, "See [the guide][gudie].")]


def test_a_definition_inside_a_fence_is_that_fences_text():
    assert a.parse_authored_doc("```\n[a]: https://example.org/a\n```\n") == [
        ("code", 1, "[a]: https://example.org/a")]


# ── bars ─────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("cell, share", [
    ("62%", 0.62), ("**90%** of beds", 0.9), ("3/4", 0.75), ("12 of 1,200", 0.01), ("5 out of 10", 0.5),
    ("1 of 4 (30%)", 0.3), ("0%", 0.0), ("62,5 %", 0.625), ("62.5%", 0.625), ("beds,40%", 0.4),
    ("", None), ("not measured", None), ("140%", None), ("1,200%", None), ("9 of 7", None), ("1 of 0", None),
    ("28/02/2031", None), ("3/4/2031", None), ("FY30/31", None), (", of ,", None)])
def test_a_bar_is_the_share_the_cell_states_or_nothing(cell, share):
    assert a.bar_share(cell) == (None if share is None else pytest.approx(share))


def test_the_bar_marker_is_read_and_taken_off():
    assert a.wants_bar("Watered {bar}") and not a.wants_bar("Watered")
    assert a.strip_bar("Watered {bar}") == "Watered"


# ── folds and registers ──────────────────────────────────────────────────────

FOLD = "```fold\ntitle: How we counted\n\n#### By hand\n\nTwice.\n\n- one\n\n" + TABLE + "```\n"
REGISTER = "```register\nsheet: Plots\ntitle: Every plot\n\n" + TABLE + "```\n"


def test_a_fold_holds_a_title_and_blocks():
    [block] = a.parse_authored_doc(FOLD)
    assert block[:2] == ("fold", 0) and block[2]["title"] == "How we counted"
    assert [b[0] for b in block[2]["blocks"]] == ["h", "p", "bullet", "table"]


@pytest.mark.parametrize("body, why", [
    ("no title", "title:"), ("title:\n\nWords.", "is empty"), ("title: x", "nothing inside"),
    ("title: x\n\n## A section", "not a section")])
def test_a_fold_that_could_not_be_opened_or_is_a_section_is_refused(body, why):
    with pytest.raises(ValueError, match=why):
        a.parse_authored_doc(f"```fold\n{body}\n```\n")


def test_a_fold_read_directly_refuses_anything_but_prose_and_tables():
    with pytest.raises(ValueError, match="holds a register: a fold takes prose and tables only"):
        a.parse_fold(f"title: x\n\n{REGISTER}")


def test_a_register_holds_one_table_and_says_where_its_rows_are():
    [(kind, _, reg)] = a.parse_authored_doc(REGISTER)
    assert kind == "register"
    assert reg == {"sheet": "Plots", "title": "Every plot", "headers": ["Plot", "Picked"],
                   "rows": [["North", "12"]]}
    assert a.register_pointer(reg, "The season's figures") == (
        "**Every plot**: 1 rows, in the workbook *The season's figures*, on the sheet *Plots*.")
    assert a.register_pointer(reg, "W", "{sheet}/{rows}") == "Plots/1"
    with pytest.raises(ValueError, match="no workbook to point at"):
        a.register_pointer(reg, " ")


@pytest.mark.parametrize("body, why", [
    (f"title: t\n\n{TABLE}", "sheet:"), (f"sheet: {'x' * 32}\ntitle: t\n\n{TABLE}", "Excel accepts"),
    (f"sheet: a/b\ntitle: t\n\n{TABLE}", "Excel accepts"), (f"sheet: s\n\n{TABLE}", "no `title:`"),
    (f"sheet: s\ntitle: t\n\nWords.\n\n{TABLE}", "exactly one table"),
    (f"sheet: s\ntitle: t\n\n{TABLE}\n{TABLE}", "exactly one table"),
    ("sheet: s\ntitle: t", "it holds nothing"), ("sheet: s\ntitle: t\n\n| A |\n|---|", "no rows")])
def test_a_register_that_is_not_one_named_table_is_refused(body, why):
    with pytest.raises(ValueError, match=why):
        a.parse_authored_doc(f"```register\n{body}\n```\n")


def test_unfolding_gives_paper_everything_it_can_print():
    drawing = ("drawing", 0, {"svg": "<svg/>", "alt": "Two beds."})
    blocks = [("h", 2, "Plots"), *a.parse_authored_doc(FOLD + "\n" + REGISTER), drawing]
    flat = a.unfold(blocks, "Figures")
    assert [b[0] for b in flat] == ["h", "h", "h", "p", "bullet", "table", "p", "p"]
    assert flat[1] == ("h", 3, "How we counted") and "*Figures*" in flat[6][2]
    assert flat[7] == ("p", 0, "Two beds.")
    assert a.unfold(blocks, "Figures", keep={"drawing"})[-1] == drawing


# ── the fence table ──────────────────────────────────────────────────────────

def test_a_callers_directive_is_read_by_its_own_reader_with_the_same_table():
    def aside(body: str, parse) -> dict:
        return {"blocks": parse(body)}

    fences = {**a.FENCES, "aside": aside}
    [(kind, _, payload)] = a.parse_authored_doc("``` Aside\nWords.\n```\n", fences)
    assert (kind, payload) == ("aside", {"blocks": [("p", 0, "Words.")]})
    # Without its reader it is code, and nothing can say so.
    assert kinds("```aside\nWords.\n```\n") == ["code"]


@pytest.mark.parametrize("entry, why", [
    ({"Chart": print}, "lower case"), ({"": print}, "lower case"), ({"two words": print}, "lower case"),
    ({"table": print}, "already a kind of block"), ({"chart": None}, "not a function")])
def test_a_fence_table_that_could_not_work_is_refused(entry, why):
    with pytest.raises(ValueError, match=why):
        a.parse_authored_doc("# T\n", {**a.FENCES, **entry})


def test_a_reader_that_returns_nothing_is_refused_with_its_line():
    with pytest.raises(ValueError, match="`chart` fence opened on line 3 returned nothing"):
        a.parse_authored_doc("# T\n\n```chart\nx\n```\n", {**a.FENCES, "chart": lambda body, parse: None})


# ── a directive that would be lost ───────────────────────────────────────────

SVG = '<svg role="img" aria-label="x"></svg>'
INNER = {"fold": "title: More\n\nWords.", "register": f"sheet: S\ntitle: T\n\n{TABLE}", "drawing": SVG,
         "python": "x = 1"}


@pytest.mark.parametrize("name", ["fold", "register", "drawing"])
def test_a_directive_left_open_is_refused_with_its_line(name):
    """The line is the author's own: a comment and a link definition stand
    above it, and the comment shows the same fence."""
    text = (f"# T\n\n<!-- a note\n```{name}\nover lines -->\n\n[a]: https://example.org/\n\n"
            f"```{name}\n{INNER[name]}\n\nThe rest of the document.\n")
    with pytest.raises(ValueError, match=f"the `{name}` fence opened on line 9 is never closed"):
        a.parse_authored_doc(text)


@pytest.mark.parametrize("name", INNER)
def test_a_fence_inside_a_directive_is_refused_with_both_lines(name):
    text = f"# T\n\n```fold\ntitle: More\n\nWords.\n\n```{name}\n{INNER[name]}\n```\n\nAfter.\n```\n"
    with pytest.raises(ValueError, match=f"a `{name}` fence opens on line 8, inside the `fold` "
                                         "fence opened on line 3"):
        a.parse_authored_doc(text)


def test_a_directive_opened_inside_an_open_code_block_is_refused():
    with pytest.raises(ValueError, match="a `fold` fence opens on line 6, inside the code block "
                                         "opened on line 3"):
        a.parse_authored_doc("# T\n\n```python\nx = 1\n\n```fold\ntitle: M\n\nW.\n```\n")


@pytest.mark.parametrize("opener", ["```fold more words", "````fold", "```{.fold}", "```{fold}", "```fold:",
                                    "```my fold", "```a {.fold} b", "``fold", "`` Fold",
                                    "~~~fold", "~~~ Fold", "~~~~{.fold}", "```` register"])
def test_a_fence_that_nearly_names_a_directive_is_refused(opener):
    with pytest.raises(ValueError, match="the fence on line 3, .* on its own"):
        a.parse_authored_doc(f"# T\n\n{opener}\ntitle: M\n\nWords.\n```\n")


@pytest.mark.parametrize("name, meant", [
    ("folds", "fold"), ("fol", "fold"), ("flod", "fold"), ("fo1d", "fold"), ("f\u043eld", "fold"), ("old", "fold"),
    ("registers", "register"), ("regsiter", "register"), ("Drawings", "drawing")])
def test_a_name_one_letter_from_a_directives_is_refused(name, meant):
    with pytest.raises(ValueError, match=f"fence on line 3, .* is one letter from the `{meant}` directive"):
        a.parse_authored_doc(f"# T\n\n```{name}\ntitle: M\n\nWords.\n```\n")


def test_a_short_directives_name_is_not_guessed_at():
    fences = {**a.FENCES, "map": lambda body, parse: body}
    assert kinds("```maps\nx\n```\n", fences=fences) == ["code"]


@pytest.mark.parametrize("line, sign", [
    ("\u200b```fold", "200B"), ("\ufe0f```fold", "FE0F"), ("\u3164```fold", "3164"), ("\x07```fold", "0007"),
    ("\u2800```my fold", "2800"), ("`\u034f``fold", "034F"), ("```\u200bfolds", "200B"), ("\u200b```flod", "200B"),
    ("\U00016fe4```fold", "16FE4"), ("```fo\U0001d159ld", "1D159"), ("\u2065```fold", "2065"),
    ("\ufff0```fold", "FFF0"), ("\U000e0002```fold", "E0002"),
    ("\u2060``` fold", "2060"), ("```fo\u00adld", "00AD"), ("\u200e~~~fold", "200E")])
def test_a_directive_behind_a_character_nobody_can_see_is_refused(line, sign):
    with pytest.raises(ValueError, match=rf"fence on line 3, .*cannot be seen \(U\+{sign}\).*`fold`"):
        a.parse_authored_doc(f"# T\n\n{line}\ntitle: M\n\nWords.\n```\n")


@pytest.mark.parametrize("line", ["Note: ```fold", "a) ```fold", "\u2022 ```fold", "- [ ] ```fold"])
def test_a_fence_with_anything_else_before_it_is_text_as_the_readme_says(line):
    assert "fold" not in kinds(f"{line}\ntitle: M\n")


@pytest.mark.parametrize("opener, read_as", [
    ("```", "code"), ("``` ", "code"), ("```fold-1", "code"), ("```my folds", "code"), ("``fold``", "p"),
    ("```{#fold}", "code"), ("```{=fold}", "code"), ("```(fold)", "code"),
    ("``folds", "p"), ("```scaffold", "code"), ("```python title=fold", "code"),
    ("```Fold", "fold"), ("``` fold", "fold"), ("~~~", "p"), ("~~~text", "p")])
def test_what_every_other_opener_is_read_as(opener, read_as):
    close = "" if read_as == "p" else "```\n"
    blocks = a.parse_authored_doc(f"{opener}\ntitle: M\n\nWords.\n{close}")
    assert {b[0] for b in blocks} == {read_as}


def test_a_longer_run_of_backticks_still_closes_a_directive():
    assert kinds("```fold\ntitle: M\n\nWords.\n````\n\nAfter.\n") == ["fold", "p"]


# After a marker the fence is part of an item or a quotation. Nothing else says so.

@pytest.mark.parametrize("marker", ["> ", ">", "- ", "* ", "+ ", "1. ", "12) ", "> - ", "- > ", "  - "])
@pytest.mark.parametrize("opener", ["```fold", "~~~ fold", "```fold more", "```folds", "\u200b```fold"])
def test_a_directive_opened_after_a_list_or_quotation_marker_is_refused(marker, opener):
    text = f"# T\n\nWords.\n\n{marker}{opener}\n  title: More\n\n  Words.\n  ```\n\nAfter.\n"
    with pytest.raises(ValueError, match="a `fold` fence opens after a list or quotation marker on line 5"):
        a.parse_authored_doc(text)


@pytest.mark.parametrize("line, read_as", [
    ("- ```fold``` opens a fold", "bullet"), ("> `fold` is a directive", "quote"),
    ("- fold the sheets", "bullet"), ("- ```python", "bullet"), ("-```fold", "p")])
def test_a_marker_before_anything_else_is_read_as_it_was(line, read_as):
    assert kinds(line + "\n") == [read_as]


def test_a_marked_directive_shown_in_a_code_block_is_code():
    assert kinds("```\n> ```fold\n```\n") == ["code"]


# The line a refusal names is the author's own, or none.

def test_a_refusal_inside_a_fold_names_the_line_in_the_authors_file():
    """The fold's body is read by itself, and its own count would say 5."""
    text = ("# T\n\n<!-- a note\nover lines -->\nWords.\n\n```fold\ntitle: More\n\nWords.\n\n"
            "~~~fold\nx\n~~~\n```\n")
    with pytest.raises(ValueError, match="the fence on line 12, '~~~fold'"):
        a.parse_authored_doc(text)


def test_a_marked_directive_inside_a_fold_names_the_line_in_the_authors_file():
    text = "# T\n\n```fold\ntitle: More\n\nWords.\n\n> ~~~fold\n> x\n```\n"
    with pytest.raises(ValueError, match="marker on line 8, '> ~~~fold'"):
        a.parse_authored_doc(text)


def test_the_right_one_of_two_lines_that_read_the_same_is_named():
    text = "```text\n~~~fold\n```\n\n```fold\ntitle: More\n\nWords.\n\n~~~fold\n```\n"
    with pytest.raises(ValueError, match="the fence on line 10, "):
        a.parse_authored_doc(text)


def test_a_line_that_cannot_be_told_for_certain_is_left_out():
    """The reader hands on a body it has rewritten, so no line of the author's
    file is the one refused."""
    fences = {**a.FENCES, "aside": lambda body, parse: parse(body.replace("X", "~~~"))}
    with pytest.raises(ValueError, match="^the fence, '~~~fold', nearly names"):
        a.parse_authored_doc("# T\n\n```aside\nWords.\n\nXfold\n```\n", fences)


def test_a_line_is_right_past_a_wrapped_link_and_a_removed_definition():
    text = "[a]: https://example.org/a\n\nSee [a long\nname][a].\n~~~fold\n"
    with pytest.raises(ValueError, match="the fence on line 5, "):
        a.parse_authored_doc(text)


def test_a_line_after_the_end_of_a_comment_is_the_one_it_stands_on():
    with pytest.raises(ValueError, match="the fence on line 3, "):
        a.parse_authored_doc("# T\n<!-- a note\nover lines --> ~~~fold\n")


# ── time on a hostile document ───────────────────────────────────────────────

def read_whole(text: str) -> None:
    for block in a.parse_authored_doc(text):
        a.runs(str(block[2]))


@pytest.mark.parametrize("make, n", [
    (lambda n: "<!--" * n, 30000), (lambda n: "[" * n + "\n\n[x]: u", 30000),
    (lambda n: "][" * n + "\n\n[x]: u", 120000), (lambda n: "`" * n + "a", 30000),
    (lambda n: "` `` " * n, 10000), (lambda n: "[" * n + "](", 30000),
    (lambda n: "**a " * (2 * n + 1), 15000), (lambda n: " " + "<!--" * n, 30000), (lambda n: " " + "-->" * n, 30000),
    (lambda n: "[a]: u" + " " * n + "x", 30000), (lambda n: "[a" + " " * n + "b][x]\n\n[x]: u", 30000),
    (lambda n: "`[` " * n + "\n\n[x]: u", 30000), (lambda n: ("[a](u" + " " * 1900 + "x) ") * n, 300),
    (lambda n: "<!-- -->" * n, 30000), (lambda n: "<!-- --> " * n + "``", 30000)],
    ids=["comments", "brackets", "labels", "one run", "runs", "a link", "bold", "comments after a space",
         "ends after a space", "a definition", "wrapped words", "spans", "titles", "many comments",
         "comments before marks"])
def test_a_long_line_of_opening_marks_does_not_take_the_square_of_its_length(make, n):
    assert timing.growth(read_whole, make, n) < timing.MOST


@pytest.mark.parametrize("make, n", [
    (lambda n: "a <!--\n" + "--> b <!--\n" * n + "-->\n", 60000), (lambda n: "x <!--\n--> " * n + "\n", 60000),
    (lambda n: "```\n" + "x\n" * n + "```\n", 60000), (lambda n: "word\n" * n, 60000),
    (lambda n: "[a][x]\n" * n + "\n[x]: u\n", 15000), (lambda n: "`a <!-- x\n" * n + "-->\n", 30000),
    (lambda n: "`a\n" * n, 60000), (lambda n: "` `` ``` <!-- ` -->\n" * n, 15000),
    (lambda n: "<!--\n" + "` `` a\n" * n + "--> b", 30000)],
    ids=["comments end to end", "comments in a row", "code", "a paragraph", "links", "comments in wrapped code",
         "wrapped code", "runs and comments", "backticks in a comment"])
def test_a_document_of_many_short_lines_does_not_take_the_square_of_their_number(make, n):
    assert timing.growth(a.parse_authored_doc, make, n) < timing.MOST


def test_a_long_line_of_marks_is_not_kept_once_for_each():
    text = " " + "<!--" * 60000
    tracemalloc.start()
    try:
        with pytest.raises(ValueError, match="comment did not close"):
            a.parse_authored_doc(text)
        assert tracemalloc.get_traced_memory()[1] < 200 * len(text)
    finally:
        tracemalloc.stop()


# ── what a document says about itself ────────────────────────────────────────

def test_only_the_words_in_view_are_counted():
    blocks = a.parse_authored_doc("# Two words\n\nThree more words.\n\n" + TABLE + "\n" + FOLD + "\n" + REGISTER)
    assert a.visible_words(blocks) == 2 + 3 + 4


@pytest.mark.parametrize("words, said", [
    (0, "about 1 min"), (900, "about 4 min"), (2600, "about 10 min"), (10300, "about 45 min"),
    (24000, "about 1.75 hr"), (26400, "about 2 hr")])
def test_reading_time_is_rounded_to_what_a_day_is_planned_in(words, said):
    assert a.reading_time(words) == said


def test_the_words_around_a_time_and_an_author_are_the_callers():
    assert a.reading_time(900, minutes="{n} minutes") == "4 minutes"
    assert a.reading_time(26400, hours="{n} hours") == "2 hours"
    assert a.byline({"author": " A Writer "}) == "By A Writer"
    assert a.byline({"author": "A Writer"}, "Written for the Trust by {author}").endswith("by A Writer")
    assert a.byline({}) == a.byline(None) == ""
