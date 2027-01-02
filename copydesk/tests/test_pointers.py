"""Section numbers and the pointers at them, when documents are joined.

Every example is invented."""

from __future__ import annotations

import re

import pytest

from copydesk import authored as a

NUMBERS = {"2": "5.2", "2.3": "5.2.3", "7": "5.7"}


def moved(text: str, *siblings: a.Sibling, **kw) -> tuple[str, list[str]]:
    blocks, log = a.cross_reference([("p", 0, text)], NUMBERS, list(siblings), **kw)
    return blocks[0][2], log


# ── numbers ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("heading, number, words", [
    ("8 · Watering", "8", "Watering"), ("1.2 The plots", "1.2", "The plots"),
    ("6.2a: Late sowing", "6.2a", "Late sowing"),
    ("A · Tools", "A", "Tools"), ("C.1.2 Spades", "C.1.2", "Spades"), ("Part 1 — Beds", "1", "Beds"),
    ("7 plots were empty", None, "7 plots were empty"), ("A plan for spring", None, "A plan for spring"),
    ("Summary", None, "Summary"),
    ("2031: a dry year", None, "2031: a dry year"), ("2031 · Costs", "2031", "Costs"),
    ("A. Writer's notes", None, "A. Writer's notes"), ("Part 2031: Costs", "2031", "Costs")])
def test_a_headings_own_number_is_told_from_words_that_open_like_one(heading, number, words):
    assert a.heading_number(heading) == (number, words)


def test_a_documents_numbers_go_under_its_prefix_and_the_rest_is_left():
    blocks = [("h", 2, "Summary"), ("h", 2, "2 · Beds"), ("h", 3, "2.1 Soil"), ("p", 0, "2 · Words.")]
    assert a.number_headings(blocks, "5") == (
        [("h", 2, "Summary"), ("h", 2, "5.2 · Beds"), ("h", 3, "5.2.1 · Soil"), ("p", 0, "2 · Words.")],
        {"2": "5.2", "2.1": "5.2.1"})


def test_the_mark_between_a_number_and_its_words_is_the_callers():
    blocks = [("h", 2, "2 · Beds"), ("h", 2, "A | Tools")]
    assert a.number_headings(blocks, "5", "|")[0] == [("h", 2, "5.2 | Beds"), ("h", 2, "5.A | Tools")]
    assert a.heading_number("A | Tools") == (None, "A | Tools")


# ── this document's own pointers ─────────────────────────────────────────────

@pytest.mark.parametrize("text, now", [
    ("for the reason section 2.3 gives", "for the reason section 5.2.3 gives"),
    ("The rest is in section 7. Next.", "The rest is in section 5.7. Next."),
    ("sections 2 and 7 agree", "sections 5.2 and 5.7 agree"), ("see § 2 to 7", "see § 5.2 to 5.7"),
    ("sections 2 and 22", "sections 5.2 and 22"),
    # A name in an earlier clause, a bracket or a word between: still ours.
    ("The planting guide sets the bar, and section 2 meets it",
     "The planting guide sets the bar, and section 5.2 meets it"),
    ("our Watering Standard (§ 2)", "our Watering Standard (§ 5.2)"),
    ("the standard in section 2.3", "the standard in section 5.2.3"),
    ("ISO names the soil types, and section 2 lists ours", "ISO names the soil types, and section 5.2 lists ours"),
    ("the rules § 7 of this document sets", "the rules § 5.7 of this document sets"),
    ("filed [in the shed](https://example.org/a.b); section 2 says",
     "filed [in the shed](https://example.org/a.b); section 5.2 says"),
])
def test_a_pointer_at_a_section_of_this_document_moves(text, now):
    assert moved(text)[0] == now


@pytest.mark.parametrize("text", [
    "set out in section 22", "Part 6, sections 31 to 37",
    "RFC 9110 § 7", "RFC 9110 (Internet Standard, June 2022) § 7", "*The tool list* § 7",
    "as [RFC 9110](https://www.example.org/rfc/rfc9110.html) § 7 says",
    "the planting guide § 7", "the framework's § 2.3", "the Example Growing Manual, section 2.3",
    "RFC 9110 replaces an older one, and its section 2.3 says", "§ 7 of the planting guide",
    "sections 2 and 7 of the growers' guide"])
def test_a_pointer_at_nothing_or_at_somebody_elses_section_is_left_as_written(text):
    assert moved(text) == (text, [])


def test_the_names_whose_sections_are_not_ours_are_the_callers_to_extend():
    text = "GROW 12 § 7 covers it"
    assert moved(text)[0] == "GROW 12 § 5.7 covers it"
    assert moved(text, standards=(*a.STANDARDS, "GROW"))[0] == text
    # And to empty: nothing is somebody else's by its name.
    assert moved("RFC 9110 § 7", standards=())[0] == "RFC 9110 § 5.7"


def test_what_another_document_is_called_is_the_callers():
    text = "the almanac § 7 and the planting guide § 7"
    assert moved(text)[0] == "the almanac § 5.7 and the planting guide § 7"
    assert moved(text, documents=("almanac",))[0] == "the almanac § 7 and the planting guide § 5.7"
    assert moved(text, documents=())[0] == "the almanac § 5.7 and the planting guide § 5.7"
    # A word with a capital is matched as written, any other in either case.
    assert moved("the Act § 7; they act § 7; The Guide § 7")[0] == "the Act § 7; they act § 5.7; The Guide § 7"


def test_what_a_document_calls_itself_is_the_callers():
    assert moved("§ 7 of the report and § 7 of the almanac")[0] == "§ 5.7 of the report and § 7 of the almanac"
    assert moved("§ 7 of our almanac", itself=("almanac",))[0] == "§ 5.7 of our almanac"
    assert moved("§ 7 of the report and § 7 of this one", itself=())[0] == "§ 7 of the report and § 5.7 of this one"


def test_a_row_about_a_source_is_told_by_the_callers_pattern_and_by_none_without_one():
    note = "*HTTP Semantics*, Internet Standard, June 2022. § 7 lists the methods."
    table = ("table", ["Key", "Note"], [["SRC 4", note], ["SRC 4 and beds", note]])
    fold = ("fold", 0, {"title": "x", "blocks": [table]})
    blocks, log = a.cross_reference([table, fold], NUMBERS, [], source_row=re.compile(r"SRC \d+"))
    for _, _, rows in (blocks[0], blocks[1][2]["blocks"][0]):
        assert rows[0][1] == note and "§ 5.7 lists" in rows[1][1]
    assert log == ["7 → 5.7"] * 2
    for first in ("SRC 4", "`[s-4]`", "[4]"):
        blocks, _ = a.cross_reference([("table", ["Key", "Note"], [[first, note]])], NUMBERS, [])
        assert "§ 5.7 lists" in blocks[0][2][0][1]


def test_headings_folds_registers_and_a_callers_own_prose_move_too():
    chart = {"caption": "from section 2", "source": "section 2"}
    register = {"sheet": "S", "title": "T", "headers": ["§ 2"], "rows": [["see § 7"]]}
    blocks = [("h", 3, "5.7.6 · A correction to section 2"),
              ("fold", 0, {"title": "x", "blocks": [("bullet", 0, "see § 7")]}),
              ("register", 0, register), ("chart", 0, chart), ("code", 0, "section 2")]
    out, log = a.cross_reference(blocks, NUMBERS, [], prose={"chart": ("caption",)})
    assert out[0][2] == "5.7.6 · A correction to section 5.2"
    assert out[1][2]["blocks"] == [("bullet", 0, "see § 5.7")]
    assert (out[2][2]["headers"], out[2][2]["rows"]) == (["§ 5.2"], [["see § 5.7"]])
    assert out[3][2] == {"caption": "from section 5.2", "source": "section 2"}
    assert out[4] == ("code", 0, "section 2") and len(log) == 5
    assert chart["caption"] == "from section 2" and register["rows"] == [["see § 7"]], "a copy is changed"


# ── another document in the same set ─────────────────────────────────────────

def tools() -> a.Sibling:
    return a.Sibling("Tools", ["The Tool List", "tool list — what the shed holds"], "section 6", {"2.3": "6.2.3"})


def test_a_pointer_after_a_siblings_name_is_that_siblings():
    assert moved("The tool list, section 2.3, has it", tools()) == (
        "The tool list, section 6.2.3, has it", ["2.3 → 6.2.3 (via Tools)"])
    out, _ = moved("[The tool list](https://example.org/" + "a" * 80 + ".html), section 2.3", tools())
    assert out.endswith(", section 6.2.3")


def test_its_section_belongs_to_the_document_the_sentence_named():
    name = "*Tool list — what the shed holds*"
    far = " lists every spade, every fork and every barrow we own or have on loan this year in its section 2.3."
    assert "its section 6.2.3." in moved(name + far, tools())[0]
    assert "its section 2.3." in moved(name + " is long. The page" + far, tools())[0]


def test_the_first_mention_of_a_sibling_gains_its_pointer():
    blocks, log = a.cross_reference(
        [("p", 0, "It is in *the tool list*, below."), ("p", 0, "The tool list is long.")], {}, [tools()])
    assert [b[2] for b in blocks] == ["It is in *the tool list* (section 6), below.", "The tool list is long."]
    assert log == ["the tool list → section 6"]


def test_a_short_name_inside_a_longer_title_is_not_given_a_second_pointer():
    short = a.Sibling("short", ["watering"], "section 2")
    long = a.Sibling("long", ["watering in full"], "a separate file")
    assert moved("Read watering in full, then watering.", short, long)[0] == (
        "Read watering in full (a separate file), then watering (section 2).")
