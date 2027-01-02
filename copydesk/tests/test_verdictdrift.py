"""A typed ✅ or ❌ against the readings. Every example is invented."""

from __future__ import annotations

import re

import pytest
import timing

from copydesk import verdictdrift as v


def rows(*statuses: str, requirement: str = "GARDEN-WATER-01", **more) -> list[dict]:
    return [{"requirement": requirement, "status": s, **more} for s in statuses]


def one(cell: str, readings: list[dict], **kw) -> v.Event:
    [event] = v.check(f"| Watered weekly | MUST | {cell} |\n", "beds.md", readings, **kw)
    return event


MARK = "<!--verdict:GARDEN-WATER-01-->"


@pytest.mark.parametrize("mark, statuses, kind, says", [
    ("✅", ("pass", "pass"), v.AGREE, "2 reading"),
    ("✅", ("pass", "fail"), v.DRIFTED, "1 of 2"),
    ("❌", ("pass", "fail"), v.AGREE, "2 reading"),
    ("❌", ("pass", "pass"), v.DRIFTED, "all 2"),
    ("✅", ("not-measured", "pass"), v.AGREE, "1 reading"),
    ("✅", ("not-measured",), v.UNRESOLVED, "nothing to check"),
    ("✅", (), v.UNRESOLVED, "check its identifier"),
    ("plain words", ("pass",), v.UNRESOLVED, "no ✅ or ❌")])
def test_a_plain_mark_agrees_drifts_or_cannot_be_checked(mark, statuses, kind, says):
    event = one(f"{mark} {MARK} all of them", rows(*statuses))
    assert event.kind == kind and says in event.detail
    assert event.asserted == {"✅": v.PASS, "❌": v.FAIL}.get(mark, "")


def test_a_mark_that_already_carries_a_caveat_is_skipped():
    text = f"| Watered | ⚠️ {MARK} split: ✅ the raised beds, ❌ the rest |\n"
    assert v.check(text, "beds.md", rows("fail")) == []
    # The same sign without its colour, after a mark it takes back.
    assert v.check(f"| Watered | ✅ at first, now \u26a0 {MARK} |\n", "beds.md", rows("pass")) == []


@pytest.mark.parametrize("comment", [
    "<!-- verdict:GARDEN-WATER-01 -->", "<!--verdict: GARDEN-WATER-01-->", "<!--Verdict:GARDEN-WATER-01-->",
    "<!--verdict:GARDEN.WATER.01-->", "<!--verdict:GARDEN-WATER-01@-->", "<!--verdict:GARDEN-WATER-01 @raised-->",
    "<!--verdict:GARDEN-WATER-01\n-->", "<!--verdict:GARDEN-WATER-01", "<!-- see verdict:GARDEN-WATER-01 -->",
    "<!--verdict GARDEN-WATER-01-->", "<!--verdicts:GARDEN-WATER-01-->", "<!--verdict;GARDEN-WATER-01-->",
    "<!--verdict=GARDEN-WATER-01-->", "<!--verdict-GARDEN-WATER-01-->", "<!--\nverdict:GARDEN-WATER-01-->",
    "<!--\n  verdict:GARDEN-WATER-01\n-->", "<!-- the beds,\n  see verdict:GARDEN-WATER-01 -->"])
def test_a_comment_meant_for_a_marker_and_not_written_as_one_is_reported(comment):
    [event] = v.check(f"Beds\n| Watered | ✅ {comment} |\n", "beds.md", rows("fail"))
    assert (event.kind, event.line) == (v.UNRESOLVED, 2) and "not written as a marker" in event.detail
    assert "1 unresolved" in v.report([event])
    # What it is called by is the line that was meant for a marker, and no more.
    assert "GARDEN" in event.label and "\n" not in event.label and "beds" not in event.label


def test_what_the_report_quotes_cannot_end_its_code_span():
    text = "✅ <!-- verdict:`<img src=x onerror=alert(1)>` ` -->\n"
    out = v.report(v.check(text, "a`b.md", []))
    line = out.split("\n")[4]
    assert "`verdict:'<img src=x onerror=alert(1)>' '`" in line and "`a'b.md:1`" in line
    # Everything with a mark of HTML in it is inside a pair of backticks.
    assert "<" not in re.sub("`[^`]*`", "", line)


def test_a_comment_that_only_uses_the_word_is_left_alone():
    assert v.check("<!-- The verdict: a good year. -->\n<!-- no verdict yet -->\n"
                   "<!-- verdictdrift reads the marks below -->\n", "beds.md", []) == []


def test_a_marker_inside_a_comment_is_checked_once_and_as_itself():
    text = f"<!-- the old table\n| Watered | ✅ {MARK} |\n-->\n"
    [event] = v.check(text, "beds.md", rows("pass"))
    assert (event.kind, event.line) == (v.AGREE, 2)


def test_a_marker_shown_as_code_is_checked_as_the_modules_text_says():
    for text in (f"Write `{MARK}` beside the ✅.", f"```\n✅ {MARK}\n```"):
        assert len(v.check(text, "beds.md", rows("fail"))) == 1


@pytest.mark.parametrize("comment", [
    "<!--verdit:GARDEN-WATER-01-->", "<!-verdict:GARDEN-WATER-01-->", "<!\u2014verdict:GARDEN-WATER-01\u2014>",
    "<!-- see the verdict: GARDEN-WATER-01 -->"])
def test_what_is_further_from_a_marker_is_not_reported_as_the_modules_text_says(comment):
    assert v.check(f"✅ {comment}\n", "beds.md", rows("fail")) == []


@pytest.mark.parametrize("piece, n", [(f"✅ {MARK}\n", 16000), (f"✅ {MARK} ", 4000),
                                      ("✅ <!-- verdict:GARDEN -->\n", 16000)],
                         ids=["a marker on each line", "markers on one line", "a near miss on each line"])
def test_many_markers_do_not_take_the_square_of_their_number(piece, n):
    readings = rows("pass")
    assert timing.growth(lambda text: v.check(text, "beds.md", readings), lambda n: piece * n, n) < timing.MOST


def test_the_nearest_mark_on_the_same_line_is_the_one_read():
    text = f"| Dug | ❌ |\n| Watered | ❌ once, now ✅ {MARK} |\n| Fed | {MARK} |\n"
    first, second = v.check(text, "beds.md", rows("pass"))
    assert (first.line, first.asserted, first.kind) == (2, v.PASS, v.AGREE)
    assert (second.line, second.asserted, second.kind) == (3, "", v.UNRESOLVED)


SCOPES = {"raised": lambda r: r["raised"], "ground": lambda r: not r["raised"]}
SPLIT = rows("pass", raised=True) + rows("fail", raised=False)


def test_a_scope_narrows_what_a_marker_is_checked_against():
    def scoped(mark: str, scope: str, readings: list[dict]) -> v.Event:
        return one(f"{mark} <!--verdict:GARDEN-WATER-01@{scope}-->", readings, scopes=SCOPES)

    assert one(f"✅ {MARK}", SPLIT).kind == v.DRIFTED
    raised = scoped("✅", "raised", SPLIT)
    assert (raised.kind, raised.scope, raised.label) == (v.AGREE, "raised", "GARDEN-WATER-01@raised")
    assert scoped("❌", "ground", SPLIT).kind == v.AGREE
    none = scoped("✅", "raised", rows("pass", raised=False))
    assert none.kind == v.UNRESOLVED and "in scope @raised" in none.detail


def test_a_scope_nobody_defined_is_reported_never_read_as_everything():
    cell = "❌ <!--verdict:GARDEN-WATER-01@rased-->"
    event = one(cell, SPLIT, scopes=SCOPES)
    assert event.kind == v.UNRESOLVED and "@rased — the scopes are @raised, @ground" in event.detail
    assert "no scopes are defined" in one(cell, SPLIT).detail


def test_the_report_says_the_check_ran_even_when_all_is_well():
    assert v.report([]) == ""
    text = v.report([one(f"✅ {MARK}", rows("pass"))])
    assert "**1 marker(s) checked · 1 agree · 0 drifted · 0 unresolved.**" in text


def test_the_reports_heading_is_the_callers():
    event = one(f"✅ {MARK}", rows("pass"))
    assert v.report([event]).startswith("## Typed verdicts against the latest readings\n")
    assert v.report([event], "Marks").startswith("## Marks\n")


def test_the_report_names_each_line_to_read_again():
    text = v.report([one(MARK, rows("pass")), one(f"✅ {MARK}", rows("fail"))])
    assert "1 drifted · 1 unresolved" in text
    assert text.index("🛑 `beds.md:1` — `GARDEN-WATER-01`: typed ✅") < text.index("⚠️ `beds.md:1`")
