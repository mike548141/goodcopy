"""Charts of counts, crosstabs and the table to filter: that a zero, an unknown
and a small count each show as what they are, and what is refused.

Filtering itself runs in a browser and is checked by `tools/probe.py`."""

from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import sys
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

import pytest

import pagekit as kit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))
import counts as example  # noqa: E402

PARTS = [kit.stacked_bar, kit.ranked_bars, kit.unit_chart, kit.strip_bar]
#: A clear night's count of owls, with a zero, a count nobody made and one far smaller than the rest.
OWLS = {"barn": {"count": 900, "label": "Barn"}, "snowy": {"count": 0, "label": "Snowy"},
        "tawny": {"count": None, "label": "Tawny"}, "scops": {"count": 1, "label": "Scops"}}
TWO = [{"key": "up", "label": "Awake", "colour": "#1f6f8b"}, {"key": "down", "label": "Asleep", "colour": "#8c4a6b"}]
ATTACK = "\"'><img src=x onerror=alert(1)></script><!--"
VOID = {"img", "br", "input", "hr"}


class Page(HTMLParser):
    """The rows of a piece's table, the items of its lists and its paragraphs, as a
    reader has them: ``read`` is without what is hidden from a screen reader."""

    def __init__(self, markup: str) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.rows: list[list[str]] = []
        self.said: list[str] = []
        self.stack: list[tuple[str, bool]] = []
        self.feed(markup)
        self.close()
        assert not self.stack, f"unclosed: {self.stack}"

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a))
        if tag in VOID:
            return
        self.stack.append((tag, a.get("aria-hidden") == "true" or bool(self.stack and self.stack[-1][1])))
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th"):
            self.rows[-1].append("")
        elif tag in ("li", "p", "figcaption", "caption"):
            self.said.append("")

    def handle_endtag(self, tag):
        assert self.stack and self.stack.pop()[0] == tag, f"</{tag}> closes nothing"

    def handle_data(self, data):
        if not self.stack or self.stack[-1][1]:
            return
        open_tags = [t for t, _ in self.stack]
        if "td" in open_tags or "th" in open_tags:
            self.rows[-1][-1] += data
        elif {"li", "p", "figcaption", "caption"} & set(open_tags):
            self.said[-1] += data

    def of(self, cls: str) -> list[dict[str, str | None]]:
        return [a for _, a in self.tags if cls in (a.get("class") or "").split()]


def row(markup: str, name: str) -> list[str]:
    found = [r for r in Page(markup).rows if name in r]
    assert len(found) == 1, f"{len(found)} rows hold {name!r}"
    return found[0]


# ── a zero, an unknown and a small count ─────────────────────────────────────

def test_a_zero_is_written_as_zero_and_has_no_bar():
    page = kit.stacked_bar(OWLS, title="Owls")
    assert row(page, "Snowy") == ["not drawn", "Snowy", "0", "0%"]
    assert len(Page(page).of("pk-ch-seg")) == 2, "only the two parts above 0"
    ranked = kit.ranked_bars(OWLS, title="Owls", whole=True)
    assert row(ranked, "Snowy") == ["Snowy", "0", "0%"] and len(Page(ranked).of("pk-ch-len")) == 2
    units = kit.unit_chart({"a": 3, "b": 0}, title="Owls", whole=True)
    assert "b: 0 (0%)" in Page(units).said and len(Page(units).of("pk-ch-mark")) == 3
    assert len(Page(units).of("pk-ch-marks")) == 1, "a part of 0 has no row of marks"
    assert "Snowy: 0 (0% of the known), not drawn" in Page(kit.strip_bar(OWLS, title="Owls")).said


def test_an_unknown_count_is_written_as_unknown_and_is_in_no_total_or_share():
    for owls in (OWLS, {**OWLS, "tawny": {"label": "Tawny"}}):   # null, and left out
        page = kit.stacked_bar(owls, title="Owls")
        assert row(page, "Tawny") == ["not drawn", "Tawny", "unknown", "–"]
        assert row(page, "Total") == ["", "Total", "at least 901", "100%"]
        assert "Share of the known" in Page(page).rows[0] and "Share" not in Page(page).rows[0]
        assert "Not known, so not in the total or the shares: Tawny." in Page(page).said
        ranked = kit.ranked_bars(owls, title="Owls", whole=True)
        assert row(ranked, "Tawny") == ["Tawny", "unknown", "–"] and row(ranked, "Total") == ["Total", "at least 901", "100%"]
        strip = Page(kit.strip_bar(owls, title="Owls")).said
        assert "Tawny: unknown, not drawn" in strip and "Total: at least 901" in strip
        units = Page(kit.unit_chart(owls, title="Owls", unit="Owls", whole=True)).said
        assert "Tawny: unknown" in units and any("Total: at least 901." in s for s in units)
    known = kit.stacked_bar({"a": 1, "b": 2}, title="Owls")
    assert "Share" in Page(known).rows[0] and row(known, "Total") == ["", "Total", "3", "100%"]


def test_a_count_above_nothing_always_shows_and_is_never_rounded_to_none_or_all():
    page = kit.stacked_bar(OWLS, title="Owls")
    assert row(page, "Scops") == ["2", "Scops", "1", "<1%"] and row(page, "Barn") == ["1", "Barn", "900", ">99%"]
    grow = [float(re.search(r"flex-grow:([\d.]+)", a["style"])[1]) for a in Page(page).of("pk-ch-seg")]
    assert grow[0] > grow[1] > 0
    huge = kit.ranked_bars({"a": 10 ** 30, "b": 1}, title="Owls", whole=True)
    assert row(huge, "a")[2] == ">99%" and row(huge, "b") == ["b", "1", "<1%"]
    css = (ROOT / "src/pagekit/counts.css").read_text(encoding="utf-8")
    for cls in ("pk-ch-seg", "pk-ch-len"):
        assert re.search(rf"^\.{cls} \{{[^}}]*min-width: 4px", css, re.M), f".{cls} can shrink away to nothing"
    assert row(kit.stacked_bar({"a": 5}, title="Owls"), "a")[3] == "100%", "all of it is 100%"


def test_counts_are_written_in_full():
    page = kit.ranked_bars({"a": 0.1, "b": 0.2, "c": 1234567, "d": 0.0004}, title="Owls", whole=True)
    assert [row(page, k)[1] for k in "abcd"] == ["0.1", "0.2", "1,234,567", "0.0004"]
    assert row(page, "Total")[1] == "1,234,567.3004"


def test_nothing_known_or_nothing_counted_says_so_and_draws_no_bar():
    for draw in (kit.stacked_bar, kit.strip_bar):
        none = Page(draw({"a": 0, "b": 0}, title="Owls"))
        assert "Nothing to draw: every count is 0." in none.said and not none.of("pk-ch-bar")
        dark = draw({"a": None, "b": 0}, title="Owls")
        assert "Nothing to draw: no count above 0 is known." in Page(dark).said and not Page(dark).of("pk-ch-bar")
        assert "every count is 0" not in dark
    assert Page(kit.strip_bar({"a": 0, "b": 0}, title="Owls")).said[-3:] == ["a: 0, not drawn", "b: 0, not drawn", "Total: 0"], "no share of nothing"
    assert row(kit.stacked_bar({"a": None, "b": 0}, title="Owls"), "Total") == ["", "Total", "unknown", "–"]


@pytest.mark.parametrize("draw", [kit.ranked_bars, kit.unit_chart])
def test_no_total_or_share_is_written_unless_the_parts_are_said_to_make_a_whole(draw):
    page = draw({"a": 4, "b": 7, "c": None}, title="Owls")
    text = " ".join([*Page(page).said, *(c for r in Page(page).rows for c in r)])
    assert "Total" not in text and "11" not in text and "%" not in text and "Share" not in text
    assert "7" in text and "unknown" in text
    said = draw({"a": 4, "b": 7}, title="Owls", whole=True)
    assert "Total" in said and "11" in said and "64%" in said


def test_a_share_worked_out_without_an_unknown_says_so_beside_it():
    for draw, more in ((kit.strip_bar, {}), (kit.unit_chart, {"whole": True})):
        said = Page(draw({"a": 4, "b": None}, title="Owls", **more)).said
        assert [s for s in said if s.endswith("a: 4 (100% of the known)")], said
        assert [s for s in Page(draw({"a": 4, "b": 0}, title="Owls", **more)).said if s.endswith("a: 4 (100%)")]
    for draw, more in ((kit.stacked_bar, {}), (kit.ranked_bars, {"whole": True})):   # a column's head says it for each
        assert Page(draw({"a": 4, "b": None}, title="Owls", **more)).rows[0][-1] == "Share of the known"


def test_a_part_s_number_shows_whole_or_not_at_all():
    page = Page(kit.stacked_bar({str(i): i for i in range(1, 13)}, title="Owls"))
    assert len([t for t, _ in page.tags if t == "b"]) == 12
    css = (ROOT / "src/pagekit/counts.css").read_text(encoding="utf-8")
    assert ".pk-ch-seg > b { display: none; }\n@container (min-width: 42px) { .pk-ch-seg > b { display: block; } }" in css
    assert re.search(r"^\.pk-ch-seg \{[^}]*container-type: inline-size", css, re.M)


# ── what is refused ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("draw", PARTS)
@pytest.mark.parametrize("bad", [-1, -0.5, float("nan"), float("inf"), float("-inf"), "12", "", True, [1], {"count": "3"}, {"count": -2}])
def test_what_is_not_a_count_is_refused_by_name(draw, bad):
    with pytest.raises(kit.ChartError, match="barn"):
        draw({"owls": {"barn": bad, "snowy": 2}}, "owls", title="Owls")


@pytest.mark.parametrize("bad", [None, [], [["a", 1]], 7, "x", {}, {"a": {"cuont": 5}}, {"a": {"count": 5, "note": "x"}},
                                 {"a": {"label": "A", "unit": "x"}}, {None: 1}, {True: 1}])
def test_what_is_not_an_object_of_counts_is_refused(bad):
    with pytest.raises(kit.ChartError, match="owls"):
        kit.stacked_bar({"owls": bad}, "owls", title="Owls")


def test_a_key_or_label_given_twice_is_refused(tmp_path):
    with pytest.raises(kit.ChartError, match="'5' is given twice"):
        kit.stacked_bar({5: 1, "5": 2}, title="Owls")
    with pytest.raises(kit.ChartError, match="label 'Barn' is given twice"):
        kit.stacked_bar({"a": {"count": 1, "label": "Barn"}, "b": {"count": 2, "label": "Barn"}}, title="Owls")
    f = tmp_path / "owls.json"
    f.write_text('{"owls": {"barn": 3, "barn": 4}}', encoding="utf-8")
    with pytest.raises(kit.ChartError, match="'barn' is given twice"):
        kit.read_tree(f)
    f.write_text('{"barn": NaN}', encoding="utf-8")
    with pytest.raises(kit.ChartError, match="NaN"):
        kit.read_tree(f)
    f.write_text("{", encoding="utf-8")
    with pytest.raises(kit.ChartError, match="not JSON"):
        kit.read_tree(f)
    f.write_text(json.dumps(OWLS), encoding="utf-8")
    assert kit.read_tree(f) == OWLS


def test_a_number_in_a_file_is_read_and_written_exactly(tmp_path):
    f = tmp_path / "owls.json"
    long = "0.12345678901234567890123"
    f.write_text(f'{{"owls": {{"tiny": 1e-400, "long": {long}, "big": 1.5e20, "none": 0.0, "whole": 3.0}}}}', encoding="utf-8")
    tree = kit.read_tree(f)
    page = kit.ranked_bars(tree, "owls", title="Owls", whole=True)
    assert row(page, "tiny")[1:] == ["0." + "0" * 399 + "1", "<1%"] and row(page, "long")[1] == long
    assert row(page, "big")[1] == "150,000,000,000,000,000,000" and row(page, "none")[1:] == ["0", "0%"] and row(page, "whole")[1] == "3"
    assert len(Page(page).of("pk-ch-len")) == 4, "all but the zero"
    cells = {"columns": ["n"], "rows": [{"n": tree["owls"][k]} for k in ("long", "tiny", "none")]}
    assert [r[0] for r in Page(kit.filter_table(cells, ident="t", title="Owls")).rows[1:]] == [long, "0." + "0" * 399 + "1", "0"]
    for bad in ("1e999999999", "1e-999999999", "9" * 5000):
        f.write_text(f'{{"barn": {bad}}}', encoding="utf-8")
        with pytest.raises(kit.ChartError):
            kit.stacked_bar(kit.read_tree(f), title="Owls")
    assert row(kit.stacked_bar({"barn": Decimal("0E-999999999"), "elm": 1}, title="Owls"), "barn")[2] == "0"
    for bad in (Decimal("NaN"), Decimal("Infinity"), Decimal("-1")):
        with pytest.raises(kit.ChartError, match="barn"):
            kit.stacked_bar({"barn": bad}, title="Owls")


def test_a_path_that_leads_nowhere_is_refused_and_named():
    tree = {"nights": [{"owls": {"barn": 3}}], "a.b": {"barn": 1}, 2041: {"barn": 2}}
    assert kit.value_at(tree, "nights.0.owls") == {"barn": 3} == kit.value_at(tree, ["nights", 0, "owls"])
    assert kit.value_at(tree, ["a.b"]) == {"barn": 1} and kit.value_at(tree, "2041.barn") == 2 and kit.value_at(tree) is tree
    for path, said in (("nights.1.owls", r"nights\.1\.owls.*no '1' in 'nights'"), ("nights.0.bats", r"no 'bats' in 'nights\.0' \(it has owls\)"),
                       ("days", r"'days'.*at the top \(it has nights"), ("nights.0.owls.barn.x", "'x'"), ("nights.-1", "'-1'"), ("nights.", "''")):
        with pytest.raises(kit.ChartError, match=said):
            kit.stacked_bar(tree, path, title="Owls")


def test_an_order_must_name_every_part_once():
    page = kit.stacked_bar(OWLS, title="Owls", order=["scops", "tawny", "barn", "snowy"])
    assert [r[1] for r in Page(page).rows[1:-1]] == ["Scops", "Tawny", "Barn", "Snowy"]
    for order in (["barn", "snowy", "tawny"], ["barn", "snowy", "tawny", "scops", "eagle"], ["barn", "barn", "snowy", "tawny", "scops"]):
        with pytest.raises(kit.ChartError):
            kit.stacked_bar(OWLS, title="Owls", order=order)


def test_bars_are_ranked_largest_first_and_unknown_last():
    page = kit.ranked_bars({"a": 2, "b": None, "c": 0, "d": 9, "e": 2}, title="Owls")
    assert [r[0] for r in Page(page).rows[1:]] == ["d", "a", "e", "c", "b"]
    wide = [a["style"] for a in Page(page).of("pk-ch-len")]
    assert wide[0].endswith("width:100.0000%") and wide[1].endswith("width:22.2222%")


def test_a_mark_for_each_needs_whole_counts_and_few_enough_to_count():
    with pytest.raises(kit.ChartError, match="1.5"):
        kit.unit_chart({"a": 1.5}, title="Owls")
    with pytest.raises(kit.ChartError, match="1,001"):
        kit.unit_chart({"a": 1000, "b": 1}, title="Owls")
    assert len(Page(kit.unit_chart({"a": 1000.0}, title="Owls")).of("pk-ch-mark")) == 1000


@pytest.mark.parametrize("named", [{}, {"title": "Owls", "labelled_by": "owls"}, {"labelled_by": "an id"}, {"labelled_by": '"x'}])
def test_a_chart_is_named_once(named):
    for draw in PARTS:
        with pytest.raises(kit.ChartError):
            draw({"a": 1}, **named)
    with pytest.raises(kit.ChartError):
        kit.filter_table(ROWS, ident="t", **named)


def test_only_known_words_with_their_fields_are_replaced():
    assert row(kit.ranked_bars(OWLS, title="Owls", words={"unknown": "not counted"}), "Tawny")[1] == "not counted"
    for words in ({"unknwon": "x"}, {"at_least": "some"}, {"left_out": "{part}"}, {"unknown": 3}):
        with pytest.raises(kit.ChartError):
            kit.ranked_bars(OWLS, title="Owls", words=words)
    # An unknown can't be made to read as nothing, as a number, or as another state.
    for words in ({"unknown": ""}, {"unknown": " "}, {"unknown": "0"}, {"unknown": "–"}, {"none": "0"}, {"blank": ""}, {"not_drawn": "0%"},
                  {"at_least": "{n}"}, {"of_known": "{share}"}, {"unknown": "None"}, {"blank": "unknown "}):
        with pytest.raises(kit.ChartError):
            kit.ranked_bars(OWLS, title="Owls", words=words)


# ── colour ───────────────────────────────────────────────────────────────────

def test_a_key_the_scale_does_not_have_is_refused_and_one_the_data_lacks_is_unknown():
    with pytest.raises(kit.ChartError, match="'gone' is not in the scale"):
        kit.stacked_bar({"up": 3, "gone": 1}, title="Owls", scale=TWO)
    page = kit.stacked_bar({"down": 3}, title="Owls", scale=TWO)
    assert row(page, "Awake") == ["not drawn", "Awake", "unknown", "–"] and row(page, "Total")[2] == "at least 3"
    assert [r[1] for r in Page(page).rows[1:-1]] == ["Awake", "Asleep"], "in the scale's order"


def test_a_scale_step_looks_the_same_wherever_it_is_drawn_and_can_be_seen():
    pale = [{"key": "up", "colour": "#fafafa"}, {"key": "down", "colour": ["#333333", "#dddddd"]}]
    for scale in (TWO, pale):
        looks = {(a["class"].split(" ", 1)[1], a["style"].split(";flex")[0].split(";width")[0])
                 for draw in PARTS for data in ({"up": 0, "down": 9}, {"down": 2, "up": None})
                 for a in Page(draw(data, title="Owls", scale=scale)).of("pk-ch-fill")}
        assert len(looks) == 1, "one step of the scale, one look"
        both = Page(kit.stacked_bar({"up": 1, "down": 1}, title="Owls", scale=scale)).of("pk-ch-seg")
        for a in both:
            light, dark = re.findall(r"#[0-9a-f]{3,6}", a["style"])
            assert kit.contrast(light, kit.LIGHT_BG) >= 3 and kit.contrast(dark, kit.DARK_BG) >= 3
        assert both[0]["class"] != both[1]["class"], "a pattern of its own as well as a colour"


@pytest.mark.parametrize("scale", [
    [], {}, "up", [{"label": "Up", "colour": "#123456"}], [{"key": "up"}], [{"key": "up", "colour": "teal"}],
    [{"key": "up", "colour": "#123456\n"}], [{"key": "up", "colour": ["#123456", "#abc\n"]}],
    [{"key": "up", "colour": ["#123456"]}], [TWO[0], TWO[0]], [TWO[0], {**TWO[1], "label": "Awake"}],
    [TWO[0], {**TWO[1], "colour": TWO[0]["colour"].upper()}]])
def test_a_scale_that_cannot_tell_its_steps_apart_is_refused(scale):
    with pytest.raises(kit.ChartError):
        kit.stacked_bar({"up": 1}, title="Owls", scale=scale)


def test_a_scale_with_one_label_twice_is_refused_even_where_only_one_step_is_used():
    data = {"columns": ["s"], "rows": [{"s": "up"}]}
    with pytest.raises(kit.ChartError, match="scale's label 'Awake' is given twice"):
        kit.filter_table(data, ident="t", title="Owls", scales={"s": [TWO[0], {**TWO[1], "label": "Awake"}]})


def test_neighbours_without_a_scale_differ_in_pattern_and_the_key_repeats_each_look():
    page = Page(kit.stacked_bar({str(i): i + 1 for i in range(12)}, title="Owls"))
    looks = [a["class"].split(" ", 1)[1] for a in page.of("pk-ch-seg")]
    assert len(set(looks)) == 12 and looks == [a["class"].split(" ", 1)[1] for a in page.of("pk-ch-sw")]


# ── crosstab ─────────────────────────────────────────────────────────────────

CROSS = {"row_label": "Wood", "cols": [{"key": "up", "label": "Awake"}, {"key": "down", "label": "Asleep"}],
         "rows": [{"key": "elm", "label": "Elm", "cells": [2, 0]}, {"key": "oak", "label": "Oak", "cells": [1, None]}], "note": "At dusk."}


@pytest.mark.parametrize("totals, across, down", [
    (None, False, False), (False, False, False), ("none", False, False), (True, True, True), ("both", True, True),
    ("across", True, False), ("down", False, True)])
def test_a_crosstab_writes_only_the_totals_that_count_something(totals, across, down):
    rows = Page(kit.crosstab({**CROSS, "totals": totals}, title="Owls")).rows
    assert rows == Page(kit.crosstab(CROSS, title="Owls", totals=totals)).rows, "said by the data or by the caller"
    assert rows[0] == ["Wood", "Awake", "Asleep", *(["Total"] if across else [])]
    assert rows[1] == ["Elm", "2", "0", *(["2"] if across else [])]
    assert rows[2] == ["Oak", "1", "unknown", *(["at least 1"] if across else [])]
    assert rows[3:] == ([["Total", "3", "unknown", *(["at least 3"] if across else [])]] if down else [])


def test_a_row_s_own_total_is_held_to_its_cells():
    def cross(cells, total, totals=True):
        return Page(kit.crosstab({**CROSS, "rows": [{"key": "elm", "cells": cells, "total": total}]}, title="Owls", totals=totals)).rows
    assert cross([2, 3], 5)[1][-1] == "5" and cross([2, None], 9)[1][-1] == "9"
    assert cross([2, 3], 4, totals=False)[1] == ["elm", "2", "3"], "a sum that counts nothing is not read"
    for cells, total in (([2, 3], 4), ([2, 3], 6), ([2, None], 1), ([2, 3], -5), ([2, 3], "5")):
        with pytest.raises(kit.ChartError, match="total of the row 'elm'"):
            cross(cells, total)


@pytest.mark.parametrize("change", [
    {"cols": []}, {"cols": "ab"}, {"rows": None}, {"rows": ["Elm"]}, {"totals": "sideways"}, {"totals": 1},
    {"cols": [{"key": "up"}, {"key": "up"}]}, {"cols": [{"key": "up", "label": "A"}, {"key": "down", "label": "A"}]},
    {"rows": [{"key": "elm", "cells": [1]}]}, {"rows": [{"key": "elm", "cells": [1, 2, 3]}]}, {"rows": [{"key": "elm"}]},
    {"rows": [{"key": "elm", "cells": [1, -2]}]}, {"rows": [{"key": "elm", "cells": [1, float("nan")]}]},
    {"rows": [{"key": "elm", "cells": [1, 2]}, {"key": "elm", "cells": [3, 4]}]}])
def test_a_crosstab_that_does_not_hold_together_is_refused(change):
    with pytest.raises(kit.ChartError):
        kit.crosstab({**CROSS, **change}, title="Owls")


def test_a_crosstab_takes_its_column_colours_from_a_scale_and_refuses_a_column_not_in_it():
    assert len(Page(kit.crosstab(CROSS, title="Owls", scale=TWO)).of("pk-ch-sw")) == 2
    with pytest.raises(kit.ChartError, match="'down' is not in the scale"):
        kit.crosstab(CROSS, title="Owls", scale=TWO[:1])
    with pytest.raises(kit.ChartError, match="the scale has 'away', and no column does"):
        kit.crosstab(CROSS, title="Owls", scale=[*TWO, {"key": "away", "colour": "#333333"}])
    assert ["No rows."] in Page(kit.crosstab({**CROSS, "rows": []}, title="Owls")).rows


# ── the table to filter ──────────────────────────────────────────────────────

ROWS = {"columns": [{"key": "wood", "label": "Wood"}, {"key": "owls", "label": "Owls"}, {"key": "seen", "label": "Seen by"},
                    {"key": "ringed", "label": "Ringed"}],
        "facets": [{"key": "seen", "label": "Seen by"}, {"key": "state", "label": "State"}],
        "rows": [{"wood": "Elm", "owls": 2, "seen": ["Ana", "Bo"], "ringed": True, "state": "up"},
                 {"wood": "Oak", "owls": 0, "seen": [], "ringed": False, "state": "down"},
                 {"wood": "Yew", "owls": None, "seen": ["Bo"], "ringed": "", "state": "up"},
                 {"wood": "Ash", "owls": 1500, "seen": "Ana"}]}


def held(markup: str) -> dict:
    return json.loads(Page(markup).of("pk-ft")[0]["data-pk-ft"])


def test_a_table_writes_each_kind_of_cell_as_what_it_is():
    rows = Page(kit.filter_table(ROWS, ident="t", title="Owls")).rows
    assert rows == [["Wood", "Owls", "Seen by", "Ringed"], ["Elm", "2", "Ana; Bo", "yes"], ["Oak", "0", "none", "no"],
                    ["Yew", "unknown", "Bo", "blank"], ["Ash", "1,500", "Ana", "unknown"]]


def test_a_table_s_filters_come_from_its_rows():
    page = kit.filter_table(ROWS, ident="t", title="Owls", also=["wood"])
    seen, state, wood = held(page)["keys"]
    assert (seen["values"], seen["counts"]) == (["Ana", "Bo", "none"], [2, 2, 1])
    assert (state["values"], state["counts"]) == (["up", "down", "unknown"], [2, 1, 1]), "a row without the field is unknown"
    assert wood["values"] == ["Ash", "Elm", "Oak", "Yew"] and "counts" not in wood, "no list to choose from"
    assert re.findall(r'data-pk-v="([^"]*)"', page) == ["0 1|0|1", "2|1|2", "1|0|3", "0|2|0"]
    given = {**ROWS, "facets": [{"key": "state", "values": [{"value": "down", "count": 1}, {"value": "away", "count": 0}, "up", None]}]}
    assert held(kit.filter_table(given, ident="t", title="Owls"))["keys"][0] == {
        "key": "state", "label": "state", "values": ["down", "away", "up", "unknown"], "counts": [1, 0, 2, 1]}


@pytest.mark.parametrize("two, apart", [
    ([None, "unknown"], {"unknown": "not recorded"}), ([[], "none"], {"none": "nobody"}), (["", "blank"], {"blank": "left empty"}),
    ([True, "yes"], {"yes": "it was"}), ([False, "no"], {"no": "it was not"}), ([1000, "1,000"], None), ([1000, "1000"], None),
    (["Ana", " Ana"], None), (["\u0101", "a\u0304"], None)])
@pytest.mark.parametrize("use", ["facets", "also"])
def test_two_things_that_look_the_same_are_refused_where_they_can_be_picked(two, apart, use):
    data = {"columns": ["wood"], "facets": ["x"] if use == "facets" else [],
            "rows": [{"wood": "Elm", "x": two[0]}, {"wood": "Oak", "x": two[1]}]}
    more = {"ident": "t", "title": "Owls", "also": ["x"] if use == "also" else []}
    with pytest.raises(kit.ChartError, match="look the same|one name to a crosstab") as refused:
        kit.filter_table(data, **more)
    assert ("words=" in str(refused.value)) == bool(apart), "it says what would help"
    if apart:
        page = kit.filter_table(data, **more, words=apart)
        if use == "facets":
            assert held(page)["keys"][0]["counts"] == [1, 1]


def test_a_column_nobody_picks_by_may_hold_two_things_that_look_the_same():
    rows = [{"wood": "Elm", "x": "a  b"}, {"wood": "Oak", "x": "a b"}, {"wood": "Yew", "x": None}]
    data = {"columns": ["wood", "x"], "facets": ["wood"], "rows": rows}
    assert [r[1] for r in Page(kit.filter_table(data, ident="t", title="Owls")).rows] == ["x", "a  b", "a b", "unknown"]
    with pytest.raises(kit.ChartError, match="'a  b' and 'a b' differ only in their spaces") as refused:
        kit.filter_table({**data, "facets": ["x"]}, ident="t", title="Owls")
    assert "text and for text" not in str(refused.value) and "words=" not in str(refused.value)


@pytest.mark.parametrize("hidden", ["\u00ad", "\u200b", "\u200e", "\u200f", "\u061c", "\u2060", "\ufeff"])
def test_an_invisible_character_does_not_make_two_names_of_one(hidden):
    with pytest.raises(kit.ChartError, match="given twice"):
        kit.stacked_bar({"Elm": 1, f"El{hidden}m": 2}, title="Owls")
    rows = {"columns": ["wood"], "facets": ["wood"], "rows": [{"wood": "Elm"}, {"wood": f"El{hidden}m"}]}
    with pytest.raises(kit.ChartError, match="an invisible character such as a zero-width space"):
        kit.filter_table(rows, ident="t", title="Owls")


@pytest.mark.parametrize("nothing", ["\u200b", "\u00ad \u2060", "\u200d", "\u200c", "\u200d \u200c"])
def test_text_that_shows_nothing_is_blank(nothing):
    only = kit.filter_table({"columns": ["wood"], "rows": [{"wood": nothing}, {"wood": "Elm"}]}, ident="t", title="Owls")
    assert ">blank</span>" in only
    with pytest.raises(kit.ChartError, match="is blank; give null"):
        kit.flow_diagram({"stops": ["in", "out"], "rows": [{"path": [nothing, "b"]}]}, title="Owls")
    with pytest.raises(kit.ChartError, match="has no label"):
        kit.box_picture({"bands": [{"label": nothing, "nodes": []}]}, title="Owls", scale=TWO)


def flag(region: str) -> str:
    return "\U0001f3f4" + "".join(chr(0xE0000 + ord(c)) for c in region) + "\U000e007f"


@pytest.mark.parametrize("one, other", [
    (flag("gbeng"), flag("gbsct")),
    ("\U0001f468\u200d\U0001f469\u200d\U0001f467", "\U0001f468\U0001f469\U0001f467"),
    ("نامه\u200cای", "نامهای"),
    ("क्\u200dष", "क्\u200cष"), ("क्\u200dष", "क्ष"), ("क्\u200cष", "क्ष"),
    ("\u0600\u0661\u0662", "\u0661\u0662"),
], ids=["flags", "family", "persian", "hindi-joiners", "hindi-joined", "hindi-apart", "number-sign"])
def test_two_names_that_are_drawn_differently_are_two_names(one, other):
    for draw in PARTS:
        page = draw({one: 1, other: 2}, title="Owls")
        assert one in page and other in page
    table = kit.filter_table({"columns": ["wood"], "facets": ["wood"], "rows": [{"wood": one, "c": "a"}, {"wood": other, "c": "a"}]},
                             ident="t", title="Owls", also=["c"])
    assert held(table)["keys"][0]["counts"] == [1, 1]
    cross = {"cols": ["a"], "rows": [{"key": k, "cells": [1]} for k in (one, other)], "totals": True}
    assert len(Page(kit.crosstab(cross, title="Owls", table=table, row_key="wood", col_key="c")).of("pk-ch-pick")) == 4
    kit.crosstab({"cols": [one, other], "rows": [{"key": "Elm", "cells": [1, 2]}]}, title="Owls")
    flows = kit.flow_diagram({"stops": ["in", "out"], "rows": [{"path": [one, "b"]}, {"path": [other, "b"]}]}, title="Owls")
    assert flows.count('class="pk-fl-n"') == 3 and f"{one} → b" in flows and f"{other} → b" in flows


def test_a_scale_s_key_may_be_another_step_s_label():
    scale = [{"key": 1, "label": "2", "colour": "#1f6f8b"}, {"key": 2, "label": "3", "colour": "#8c4a6b"}]
    data = {"columns": ["s"], "facets": ["s"], "rows": [{"s": n, "w": "Elm"} for n in (1, 1, 2)]}
    table = kit.filter_table(data, ident="t", title="Owls", scales={"s": scale}, also=["w"])
    assert held(table)["keys"][0]["values"] == ["2", "3"] and held(table)["keys"][0]["ids"] == ["1", "2"]
    cross = {"cols": [{"key": 1, "label": "2"}, {"key": 2, "label": "3"}], "rows": [{"key": "Elm", "cells": [2, 1]}], "row_key": "w", "col_key": "s"}
    assert Page(kit.crosstab(cross, title="Owls", scale=scale, table=table)).rows[1] == ["Elm", "2", "1"], "each count goes by its key"


def test_a_scale_s_label_is_not_taken_for_an_unknown():
    scale = [{"key": "up", "label": "unknown", "colour": "#1f6f8b"}]
    with pytest.raises(kit.ChartError, match="look the same"):
        kit.filter_table({"columns": ["s"], "facets": ["s"], "rows": [{"s": "up"}, {"s": None}]}, ident="t", title="Owls", scales={"s": scale})


def test_a_table_with_a_scale_shows_its_labels_and_refuses_another_key():
    data = {"columns": [{"key": "state", "label": "State"}], "facets": [{"key": "state"}],
            "rows": [{"state": "down"}, {"state": "down"}, {"state": "up"}, {"state": None}]}
    page = kit.filter_table(data, ident="t", title="Owls", scales={"state": TWO})
    assert [r[0] for r in Page(page).rows] == ["State", "Asleep", "Asleep", "Awake", "unknown"] and len(Page(page).of("pk-ch-sw")) == 3
    key = held(page)["keys"][0]
    assert key["values"] == ["Awake", "Asleep", "unknown"] and key["ids"] == ["up", "down", "unknown"], "in the scale's order"
    data["rows"].append({"state": "gone"})
    with pytest.raises(kit.ChartError, match="row 5.*'gone' is not in the scale"):
        kit.filter_table(data, ident="t", title="Owls", scales={"state": TWO})


@pytest.mark.parametrize("change, more", [
    ({"columns": []}, {}), ({"rows": {}}, {}), ({"rows": ["Elm"]}, {}), ({"rows": [{"wood": {"a": 1}}]}, {}),
    ({"rows": [{"wood": float("nan"), "owls": 1, "seen": "", "ringed": "", "state": ""}]}, {}),
    ({"rows": [{"wood": [["a"]], "owls": 1, "seen": "", "ringed": "", "state": ""}]}, {}),
    ({"columns": [{"key": "wood"}, {"key": "wood"}]}, {}), ({"columns": [{"key": "wodo"}]}, {}), ({"facets": [{"key": "stat"}]}, {}),
    ({"facets": [{"key": "state"}, {"key": "state"}]}, {}), ({}, {"also": ["colour"]}), ({}, {"scales": {"colour": TWO}}),
    ({"facets": [{"key": "state", "values": ["up", "down"]}]}, {}),
    ({"facets": [{"key": "state", "values": [{"value": "up", "count": 3}, "down", None]}]}, {}), ({}, {"ident": "a b"}), ({}, {"ident": '"x'})])
def test_a_table_that_does_not_hold_together_is_refused(change, more):
    with pytest.raises(kit.ChartError):
        kit.filter_table({**ROWS, **change}, **{"ident": "t", "title": "Owls", **more})


def test_a_table_needs_no_script_to_be_read_and_an_empty_one_says_so():
    page = kit.filter_table(ROWS, ident="t", title="Owls")
    assert not re.search(r"<(?:input|select|button|script)\b|\shidden\b", page), "no control that does nothing without the script"
    empty = kit.filter_table({**ROWS, "rows": []}, ident="t", title="Owls")
    assert Page(empty).rows[1:] == [["No rows."]] and "data-pk-ft" not in empty
    css = (ROOT / "src/pagekit/counts.css").read_text(encoding="utf-8")
    assert re.findall(r"^.*tr\.pk-filtered.*$", css, re.M) == ["@media screen { .pk-ft tr.pk-filtered { display: none; } }"], "paper has every row"


def test_a_crosstab_links_each_count_to_exactly_its_rows():
    table = kit.filter_table(ROWS, ident="owl-rows", title="Owls", also=["wood"])
    cross = {"cols": ["up", "down", "unknown"], "row_key": "seen", "col_key": "state",
             "rows": [{"key": "Ana", "cells": [1, 0, 1]}, {"key": "Bo", "cells": [2, 0, 0]}, {"key": "Cy", "cells": [0, None, 0]}]}
    links = Page(kit.crosstab(cross, title="Owls", table=table)).of("pk-ch-pick")
    assert [json.loads(a["data-pk-pick"]) for a in links] == [
        [["seen", "Ana"]], [["seen", "Ana"], ["state", "up"]], [["seen", "Ana"], ["state", "unknown"]],
        [["seen", "Bo"]], [["seen", "Bo"], ["state", "up"]]], "a count above 0 links; a zero and an unknown do not"
    assert {a["href"] for a in links} == {"#owl-rows"} and links[1]["aria-label"] == "1, Ana, up"
    wrong = {**cross, "rows": [{"key": "Ana", "cells": [2, 0, 1]}]}
    with pytest.raises(kit.ChartError, match="the table has 1 such rows"):
        kit.crosstab(wrong, title="Owls", table=table)
    for change in ({"row_key": ""}, {"row_key": "owls"}, {"col_key": "nope"}):
        with pytest.raises(kit.ChartError):
            kit.crosstab({**cross, **change}, title="Owls", table=table)
    del cross["col_key"]
    with pytest.raises(kit.ChartError, match="needs col_key"):
        kit.crosstab(cross, title="Owls", table=table)
    del cross["row_key"]
    with pytest.raises(kit.ChartError, match="needs row_key"):
        kit.crosstab(cross, title="Owls", table=table)
    with pytest.raises(kit.ChartError, match="filter_table"):
        kit.crosstab(cross, title="Owls", table="<table></table>")


#: Five sightings: what a crosstab that leads to them may say of them.
SEEN = {"columns": ["wood", "state"], "rows": [
    {"wood": "Elm", "state": "up"}, {"wood": "Elm", "state": "up"}, {"wood": "Elm", "state": "down"}, {"wood": "Oak", "state": "down"},
    {"wood": "Oak", "state": None}]}
WHOLE = {"cols": ["up", "down", "unknown"], "row_key": "wood", "col_key": "state", "totals": True,
         "rows": [{"key": "Elm", "cells": [2, 1, 0]}, {"key": "Oak", "cells": [0, 1, 1]}]}


@pytest.mark.parametrize("change, said", [
    ({"rows": [{"key": "Elm", "cells": [2, None, 0]}, WHOLE["rows"][1]]}, "'Elm' and 'down' is unknown, and the table has 1"),
    ({"cols": ["up", "down"], "totals": None, "rows": [{"key": "Elm", "cells": [2, 1]}, {"key": "Oak", "cells": [0, 1]}]},
     "'unknown', which has no column"),
    ({"rows": WHOLE["rows"][:1]}, "the total of 'down' is 1, and the table has 2"),
    ({"rows": [{"key": "Elm", "cells": [2, 1, 0]}, {"key": "Oak", "cells": [1, 1, 1]}]}, "'Oak' and 'up' is 1, and the table has 0"),
])
def test_a_crosstab_is_held_to_the_table_it_leads_to(change, said):
    table = kit.filter_table(SEEN, ident="t", title="Owls", also=["wood", "state"])
    assert Page(kit.crosstab(WHOLE, title="Owls", table=table)).rows[-1] == ["Total", "2", "2", "1", "5"]
    with pytest.raises(kit.ChartError, match=said):
        kit.crosstab({**WHOLE, **change}, title="Owls", table=table)


def test_a_grand_total_is_held_to_every_row_of_the_table():
    # A sighting in a wood and a state the crosstab has neither of is in no row's total and no column's.
    more = {**SEEN, "rows": [*SEEN["rows"], {"wood": "Yew", "state": "away"}]}
    table = kit.filter_table(more, ident="t", title="Owls", also=["wood", "state"])
    with pytest.raises(kit.ChartError, match="the total of everything is 5, and the table has 6"):
        kit.crosstab(WHOLE, title="Owls", table=table)
    kit.crosstab(WHOLE, title="Owls", table=table, totals="across")


def test_a_total_a_row_s_link_would_not_show_is_refused():
    # One sighting of two states is in two cells and one row, so the cells come to more than the rows the link shows.
    both = {**SEEN, "rows": [{"wood": "Elm", "state": ["up", "down"]}]}
    table = kit.filter_table(both, ident="t", title="Owls", also=["wood", "state"])
    cross = {**WHOLE, "cols": ["up", "down"], "rows": [{"key": "Elm", "cells": [1, 1]}]}
    with pytest.raises(kit.ChartError, match="the total of 'Elm' is 2, and the table has 1"):
        kit.crosstab(cross, title="Owls", table=table, totals="across")
    assert len(Page(kit.crosstab(cross, title="Owls", table=table, totals=False)).of("pk-ch-pick")) == 3


def test_numbers_sort_as_numbers_with_blanks_and_unknowns_last():
    data = {"columns": ["n"], "rows": [{"n": v} for v in (10, "", 9, None, 100, Decimal("9.00000000000000000001"), 9)]}
    page = kit.filter_table(data, ident="t", title="Owls")
    cells = [a for t, a in Page(page).tags if t == "td"]
    assert [a.get("data-pk-rank") for a in cells] == ["2", None, "0", None, "3", "1", "0"] and all(a["class"] == "num" for a in cells)
    node = shutil.which("node")
    if not node:
        pytest.skip("no node here to run the order; the probe sorts in real engines")
    js = kit._read("kit.js")
    code = "var window = globalThis;" + re.search(r"^var FT_ORDER = .*$", js, re.M)[0] + re.search(r"^function ftOrder\(.*?^\}$", js, re.S | re.M)[0]
    given = [{"none": "data-pk-rank" not in a, "rank": int(a["data-pk-rank"]) if "data-pk-rank" in a else None, "text": ""} for a in cells]
    words = [{"none": n, "rank": r, "text": t} for n, r, t in ((False, None, "Yew"), (True, None, "–"), (False, None, "ash"), (False, 0, "7"))]
    code += f"var both = {json.dumps([given, words])}.map(function (c) {{ return [ftOrder(c, false), ftOrder(c, true)]; }});"
    code += "console.log(JSON.stringify(both));"
    out = subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [[[2, 6, 5, 0, 4, 1, 3], [4, 0, 5, 2, 6, 1, 3]], [[3, 2, 0, 1], [0, 2, 3, 1]]]


# ── markup, and the page ─────────────────────────────────────────────────────

def test_all_text_is_escaped_attributes_included():
    scale = [{"key": ATTACK, "label": ATTACK + "s", "colour": "#1f6f8b"}]
    parts = {"title": ATTACK, "note": ATTACK, "words": {"unknown": ATTACK, "total": ATTACK}}
    pieces = [draw({ATTACK: 3, ATTACK + "2": None}, **parts) for draw in PARTS]
    pieces += [draw({ATTACK: 3}, scale=scale, **parts) for draw in PARTS]
    table = kit.filter_table({"columns": [{"key": ATTACK, "label": ATTACK}], "facets": [{"key": ATTACK, "label": ATTACK}],
                              "rows": [{ATTACK: ATTACK, "c": "a"}, {ATTACK: [ATTACK, "b"], "c": "a"}]},
                             ident="t", title=ATTACK, note=ATTACK, also=["c"], words={"any": ATTACK})
    pieces += [table, kit.crosstab({"row_label": ATTACK, "cols": [{"key": "a", "label": ATTACK}], "note": ATTACK, "totals": True,
                                    "rows": [{"key": ATTACK, "cells": [2]}]}, table=table, row_key=ATTACK, col_key="c", **parts)]
    for piece in pieces:
        page = Page(piece)
        assert ATTACK in html.unescape(piece) and "<img" not in piece and "<!--" not in piece
        assert not [a for _, a in page.tags if "onerror" in a or "src" in a]
    assert held(table)["keys"][0]["values"][0] == ATTACK, "whole, in the attribute the script reads"


def test_the_script_writes_names_and_values_as_text_only():
    js = re.search(r"/\* pk:feature filter-table \*/(.*?)/\* pk:end filter-table \*/", kit._read("kit.js"), re.S)[1]
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\b", js)
    assert not re.search(r"\bel\([^,()]+,[^,()]+,", js), "el()'s third argument is HTML"


def test_every_drawing_is_hidden_from_a_screen_reader_and_its_numbers_are_not():
    for draw in PARTS:
        page = Page(draw({"a": 17, "b": 5}, title="Owls"))
        said = " ".join([*page.said, *(c for r in page.rows for c in r)])
        assert "17" in said and "5" in said and "Owls" in said
        drawn = [a for cls in ("pk-ch-bar", "pk-ch-track", "pk-ch-marks") for a in page.of(cls)]
        assert drawn and all(a.get("aria-hidden") == "true" for a in drawn)


def test_the_styles_come_only_with_what_uses_them():
    plain = kit.page("Owls", body="<p>None tonight.</p>")
    assert "pk-ch-" not in plain and "pk-ft" not in plain
    bars = kit.page("Owls", body=kit.stacked_bar(OWLS, title="Owls"))
    assert "count-charts" in kit.features_carried(bars) and ".pk-ch-bar" in bars and "pk-ft" not in bars
    table = kit.page("Owls", body=kit.filter_table(ROWS, ident="t", title="Owls"))
    carried = kit.features_carried(table)
    assert "filter-table" in carried and "long-tables" not in carried and "initFilterTables" in table and "pk-ch-bar" not in table
    text = kit._read("counts.css")
    fences = re.findall(r"^/\* pk:(?:feature|end) ([a-z-]+) \*/$", text, re.M)
    assert fences == ["count-charts", "count-charts", "filter-table", "filter-table"]
    assert kit._FENCE.sub("", text) == "", "nothing outside a fence, so a page using none of it gains nothing"


def test_a_built_page_with_every_piece_travels_as_one_file(tmp_path):
    dest = tmp_path / "counts.html"
    out = subprocess.run([sys.executable, str(ROOT / "examples/counts.py"), "-o", str(dest)], capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    assert dest.read_text(encoding="utf-8") == example.build()
