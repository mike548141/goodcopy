"""A writing guide's table, applied to a document. Every example is invented."""

from __future__ import annotations

from pathlib import Path

import pytest
import timing

from copydesk import authored
from copydesk import writingguide as wg

TABLE = """
substitutions:
- guide: 'verdant: green, leafy'
  section: Garden words
  use: [green, leafy]
  match: [verdant]
- guide: 'irrigate: water'
  section: Garden words
  use: [water]
  match: [irrigate, irrigates, irrigated, irrigating]
- guide: 'prior to: before'
  section: Garden words
  use: [before]
  match: [prior to]
- guide: 'harvest: pick'
  section: Garden words
  use: [pick]
  match: [harvest, harvested]
exempt:
- phrase: the harvest
  reason: a noun; the guide's word is a verb
"""


def load(tmp_path: Path, text: str) -> wg.Table:
    path = tmp_path / "words.yaml"
    path.write_text(text, encoding="utf-8")
    return wg.load_table(path)


@pytest.fixture
def table(tmp_path: Path) -> wg.Table:
    return load(tmp_path, TABLE)


def found(text: str, table: wg.Table, **kw) -> list[tuple[int, str]]:
    return [(h.line, h.found) for h in wg.scan(text, table, **kw)]


def test_a_phrase_is_found_whatever_its_case_and_across_a_line_break(table):
    text = "We dug the beds\nPrior\nto planting.\nVerdant rows follow.\n"
    assert found(text, table) == [(2, "Prior to"), (4, "Verdant")]


def test_only_whole_words_and_only_the_endings_listed(table):
    assert found("The irrigator, a re-irrigate step, an irrigate-ready kit.\n", table) == []
    assert found("We irrigated it and are irrigating more.\n", table) == [(1, "irrigated"), (1, "irrigating")]


def test_a_macron_is_one_letter_however_it_is_typed(tmp_path):
    one, two = "m\u0101ra", "ma\u0304ra"
    for phrase in (one, two):
        table = load(tmp_path, f"substitutions:\n- guide: g\n  section: s\n  use: [garden]\n  match: [{phrase}]\n")
        assert found(f"A {one}.\nA {two}.\nA mara.\n", table) == [(1, one), (2, one)]


def test_a_hit_says_what_the_guide_says(table):
    [hit] = wg.scan("Two verdant beds.\n", table)
    assert hit.describe("beds.md") == ("beds.md:1 — 'verdant': the guide says use 'green / leafy' "
                                       "(Garden words: 'verdant: green, leafy')")


def test_somebody_elses_words_are_left_alone(table):
    text = ('The seller says "a verdant bed is\nbest" and “irrigate it”.\n'
            'An "open mark\n\ndoes not cross a blank line, so verdant is ours.\n'
            "They wrote 'we didn't irrigate the grower's plot', and ‘verdant’; we irrigated ours.\n")
    assert found(text, table) == [(5, "verdant"), (6, "irrigated")]


def test_an_apostrophe_is_not_a_quotation_and_can_end_one_early(table):
    assert found("The growers' plan and Sam's rota irrigate it.\n", table) == [(1, "irrigate")]
    # The stated direction of the fault: too much is read, never too little.
    assert found("They said 'the growers' plot was irrigated late'.\n", table) == [(1, "irrigated")]


def test_code_comments_and_addresses_are_skipped(table):
    text = ("Run `irrigate --all`. <!-- verdant -->\nSee [the guide](https://example.org/verdant).\n"
            "```text\nverdant output <!--\n```\nA verdant line. <!-- a note\n```\nverdant -->\n")
    assert found(text, table) == [(6, "verdant")]


@pytest.mark.parametrize("text", [
    "~~~\nA verdant line in tildes.\n~~~\n", "```\ncode\n```python\nA verdant line.\n\nMore words.\n",
    "<!--\n```\n-->\nA verdant line.\n", "````\nverdant\n```\nA verdant line.\n",
    "Write `<!--` first.\n\nA verdant line, and `-->`.\n", "\ufeffA verdant line.\n"])
def test_what_the_reader_prints_as_prose_is_checked(table, text):
    """The two modules agree on what is code, or a page holds prose nobody checked."""
    printed = [b[2] for b in authored.parse_authored_doc(text) if b[0] != "code"]
    assert len(found("\n\n".join(printed), table)) == len(found(text, table)) == 1


@pytest.mark.parametrize("make, n", [
    (lambda n: "'a " * n, 10000), (lambda n: "\u201c" * n, 10000), (lambda n: "](" * n, 20000),
    (lambda n: "`" * (2 * n + 1), 10000), (lambda n: "`a`" * n, 30000),
    (lambda n: "guidescan:allow: x" + " " * n + "y", 30000), (lambda n: "A verdant bed.\n" * n, 15000)],
    ids=["quotations", "curly quotations", "addresses", "one run", "spans", "a reason", "a hit on each line"])
def test_neither_a_long_line_nor_many_lines_take_the_square_of_their_length(table, make, n):
    assert timing.growth(lambda text: wg.scan(text, table), make, n) < timing.MOST


def test_a_fence_a_reader_meets_as_prose_is_read(table):
    text = "```Fold\ntitle: Verdant notes\n\nWe irrigated it.\n```\n```chart\ncaption: Verdant beds\n```\n"
    assert found(text, table) == [(2, "Verdant"), (4, "irrigated")]
    assert found(text, table, prose_fences={"chart"}) == [(7, "Verdant")]
    assert found(text, table, prose_fences=()) == []


def test_a_line_is_let_off_only_with_a_reason_and_only_itself(table):
    text = ("Growers irrigate the plot. <!-- guidescan:allow: the grower's own verb -->\nWe irrigate it.\n"
            "We dig prior <!-- guidescan:allow: a quoted title -->\nto planting.\n"
            "A verdant bed. <!-- guidescan:allow: -->\n")
    assert found(text, table) == [(2, "irrigate"), (5, "verdant")]
    assert wg.allowed_lines(text) == {1: "the grower's own verb", 3: "a quoted title"}
    assert wg.unreasoned_markers(text) == [5]


def test_a_use_the_table_exempts_is_skipped_everywhere(table):
    assert found("The harvest is in. We harvested two.\n", table) == [(1, "harvested")]


ENTRY = "substitutions:\n- guide: x\n  section: s\n  use: [y]\n  match: [x]\n"


@pytest.mark.parametrize("text, why", [
    ("", "no `substitutions:` list"), ("- a\n", "no `substitutions:` list"),
    ("substitutions: []\n", "no `substitutions:` list"), ("substitutions: [x]\n", "entry 0 is not a mapping"),
    ("substitutions:\n- guide: x\n", "lacks guide/section/use/match"),
    (ENTRY.replace("[y]", "[]"), "empty use or match"), (ENTRY.replace("[x]", "['']"), "empty match phrase"),
    (ENTRY.replace("[x]", "two words"), "are lists"),
    ("substitutions: [\n", "not YAML that can be read"),
    (ENTRY + "exempt:\n- phrase: x\n", "needs a phrase and a reason"), (ENTRY + "exempt: 5\n", "is not a list"),
    (ENTRY.replace("[x]", "[null]"), "reads a word of it as None"), (ENTRY.replace("[y]", "[no]"), "as False")])
def test_a_table_that_cannot_be_used_is_an_error_never_a_clean_result(tmp_path, text, why):
    with pytest.raises(wg.TableError, match=why):
        load(tmp_path, text)
