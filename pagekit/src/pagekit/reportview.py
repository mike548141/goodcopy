"""A page of one report view: a staged report on what was found in an IT estate.

``report_page(view)`` draws a report view, the JSON document that takestock
writes for one observation (``takestock view``, described in its
``docs/REPORT-VIEW.md``), as one self-contained page in three parts: a
summary, the architecture, and the whole inventory with the evidence under each row. Nothing is
imported from takestock: this module reads the file's shape, and refuses by name a
``format`` or ``version`` it does not know, and a list or an object that is
something else where the script goes through one (`_INSIDE`).

The page's own words are `reportwords.REPORT_WORDS`, any of which the caller can
replace; its colours come from the brand. The stylesheet is ``report.css`` and
the script ``report.js``, both written into the page.

**What is trusted.** The view is not: it holds names, notes and certificates
collected from other people's machines, so every value in it is escaped on its
way into markup, and the fields that may carry Markdown (`HTML_FIELDS`) are made
into HTML here, by a renderer that lets no markup through but its own. The data
sits in the page as JSON the browser never runs, with every ``<`` written
``\\u003c`` so that no text can end the element it is in. The caller's words may
hold a short list of inline tags and nothing else. ``sections`` are the caller's
own HTML, written as given but for a paragraph or heading left empty.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
from html import escape as _esc
from html import unescape
from pathlib import Path
from typing import Any

from .reportwords import REPORT_WORDS as REPORT_WORDS

FORMAT = "takestock-report-view"
VERSIONS = (1,)

#: Where a caller's own section can go: after this section of this part.
REPORT_SECTIONS = tuple(
    [f"executive:{s}" for s in ("headline", "missing", "sharing", "work", "migration", "estate",
                                "gaps", "decisions")]
    + [f"architect:{s}" for s in ("opening", "classes", "findings", "lifecycle", "programme", "plan",
                                  "declared", "suppliers", "conformance", "keys")])

#: The fields the script writes as HTML, as paths from the top of the view
#: (``[]`` is any list index, ``*`` any object key). Each is Markdown where the
#: view's own ``markdown`` list says so and plain text where it does not; either
#: way what reaches the page is safe HTML.
HTML_FIELDS: tuple[tuple[str, ...], ...] = tuple(tuple(p.split(".")) for p in """
rows.[].disposition_reason
rows.[].notes
rows.[].role
summary.gaps.[]
summary.gap_harvests.[]
summary.flows.channels.[].note
summary.flows.channels.[].legs.[].would_measure
summary.flows.requests.*.note
stages.architect.remediation.rows.[].kind
stages.architect.remediation.rows.[].fix
stages.architect.remediation.kinds.[].kind
stages.architect.remediation.kinds.[].fix
stages.architect.remediation.axes.[].source
stages.architect.remediation.axes.[].note
stages.architect.remediation.order.principle
stages.architect.remediation.order.note
stages.executive.information_sharing.matrix.[].note
stages.executive.information_sharing.requests.[].note
evidence.fixes.*.switch
evidence.fixes.*.breaks
evidence.fixes.*.verdict
evidence.fixes.*.why
evidence.fixes.*.note
evidence.fixes.*.cite
evidence.fixes.*.gloss
evidence.standards.authorities.*.note
evidence.standards.cites.*.[].note
""".split())


class ReportViewError(ValueError):
    """A view, a word or a setting the page cannot be drawn from; the message names it."""


# ── reading the view ─────────────────────────────────────────────────────────

#: What else the script goes through, by section: a name ending in ``[]`` is a list,
#: in ``{}`` an object, and in ``[]{}`` a list of objects. Missing or null is fine.
_INSIDE = """
rows[]{} rows[].flags[] rows[].citations[] rows[].protocol_versions[] rows[].extra{}
observation.failed_collectors[] observation.disposition_set{} observation.carried_scan.measured[]
observation.derived_from.rereads[]{} observation.derived_from.rereads[].readers[]
observation.derived_from.rereads[].collected{}
summary.by_verdict{} summary.gaps[] summary.gap_kinds[] summary.gap_impacts[] summary.gap_impact_kinds[]
summary.gap_harvests[] summary.gap_natures[]
diff.coverage_lost[]{}
stages.executive.posture.by_verdict{} stages.executive.lenses[]{} stages.executive.depth.rows[]{}
stages.executive.missing_encryption.measured_by_protocol{} stages.executive.missing_encryption.exposes{}
stages.executive.missing_encryption.unverified_by_protocol{} stages.executive.warnings.scans_measured[]
stages.executive.information_sharing.totals{} stages.executive.information_sharing.register{}
stages.executive.information_sharing.matrix[]{} stages.executive.information_sharing.matrix[].data_requests[]
stages.executive.information_sharing.requests[]{} stages.executive.information_sharing.requests[].channels[]
stages.executive.information_sharing.headline.outbound_unmeasured_hop.channels[]
stages.executive.information_sharing.headline.unmeasurable.channels[]
stages.executive.information_sharing.headline.unmeasurable.by_compliance{}
stages.executive.information_sharing.by_external_category{} stages.executive.information_sharing.by_information_type{}
stages.executive.information_sharing.kind_labels.*{}
stages.executive.work[]{} stages.executive.work[].effort{} stages.executive.migration_horizon.hardware_by_class{}
stages.executive.migration_horizon.software_by_class{} stages.executive.migration_horizon.unplaced[]{}
stages.executive.estate.reasons[]{} stages.executive.not_measured[]{}
stages.executive.decisions[]{} stages.executive.decisions[].by_track{}
stages.architect.opening.context.finding_binding{} stages.architect.opening.context.partners[]{}
stages.architect.opening.context.partners[].operates[] stages.architect.opening.reading_guide[]{}
stages.architect.opening.keep_and_change.working[]{} stages.architect.opening.keep_and_change.working[].by_verdict{}
stages.architect.opening.keep_and_change.not_working[]{}
stages.architect.opening.picture.bands[]{} stages.architect.opening.picture.bands[].nodes[]{}
stages.architect.opening.picture.legend[]{} stages.architect.opening.picture.edges[]{}
stages.architect.opening.picture.caveats[] stages.architect.opening.picture.overlay.spans[]
stages.architect.by_class[]{} stages.architect.by_class[].by_verdict{} stages.architect.finding_classes{}
stages.architect.lifecycle.by_migration_strategy{} stages.architect.lifecycle.by_support_status{}
stages.architect.programme[]{} stages.architect.shared_keys{}
stages.architect.remediation.totals{} stages.architect.remediation.coverage.by_source{}
stages.architect.remediation.integrity[]{} stages.architect.remediation.decision_owed{}
stages.architect.remediation.axes[]{} stages.architect.remediation.kinds[]{}
stages.architect.remediation.kinds[].sizes{} stages.architect.remediation.kinds[].grouping{}
stages.architect.remediation.kinds[].finding_classes{} stages.architect.remediation.kinds[].sources[]
stages.architect.remediation.rows[]{} stages.architect.remediation.rows[].actions{}
stages.architect.remediation.rows[].leverage{} stages.architect.remediation.rows[].end_condition{}
stages.architect.remediation.rows[].finding_classes{}
stages.architect.declared_infrastructure[]{} stages.architect.declared_infrastructure[].crypto[]
stages.architect.no_control.levers[]{} stages.architect.no_control.classes[]{} stages.architect.no_control.passive{}
stages.architect.no_control.counts{} stages.architect.no_control.rows[]{} stages.architect.no_control.rows[].uses[]
stages.architect.no_control.rows[].carries{} stages.architect.no_control.rows[].measured{}
stages.architect.no_control.rows[].levers[]{} stages.architect.no_control.register[]{}
stages.architect.no_control.gaps[]{} stages.architect.no_control.gaps[].names[]
stages.architect.no_control.undeclared.loudest[]{} stages.architect.no_control.handoff[]{}
stages.architect.no_control.handoff[].names[]
stages.architect.standards_conformance.standard{} stages.architect.standards_conformance.counts{}
stages.architect.standards_conformance.domains[] stages.architect.standards_conformance.failing[]{}
stages.architect.standards_conformance.failing[].subjects[] stages.architect.standards_conformance.met[]{}
stages.architect.standards_conformance.met[].subjects[] stages.architect.standards_conformance.unmeasurable[]{}
stages.architect.standards_conformance.unmeasurable[].subjects[]
stages.architect.standards_conformance.unmeasurable[].subject_notes{}
stages.engineer.work_unit_assets.*[]
evidence.rows[]{} evidence.rows[].cmd[] evidence.rows[].raw[] evidence.rows[].fl.channels[]
evidence.rows[].fl.shown[]{} evidence.rows[].fl.data_requests[]
evidence.kinds{} evidence.states{} evidence.fixes.*{} evidence.standards.status_notes{}
evidence.standards.cites.*[]{}
labels.verdicts[] labels.tracks{} labels.sources{} labels.end_conditions.acceptance_tracks[]
labels.gaps.kinds.*[] labels.gaps.impacts.*[] labels.gaps.natures.*[]
labels.gaps.impact_unwritten{} labels.gaps.nature_unstated{}
""".split()

_SHAPE: dict[str, type] = {"observation": dict, "rows": list, "summary": dict, "stages": dict,
                           "evidence": dict, "labels": dict}
#: The words the page cannot do without; the rest of a view may be missing.
_LABELS = """verdicts tracks basis_decided sources same_fact end_conditions.until_template end_conditions.until_note
end_conditions.open_text end_conditions.open_note gaps.kinds gaps.impacts gaps.impact_unwritten gaps.natures
gaps.nature_unstated""".split()


def _read(view: Mapping[str, Any] | str | Path) -> dict[str, Any]:
    if isinstance(view, (str, Path)):
        try:
            view = json.loads(Path(view).read_text(encoding="utf-8"))
        except ValueError as exc:
            raise ReportViewError(f"the view is not JSON: {exc}") from exc
    if not isinstance(view, Mapping):
        raise ReportViewError("a view is a JSON object")
    if view.get("format") != FORMAT:
        raise ReportViewError(f"this page reads the format {FORMAT!r}, not {view.get('format')!r}")
    version = view.get("version")
    if isinstance(version, bool) or version not in VERSIONS:
        raise ReportViewError(f"this page reads version {', '.join(map(str, VERSIONS))} of {FORMAT}, "
                              f"not {version!r}")
    for key, kind in _SHAPE.items():
        if not isinstance(view.get(key), kind):
            raise ReportViewError(f"the view's {key!r} must be {'a list' if kind is list else 'an object'}")
    for name in _LABELS:
        node: Any = view["labels"]
        for step in name.split("."):
            node = node.get(step) if isinstance(node, Mapping) else None
        if node is None:
            raise ReportViewError(f"the view's 'labels' has no {name}")
    for path in _INSIDE:
        _check(view, re.findall(r"\w+|\[\]|\{\}|\*", path), "")
    return dict(view)


def _check(node: Any, path: Sequence[str], where: str) -> None:
    """Refuses, by name, a list or an object that is something else."""
    if not path:
        return
    step, rest = path[0], path[1:]
    if step == "[]":
        if not isinstance(node, list):
            raise ReportViewError(f"the view's '{where}' must be a list")
        for item in node if rest else []:
            _check(item, rest, f"{where}[]")
        return
    if not isinstance(node, Mapping):
        raise ReportViewError(f"the view's '{where}' must be an object")
    if step != "{}":
        for key in node if step == "*" else [step]:
            if node.get(key) is not None:
                _check(node[key], rest, f"{where}.{key}" if where else key)


def _rewrite(node: Any, path: Sequence[str], fn: Callable[[Any], Any], where: str) -> Any:
    """A copy of ``node`` with ``fn`` applied to what is at ``path`` in it.

    A list or an object of the wrong kind on the way is refused: the script
    would find its text where nothing here had made it safe."""
    if node is None:
        return None
    if not path:
        return fn(node)
    step, rest = path[0], path[1:]
    if step == "[]":
        if not isinstance(node, list):
            raise ReportViewError(f"the view's '{where}' must be a list")
        return [_rewrite(v, rest, fn, f"{where}[]") for v in node]
    if not isinstance(node, Mapping):
        raise ReportViewError(f"the view's '{where}' must be an object")
    if step == "*":
        return {k: _rewrite(v, rest, fn, f"{where}.*") for k, v in node.items()}
    if step not in node:
        return node
    return {**node, step: _rewrite(node[step], rest, fn, f"{where}.{step}" if where else step)}


# ── Markdown ─────────────────────────────────────────────────────────────────

_INLINE = re.compile(r"\*\*(?P<strong>.+?)\*\*"
                     r"|(?<![*\w])\*(?P<em>[^*\n]+?)\*(?![*\w])"
                     r"|`(?P<code>[^`]+?)`"
                     r"|\[(?P<text>[^\[\]]+)\]\((?P<url>[^()]+)\)")
_NUMBERED = re.compile(r"\d+\.\s+(.*)")


def _inline(text: str) -> str:
    """Emphasis, code spans and links; everything else as it is written.
    A link keeps its address only when that is http or https."""
    out, at = [], 0
    for m in _INLINE.finditer(text):
        out.append(_esc(text[at:m.start()]))
        at = m.end()
        if m["strong"] is not None:
            out.append(f"<strong>{_inline(m['strong'])}</strong>")
        elif m["em"] is not None:
            out.append(f"<em>{_inline(m['em'])}</em>")
        elif m["code"] is not None:
            out.append(f"<code>{_esc(m['code'])}</code>")
        elif m["url"].strip().lower().startswith(("http://", "https://")):
            out.append(f'<a href="{_esc(m["url"].strip())}" rel="noopener noreferrer" target="_blank">'
                       f"{_inline(m['text'])}</a>")
        else:
            out.append(_inline(m["text"]))
    return "".join(out) + _esc(text[at:])


def _is_row(line: str) -> bool:
    return line.startswith("|") and line.endswith("|") and line.count("|") >= 2


def _table(lines: Sequence[str]) -> str:
    rows = [[c.strip() for c in line.strip("|").split("|")] for line in lines]
    rows = [r for r in rows if not all(re.fullmatch(r":?-+:?", c) for c in r)]
    if not rows:
        return ""
    width = max(map(len, rows))

    def cells(row: list[str], tag: str) -> str:
        return "<tr>" + "".join(f"<{tag}>{_inline(c)}</{tag}>" for c in row + [""] * (width - len(row))) + "</tr>"
    return (f'<table class="mdtable"><thead>{cells(rows[0], "th")}</thead>'
            f'<tbody>{"".join(cells(r, "td") for r in rows[1:])}</tbody></table>')


def _markdown(text: str) -> str:
    """A field's Markdown as HTML: paragraphs, lists, headings, quotes, tables and
    code blocks. Every line break ends a paragraph, since a field holds no
    wrapped lines. A field of one paragraph is given without a ``<p>``."""
    blocks: list[tuple[str, str]] = []
    lines = [line.strip() for line in text.split("\n")]
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if line.startswith("```"):
            end = next((j for j in range(i, len(lines)) if lines[j].startswith("```")), len(lines))
            blocks.append(("", "<pre>" + _esc("\n".join(text.split("\n")[i:end])) + "</pre>"))
            i = end + 1
        elif _is_row(line):
            end = next((j for j in range(i, len(lines)) if not _is_row(lines[j])), len(lines))
            blocks.append(("", _table(lines[i - 1:end])))
            i = end
        elif not line or (len(line) >= 3 and set(line) == {"-"}):
            continue
        elif line.startswith("#") and line.strip("# "):
            # The page's own headings run to h3, so a field's start at h4.
            tag = "h" + "445566"[min(len(line) - len(line.lstrip("#")), 6) - 1]
            blocks.append(("", f"<{tag}>{_inline(line.lstrip('#').strip())}</{tag}>"))
        elif line.startswith(("- ", "* ")):
            blocks.append(("ul", f"<li>{_inline(line[2:].strip())}</li>"))
        elif m := _NUMBERED.fullmatch(line):
            blocks.append(("ol", f"<li>{_inline(m[1].strip())}</li>"))
        elif line.startswith(">"):
            blocks.append(("", f"<blockquote>{_inline(line.lstrip('> ').strip())}</blockquote>"))
        else:
            blocks.append(("p", _inline(line)))
    if len(blocks) == 1 and blocks[0][0] == "p":
        return blocks[0][1]
    out, listing = [], ""
    for kind, html in blocks:
        if listing and kind != listing:
            out.append(f"</{listing}>")
            listing = ""
        if kind in ("ul", "ol") and not listing:
            out.append(f"<{kind}>")
            listing = kind
        out.append(f"<p>{html}</p>" if kind == "p" else html)
    return "".join(out) + (f"</{listing}>" if listing else "")


def _safe_html(view: dict[str, Any], rewrite: Callable[[str], str] | None) -> dict[str, Any]:
    """The view with every field in `HTML_FIELDS` made into HTML."""
    marked = {tuple(map(str, p)) for p in view.get("markdown") or [] if isinstance(p, list)}
    say = rewrite or (lambda text: text)

    def markdown(value: Any) -> str:
        return _markdown(say(value)) if isinstance(value, str) else _esc(str(value))

    def plain(value: Any) -> str:
        return _esc(say(value) if isinstance(value, str) else str(value))
    for path in HTML_FIELDS:
        view = _rewrite(view, path, markdown if path in marked else plain, "")
    return view


# ── the estate picture ───────────────────────────────────────────────────────

_WIDTH, _PAD, _GAP, _ACROSS = 900, 16, 14, 3
_BOX_W = (_WIDTH - 2 * _PAD - (_ACROSS - 1) * _GAP) // _ACROSS
_BOX_H, _BAND_HEAD, _BAND_GAP = 108, 30, 12


def _lines(text: Any, width: int) -> int:
    """How many lines the script's ``svgWrap`` breaks ``text`` into."""
    lines, used = 1, 0
    for word in str(text or "").split():
        if used and used + 1 + len(word) > width:
            lines, used = lines + 1, len(word)
        else:
            used += len(word) + (1 if used else 0)
    return lines


def _box_height(node: Mapping[str, Any]) -> int:
    """The height a box needs for its words, never cutting one short."""
    unmeasured = node.get("state_declared") or node.get("state") == "unmeasured"
    first, second = ("note", "detail") if unmeasured else ("detail", "note")
    words = node.get(first) or node.get(second)
    return max(_BOX_H, 20 + 18 * _lines(node.get("label"), 30) + 17 * _lines(words, 32) + 18)


def _lay_out(picture: Any) -> dict[str, Any]:
    """The picture's bands and boxes with their places: bands down the page in the
    order given, boxes three to a row, each row as tall as its tallest box."""
    if not isinstance(picture, Mapping):
        raise ReportViewError("the view's 'stages.architect.opening.picture' must be an object")
    if not picture:
        return {}
    bands, y = [], _PAD
    for band in picture.get("bands") or []:
        nodes, placed, top = band.get("nodes") or [], [], y + _BAND_HEAD
        rows = [nodes[i:i + _ACROSS] for i in range(0, len(nodes), _ACROSS)] or [[]]
        for row in rows:
            height = max(map(_box_height, row), default=_BOX_H)
            placed += [{**n, "x": _PAD + i * (_BOX_W + _GAP), "y": top, "w": _BOX_W, "h": height}
                       for i, n in enumerate(row)]
            top += height + _GAP
        height = top - _GAP + _PAD - y
        bands.append({**band, "nodes": placed, "x": 0, "y": y, "w": _WIDTH, "h": height})
        y += height + _BAND_GAP
    return {**picture, "bands": bands, "width": _WIDTH, "height": y - _BAND_GAP + _PAD}


# ── colours ──────────────────────────────────────────────────────────────────

_PAGE = {"light": "#ffffff", "dark": "#16181d"}
_CARD = {"light": "#f7f7f8", "dark": "#1e2128"}

#: Each verdict: its fill and the text on it in each scheme, and the pattern that
#: tells it apart in a bar without colour. ``n/a`` is pale on purpose (it is not a
#: judgement), so it also has a darker colour for text.
_VERDICTS: dict[str, dict[str, str]] = {
    "weak": {"light": "#c4142c", "on_light": "#ffffff", "dark": "#ff8f96", "on_dark": "#16181d"},
    "acceptable": {"light": "#9a5b09", "on_light": "#ffffff", "dark": "#f0a94a", "on_dark": "#16181d",
                   "pattern": "45deg,rgba(255,255,255,.42) 0 4px,transparent 4px 9px"},
    "strong": {"light": "#0f6b41", "on_light": "#ffffff", "dark": "#5cd39a", "on_dark": "#16181d",
               "pattern": "-45deg,rgba(255,255,255,.42) 0 4px,transparent 4px 9px"},
    "pqc": {"light": "#6d28d9", "on_light": "#ffffff", "dark": "#c4a2fb", "on_dark": "#16181d",
            "pattern": "90deg,rgba(255,255,255,.45) 0 3px,transparent 3px 8px"},
    "unknown": {"light": "#5f5f5f", "on_light": "#ffffff", "dark": "#b6b6b6", "on_dark": "#16181d",
                "pattern": "0deg,rgba(255,255,255,.45) 0 3px,transparent 3px 7px"},
    "n/a": {"light": "#e8e8ea", "on_light": "#3f3f46", "dark": "#3a3d45", "on_dark": "#d7d9de",
            "ink_light": "#4b5563", "ink_dark": "#cbd5e1",
            "pattern": "-45deg,rgba(0,0,0,.26) 0 3px,transparent 3px 8px"},
}

#: Each track's fill, light and dark: warmer the sooner, and never a verdict's
#: colour. A track with none here or in ``track_colours`` is grey.
_TRACKS: dict[str, tuple[str, str]] = {
    "critical": ("#9e0316", "#ff5f6f"),
    "wave-1": ("#8a6d1f", "#dfbc5e"),
    "wave-2": ("#7a6529", "#d3b46f"),
    "wave-3": ("#6b6136", "#c7b489"),
    "accept-replacement-planned": ("#2f5fbf", "#618adc"),
    "defer-migration": ("#0e7d8c", "#4bdef1"),
    "pqc-migrate": ("#7c3aed", "#a170f5"),
    "no-action": ("#1b7f4d", "#5edf9b"),
    "accept-no-alternative": ("#5b6570", "#9aa6b4"),
    "retire-planned": ("#9c3d6e", "#ee8fb6"),
}
_OTHER_TRACK = ("#5b6570", "#9aa6b4")
_USAGE = {"high": ("#a1451b", "#f08a5d"), "unknown": ("#7a6420", "#d8bb63"), "low": ("#616b76", "#98a4b2")}

#: How much of a brand colour is kept, in hundredths, before dark mode lightens it
#: further to be readable. ``divider`` never carries text.
_DARK_KEEP = {"primary": 72, "secondary": 60, "accent": 70, "attention": 70, "neutral": 45, "divider": 85}


def _slug(name: Any) -> str:
    """A name as part of a class (the script's ``vslug``)."""
    return re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-") or "x"


def _on(fill: str) -> str:
    """Black or white, whichever reads better on ``fill``."""
    from . import contrast
    return "#ffffff" if contrast(fill, "#ffffff") >= contrast(fill, "#000000") else "#000000"


def _both(light: str, dark: str) -> str:
    return f":root{{{light}}}\n@media(prefers-color-scheme:dark){{:root{{{dark}}}}}"


def _status_css(tracks: Mapping[str, tuple[str, str]]) -> str:
    """The rules for the tracks, the verdicts and the usage bands."""
    from . import contrast
    slugs = {_slug(k): v for k, v in tracks.items()}
    out = [_both(*("".join(f"--disp-{k}:{v[i]};--disp-{k}-on:{_on(v[i])};" for k, v in slugs.items())
                   for i in (0, 1))),
           "".join(f".disp-pill.{k}{{--dc:var(--disp-{k});--dco:var(--disp-{k}-on)}}" for k in slugs)]

    def verdicts(scheme: str) -> str:
        css = ""
        for k, v in _VERDICTS.items():
            s, fill = f"--verdict-{_slug(k)}", v[scheme]
            # A fill too close to the page to show its own edge gets a drawn one.
            edge = fill if contrast(fill, _PAGE[scheme]) >= 3 else "var(--line-strong)"
            css += f"{s}:{fill};{s}-on:{v[f'on_{scheme}']};{s}-ink:{v.get(f'ink_{scheme}', fill)};{s}-line:{edge};"
        return css
    out += [_both(verdicts("light"), verdicts("dark")),
            "".join(f".v-{s}{{--vc:var(--verdict-{s});--von:var(--verdict-{s}-on);--vink:var(--verdict-{s}-ink);"
                    f"--vline:var(--verdict-{s}-line)}}.vtext-{s}{{color:var(--verdict-{s}-ink)}}"
                    for s in map(_slug, _VERDICTS)),
            "".join(f'.stack div[data-v="{k}"],.legend i[data-v="{k}"]'
                    f"{{background-image:repeating-linear-gradient({v['pattern']})}}"
                    for k, v in _VERDICTS.items() if "pattern" in v)]
    out += [_both(*("".join(f"--usage-{k}:{v[i]};" for k, v in _USAGE.items()) for i in (0, 1))),
            "".join(f".usage-{k}{{border-color:var(--usage-{k});color:var(--usage-{k})}}" for k in _USAGE)]
    return "\n".join(out)


def _brand_css(brand: Mapping[str, Any] | None) -> str:
    """The brand's colours for both schemes: each as given (lightened for dark), a
    version of it readable as text on a card, and the text to write on it."""
    from . import NEUTRAL_BRAND, contrast, mix
    palette = {**NEUTRAL_BRAND["palette"], **{k: str(v).strip() for k, v in ((brand or {}).get("palette") or {}).items()
                                              if k in NEUTRAL_BRAND["palette"] and v}}
    font = str((brand or {}).get("font") or NEUTRAL_BRAND["font"]).strip()
    if re.search(r"[;{}<>]", font):
        raise ValueError(f"font stack may not contain ; {{ }} < >: {font!r}")

    def readable(colour: str, toward: str, card: str, keep: int, need: float) -> str:
        """``colour`` moved toward black or white a hundredth at a time until it is."""
        for kept in range(keep, -1, -1):
            moved = mix(colour, toward, (100 - kept) / 100)
            if contrast(moved, card) >= need:
                break
        return moved
    light = dark = ""
    for k, colour in palette.items():
        light += (f"--brand-{k}:{colour};--brand-{k}-text:{readable(colour, '#000000', _CARD['light'], 100, 4.5)};"
                  f"--brand-{k}-on:{_on(colour)};")
        fill = readable(colour, "#ffffff", _CARD["dark"], _DARK_KEEP[k], 3.0 if k == "divider" else 4.5)
        text = readable(colour, "#ffffff", _CARD["dark"], _DARK_KEEP[k], 4.5)
        dark += f"--brand-{k}:{fill};--brand-{k}-text:{text};--brand-{k}-on:{_on(fill)};"
    return _both(f"{light}--brand-font:{font}", dark)


# ── what the caller says ─────────────────────────────────────────────────────

_TAG = re.compile(r"</?(?:b|i|em|strong|code)>|<br>|<span class=\"[\w -]+\">|</span>")
_FIELD = re.compile(r"\{(\w+)\}")
#: Fields the page fills in a word whose default leaves them out: the s of a plural.
_ALSO = {"suppliers_flows": {"s"}, "suppliers_flows_parties": {"s"}}


def _words(given: Mapping[str, str] | None) -> dict[str, str]:
    """The page's words with the caller's over them, each checked."""
    for key, text in (given or {}).items():
        if key not in REPORT_WORDS:
            raise ReportViewError(f"the page has no word named {key!r}")
        if not isinstance(text, str):
            raise ReportViewError(f"the word {key!r} must be text")
        if "<" in _TAG.sub("", text):
            raise ReportViewError(f"the word {key!r} holds a tag other than b, i, em, strong, code, br and span class")
        extra = set(_FIELD.findall(text)) - set(_FIELD.findall(REPORT_WORDS[key])) - {"org"} - _ALSO.get(key, set())
        if extra:
            raise ReportViewError(f"the word {key!r} names {{{'}, {'.join(sorted(extra))}}}, which the page does not fill in there")
    return {**REPORT_WORDS, **(given or {})}


def _said(word: str, org: str) -> str:
    """A word written into the page here, not by the script, with its ``{org}``."""
    return word.replace("{org}", _esc(org or "the organisation"))


def _plain(word: str) -> str:
    """A word's text without its tags, for a place that can hold none."""
    return unescape(re.sub(r"<[^>]*>", "", word))


def _stamp(view: Mapping[str, Any], given: Mapping[str, Any] | None) -> dict[str, Any]:
    """What tells this copy from another, from the run record; ``given`` over it."""
    run, sources = view["observation"], view["labels"].get("sources") or {}
    derived, basis = run.get("derived_from") or {}, run.get("disposition_set") or {}

    def readers(step: Mapping[str, Any]) -> str:
        on = step.get("collected") or {}
        return " · ".join(str(sources.get(r) or r) + (f" (collected {on[r]})" if on.get(r) else "")
                          for r in step.get("readers") or [])
    return {"observed": derived.get("observation") or run.get("timestamp") or "",
            "rereads": [{"at": s.get("at") or "", "readers": readers(s)} for s in derived.get("rereads") or []],
            "scans_measured": ", ".join(map(str, (run.get("carried_scan") or {}).get("measured") or [])),
            "rendered_at": basis.get("rendered_at") or "", "decisions_applied": basis.get("rendered") or "",
            "tool": run.get("tool") or "", **(given or {})}


def _org(view: Mapping[str, Any]) -> str:
    """Whose estate it is, in the view's own words."""
    return str((view["stages"].get("executive") or {}).get("org") or view["observation"].get("org") or "")


def _masthead(view: Mapping[str, Any], brand: Mapping[str, Any] | None, words: Mapping[str, str]) -> tuple[str, str]:
    """The top of the page, and its title."""
    from . import logo_uri
    b, first = brand or {}, view["stages"].get("executive") or {}
    name, other = str(b.get("name") or "").strip(), str(b.get("name_te_reo") or b.get("name_alt") or "").strip()
    org = str(view["observation"].get("org") or _org(view))
    title = str(first.get("title") or _plain(_said(words["title"], _org(view))))
    out = ""
    if logo := logo_uri(b.get("logo")):
        out += f'<img class="brandmark" src="{logo}" alt="{_esc(f"{name} logo" if name else "Logo")}">'
    if name:
        out += f'<div class="brandorg">{_esc(name)}{f" · {_esc(other)}" if other else ""}</div>'
    when = f" · {first['observed_human']}" if first.get("observed_human") else ""
    out += (f'<h1><span id="doctitle">{_esc(title)}</span></h1>'
            f'<div class="docsub" id="docsub">{_esc(str(first.get("subtitle") or ""))}</div>'
            f'<div class="sub" id="sub">{_esc(org + when)}</div>')
    return out, title + (f" — {org}" if org else "")


# ── the page ─────────────────────────────────────────────────────────────────

_PAGE_HTML = """<!doctype html><html lang="@@LANG@@"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>@@TITLE@@</title>
<style>
@@CSS@@</style></head><body>
<header>@@MASTHEAD@@</header>
<noscript><p class="wrap">@@NOSCRIPT@@</p></noscript>
<div id="banners"></div>
<nav class="stagenav" id="stagenav" role="tablist" aria-label="Report stage"></nav>
<div class="wrap">
  <section class="stage exec" id="stage-executive"></section>
  <section class="stage" id="stage-architect" hidden></section>
  <section class="stage" id="stage-engineer" hidden>
  <div class="cards" id="cards"></div>
  <div class="gaps" id="gaps"></div>
  <div class="tabs" id="tabs" role="tablist" aria-label="Report view" hidden></div>
  <div id="panel-inventory">
    <div class="controls">
      <input id="q" placeholder="@@FILTER@@" style="min-width:240px">
      <select id="state"><option value="">all states</option></select>
      <select id="verdict"><option value="">all verdicts</option></select>
      <select id="srcclass"><option value="">all provenance</option></select>
      <select id="disposition"><option value="">all dispositions</option></select>
      <select id="group">@@GROUPS@@</select>
    </div>
    <p class="printnote">@@PRINTNOTE@@</p>
    <table id="invtable"><thead><tr>@@COLUMNS@@<th>Detail / flags</th></tr></thead>
    </table>
  </div>
  <div id="panel-work" hidden></div>
  <div id="panel-gaps" hidden></div>
  </section>
</div>
<footer id="sources"></footer>
<script type="application/json" id="report-data">@@DATA@@</script>
<script>
@@JS@@</script></body></html>"""

_GROUPS = (("service", "service (protocol / port)"), ("software", "software"), ("data_state", "data state"),
           ("category", "CT category"), ("protocol", "protocol"), ("disposition", "disposition"),
           ("source_class", "source class"))
_COLUMNS = (("name", "Asset / group"), ("verdict", "Verdict"), ("source_class", "Provenance"),
            ("disposition", "Disposition"), ("effort", "Effort"), ("protocol", "Proto"), ("version", "Version"),
            ("usage_count", "Usage"))


def _fill(template: str, values: Mapping[str, str]) -> str:
    """Every ``@@NAME@@`` replaced in one pass, so a value is never read for another."""
    return re.sub(r"@@([A-Z]+)@@", lambda m: values[m[1]], template)


def _no_comments(text: str) -> str:
    return re.sub(r"\n{2,}", "\n", re.sub(r"/\*.*?\*/", "", text, flags=re.S)).lstrip("\n")


def report_page(view: Mapping[str, Any] | str | Path, *, words: Mapping[str, str] | None = None,
                brand: Mapping[str, Any] | None = None, bodies: Iterable[Mapping[str, str]] = (),
                stamp: Mapping[str, Any] | None = None, sections: Mapping[str, str] | None = None,
                track_colours: Mapping[str, tuple[str, str]] | None = None,
                rewrite: Callable[[str], str] | None = None, lang: str = "en-NZ") -> str:
    """One self-contained page of a report view.

    ``view`` is the view, or the path of its JSON file. ``words`` replaces any
    of `REPORT_WORDS`. ``brand`` is the brand dict every page here takes.
    ``bodies`` explains the evidence at the foot of the page, each ``{"name",
    "what"}``. ``stamp`` adds to or replaces what identifies this copy there
    (``grading`` is not in the view, and names what graded it). ``sections`` is
    HTML of the caller's own, each placed after one of `REPORT_SECTIONS`.
    ``track_colours`` is ``{track: (light, dark)}``. ``rewrite`` is called on the
    text of each of `HTML_FIELDS` before its Markdown is read, for a caller that
    says things its own way.

    Raises `ReportViewError` for a view, a word or a section it cannot use."""
    from . import _read as asset
    if not re.fullmatch(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})*", lang):
        raise ReportViewError(f"not a language tag: {lang!r}")
    unknown = sorted(set(sections or {}) - set(REPORT_SECTIONS))
    if unknown:
        raise ReportViewError(f"no place named {', '.join(unknown)}; the places are {', '.join(REPORT_SECTIONS)}")
    v = _safe_html(_read(view), rewrite)
    v = _rewrite(v, ("stages", "architect", "opening", "picture"), _lay_out, "")
    said = _words(words)
    # The page shows which set of decisions it was made with and never the view's two
    # sentences on whether that set has changed, so its data does not hold them.
    if basis := v["observation"].get("disposition_set"):
        v["observation"] = {**v["observation"], "disposition_set": {**basis, "headline": "", "note": ""}}
    masthead, title = _masthead(v, brand, said)
    tracks = dict(track_colours or {})
    for track in [*_TRACKS, *(v["labels"].get("tracks") or {})]:
        tracks.setdefault(track, _TRACKS.get(track, _OTHER_TRACK))
    css = _fill(_no_comments(asset("report.css")), {"STATUS": _status_css(tracks), "BRAND": _brand_css(brand)})
    data = {"org": _org(v),
            **{k: v.get(k) for k in ("rows", "summary", "observation", "diff", "stages", "evidence", "labels")},
            "bodies": [{"name": str(b["name"]), "what": str(b["what"])} for b in bodies],
            "stamp": _stamp(v, stamp), "words": said, "sections": dict(sections or {})}
    try:
        packed = json.dumps(data, default=str, allow_nan=False)
    except ValueError as exc:
        raise ReportViewError(f"the view cannot be written as JSON: {exc}") from exc
    return _fill(_PAGE_HTML, {
        "LANG": lang, "TITLE": _esc(title), "CSS": css, "MASTHEAD": masthead,
        "NOSCRIPT": _said(said["no_script"], _org(v)), "FILTER": _esc(_plain(_said(said["filter_hint"], _org(v)))),
        "GROUPS": "".join(f'<option value="{k}">group: {name}</option>' for k, name in _GROUPS),
        "PRINTNOTE": _said(said["print_note"], _org(v)),
        "COLUMNS": "".join(f'<th data-k="{k}">{name}</th>' for k, name in _COLUMNS),
        "DATA": packed.replace("<", "\\u003c"),
        "JS": _no_comments(asset("report.js"))})


# ── drawing for a caller's own section ───────────────────────────────────────

_TONES = {"primary": "s1", "secondary": "s2", "neutral": "s3"}
_CHEVRON = ('<svg class="chev" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" focusable="false">'
            '<path d="M5.75 3.5 10.25 8 5.75 12.5" fill="none" stroke="currentColor" stroke-width="2" '
            'stroke-linecap="round" stroke-linejoin="round"/></svg>')


def _px(value: float) -> str:
    """A coordinate to one decimal place, a half going up as a browser's ``toFixed`` does."""
    return str(Decimal(value).quantize(Decimal("0.1"), ROUND_HALF_UP))


def _num(value: float) -> str:
    return f"{value:,.3f}".rstrip("0").rstrip(".")


def report_chart(months: Sequence[str], series: Iterable[Mapping[str, Any]], *, label: str, top: float,
                 missing: Iterable[str] = (), missing_title: str = "{month}: no value",
                 divide: tuple[str, str] | None = None, marks: Iterable[tuple[str, str]] = (),
                 unit: str = "", height: int = 250) -> str:
    """A line chart of values by month, in the report page's style, for ``sections``.

    ``months`` is the whole axis, in order. Each of ``series`` is ``{"points":
    [{"month", "value", "title"}], "tone": "primary" | "secondary" | "neutral",
    "name", "dots": bool}``: ``name`` is written at the end of the line, and
    ``dots`` draws points with their values and no line. A month with no
    point leaves a gap in its line. The ``missing`` months are shaded. ``divide`` is ``(month, words)``, a dashed
    line before that month; ``marks`` are ``(month, title)`` crosses for a figure
    given and not drawn. ``top`` is the value at the top of the axis."""
    series = list(series)
    if not months:
        return ""
    width, left, above, below = 940, 48, 16, 34
    right = max([120.0] + [len(s.get("name") or "") * 7.5 + 22 for s in series])
    pw, ph, n = width - left - right, height - above - below, len(months)
    at = {m: i for i, m in enumerate(months)}
    half = (pw / (n - 1) if n > 1 else pw) / 2

    def x(i: int) -> float:
        return left + (i * pw / (n - 1) if n > 1 else pw / 2)

    def y(v: float) -> float:
        return above + ph * (1 - v / top)
    out = "".join(f'<rect class="nomeas" x="{_px(x(at[m]) - half)}" y="{above}" width="{_px(half * 2)}" '
                  f'height="{_px(ph)}"><title>{_esc(missing_title.replace("{month}", m))}</title></rect>'
                  for m in missing if m in at)
    for t in range(5):
        v = top * t / 4
        out += (f'<line class="gline" x1="{left}" x2="{width - right:g}" y1="{_px(y(v))}" y2="{_px(y(v))}"/>'
                f'<text class="axis" x="{left - 6}" y="{_px(y(v) + 4)}" text-anchor="end">{_num(v)}{_esc(unit)}</text>')
    every = max(1, -(-n // 9))
    out += "".join(f'<text class="axis" x="{_px(x(i))}" y="{height - 8}" text-anchor="middle">{_esc(m)}</text>'
                   for i, m in enumerate(months)
                   if i % every == 0 or (i == n - 1 and (n - 1) % every >= every / 2))
    if divide and divide[0] in at:
        line = _px(x(at[divide[0]]) - half)
        out += (f'<line class="divide" x1="{line}" x2="{line}" y1="{above}" y2="{above + ph}"/>'
                f'<text class="axis" x="{_px(float(line) + 5)}" y="{above + 12}">{_esc(divide[1])}</text>')
    ends: list[list[Any]] = []
    for s in series:
        tone, dots = _TONES[s.get("tone") or "primary"], bool(s.get("dots"))
        points = [p for p in s.get("points") or [] if p["month"] in at and p.get("value") is not None]
        runs: list[list[Mapping[str, Any]]] = []
        for p in points:
            if runs and at[p["month"]] - at[runs[-1][-1]["month"]] <= 1:
                runs[-1].append(p)
            else:
                runs.append([p])
        if not dots:
            out += "".join(f'<polyline class="ln {tone}" points="'
                           + " ".join(f"{_px(x(at[p['month']]))},{_px(y(p['value']))}" for p in run) + '"/>'
                           for run in runs if len(run) > 1)
        for p in points:
            px, v = x(at[p["month"]]), p["value"]
            title = str(p.get("title") or "") or f"{p['month']}: {_num(v)}"
            out += (f'<circle class="{"dotv" if dots else f"pt {tone}"}" cx="{_px(px)}" cy="{_px(y(v))}" '
                    f'r="{4.5 if dots else 3}"><title>{_esc(title)}</title></circle>')
            if dots:
                out += f'<text class="vlab" x="{_px(px)}" y="{_px(y(v) - 9)}" text-anchor="middle">{_num(v)}</text>'
        if points and s.get("name"):
            ends.append([x(at[points[-1]["month"]]) + 9, y(points[-1]["value"]) + 5, s["name"]])
    ends.sort(key=lambda e: e[1])
    for above_it, end in zip(ends, ends[1:], strict=False):
        end[1] = max(end[1], above_it[1] + 16)
    out += "".join(f'<text class="slab" x="{_px(ex)}" y="{_px(ey)}">{_esc(name)}</text>' for ex, ey, name in ends)
    out += "".join(f'<path class="suspect" d="M{_px(x(at[m]) - 5)} {_px(above + 7)} l10 10 m0 -10 l-10 10">'
                   f"<title>{_esc(title)}</title></path>" for m, title in marks if m in at)
    out += (f'<line class="base" x1="{left}" x2="{width - right:g}" y1="{_px(above + ph)}" y2="{_px(above + ph)}"/>')
    return (f'<div class="trend"><svg viewBox="0 0 {width} {height}" width="100%" role="img" '
            f'aria-label="{_esc(label)}">{out}</svg></div>')


def report_key(items: Iterable[tuple[str, str]]) -> str:
    """A chart's key, for ``sections``: ``(tone, words)`` each, the tone one of
    primary, secondary, neutral, attention, or ``missing`` for the shaded months."""
    style = {t: f"background:var(--brand-{t})" for t in (*_TONES, "attention")}
    style["missing"] = style["neutral"] + ";opacity:.25"
    return ('<div class="piclegend">' + "".join(f'<span><i style="{style[tone]}"></i>{_esc(words)}</span>'
                                                for tone, words in items) + "</div>")


def report_fold(label: str, html: str, ident: str) -> str:
    """HTML behind a button that shows it, for ``sections``; shown on paper."""
    return (f'<button type="button" class="disc trendbtn" aria-expanded="false" aria-controls="{_esc(ident)}">'
            f'{_CHEVRON}<span>{_esc(label)}</span></button><div class="trendrows" id="{_esc(ident)}">{html}</div>')
