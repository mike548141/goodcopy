"""Flow diagrams and boxes in bands: that every row and every box given is drawn,
that what is written is what was drawn, and what is refused.

Pointing, selecting and listing run in a browser and are checked by `tools/probe.py`."""

from __future__ import annotations

import html
import json
import random
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

import pagekit as kit
from pagekit import flowdiagram, reportview

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))
import diagrams as example  # noqa: E402

SKY = [{"key": "clear", "label": "Seen clearly", "colour": "#1f6f8b"}, {"key": "faint", "label": "Seen faintly", "colour": "#b5651d"},
       {"key": "cloud", "label": "Hidden by cloud", "colour": "#6b6b6b"}]
#: Kites passing a headland: four stops, of which a kite may miss the first or the last.
KITES = {
    "stops": ["reef", "point", "bay", "marsh"],
    "columns": [{"key": "name", "label": "Kite"}, {"key": "rings", "label": "Rings"}],
    "rows": [
        {"name": "Ada", "path": ["North reef", "The point", "Long bay", "Marsh"], "state": "clear", "rings": ["r1", "r2"]},
        {"name": "Bo", "path": ["North reef", "The point", "Long bay"], "start": "reef", "state": "cloud", "rings": []},
        {"name": "Cy", "path": ["The point", "Long bay", "Marsh"], "start": "point", "state": "clear", "rings": None},
        {"name": "Di", "path": ["South reef", None, "Short bay", "Marsh"], "state": "faint", "rings": ["r9"]},
        {"name": "Ed", "path": ["North reef", "The point", "Long bay", "Marsh"], "state": "clear", "rings": ["r3"]},
    ],
}
ROOMS = example.tree()["rooms"]
ATTACK = "\"'><img src=x onerror=alert(1)></script><!--"


def flow(data: dict, **more) -> str:
    given = {"title": "Kites", "scale": SKY, **more}
    return kit.flow_diagram(data, **given)


def drawn(page: str) -> dict:
    """What a flow diagram shows, read from its markup alone."""
    def attr(tag: str, name: str) -> str:
        return html.unescape(re.search(rf'{name}="([^"]*)"', tag)[1])
    shapes = {c: re.findall(rf'<(?:path|g) class="{c}[ "][^>]*>', page) for c in ("pk-fl-r", "pk-fl-b", "pk-fl-n")}
    of = {c: [[int(i) for i in attr(t, "data-pk-f").split()] for t in tags] for c, tags in shapes.items()}
    rects = [tuple(map(float, r)) for r in re.findall(r'<rect x="([\d.]+)" y="([\d.]+)" width="[\d.]+" height="([\d.]+)"', page)]
    table = page[page.index("<details"):]
    return {"ribbons": of["pk-fl-r"], "bands": [b[0] for b in of["pk-fl-b"]], "boxes": of["pk-fl-n"], "rects": rects,
            "names": [attr(t, "data-pk-name") for t in shapes["pk-fl-n"]],
            "paths": {c: [[float(n) for n in re.findall(r"-?[\d.]+", attr(t, " d"))] for t in shapes[c]] for c in ("pk-fl-r", "pk-fl-b")},
            "rows": [int(n.replace(",", "")) for n in re.findall(r'<td class="num">([\d,]+)</td></tr>', table.split("<tfoot>")[0])],
            "foot": int(re.search(r'<tfoot>.*<td class="num">([\d,]+)</td>', table)[1].replace(",", "")),
            "total": int(re.search(r"Total: <b>([\d,]+)</b>", page)[1].replace(",", "")),
            "key": dict((html.unescape(k), int(n)) for k, n in re.findall(r"</span>([^<]+): <b>([\d,]+)</b>", page)),
            "data": json.loads(re.search(r'class="pk-fl-data">(.*?)</script>', page, re.S)[1])}


def assert_whole(data: dict, page: str) -> None:
    """Every row is drawn from its first stop to its last, once, each band the same width
    and between the right two boxes, and every number on the page says so."""
    got, rows = drawn(page), data["rows"]
    want = Counter({i: len(r["path"]) - 1 for i, r in enumerate(rows)})
    assert Counter(got["bands"]) == want, "one band to a flow between each two of its stops"
    assert Counter(i for r in got["ribbons"] for i in r) == want
    assert Counter(i for b in got["boxes"] for i in b) == Counter({i: n + 1 for i, n in want.items()})
    assert got["total"] == got["foot"] == sum(got["rows"]) == len(got["data"]["flows"]) == len(rows)
    if "state" in rows[0]:
        assert sum(got["key"].values()) == len(rows) and got["key"] == {s["label"]: sum(r["state"] == s["key"] for r in rows) for s in SKY}

    def ends(p: list[float]) -> tuple[float, float, float, float, float]:
        return p[0], p[1], p[6], p[7], p[8] - p[7]
    unit = ends(got["paths"]["pk-fl-b"][0])[4]
    for flows, path in [*(([f], p) for f, p in zip(got["bands"], got["paths"]["pk-fl-b"], strict=True)),
                        *zip(got["ribbons"], got["paths"]["pk-fl-r"], strict=True)]:
        x0, y0, x1, y1, h = ends(path)
        assert h == pytest.approx(len(flows) * unit, abs=.11), "width is the number of flows and nothing else"
        for at, y in ((x0 - 14, y0), (x1, y1)):
            here = [b for b, (x, *_) in zip(got["boxes"], got["rects"], strict=True) if abs(x - at) < .11 and set(flows) <= set(b)]
            top, tall = next((t, h) for b, (x, t, h) in zip(got["boxes"], got["rects"], strict=True) if b in here and abs(x - at) < .11)
            assert len(here) == 1 and top - .11 <= y and y + h <= top + tall + .11, "a band starts and ends on its own boxes"


def random_flows(r: random.Random) -> dict:
    stops = [f"s{i}" for i in range(r.randint(2, 7))]
    rows = [{"path": ["a", "b"], "start": s, "state": "clear"} for s in stops[:-1]]   # so that every stop is reached
    for _ in range(r.choice([0, 3, 40, 300])):
        start = r.randint(0, len(stops) - 2)
        path = [r.choice(["a", "b", "a long name of several words", "x" * 40, None]) for _ in range(r.randint(2, len(stops) - start))]
        rows.append({"path": path, "start": stops[start], "state": r.choice(SKY)["key"]})
    r.shuffle(rows)
    return {"stops": stops, "rows": rows}


# ── every flow, and nothing but the flows ────────────────────────────────────

def test_every_flow_is_drawn_once_from_its_first_stop_to_its_last():
    assert_whole(KITES, flow(KITES))
    got = drawn(flow(KITES))
    assert got["names"][:2] == ["North reef (reef)", "South reef (reef)"] and "unknown (point)" in got["names"]


@pytest.mark.parametrize("seed", range(40))
def test_any_flows_at_all_are_drawn_whole_and_in_place(seed):
    data = random_flows(random.Random(seed))
    assert_whole(data, flow(data))


def test_two_rows_alike_are_two_flows():
    data = {"stops": ["in", "out"], "rows": [{"path": ["door", "yard"]}] * 3}
    page = flow(data, scale=None)
    assert_whole(data, page)
    assert drawn(page)["rows"] == [3] and "<th scope=\"row\">door → yard</th>" in page


@pytest.mark.parametrize("spoil, says", [
    (lambda rs: rs[0].flows.pop(), "1 of 5 rows would not be drawn whole, the first of them row"),
    (lambda rs: rs.pop(), "rows would not be drawn whole"),
    (lambda rs: rs[0].flows.append(rs[0].flows[0]), "drawn in pieces|not be drawn whole"),
])
def test_a_drawing_that_lost_or_doubled_a_flow_is_refused(monkeypatch, spoil, says):
    """The failure this diagram is built against, made to happen on purpose."""
    real = flowdiagram._ribbons

    def broken(*a):
        found = real(*a)
        spoil(found)
        return found
    monkeypatch.setattr(flowdiagram, "_ribbons", broken)
    with pytest.raises(kit.ChartError, match=says):
        flow(KITES)


def test_a_ribbon_that_would_be_drawn_in_pieces_is_refused(monkeypatch):
    real = flowdiagram._lay_out

    def broken(columns, ribbons, *a):
        laid = real(columns, ribbons, *a)
        next(r for r in ribbons if len(r.flows) > 1).lands[1] += 5
        return laid
    monkeypatch.setattr(flowdiagram, "_lay_out", broken)
    with pytest.raises(kit.ChartError, match="drawn in pieces"):
        flow(KITES)


def test_a_total_that_is_not_the_number_of_rows_is_refused():
    assert flow({**KITES, "total": 5})
    with pytest.raises(kit.ChartError, match="the total is given as 6, and there are 5 rows"):
        flow({**KITES, "total": 6})


@pytest.mark.parametrize("row, says", [
    ({"path": ["North reef"], "state": "clear"}, "two or more stops"),
    ({"path": "North reef", "state": "clear"}, "two or more stops"),
    ({"state": "clear"}, "two or more stops"),
    ({"path": ["a", "b", "c", "d", "e"], "state": "clear"}, "5 stops from 'reef' on, and there are 4 columns there"),
    ({"path": ["a", "b"], "start": "marsh", "state": "clear"}, "2 stops from 'marsh' on, and there are 1 columns there"),
    ({"path": ["a", "b"], "start": "moor", "state": "clear"}, "starts at 'moor', and the stops are reef, point, bay, marsh"),
    ({"path": ["a", ["b", "c"]], "state": "clear"}, "give the combination a name of its own"),
    ({"path": ["a", " "], "state": "clear"}, "is blank; give null"), ({"path": ["a", "\u200b"], "state": "clear"}, "is blank; give null"),
    ({"path": ["a", "b"], "begin": "bay", "state": "clear"}, "2 stops for 4 columns; give the key of the one it starts at"),
    ({"path": ["a", True], "state": "clear"}, "must be text"),
    ({"path": ["a", "b"]}, "has no state; give one of clear, faint, cloud"),
    ({"path": ["a", "b"], "state": "fog"}, "'fog' is not in the scale"),
    ("a to b", "must be an object"),
])
def test_a_row_that_cannot_be_drawn_whole_is_refused_by_its_number(row, says):
    with pytest.raises(kit.ChartError, match=re.escape(says)) as said:
        flow({**KITES, "rows": [*KITES["rows"], row]})
    assert "row 6" in str(said.value)


def two(*firsts: object) -> dict:
    return {"stops": ["in", "out"], "columns": [], "rows": [{"path": [f, "b"], "state": "clear"} for f in firsts]}


@pytest.mark.parametrize("change, says", [
    ({"rows": []}, "0 rows"), ({"rows": None}, "a list of rows"), ({"stops": ["one"]}, "two stops or more"),
    ({"stops": ["in", "out", "moor"], "columns": [], "rows": [{"path": ["a", "b"], "start": "in", "state": "clear"}]},
     "no row reaches the stop 'moor'"),
    ({"stops": ["reef", "reef", "bay", "marsh"]}, "given twice"),
    ({"rows": [{"path": ["a", "b"], "state": "clear", "key": "k"}] * 2, "stops": ["in", "out"]}, "the key 'k' is given twice"),
    ({"columns": ["wind"]}, "no row has 'wind'"),
    (two("a", "a "), "look the same"), (two(None, "unknown"), "look the same"), (two(1, "1"), "look the same"),
    (two("ab", "a\u200bb"), "look the same"),
    ({"stops": [{"key": "reef", "order": ["North reef"]}, "point", "bay", "marsh"]}, "it differs on 'South reef'"),
    ({"stops": [{"key": "reef", "order": ["North reef", "South reef", "East reef"]}, "point", "bay", "marsh"]}, "it differs on 'East reef'"),
])
def test_data_that_would_mislead_is_refused(change, says):
    with pytest.raises(kit.ChartError, match=re.escape(says)):
        flow({**KITES, **change})


def test_settings_that_cannot_be_honoured_are_refused():
    for more, says in (({"scale": None}, "there is no scale to draw it by"), ({"empty": "fog"}, "'fog' is not in the scale"),
                       ({"names": "wind"}, "no row has 'wind'"), ({"words": {"total": "All {n}"}}, "same fields"),
                       ({"words": {"sum": "x"}}, "no word named"), ({"title": ""}, "needs a title"), ({"labelled_by": "x"}, "not both")):
        with pytest.raises(kit.ChartError, match=re.escape(says)):
            flow(KITES, **more)
    with pytest.raises(kit.ChartError, match="1,001 rows to draw, and a diagram takes from 1 to 1,000"):
        flow({"stops": ["in", "out"], "rows": [{"path": ["a", "b"]}] * 1001}, scale=None)


# ── what a reader is told ────────────────────────────────────────────────────

def test_a_box_says_its_name_and_its_number_and_no_name_is_cut_short():
    page = flow({"stops": ["in", "out"], "rows": [{"path": ["a box whose name runs on over several lines of the page", "b" * 60]}]}, scale=None)
    words = [html.unescape(re.sub(r"<[^>]+>", "", t)) for t in re.findall(r"<text x=.*?</text>", page)]
    assert " ".join(words).count("a box whose name runs on over several lines of the page 1") == 1
    assert "b" * 60 + "1" in "".join(words).replace(" ", "")
    assert all(len(w) <= 18 for w in words)


def test_boxes_stand_most_flows_first_and_the_unknown_last_or_as_the_stop_says():
    data = {"stops": ["in", "out"], "rows": [{"path": [n, "x"]} for n in ("b", None, None, None, "a", "c", "c")]}
    assert drawn(flow(data, scale=None))["names"][:4] == ["c (in)", "a (in)", "b (in)", "unknown (in)"]
    data["stops"] = [{"key": "in", "order": [None, "a", "b", "c"]}, "out"]
    assert drawn(flow(data, scale=None))["names"][:4] == ["unknown (in)", "a (in)", "b (in)", "c (in)"]


def test_a_box_every_flow_passes_is_named_by_its_heading():
    desk = {"stops": ["in", {"key": "desk", "label": "The desk"}, "out"], "rows": [{"path": ["a", "Long counter", "b"]}] * 2}
    page = flow(desk, scale=None)
    heads = page[page.index("pk-fl-heads"):page.index("</g>")]
    assert "The desk" in heads and "Long counter" in heads
    assert "Long counter" not in flow({**desk, "rows": [{"path": ["a", "The desk", "b"]}]}, scale=None)


def test_every_cell_of_the_list_says_what_the_row_holds():
    flows = drawn(flow(KITES, names="name"))["data"]
    assert flows["columns"] == ["Kite", "Rings", "State"]
    assert [f["c"] for f in flows["flows"]][:3] == [["Ada", ["r1", "r2"], "Seen clearly"], ["Bo", "none", "Hidden by cloud"],
                                                  ["Cy", "unknown", "Seen clearly"]]
    assert [f["n"] for f in flows["flows"]] == ["Ada", "Bo", "Cy", "Di", "Ed"]
    assert "<td>Ada; Ed</td>" in flow(KITES, names="name"), "and the table names them, with no script"


def test_the_state_nobody_looked_into_is_an_empty_frame_everywhere_it_is_drawn():
    page = flow(KITES, empty="cloud")
    assert page.count("pk-fl-empty") == 1 + 2 + 1, "in the key, on both its ribbons, and round its bands"
    assert "pk-fl-empty" not in flow(KITES)


def test_a_path_with_braces_in_a_name_is_written_as_it_is():
    page = flow({"stops": ["{stop}", "out"], "rows": [{"path": ["{b}", "{a}"]}]}, scale=None)
    assert 'data-pk-name="{b} to {a}"' in page and 'data-pk-name="{b} ({stop})"' in page


# ── boxes in bands ───────────────────────────────────────────────────────────

def picture(data: dict, **more) -> str:
    return kit.box_picture(data, **{"title": "Rooms", "scale": example.BACK, "empty": "unseen", **more})


def spoken(markup: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def test_every_box_is_drawn_and_every_word_of_it_is_in_the_table():
    page = picture(ROOMS)
    svg, rest = page[page.index("<svg"):page.index("</svg>")], page[page.index("</svg>"):]
    assert svg.count('class="pk-bx-box') == 4 and svg.count('class="pk-bx-band"') == 2
    for band in ROOMS["bands"]:
        assert band["label"] in spoken(svg) and band["label"] in spoken(rest) and band.get("note", "") in spoken(rest)
        for box in band["nodes"]:
            assert box["label"] in spoken(svg) and box["figure"] in spoken(svg)
            assert all(box[k] in spoken(rest) for k in ("label", "detail", "figure"))
    assert "Nobody has been up since the ladder broke" in spoken(svg) and "Given years ago" not in spoken(svg), "why, before what"
    assert "Given years ago" in spoken(rest), "the table has both"


def test_one_geometry_places_every_picture_of_boxes():
    bands = [{"label": "One", "nodes": [{"label": "n " * i, "state": "holding", "detail": "word " * (9 * i)} for i in range(1, 8)]},
             {"label": "Two", "nodes": [{"label": "m", "state": "unmeasured", "note": "why " * 30, "detail": "what"}]}]
    page = kit.box_picture({"bands": bands}, title="t", empty="unmeasured", scale=[
        {"key": "holding", "colour": "#1f6f8b"}, {"key": "unmeasured", "colour": "#6b6b6b"}])
    ours = [tuple(map(int, m)) for m in re.findall(r'class="pk-bx-box[^>]* x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)"', page)]
    report = reportview._lay_out({"bands": bands})
    assert ours == [(n["x"], n["y"], n["w"], n["h"]) for b in report["bands"] for n in b["nodes"]]
    assert f'viewBox="0 0 900 {report["height"]}"' in page


def test_no_words_run_out_of_their_box_or_their_band():
    wide = {"bands": [{"label": "A label " * 20, "note": "a note " * 60, "nodes": [
        {"label": "host" * 20, "detail": "d" * 90, "state": "whole", "figure": "figure " * 12}, {"label": "b", "state": "worn"}]}]}
    page = picture(wide)
    lines = [(c, int(x), int(y), html.unescape(re.sub(r"<[^>]+>", "", t))) for c, x, y, t in
             re.findall(r'<text class="(pk-bx-[a-z]+)" x="(\d+)" y="(\d+)">(.*?)</text>', page)]
    most = {"pk-bx-label": 30, "pk-bx-under": 32, "pk-bx-foot": 32, "pk-bx-head": 84, "pk-bx-note": 125}
    assert all(len(t) <= most[c] for c, _, _, t in lines)
    x, y, w, h = map(int, re.search(r'class="pk-bx-box[^>]* x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)"', page).groups())
    inside = sorted(ly for c, lx, ly, _ in lines if c in ("pk-bx-label", "pk-bx-under", "pk-bx-foot") and lx == x + 10)
    assert y < inside[0] and inside[-1] < y + h and all(b - a >= 17 for a, b in zip(inside, inside[1:], strict=False))
    assert max(ly for c, _, ly, _ in lines if c in ("pk-bx-head", "pk-bx-note")) < y
    assert "".join(t for c, _, _, t in lines if c == "pk-bx-under") == "d" * 90


def test_a_box_with_no_figure_says_its_state():
    page = picture({"bands": [{"label": "b", "nodes": [{"label": "n", "state": "worn"}]}]})
    assert ">Came back worn</text>" in page


def test_an_edge_is_written_by_the_names_of_its_ends():
    page = picture({**ROOMS, "edges": [*ROOMS["edges"], {"frm": "the street", "to": "front", "label": "Through the gate"}]})
    for ends in ("Low shelves → Mending bench", "window → Front room", "the street → Front room"):
        assert ends in spoken(page)
    assert "How we know" in page
    bare = picture({**ROOMS, "edges": [{"frm": "low", "to": "back", "label": "x"}]})
    assert "How we know" not in bare and "What it means" in bare


def test_the_legend_names_a_step_that_has_no_label_of_its_own():
    data = {"bands": [{"label": "b", "nodes": [{"label": "n", "state": "up"}]}], "legend": [{"state": "up", "label": "Flying"}]}
    assert "Flying" in kit.box_picture(data, title="t", scale=[{"key": "up", "colour": "#1f6f8b"}])
    assert "Flying" not in kit.box_picture(data, title="t", scale=[{"key": "up", "label": "Aloft", "colour": "#1f6f8b"}])


BOX = {"label": "n", "state": "worn"}


@pytest.mark.parametrize("bands, says", [
    ([], "no boxes to draw"), ([{"label": "b", "nodes": []}], "no boxes to draw"),
    ([{"label": "b", "boxes": [BOX]}], "the band 'b' has no nodes"), ([{"label": "\u200b", "nodes": [BOX]}], "band 1 has no label"),
    ([{"nodes": [BOX]}], "band 1 has no label"),
    ([{"label": "b", "nodes": [{"state": "worn"}]}], "box 1 of 'b' has no label"),
    ([{"label": "b", "nodes": [{"label": "n"}]}], "the box 'n' has no state; give one of whole, worn, unseen"),
    ([{"label": "b", "nodes": [{"label": "n", "state": "lost"}]}], "'lost' is not in the scale"),
    ([{"label": "b", "nodes": [{**BOX, "outline": "wavy"}]}], "outline is 'dashed' or 'dotted', not 'wavy'"),
    ([{"label": "b", "id": "x", "nodes": [{**BOX, "id": "x"}]}], "the id 'x' is given twice"),
    ([{"label": "b", "nodes": [BOX, "n"]}], "must be an object"), ({"label": "b"}, "bands must be a list"),
])
def test_a_picture_that_would_leave_something_out_is_refused(bands, says):
    with pytest.raises(kit.ChartError, match=re.escape(says)):
        picture({"bands": bands})


def test_an_edge_without_an_end_and_a_legend_off_the_scale_are_refused():
    for more, says in (({"edges": [{"frm": "low", "label": "x"}]}, "edge 1 needs both of its ends"),
                       ({"legend": [{"state": "lost", "label": "x"}]}, "'lost' is not in the scale"), ({"caveats": "one"}, "must be a list of text")):
        with pytest.raises(kit.ChartError, match=re.escape(says)):
            picture({**ROOMS, **more})
    with pytest.raises(kit.ChartError, match="needs a scale"):
        picture(ROOMS, scale=None)


# ── markup, and the page ─────────────────────────────────────────────────────

def hostile_pieces() -> list[str]:
    scale = [{"key": ATTACK, "label": ATTACK + "s", "colour": "#1f6f8b"}]
    words = {"total": ATTACK, "table": ATTACK, "hint": ATTACK}
    flows = {"stops": [{"key": ATTACK, "label": ATTACK}, "b"], "columns": [{"key": ATTACK, "label": ATTACK}],
             "rows": [{"path": [ATTACK, ATTACK], "state": ATTACK, ATTACK: v} for v in (ATTACK, [ATTACK, "b"])]}
    boxes = {"bands": [{"id": ATTACK, "label": ATTACK, "note": ATTACK, "nodes": [
        {"label": ATTACK, "detail": ATTACK, "note": ATTACK, "figure": ATTACK, "state": ATTACK}]}],
        "edges": [{"frm": ATTACK, "to": ATTACK + "2", "label": ATTACK, "how_known_label": ATTACK}], "caveats": [ATTACK]}
    return [kit.flow_diagram(flows, title=ATTACK, note=ATTACK, scale=scale, names=ATTACK, words=words),
            kit.box_picture(boxes, title=ATTACK, note=ATTACK, scale=scale, words={"table": ATTACK, "between": ATTACK})]


def test_all_text_is_escaped_attributes_and_the_script_s_data_included():
    for piece in hostile_pieces():
        assert "<img" not in piece and "<!--" not in piece and piece.count("<script") == piece.count("</script>") <= 1
        assert not re.search(r"<[^>]*onerror=", re.sub(r'"[^"]*"', '""', piece))
    assert json.loads(re.search(r'class="pk-fl-data">(.*?)</script>', hostile_pieces()[0], re.S)[1])["flows"][0]["c"][0] == ATTACK


def test_nothing_drawn_has_an_id_so_two_on_a_page_cannot_meet():
    assert not any(re.search(r"\sid=", piece) for piece in (flow(KITES), picture(ROOMS)))


def test_a_drawing_is_hidden_from_a_screen_reader_until_the_script_makes_it_work():
    for piece in (flow(KITES), picture(ROOMS)):
        svg = piece[piece.index("<svg"):piece.index("</svg>")]
        assert 'aria-hidden="true"' in svg.split(">")[0] and not re.search(r"role=|tabindex=|<a\b", svg)


def test_the_script_writes_values_as_text_only_and_asks_nothing_a_locked_frame_refuses():
    js = re.search(r"/\* pk:feature flow-diagram \*/(.*?)/\* pk:end flow-diagram \*/", kit._read("kit.js"), re.S)[1]
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\b|[sS]torage|clipboard|history|location", js)
    assert not re.search(r"\bel\([^,()]+,[^,()]+,", js), "el()'s third argument is HTML"


def test_nothing_drawn_here_moves():
    assert not re.search(r"@keyframes|animation|transition", kit._read("diagrams.css"))


def test_the_styles_and_the_script_come_only_with_what_uses_them():
    plain = kit.page("Kites", body="<p>None today.</p>")
    assert "pk-fl-" not in plain and "pk-bx-" not in plain and "pk-dg-" not in plain
    flows, rooms = kit.page("Kites", body=flow(KITES)), kit.page("Rooms", body=picture(ROOMS))
    assert {"count-charts", "flow-diagram"} <= set(kit.features_carried(flows)) and "function flInit(" in flows and ".pk-bx-box" not in flows
    assert {"count-charts", "box-picture"} <= set(kit.features_carried(rooms)) and "function flInit(" not in rooms and ".pk-bx-box" in rooms
    text = kit._read("diagrams.css")
    assert re.findall(r"^/\* pk:(?:feature|end) ([a-z-]+) \*/$", text, re.M) == ["flow-diagram"] * 2 + ["box-picture"] * 2
    assert kit._FENCE.sub("", text) == ""


def test_a_built_page_with_every_diagram_travels_as_one_file(tmp_path):
    dest = tmp_path / "diagrams.html"
    out = subprocess.run([sys.executable, str(ROOT / "examples/diagrams.py"), "-o", str(dest)], capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    assert dest.read_text(encoding="utf-8") == example.build()
