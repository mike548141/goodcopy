"""The page of a report view: what it refuses, what it lets into markup, and
that its script draws every section from the example's view.

The page itself is exercised in real engines by `tools/probe.py`."""

from __future__ import annotations

import copy
import html
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Container
from pathlib import Path

import pytest

import pagekit as kit
from pagekit import reportview

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))
import report as example  # noqa: E402

SCRIPT = (ROOT / "src/pagekit/report.js").read_text(encoding="utf-8")
ATTACK = "\"'><img src=x onerror=alert(1)></script><!--"


def view(**changes) -> dict:
    return {**copy.deepcopy(example.VIEW), **changes}


def data_of(page: str) -> dict:
    return json.loads(re.search(r'<script type="application/json" id="report-data">(.*?)</script>', page, re.S)[1])


def field(text: str) -> str:
    """A Markdown field as the page gets it."""
    return reportview._markdown(text)


# ── what it reads ────────────────────────────────────────────────────────────

def test_it_reads_the_view_or_the_path_of_its_file(tmp_path):
    f = tmp_path / "report-view.json"
    f.write_text(json.dumps(example.VIEW), encoding="utf-8")
    assert kit.report_page(f) == kit.report_page(str(f)) == kit.report_page(example.VIEW)


@pytest.mark.parametrize("changes, names", [
    ({"format": "something-else"}, "something-else"), ({"format": None}, "takestock-report-view"),
    ({"version": 2}, "not 2"), ({"version": "1"}, "'1'"), ({"version": True}, "True"),
    ({"rows": {}}, "'rows' must be a list"), ({"stages": None}, "'stages' must be an object"),
    ({"labels": {"verdicts": []}}, "has no tracks"), ({"diff": {"coverage_lost": "x"}}, "diff.coverage_lost"),
    ({"rows": [None]}, "'rows[]' must be an object"),
    ({"evidence": {"fixes": [{"verdict": ATTACK}]}}, "evidence.fixes"),
    ({"summary": {"gaps": ATTACK}}, "summary.gaps"),
    ({"stages": {"architect": {"opening": {"picture": "x"}}}}, "opening.picture"),
])
def test_a_view_it_cannot_read_is_refused_by_name(changes, names):
    with pytest.raises(kit.ReportViewError, match=re.escape(names)):
        kit.report_page(view(**changes))


def test_a_view_with_empty_stages_still_makes_a_page():
    page = kit.report_page(view(stages={"executive": {}, "architect": {}, "engineer": {}}, diff=None))
    assert "<title>Cryptographic bill of materials — Example Observatory</title>" in page


def test_the_caller_s_view_is_not_changed():
    before = copy.deepcopy(example.VIEW)
    kit.report_page(example.VIEW, rewrite=str.upper)
    assert example.VIEW == before


def test_the_example_has_every_section_and_travels_as_one_file():
    page = example.build()
    assert kit.check(page) == []
    assert "@@" not in page and "/*" not in page.split("<script>")[1]


# ── the page's own words ─────────────────────────────────────────────────────

def test_every_word_the_script_names_exists():
    named = set(re.findall(r"sa(?:y|id)\('(\w+)'", SCRIPT)) - {"stage_", "count_"}
    assert len(named) > 200 and named <= set(kit.REPORT_WORDS)


@pytest.mark.parametrize("words, names", [
    ({"no_such_word": "x"}, "no_such_word"), ({"where_heading": 3}, "must be text"), ({"where_heading": "<script>"}, "tag"),
    ({"where_heading": "<b onclick=x>a</b>"}, "tag"), ({"keys_text": "{hosts} hosts"}, "{hosts}")])
def test_a_word_it_cannot_use_is_refused_by_name(words, names):
    with pytest.raises(kit.ReportViewError, match=re.escape(names)):
        kit.report_page(example.VIEW, words=words)


def test_a_section_goes_only_where_the_script_has_a_place_for_it():
    places = {f"{a}:{b}" for a, b in re.findall(r"after\('(\w+)','(\w+)'\)", SCRIPT)}
    assert places == set(kit.REPORT_SECTIONS)
    with pytest.raises(kit.ReportViewError, match="executive:nowhere"):
        kit.report_page(example.VIEW, sections={"executive:nowhere": "<p>x</p>"})


# ── text from the view ───────────────────────────────────────────────────────

def test_no_text_can_end_the_data_or_be_read_for_a_slot():
    rows = [example.row(ATTACK, "weak", notes="@@JS@@ @@DATA@@", version="</script><script>alert(1)</script>")]
    page = kit.report_page(view(rows=rows))
    assert page.count("</script>") == 2 and page.count("<script") == 2
    assert "<" not in re.search(r'id="report-data">(.*?)</script>', page, re.S)[1]
    got = data_of(page)["rows"][0]
    assert (got["name"], got["notes"], got["version"]) == (ATTACK, "@@JS@@ @@DATA@@", rows[0]["version"])


def test_the_fields_written_as_html_are_safe_whether_or_not_the_view_calls_them_markdown():
    for markdown in ([list(p) for p in reportview.HTML_FIELDS], []):
        page = kit.report_page(view(rows=[example.row("a", "weak", notes=f"**b** {ATTACK}", role=[ATTACK])], markdown=markdown))
        got = data_of(page)["rows"][0]
        assert "<img" not in got["notes"] + got["role"]
        assert html.escape(ATTACK) in got["notes"]
        assert got["notes"].startswith("<strong>b</strong>" if markdown else "**b**")


def test_the_masthead_escapes_what_it_is_given():
    stages = {**example.VIEW["stages"], "executive": {"title": ATTACK, "subtitle": ATTACK, "observed_human": ATTACK}}
    page = kit.report_page(view(stages=stages, observation={"org": ATTACK}), brand={"name": ATTACK, "name_te_reo": ATTACK})
    assert "<img" not in page


def test_a_number_json_cannot_write_is_refused():
    with pytest.raises(kit.ReportViewError, match="JSON"):
        kit.report_page(view(rows=[example.row("a", "weak", usage_count=float("nan"))]))


@pytest.mark.parametrize("text, made", [
    ("", ""), ("one line", "one line"), ("**a** *b* `**c**`", "<strong>a</strong> <em>b</em> <code>**c**</code>"),
    ("2*3 and a*b*c", "2*3 and a*b*c"), ("one\ntwo", "<p>one</p><p>two</p>"),
    ("[a](https://example.org/?a=1&b=2)", '<a href="https://example.org/?a=1&amp;b=2" rel="noopener noreferrer" target="_blank">a</a>'),
    ("[a](javascript:alert`1`)", "a"), ("[a](notes/a.md)", "a"),
    ("- a\n- b\n1. c", "<ul><li>a</li><li>b</li></ul><ol><li>c</li></ol>"), ("# a\n### b", "<h4>a</h4><h5>b</h5>"),
    ("> a", "<blockquote>a</blockquote>"), ("```\na <b>\n  c\n```", "<pre>a &lt;b&gt;\n  c</pre>"),
    ("| a | b |\n|---|---|\n| 1 |", '<table class="mdtable"><thead><tr><th>a</th><th>b</th></tr></thead>'
                                    "<tbody><tr><td>1</td><td></td></tr></tbody></table>"),
])
def test_markdown_in_a_field(text, made):
    assert field(text) == made


def test_a_rewrite_reaches_the_fields_that_may_carry_markdown_and_no_others():
    got = data_of(kit.report_page(view(rows=[example.row("a host", "weak", notes="a host")]), rewrite=lambda t: t.replace("host", "machine")))
    assert (got["rows"][0]["notes"], got["rows"][0]["name"]) == ("a machine", "a host")


# ── the page as its script draws it ──────────────────────────────────────────

#: Enough of a document to run the script and keep what it writes.
STUB = r"""
const made={}, all=[];
const thing=id=>({id:id,value:'',hidden:false,style:{},dataset:{},classList:{add(){},remove(){},toggle(){}},add(o){all.push(o)},
  querySelectorAll:()=>[],setAttribute(){},getAttribute:()=>'',focus(){},insertAdjacentHTML(w,h){all.push(h)},
  set innerHTML(h){all.push(h)}});
globalThis.Option=class{constructor(t){this.text=t}};
globalThis.location={hash:''}; globalThis.history={replaceState(){}};
globalThis.document={documentElement:{lang:'en-NZ'},querySelectorAll:()=>[],
  getElementById:id=>id==='report-data'?{textContent:DATA}:(made[id]=made[id]||thing(id))};
"""


def drawn(page: str) -> str:
    """Everything the page's script writes as HTML, run in node."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    code = page.rsplit("<script>", 1)[1].rsplit("</script>", 1)[0]
    held = json.dumps(json.dumps(data_of(page)))
    out = subprocess.run([node, "-"], input=f"const DATA={held};{STUB}\n{{{code}}}\nconsole.log(all.filter(x=>typeof x==='string').join('\\n'))",
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr[-2000:]
    return out.stdout


def test_the_script_draws_every_section_and_leaves_no_gap_in_a_sentence():
    page = drawn(example.build())
    for name in kit.REPORT_WORDS:
        if name.endswith("_heading"):
            words = re.sub(r"\{\w+\}", "", html.unescape(kit.REPORT_WORDS[name])).split(":")[0].strip()
            assert words in page, name
    assert not re.search(r"undefined|NaN|\[object|\{\w+\}|&amp;#x27;", page)
    for asset in example.ROWS:
        assert html.escape(asset["host"] or asset["name"]) in page


def test_a_word_set_to_nothing_leaves_no_empty_heading_or_paragraph():
    for words in ({}, dict.fromkeys(kit.REPORT_WORDS, "")):
        assert not re.search(r"<(p|h[1-6])\b[^>]*></\1>", drawn(example.build(words=words)))
    assert "Read this first." in drawn(example.build(words={"context_intro": "Read this first."}))


def test_every_word_reaches_the_page_and_can_name_the_organisation():
    """Each word in turn is replaced, by one test page with all of them marked."""
    marks = {k: f"{{org}} said {k}. " + "".join(f"{{{f}}}" for f in re.findall(r"\{(\w+)\}", v)) for k, v in kit.REPORT_WORDS.items()}
    pages = []
    for owed in ({"asked": ""}, {"asked": "2041-02-10"}):
        v = view()
        v["stages"]["executive"].pop("title")
        v["stages"]["architect"]["opening"]["picture"].pop("title")
        v["stages"]["executive"]["warnings"].update({} if owed["asked"] else {"active_scan": False})
        v["stages"]["executive"]["information_sharing"]["requests"][0].update(owed)
        v["stages"]["executive"]["information_sharing"]["register"].pop("source")
        v["evidence"]["raw_verified"] = bool(owed["asked"])
        v["diff"]["coverage_lost"][0]["reason"] = ""
        v["stages"]["architect"]["standards_conformance"]["met"][0]["citations_differ"] = True
        v["stages"]["architect"]["standards_conformance"]["unmeasurable"][0].update(reasons_differ=not owed["asked"], details_differ=True)
        v["stages"]["architect"]["remediation"]["rows"][2]["is_work"] = not owed["asked"]
        v["stages"]["architect"]["no_control"]["rows"][0].update({} if owed["asked"] else {"pq_roadmap": "2045", "levers": [], "measured": {}})
        v["stages"]["architect"]["opening"]["picture"]["bands"][1]["nodes"] += [
            example.node("a", "below-baseline", 0, matched=1), example.node("b", "holding", 1, matched=2),
            example.node("c", "unmeasured", 0, state_declared=True)]
        v["stages"]["executive"]["work"] += [{"label": "x", "decided": 1, "proposed": 1, "units": 1}, {"label": "y", "proposed": 1, "units": 1}]
        flags = [["quantum-vulnerable-kex", "quantum-vulnerable-signature"], ["quantum-vulnerable-signature"], []]
        v["rows"] += [example.row(f"{i}", "pqc", flags=f, pqc_deadline="2046", extra={str(n): n for n in range(20)}) for i, f in enumerate(flags)]
        v["evidence"]["standards"]["cites"].update({f"a/{i}": [{"document": "x"}] for i in range(14)})
        v["rows"][0]["citations"] = [f"a/{i}" for i in range(14)]
        page = kit.report_page(v, words=marks, bodies=[{"name": "a", "what": "b"}], stamp={"grading": "x"})
        pages.append(page.split("<script type=")[0] + drawn(page))
    shown = html.unescape("".join(pages))
    assert "{org}" not in shown
    assert [k for k in marks if f"Example Observatory said {k}." not in shown] == []


def test_a_list_or_an_object_of_the_wrong_kind_is_refused_and_nothing_else_stops_the_script():
    """Every list and object of the example in turn is something else: the page is
    refused by name, or its script still runs to the end."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")

    def places(x, path=()):
        if isinstance(x, (dict, list)):
            yield path
            for k, v in (x.items() if isinstance(x, dict) else enumerate(x[:1])):
                yield from places(v, (*path, k))
    runs, asked = [], []
    code = kit.report_page(example.VIEW).rsplit("<script>", 1)[1].rsplit("</script>", 1)[0]
    for path in places(example.VIEW):
        if not path or path[0] == "markdown":
            continue
        for wrong in ("text", 7, [None], ["text"], [], {}, {"a": "b"}, {"a": None}, None):
            v = view()
            at = v
            for k in path[:-1]:
                at = at[k]
            at[path[-1]] = wrong
            try:
                page = kit.report_page(v)
            except kit.ReportViewError as exc:
                assert "must be" in str(exc) or "has no" in str(exc)
                continue
            runs.append(data_of(page))
            asked.append(f"{'.'.join(map(str, path))} = {wrong!r}")
    assert len(runs) > 200
    out = subprocess.run([node, "-"], input=f"const RUNS={json.dumps(runs)},bad=[];RUNS.forEach((r,i)=>{{const DATA=JSON.stringify(r);{STUB}\n"
                         f"try{{{code}}}catch(e){{bad.push([i,String(e)])}}}});console.log(JSON.stringify(bad))",
                         capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    stopped = [f"{asked[i]}: {why}" for i, why in json.loads(out.stdout)]
    assert not stopped, "\n".join(stopped)


#: Values the script looks something up by, left alone so that every branch still runs.
KEYS = {"k", "kind", "citations", "basis", "state", "gap_kinds", "gap_impact_kinds", "gap_natures", "key"}


def hostile(node, name: str = "", numbers: bool = False, spared: Container[str] = KEYS):
    """The view with markup in every text (and, with ``numbers``, in place of every number)."""
    if isinstance(node, dict):
        # An object keyed by words of the estate's own has them in its keys too.
        opened = name in {"measured_by_protocol", "exposes", "by_compliance", "by_external_category", "by_information_type", "effort", "sizes",
                          "software_by_class", "hardware_by_class", "by_track", "by_migration_strategy", "by_support_status", "finding_classes",
                          "by_source", "subject_notes", "extra"}
        return {k + (ATTACK if opened else ""): v if k in spared else hostile(v, k, numbers, spared) for k, v in node.items()}
    if isinstance(node, list):
        return [hostile(v, name, numbers, spared) for v in node]
    if isinstance(node, str):
        return node + ATTACK
    if numbers and isinstance(node, (int, float)) and not isinstance(node, bool):
        return ATTACK
    return node


@pytest.mark.parametrize("numbers, spared", [(False, KEYS), (True, KEYS), (False, ()), (True, ())])
def test_markup_in_any_field_of_the_view_is_only_text_on_the_page(numbers, spared):
    bad = {k: v if k in ("format", "version", "markdown") else hostile(v, k, numbers, spared) for k, v in view().items()}
    page = drawn(kit.report_page(bad, sections={}))
    assert "&lt;img src=x" in page and len(page) > 20_000
    assert not re.search(r"<(?:img|/?script|!--)", page)
    # Nor does any of it reach a tag as an attribute: every tag is whole and the page's own.
    assert not re.search(r"<[^>]*onerror=(?![^\"]*\"[^>]*>)", re.sub(r'"[^"]*"', '""', page))


def test_a_link_to_a_standard_opens_only_a_web_address():
    evidence = copy.deepcopy(example.VIEW["evidence"])
    evidence["standards"]["cites"]["tls/version/tls1.0"][0]["index"] = "javascript:alert(1)"
    page = drawn(kit.report_page(view(evidence=evidence)))
    assert "javascript:" not in page and 'href="https://www.example.org/baseline"' in page


# ── the picture, the colours and the chart ───────────────────────────────────

def test_a_box_of_the_picture_is_tall_enough_for_its_words_and_inside_its_band():
    long = "word " * 60
    laid = reportview._lay_out({"bands": [{"label": "one", "nodes": [{"label": f"n{i}", "state": "holding", "detail": long if i == 4 else "x"}
                                                                    for i in range(7)]}, {"label": "two"}]})
    first, second = laid["bands"]
    boxes = first["nodes"]
    assert [b["x"] for b in boxes[:4]] == [16, 310, 604, 16]
    assert boxes[4]["h"] == boxes[3]["h"] == boxes[5]["h"] > boxes[0]["h"] == 108
    assert all(first["y"] < b["y"] and b["y"] + b["h"] < first["y"] + first["h"] for b in boxes)
    assert second["y"] > first["y"] + first["h"] and laid["height"] > second["y"] + second["h"]


def test_the_picture_wraps_its_words_as_the_script_does():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    wrap = re.search(r"^function svgWrap\(.*?^}", SCRIPT, re.S | re.M)[0]
    texts = ["", "one", "a b c", "x" * 50, "a " * 40, "the quick brown fox jumps over the lazy dog again and again", "x" * 32 + " y"]
    out = subprocess.run([node, "-e", f"{wrap};console.log(JSON.stringify({json.dumps(texts)}.map(t=>Math.max(1,svgWrap(t,32).length))))"],
                         capture_output=True, text=True, timeout=60)
    assert json.loads(out.stdout) == [max(len(reportview.wrap(t, 32)), 1) for t in texts]


def test_text_on_every_fill_can_be_read_in_both_schemes():
    pairs = [(v[s], v[f"on_{s}"]) for v in reportview._VERDICTS.values() for s in ("light", "dark")]
    pairs += [(v.get(f"ink_{s}", v[s]), reportview._CARD[s]) for v in reportview._VERDICTS.values() for s in ("light", "dark")]
    pairs += [(c, reportview._on(c)) for two in reportview._TRACKS.values() for c in two]
    pairs += [(two[i], reportview._PAGE[s])
              for two in [*reportview._TRACKS.values(), *reportview._USAGE.values()] for i, s in enumerate(("light", "dark"))]
    assert [p for p in pairs if kit.contrast(*p) < 4.5] == []


def test_a_track_of_the_view_s_own_has_a_colour_and_the_caller_can_choose_it():
    labels = {**example.VIEW["labels"], "tracks": {"by spring": "By spring"}}
    assert "--disp-by-spring:#5b6570;" in kit.report_page(view(labels=labels))
    assert "--disp-by-spring:#112233;" in kit.report_page(view(labels=labels), track_colours={"by spring": ("#112233", "#aabbcc")})


def test_a_line_breaks_where_a_month_was_not_measured():
    months = ["2040-01", "2040-02", "2040-03", "2040-04", "2040-05"]
    points = [{"month": m, "value": 10} for m in months if m != "2040-03"]
    chart = kit.report_chart(months, [{"name": "a", "points": points}], label="x", top=20, missing=["2040-03"])
    assert chart.count("<polyline") == 2 and chart.count("<circle") == 4 and chart.count('class="nomeas"') == 1
    assert kit.report_chart([], [], label="x", top=1) == ""


def test_what_the_chart_is_given_is_escaped():
    chart = kit.report_chart(["2040-01"], [{"name": ATTACK, "points": [{"month": "2040-01", "value": 1, "title": ATTACK}]}], label=ATTACK, top=2,
                             divide=("2040-01", ATTACK), marks=[("2040-01", ATTACK)], unit="<")
    assert "<img" not in chart + kit.report_key([("primary", ATTACK)]) + kit.report_fold(ATTACK, "", ATTACK)
