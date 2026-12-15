"""An estate map: a layered diagram of what runs where, and how it changes
over time (the ``estate-map`` feature in kit.js and kit.css).

The places an organisation runs things in (rooms, cloud tenancies, services
it subscribes to) are columns, grouped under the geography that hosts them;
the layers of what runs there (buildings and power at the bottom, then
networks, servers, platforms, applications) are rows. A reader steps through
points in time, folds and opens layers, environments and boxes, regroups a
layer, shows who runs each thing, draws a flow or every integration over the
grid, searches, and opens any box for its detail: what it is, its software
and how long that is supported, and how we know.

`estatemap()` returns a ``<figure class="pk-estate">`` for a page's content:
the model for the page's script (JSON, compressed: see `estate_data`), and
every box as nested lists, which is what shows with scripting off, and on
paper to the depth the diagram had open. `estatemap_page()` returns a whole
page that opens with the diagram filling the window.
`estatemap_sequence()` and `estatemap_sequence_page()` draw the same model's
flows and integrations one at a time as a sequence (a column per box on the
path, an arrow per step), on a page of their own linked both ways with the
map's.

Before it renders, `prepare_estate` does the work any model needs (copies of a
box per place, layers folded inside others, which states each box exists in,
unique ids, integrations as flows, provenance from a box's sources, who runs
what) and `check_estate` refuses a model that would draw with something
missing; `estate_report` also gives what would draw with less than its author
wrote, which is named on stderr when a page is built. Every word a reader
sees comes from the model's ``text``, with neutral English defaults
(`DEFAULT_TEXT`).
"""
from __future__ import annotations

import base64
import copy
import datetime as dt
import gzip
import html as _html
import json
import re
import sys
import urllib.parse
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from itertools import count
from typing import TYPE_CHECKING, Any

from . import estatecheck

#: The words the diagram shows that do not come from the model's content.
#: A model's ``text`` overrides any of them; the nested ones key by
#: evidence level or by who runs a thing.
DEFAULT_TEXT: dict[str, Any] = {
    "state": "State", "stateHint": "Choose a point in time: the diagram shows what exists then.",
    "statesLabel": "Which point in time to show",
    "showChanges": "Show changes", "tagNew": "New", "tagChanged": "Changed", "tagLeaving": "Leaving",
    "tagGone": "Gone", "tagOff": "Off", "tagPlanned": "Planned",
    "legendNew": "arrives at this point", "legendChanged": "changes at this point",
    "legendLeaving": "gone by the next point", "legendGone": "left since the last point",
    "groupBy": "Group by", "groupNone": "As listed", "groupKind": "Group",
    "overlays": "Overlays", "whoRuns": "Who runs it", "whoOverlay": "",
    "runBy": {"us": "We run it", "supplier": "A supplier runs it", "shared": "Run together"},
    "supportedBy": "Supported by", "supportKind": {"us": "our team", "supplier": "supplier", "maker": "maker"},
    "supportFirst": {"us": "Our team supports it first", "supplier": "A supplier supports it first", "maker": "Its maker supports it first",
                     "unknown": "Support not known", "none": "Nothing to support"},
    "supportKey": "Who supports what", "supportRow": "Support {n}",
    "allIntegrations": "Draw every integration",
    "integHint": "one line for each pair of ends, whichever way it goes; ×n where there are several, styled as the least sure of them",
    "integCount": "{n} of the {m} integrations at this point are on a line.",
    "integFolded": "{n} join things inside one box shown: open it to see them.",
    "integAway": "{n} have an end that is not there now.",
    "integrations": "Integrations", "integrationKind": "Integration",
    "sent": "Sent", "sentUnknown": "What is sent is not recorded.",
    "integData": "Data", "integHow": "How", "integWhen": "When", "integThrough": "Through",
    "goesBoth": "It goes both ways.", "goesUnknown": "Which way it goes is not recorded.",
    "orderUnknown": "The order it passes through things in is not recorded.", "noOrder": "order not recorded",
    "undrawn": "Integrations not drawn", "undrawnWhy": "One end or both has no box on this map.",
    "undrawnEnd": "no box", "unnamedEnd": "an end with no name",
    "flows": "Flows", "noFlow": "No flow drawn", "flowLabel": "Choose a flow to draw",
    "evidence": {"measured": "read by a tool", "records": "from documents",
                 "inferred": "inferred, needs confirming", "unknown": "not known"},
    "evidenceMeaning": {"measured": "A tool read this from the system itself.",
                        "records": "Taken from documents: designs, contracts, registers.",
                        "inferred": "Worked out from other facts; it needs confirming.",
                        "unknown": "No source is recorded for this."},
    "unratedSource": "A source is recorded, but not how well it knows this.",
    "borrowed": "recorded for {name}, which it sits in",
    "layers": "Layers", "layersLabel": "Fold or open a layer",
    "environments": "Environments", "envsLabel": "Fold or open an environment",
    "foundCount": "{n} found.", "foundNone": "Nothing found at this point in time.", "foundElsewhere": "Found at: {states}.",
    "find": "Find", "findPlaceholder": "Search names, products, versions…", "findLabel": "Find by name, description, software or detail",
    "openAll": "Open all layers", "foldAll": "Fold everything",
    "endOfSupport": "End of support", "about": "Sources and caveats", "aboutTitle": "About this diagram",
    "sources": "Sources", "limits": "Limits", "changeHistory": "Changes",
    "zones": "Zones", "places": "Places", "hosting": "Hosting",
    "geoOpen": "Show the places here and their hosts", "geoClose": "Fold to the geography",
    "geoAllOpen": "Show all places and their hosts", "geoAllClose": "Fold to the geographies",
    "howWeKnow": "How we know", "collected": "Collected", "openSource": "Open the source",
    "notPublished": "Not published", "whereFrom": "Source of this fact",
    "support": "Support", "eos": "Full support ends", "eol": "Support ends", "ext": "Extension held, until",
    "extOffer": "Extension that could be bought, until",
    "productPage": "Product page", "source": "Source", "noLifecycle": "No software lifecycle recorded.",
    "detail": "Detail", "acrossStates": "Across the points in time", "fate": "What happens to it",
    "alsoDrawn": "The same thing, drawn elsewhere", "toLogical": "Show it where it is used",
    "toPhysical": "Show where it runs", "toConfirm": "To confirm", "seen": "Seen",
    "inside": "Inside", "role": "What it does",
    "nothingHere": "Nothing here at this point.", "notKnown": "not known",
    "openHop": "Show the {n} steps inside", "openHopOne": "Show the step inside", "closeHop": "Hide the steps inside",
    "backTo": "Back to", "close": "Close", "detailFor": "Detail for", "openBox": "Open", "foldBox": "Fold",
    "fillWindow": "Fill the window", "leaveWindow": "Back to the page",
    "hideControls": "Hide controls", "showControls": "Show controls",
    "paperDepth": "The boxes in the diagram, place by place, to the depth it had open. Open a layer or a box there to print what is inside it.",
    "paperInside": "{n} inside, not printed",
    "listHint": "Every box in the diagram, place by place.", "inStates": "Exists at",
    "listInStates": "A box exists at the same points in time as the one it sits in, unless it says otherwise.",
    "months": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec",
    "seqOpen": "Show it as a sequence", "seqTitle": "Flows and integrations, step by step",
    "seqSteps": "The steps, in order", "seqList": "The steps as a list", "seqPick": "Choose a flow or integration",
    "seqHint": "Each column is a box the flow passes through, and each arrow is a step, with what is sent written under it. "
               "The line shows how we know the step; what is sent comes from the sources its meter lists.",
    "seqHintMap": "Select a column or a step to see it on the estate map.",
    "toMap": "Back to the estate map", "toMapFlow": "Show it on the estate map",
    "toMapBox": "Show this on the estate map", "onMap": "on the map",
    "notNow": "Not at this point", "flowNotNow": "Not at the point in time chosen. It exists at: {states}.",
    "noFlows": "There are no flows or integrations to show.",
    "cannotOpen": "This browser cannot open the interactive diagram. Every box and flow in it is in the lists below.",
}

#: How a support date marks a box's i (the box's own software) and the arrow
#: on it (what is inside the box). The date read is the end of ordinary
#: support: ``eol``, else ``eos`` (`support_band`). ``red`` is a date or
#: ``"today"`` (the reading day plus ``redWindowMonths``); ordinary support
#: ending by then is red, or, where an extension held (``ext``) runs past it,
#: a mark of its own. Ending before ``amber`` (by default two years past the
#: red date) is amber.
DEFAULT_THRESHOLDS: dict[str, Any] = {
    "red": "today", "redWindowMonths": 12,
    "redText": "past or near the end of support", "amberText": "support ends within the planning window",
    "extText": "ordinary support past or near its end; covered only by an extension held",
    "okText": "supported", "unknownText": "support dates not known", "noneText": "no software recorded",
    "insideText": "something inside carries one of the first three marks: the arrow takes the look of the worst of it",
    "groupText": "A dot beside a heading says the same of something under it.",
    "sectText": {"red": "Something here is past or near the end of support",
                 "ext": "Something here is past or near the end of ordinary support, and covered only by an extension held",
                 "amber": "Something here reaches the end of support within the planning window"},
}

EVIDENCE = estatecheck.EVIDENCE
RUN_BY = estatecheck.RUN_BY
SUPPORT_KINDS = estatecheck.SUPPORT_KINDS
#: A colour names one of the page's tokens. The script holds the same rule
#: (emModel in kit.js), for a model this file did not prepare.
_TOKEN = re.compile(r"^[a-z][a-z0-9-]*$")


class EstateModelError(ValueError):
    """A model the diagram cannot be drawn from; the message lists every
    offending id, one per line."""


def _e(s: object) -> str:
    return _html.escape(str(s), quote=True)


def _boxes(n: dict) -> Iterable[dict]:
    """A node and everything inside it, depth first."""
    yield n
    for c in n.get("children") or ():
        yield from _boxes(c)


def _rename(n: dict, prefix: str) -> None:
    """Give a copied box, and everything inside it, ids of its own; an ``alt``
    naming something else in the copy follows it."""
    inside = {b["id"] for b in _boxes(n) if "id" in b}
    for b in _boxes(n):
        if b.get("alt") in inside:
            b["alt"] = f"{prefix}/{b['alt']}"
        if "id" in b:
            b["id"] = f"{prefix}/{b['id']}"


def _expand_per_place(places: list[dict]) -> None:
    """A box listed once with ``perPlace`` becomes one copy per place named,
    each in that place's same layer, with id ``<place>/<id>`` and that place's
    overrides merged in. A box inside an environment section is copied into
    the section for the same environment in the other place's layer, which is
    made (id ``<place>/<section id>``) when that place has none. A copy into
    the place it was listed in keeps its position there; a copy into another
    place goes at the end of that layer or section."""
    by_id = {p["id"]: p for p in places}
    later: list[tuple[str, str, dict | None, dict]] = []

    def expand(pid: str, lid: str, boxes: list[dict], section: dict | None) -> list[dict]:
        out = []
        for b in boxes or []:
            if b.get("kind") == "env" and section is None:
                b["children"] = expand(pid, lid, list(b.get("children") or []), b)
                out.append(b)
                continue
            per = b.get("perPlace")
            if not per:
                out.append(b)
                continue
            base = {k: v for k, v in b.items() if k != "perPlace"}
            for target, over in per.items():
                c = copy.deepcopy(base)
                c.update(copy.deepcopy(over or {}))
                _rename(c, target)
                if target == pid:
                    out.append(c)
                else:
                    later.append((target, lid, section, c))
        return out

    for p in places:
        for lid, boxes in list((p.get("layers") or {}).items()):
            p["layers"][lid] = expand(p["id"], lid, list(boxes or []), None)
    for pid, lid, section, c in later:
        target = by_id.get(pid)
        if target is None:
            continue   # a copy for a place the model does not have: nowhere to draw it, and check_estate refuses it
        home = target.setdefault("layers", {}).setdefault(lid, [])
        if section is None:
            home.append(c)
            continue
        sect = next((x for x in home if x.get("kind") == "env" and x.get("env") == section.get("env")), None)
        if sect is None:
            sect = {k: v for k, v in section.items() if k not in ("children", "id")}
            sect["id"] = f"{pid}/{section.get('id') or section.get('env')}"
            sect["children"] = []
            home.append(sect)
        sect.setdefault("children", []).append(c)


def _states_in(own: Sequence[str] | None, parent: list[str] | None, order: list[str]) -> list[str] | None:
    """The states a box exists in: its own list within its parent's, in time
    order; None for every state."""
    if own is None:
        return None if parent is None else list(parent)
    have = {str(s) for s in own}   # a year may be written as a number
    have = have if parent is None else have & set(parent)
    return [s for s in order if s in have]


def _inherit(n: dict, parent: list[str] | None, order: list[str], never: list[tuple[dict, list[str], list[str]]]) -> None:
    """Give a box and what is inside it the states they exist in. ``never``
    gathers each box left with none, its own states and those of what it sits
    in: the outermost only, since what is inside goes with it, and not a box
    whose states are all ones the model does not have (`estatecheck.written`
    names those)."""
    own = n.get("in")
    eff = _states_in(own, parent, order)
    if eff == [] and own is not None and parent != []:
        known = _states_in(own, None, order) or []
        if known or not own:
            never.append((n, known, parent or []))
    if eff is None or eff == order:
        n.pop("in", None)
    else:
        n["in"] = eff
    for c in n.get("children") or ():
        _inherit(c, eff, order, never)


def _merge_text(given: Mapping[str, Any] | None, defaults: Mapping[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(dict(defaults))
    for k, v in (given or {}).items():
        if isinstance(v, Mapping) and isinstance(out.get(k), dict):
            out[k] = {**out[k], **v}
        else:
            out[k] = v
    return out


if TYPE_CHECKING:
    #: Where a box's ``src`` strings point: a mapping from each string to a
    #: provenance id (or a list of ids), or a function returning one, a list or None.
    SrcProv = Mapping[str, Any] | Callable[[str], Any]


def _prov_for(src: str, src_prov: SrcProv | None) -> list[str]:
    if src_prov is None:
        return []
    got = src_prov(src) if callable(src_prov) else src_prov.get(src)
    if not got:
        return []
    return [got] if isinstance(got, str) else [str(g) for g in got]


def prepare_estate(model: Mapping[str, Any], *, src_prov: SrcProv | None = None) -> dict[str, Any]:
    """The model as the page's script draws it. The caller's model is not
    changed. In order:

    1. ``perPlace``: a box listed once becomes a copy per place named
       (`_expand_per_place`).
    2. Each place's ``layers`` become one node per layer (id ``<place>:<layer>``,
       kind ``layer``), in the order the model lists its layers; a layer with
       ``within`` folds inside its host layer's node, the upper layer first;
       the place's ``ground`` boxes follow, marked ``ground``; its
       ``groupings`` and ``layerLabels`` go on the layer nodes they name. A
       grouping with ``minorLast`` lists each group's ``minor`` members after
       the rest, each part in the order the model gives.
    3. ``in``: a box exists only where its parent does, so its states are
       its own within its parent's; a list naming every state is dropped.
    4. Ids are made unique on the page: a second ``x`` becomes ``x~2``, a
       third ``x~3`` (passing over any id the model uses itself). Whatever
       names ``x`` reaches the first.
    5. Each integration becomes a flow ``int:<id>`` of kind Integration, its
       hops from → via… → to: a via hop is labelled with its box's own label
       after ``text["integThrough"]`` (no prefix when that is empty), a via
       naming either end is dropped, every hop after the first carries the
       integration's ``data`` as what is sent to it unless its via or end has a
       ``data`` of its own, the last hop carries the how and when as its
       detail, and each distinct source is a provenance entry its hops cite,
       after any ``prov`` of their own. A source written out this way has the
       strength it gives (``ev``), else that of the integration or supporter
       citing it; cited at two strengths it is two entries, so neither citer's
       label is the other's. An integration with no ``ev`` takes its source's.
       ``direction`` (one way unless it says ``"both"`` or
       ``"unknown"``) is kept on the flow, and a direction other than one way
       or an order not known is said in the flow's summary. An end or a via
       may carry its own ``ev``; without one it takes the integration's. With ``order: "unknown"`` each via hop is
       marked ``loose``: passed through, at no known step. An integration with
       an end that names no box is not drawn: it is listed in the result's
       ``skipped`` (``{"id", "why", "label", "from", "to"}`` and what it
       moves), which the page shows and `estatemap` reports on stderr.
       A hop with no ``ev`` takes the best of the provenance it cites, else
       ``unknown``.
    6. Provenance from sources: ``src_prov`` maps a box's ``src`` strings to
       provenance ids (a mapping, or a function returning an id, a list of
       ids or None), added to the box's ``prov``.
    7. ``who_runs`` is attached to each box it names as ``run``.
    8. Who supports each box (its own ``supported_by``, else the model's entry
       for its id) becomes the box's ``sup``: the name of an answer in
       ``support_answers``, where each is held once however many boxes give
       it, or ``"unknown"`` or ``"none"``. Nothing passes down to what is
       inside a box. A box with no answer that is the same thing as another
       (``alt``, either way round) takes that one's.

    ``text`` and ``thresholds`` are filled from `DEFAULT_TEXT` and
    `DEFAULT_THRESHOLDS`. The result is marked prepared, so preparing it
    again changes nothing, except that a ``src_prov`` given then is applied.
    Only a model with no point in time is refused here, but it keeps what
    `estate_report` finds in the model as written, so drawing it, or checking
    it, refuses the same faults: to mend one, change the model and prepare it
    again."""
    return _prepare(model, src_prov)


def estate_support(model: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Who supports each box, by box id, as the page shows it: for a caller
    that makes a table of its own. A box with no answer has no entry. Each
    entry is ``{"kind", "by"}``: ``by`` is the list of supporters in tier
    order, and ``kind`` that of the first (``us``, ``supplier``, ``maker``, or
    empty when it gives none); or ``unknown`` or ``none``, with no supporters.
    ``model`` may be prepared already, which saves preparing it again."""
    pm = model if model.get("_prepared") else prepare_estate(model)
    return {b["id"]: _support_of(pm, b) for place in pm["places"] for b in _boxes(place) if b.get("sup")}


def _support_of(pm: Mapping[str, Any], b: Mapping[str, Any]) -> dict[str, Any]:
    if b["sup"] in estatecheck.NO_SUPPORTER:
        return {"kind": b["sup"], "by": []}
    by = [dict(s) for s in pm["support_answers"][b["sup"]]]
    return {"kind": by[0].get("kind", ""), "by": by}


def _attach_support(m: Mapping[str, Any], index: dict[str, dict], provenance: Mapping[str, Any],
                    cite: Callable[[Mapping[str, Any], Any], list[str]]) -> tuple[dict[str, list[dict]], list[str]]:
    """Stamp each box with its answer (``sup``). Returns the answers used, each
    held once, and the ids in the model's ``supported_by`` that name no box."""
    named = m.get("support_answers") or {}
    given = {str(k): v for k, v in (m.get("supported_by") or {}).items()}
    answers: dict[str, list[dict]] = {}
    same: dict[str, str] = {}

    def supporter(s: Mapping[str, Any]) -> dict[str, Any]:
        one = {k: s[k] for k in ("tier", "name", "kind", "ev") if s.get(k)}
        prov = list(s.get("prov") or []) + cite(s.get("source") or {}, s.get("ev"))
        if prov:
            one["prov"] = prov
            if "ev" not in one:
                _hop_evidence([one], provenance)
        return one

    def held(value: Any, name: str | None = None) -> str | None:
        if isinstance(value, str):
            if value in estatecheck.NO_SUPPORTER:
                return value
            return held(named[value], value) if name is None and value in named else None
        by = [supporter(s) for s in value or [] if isinstance(s, Mapping) and s.get("name")]
        if not by:
            return None
        if name is None:
            key = json.dumps(by, sort_keys=True, default=str)
            if key not in same:
                same[key] = next(x for x in (f"answer-{n}" for n in count(1)) if x not in named and x not in answers)
            name = same[key]
        answers.setdefault(name, by)
        return name

    twins: dict[str, list[str]] = {}
    for bid, b in index.items():
        if b.get("alt") in index:
            twins.setdefault(bid, []).insert(0, b["alt"])
            twins.setdefault(b["alt"], []).append(bid)
        own = held(b.pop("supported_by", None) or given.get(bid))
        if own:
            b["sup"] = own
    told = {bid: b["sup"] for bid, b in index.items() if b.get("sup")}
    for bid, others in twins.items():
        if bid not in told:
            as_for = next((told[x] for x in others if x in told), None)
            if as_for:
                index[bid]["sup"] = as_for
    return answers, [bid for bid in given if bid not in index]


def _stamp_sources(boxes: Iterable[dict], src_prov: SrcProv | None) -> None:
    for b in boxes:
        extra = [x for s in b.get("src") or [] for x in _prov_for(str(s), src_prov)]
        if extra:
            b["prov"] = list(dict.fromkeys(list(b.get("prov") or []) + extra))


def _unique_ids(tree: list[dict]) -> dict[str, list[str]]:
    """Make every id in the tree its own; what was renamed, by the id given."""
    given = {str(b.get("id") or "box") for place in tree for b in _boxes(place)}
    seen: dict[str, int] = {}
    renamed: dict[str, list[str]] = {}
    for place in tree:
        for b in _boxes(place):
            bid = str(b.get("id") or "box")
            n = seen.get(bid, 0) + 1
            b["id"] = bid
            if n > 1:
                while f"{bid}~{n}" in given:
                    n += 1
                b["id"] = f"{bid}~{n}"
                renamed.setdefault(bid, []).append(b["id"])
            seen[bid] = n
    return renamed


def _hop_evidence(hops: Iterable[dict], provenance: Mapping[str, Any]) -> None:
    """Give every hop the evidence the model holds for it: its own, else the
    best of the provenance it cites, else unknown."""
    for h in hops:
        if not h.get("ev"):
            cited = {(provenance.get(p) or {}).get("ev") for p in h.get("prov") or []}
            h["ev"] = next((e for e in EVIDENCE if e in cited), "unknown")
        _hop_evidence(h.get("sub") or [], provenance)


def _prepare(model: Mapping[str, Any], src_prov: SrcProv | None) -> dict[str, Any]:
    """`prepare_estate`'s result. Its ``_prepared`` holds what only the model
    as written could show (``errors`` and ``warnings``, for `_report`), so a
    model prepared first is refused for the same faults as one drawn at once.
    A page carries ``True`` there: its model passed when the page was built."""
    if model.get("_prepared"):
        again = copy.deepcopy(dict(model))
        _stamp_sources((b for place in again["places"] for b in _boxes(place)), src_prov)
        return again
    m = copy.deepcopy(dict(model))
    m["states"] = [{**s, "id": str(s["id"])} for s in m.get("states") or []]
    order = [s["id"] for s in m["states"]]
    if not order:
        raise EstateModelError("a model needs at least one state")
    layers = list(m.get("layers") or [])
    layer_ids = [str(lay["id"]) for lay in layers]
    within = {str(lay["id"]): str(lay["within"]) for lay in layers if lay.get("within")}
    places = list(m.get("places") or [])
    _expand_per_place(places)

    tree: list[dict] = []
    for p in places:
        pid = str(p["id"])
        given = p.get("layers") or {}
        labels = p.get("layerLabels") or {}
        groupings = p.get("groupings") or {}
        nodes: dict[str, dict] = {}
        for lid in layer_ids + [k for k in given if k not in layer_ids]:
            if lid not in given:
                continue
            node: dict[str, Any] = {"id": f"{pid}:{lid}", "kind": "layer", "layer": lid,
                                    "children": list(given[lid] or [])}
            if labels.get(lid):
                node["heading"] = labels[lid]
            nodes[lid] = node
        every = dict(nodes)   # with the layers already folded away, which can hold others in turn
        for lid in layer_ids:   # bottom-up order, each inserted first: the upper layer ends up first
            at: str | None = lid
            path = []
            while at in every and at in within and at not in path and within[at] in layer_ids:
                path.append(at)
                host = within[at]
                fresh = host not in every
                if fresh:
                    every[host] = nodes[host] = {"id": f"{pid}:{host}", "kind": "layer", "layer": host, "children": []}
                if at in nodes and host != at:
                    every[host]["children"].insert(0, nodes.pop(at))
                at = host if fresh else None
        for lid, modes in groupings.items():
            target = nodes.get(lid) or next((n for n in _layer_nodes(nodes.values()) if n["layer"] == lid), None)
            if target is None:
                continue
            kids = {c.get("id"): c for c in target["children"]}
            fixed: dict[str, Any] = {}
            for mode, spec in (modes or {}).items():
                spec = dict(spec or {})
                groups = []
                for g in spec.get("groups") or []:
                    members = [x if x in kids or f"{pid}/{x}" not in kids else f"{pid}/{x}" for x in g.get("members") or []]
                    if spec.get("minorLast"):   # stable: the minor boxes keep their own order, after the rest
                        members.sort(key=lambda x: bool((kids.get(x) or {}).get("minor")))
                    groups.append({**g, "members": members})
                spec["groups"] = groups
                fixed[mode] = spec
            target["groupings"] = fixed
        place = {k: v for k, v in p.items() if k not in ("layers", "ground", "groupings", "layerLabels")}
        place["kind"] = "place"
        place["children"] = [nodes[k] for k in layer_ids + [k for k in nodes if k not in layer_ids] if k in nodes]
        for g in p.get("ground") or []:
            place["children"].append({**g, "ground": True})
        tree.append(place)

    never: list[tuple[dict, list[str], list[str]]] = []
    for place in tree:
        _inherit(place, None, order, never)

    renamed = _unique_ids(tree)
    index = {b["id"]: b for place in tree for b in _boxes(place)}
    names = _named({"places": tree, "layers": layers, "envs": m.get("envs") or []})
    for place in tree:   # a copy's alt may name a box copied beside it
        for b in _boxes(place):
            if b.get("alt") and b["alt"] not in index and f"{place['id']}/{b['alt']}" in index:
                b["alt"] = f"{place['id']}/{b['alt']}"

    provenance = dict(m.get("provenance") or {})
    flows = list(m.get("flows") or [])
    text = _merge_text(m.get("text"), DEFAULT_TEXT)
    sources: dict[tuple, str] = {}
    skipped: list[dict[str, Any]] = []
    by_default: list[str] = []   # the steps on the way that say the integration's own data

    def cite(src: Mapping[str, Any], ev: Any) -> list[str]:
        """A source written out where it is used, as one provenance entry for
        each strength it is cited at, however often it is written: its id, in
        a list, or none."""
        if not src.get("title"):
            return []
        ev = src.get("ev") or ev
        key = (src.get("title"), src.get("date"), src.get("link"), ev or "unknown")
        if key not in sources:
            n = len(sources) + 1
            while f"int-source-{n}" in provenance:
                n += 1
            sources[key] = f"int-source-{n}"
            provenance[sources[key]] = {k: v for k, v in (("title", src.get("title")), ("ev", ev),
                                                          ("when", src.get("date")), ("link", src.get("link"))) if v}
        return [sources[key]]
    for integ in m.get("integrations") or []:
        frm, to = integ.get("from") or {}, integ.get("to") or {}
        loose = [f"{end} {(e.get('node') or 'not given')}" for end, e in (("from", frm), ("to", to))
                 if not e.get("node") or e.get("node") not in index]
        if loose:
            out_of: dict[str, Any] = {"id": str(integ.get("id")), "why": "no box for its end: " + ", ".join(loose),
                                      "label": str(integ.get("label") or integ.get("id"))}
            for end, e in (("from", frm), ("to", to)):
                out_of[end] = {"name": str(e.get("name") or names.get(str(e.get("node"))) or e.get("node") or text["unnamedEnd"]),
                               "drawn": e.get("node") in index}
            if integ.get("direction") in ("both", "unknown"):
                out_of["direction"] = integ["direction"]
            said = " ".join(str(x) for x in (_told(integ, text), *_way(integ, text)) if x)
            if said:
                out_of["summary"] = said
            if integ.get("in_states"):
                out_of["in"] = _states_in(integ["in_states"], None, order)
            if integ.get("planned"):
                out_of["planned"] = True
            skipped.append(out_of)
            continue
        ev = integ.get("ev") or (integ.get("source") or {}).get("ev") or "unknown"
        pids = cite(integ.get("source") or {}, ev)

        def hop(at: Mapping[str, Any], label: Any, data: Any = None, detail: Any = None, ev: str = ev, pids: list[str] = pids) -> dict[str, Any]:
            node = at.get("node")
            h: dict[str, Any] = {"node": node, "label": label or names.get(str(node)) or node, "ev": at.get("ev") or ev}
            cited = list(dict.fromkeys([*(at.get("prov") or []), *pids]))
            for k, v in (("prov", cited), ("data", at.get("data") or data), ("detail", detail)):
                if v:
                    h[k] = v
            return h
        through = str(text.get("integThrough") or "")
        hops = [hop(frm, frm.get("name"))]
        vias = [v if isinstance(v, Mapping) else {"node": v} for v in integ.get("via") or []]
        met = {frm.get("node"), to.get("node")}
        for v in vias:
            if v.get("node") in met:
                continue
            met.add(v.get("node"))
            name = v.get("name") or names.get(str(v.get("node"))) or v.get("node")
            hops.append(hop(v, f"{through}: {name}" if through else name, integ.get("data")))
            if integ.get("order") == "unknown":
                hops[-1]["loose"] = True
            if integ.get("data") and not v.get("data"):
                by_default.append(f"{integ['id']} step {len(hops)}")
        last = to.get("detail") or "; ".join(str(integ[f]) for f in ("how", "when") if integ.get(f))
        hops.append(hop(to, to.get("name"), integ.get("data"), last))
        flow: dict[str, Any] = {"id": f"int:{integ['id']}", "kind": text["integrationKind"], "label": integ.get("label") or integ["id"],
                                "summary": _told(integ, text), "from": frm.get("node"), "to": to.get("node"), "ev": ev,
                                "integ": True, "hops": hops}
        if integ.get("in_states"):
            flow["in"] = _states_in(integ["in_states"], None, order)
        if integ.get("planned"):
            flow["planned"] = True
        if integ.get("direction") in ("both", "unknown"):
            flow["direction"] = integ["direction"]
        flows.append(flow)
    for f in flows:
        if f.get("in") is not None:
            f["in"] = [str(s) for s in f["in"]]
        _hop_evidence(f.get("hops") or [], provenance)
        if f.get("order") == "unknown":   # a flow's own: the steps between its first and its last
            for h in (f.get("hops") or [])[1:-1]:
                h["loose"] = True
        notes = _way(f, text) + ([text["orderUnknown"]] if any(h.get("loose") for h in f.get("hops") or []) else [])
        if any(notes):
            f["summary"] = " ".join(str(x) for x in (f.get("summary"), *notes) if x)

    _stamp_sources(index.values(), src_prov)
    who = dict(m.get("who_runs") or {})
    for bid, run in who.items():
        if bid in index:
            index[bid]["run"] = {k: run[k] for k in ("by", "who", "ev", "only") if run.get(k)}
    answers, unsupported = _attach_support(m, index, provenance, cite)

    out = {k: v for k, v in m.items() if k not in ("places", "integrations", "flows", "provenance", "text", "thresholds", "supported_by")}
    out.update(places=tree, flows=flows, provenance=provenance, text=text, who_runs=who, skipped=skipped, support_answers=answers,
               thresholds=_merge_text(m.get("thresholds"), DEFAULT_THRESHOLDS))
    for k, default in (("states", []), ("envs", []), ("layers", []), ("geos", []), ("hosts", []), ("software", {}),
                       ("changes", []), ("sources", []), ("limits", []), ("about", "")):
        out.setdefault(k, default)
    for env in out["envs"]:
        if env.get("c") and not _TOKEN.match(str(env["c"])):
            env.pop("c")   # a colour names one of the page's tokens, never a value written into a style
    errors, warnings = estatecheck.written(model)
    errors += [f"box {b['id']}: exists at {', '.join(own)}, and what it sits in only at {', '.join(around)}, so it is never drawn"
               for b, own, around in never if own]
    warnings += [f"box {b['id']}: exists at no point in time that what it sits in does, so it is never drawn" for b, own, _ in never if not own]
    errors += [f"supported_by names no box: {bid}" for bid in unsupported]
    warnings += [f"{len(new) + 1} boxes have the id {old}: what names it reaches the first, and the rest are drawn as {', '.join(new[:6])}"
                 + ("…" if len(new) > 6 else "") for old, new in renamed.items()]
    if by_default:
        n = len(by_default)
        warnings.append(f"an integration's own data is said at {n} step{'s' if n > 1 else ''} it passes through, which "
                        f"{'give none of their own' if n > 1 else 'gives none of its own'}: {', '.join(by_default)}")
    out["_prepared"] = {"errors": errors, "warnings": warnings}
    return out


def _told(integ: Mapping[str, Any], text: Mapping[str, Any]) -> str:
    """What an integration moves, how and when, and its note, in one line."""
    said = [f"{text[k]}: {integ[f]}." for k, f in (("integData", "data"), ("integHow", "how"), ("integWhen", "when")) if integ.get(f)]
    return " ".join([*said, str(integ["note"])] if integ.get("note") else said)


def _way(f: Mapping[str, Any], text: Mapping[str, Any]) -> list[str]:
    """What to say of a flow that does not go one known way."""
    return [text[k] for d, k in (("both", "goesBoth"), ("unknown", "goesUnknown")) if f.get("direction") == d]


#: How a route is written, by the flow's direction.
_ARROW = {"both": "↔", "unknown": "—"}


def _layer_nodes(nodes: Iterable[dict]) -> Iterable[dict]:
    for n in nodes:
        for b in _boxes(n):
            if b.get("kind") == "layer":
                yield b


def estate_report(model: Mapping[str, Any], *, src_prov: SrcProv | None = None) -> dict[str, list[str]]:
    """What the map would not draw as the model's author wrote it:

    * ``errors``, for what would vanish: a box, flow or integration at a point
      in time the model does not have, a box at none of the points in time
      that what it sits in exists at, boxes under a layer it does not have,
      ``perPlace`` naming no place or where it is not read, ground boxes of a
      place that takes no column, two flows, states or layers of one id, a
      layer within itself or within none, a hop or via naming no box,
      provenance with no entry, a ``who_runs`` or ``supported_by`` id naming
      no box, support that names no answer, an answer with no supporter or a
      supporter with no name, a threshold that is not a date, a value that is
      not a number, what is sent given as a list or a table.
    * ``warnings``, for what would draw with less than was written: a key the
      map does not read, two boxes of one id (the second is renamed), a box
      or flow at no point in time, a flow through a box that is not there at
      that point, a support date that is not a date, an ``alt``, a change, a
      geography, a host, a zone, an environment or a grouping naming what is
      not there, a tier named twice in one answer, an answer no box gives, a
      word for evidence, for who runs a thing, for a kind of supporter, for
      direction or for order that is not one of those the map knows, what is
      sent given for the step a path starts at, a source written out with no
      strength of its own and cited at two. And, in a line each, the steps
      whose ``data`` is not recorded, which the page says at each, and the
      steps an integration passes through that say its own ``data`` because
      they give none: true of what only carries it, and to be read once for
      a step where something joins, leaves or changes.
    * ``software``: the ids boxes cite with no entry, whose marks show as not
      known.

    An integration whose end names no box is in neither: it is left off the
    drawing and listed on the page (``skipped``), since a register of
    integrations can reach past what a map draws."""
    return _report(model, src_prov)[1]


def _named(pm: Mapping[str, Any]) -> dict[str, str]:
    """Every box's name by id, as the script gives it (emName in kit.js): its
    own label, else its layer's or its environment's, else its id."""
    layers = {lay["id"]: lay.get("label") for lay in pm["layers"]}
    envs = {e["id"]: e.get("label") for e in pm["envs"]}
    return {b["id"]: str((b.get("heading") or layers.get(b.get("layer")) or b.get("layer")) if b.get("kind") == "layer" else
                         b.get("label") or (b.get("kind") == "env" and envs.get(b.get("env"))) or b.get("env") or b["id"])
            for p in pm["places"] for b in _boxes(p)}


def _report(model: Mapping[str, Any], src_prov: SrcProv | None) -> tuple[dict[str, Any], dict[str, list[str]]]:
    pm = _prepare(model, src_prov)
    index = {b["id"]: b for place in pm["places"] for b in _boxes(place)}
    found = pm["_prepared"] if isinstance(pm["_prepared"], dict) else {"errors": [], "warnings": []}
    more, also = estatecheck.drawn(pm, index)
    sw = pm.get("software") or {}
    return pm, {"errors": found["errors"] + more, "warnings": found["warnings"] + also,
                "software": sorted({s for b in index.values() for s in b.get("sw") or [] if s not in sw})}


def check_estate(model: Mapping[str, Any], *, src_prov: SrcProv | None = None) -> list[str]:
    """Refuse a model that would draw with something missing: raises
    `EstateModelError` naming every one of `estate_report`'s errors, one a
    line. Returns the software ids that boxes cite with no entry: a warning,
    not an error. ``src_prov`` is as for `prepare_estate`, so the provenance a
    box's sources point at is checked too. A model already prepared is
    refused for the same faults as the one it was prepared from."""
    return _checked(_report(model, src_prov)[1])


def _checked(report: dict[str, list[str]]) -> list[str]:
    if report["errors"]:
        raise EstateModelError("\n".join(report["errors"]))
    return report["software"]


def support_band(entry: Mapping[str, Any] | None, thresholds: Mapping[str, Any] | None = None,
                 today: dt.date | None = None) -> str:
    """The mark a software entry gets, as the page's script works it out, for a
    caller that lists support dates beside the map: ``red``, ``ext``,
    ``amber``, ``ok`` or ``unknown``.

    The date read is the end of ordinary support: ``eol`` (the last day of
    security fixes), else ``eos`` (the last day of full support), never the
    sooner of the two. Ended by the red date is ``red``, unless an extension
    held (``ext``) runs past it: ``ext``. An extension that could be bought
    (``extOffer``) covers nothing and changes nothing. No date, or words where
    a date should be, is ``unknown``."""
    th = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    end = estatecheck.day((entry or {}).get("eol") or (entry or {}).get("eos") or "")
    if end is None:
        return "unknown"
    red = estatecheck.day(th["red"]) if th["red"] and th["red"] != "today" else _months_on(today or dt.date.today(), int(th["redWindowMonths"] or 0))
    if red is None:
        raise EstateModelError(f"thresholds: red is not a date or today: {th['red']}")
    amber = estatecheck.day(th["amber"]) if th.get("amber") else _months_on(red, 24)
    if end <= red:
        held = estatecheck.day((entry or {}).get("ext") or "")
        return "ext" if held and held > red else "red"
    return "amber" if amber and end < amber else "ok"


def _months_on(d: dt.date, months: int) -> dt.date:
    """``months`` later; a day the month lacks runs on into the next, as the
    script's dates do."""
    y, m = divmod(d.year * 12 + d.month - 1 + months, 12)
    return dt.date(y, m + 1, 1) + dt.timedelta(days=d.day - 1)


#: The type of the script element that carries a figure's model.
DATA_TYPE = "application/gzip"
#: Base64 characters per line of that element. Short enough that no line is
#: one unbroken run a secret scanner reads as key material.
DATA_LINE = 30
_DATA_CLASS = {"map": "pk-em-data", "sequence": "pk-es-data"}


def _packed(data: Any) -> str:
    """The model as the page carries it: JSON, gzipped, then base64 in short
    lines. Nothing in it can close the script element, whatever the model's
    words hold, and the same model always gives the same bytes (no time in
    the gzip header). The page's script opens it with the browser's own
    ``DecompressionStream``."""
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    text = base64.b64encode(gzip.compress(raw, compresslevel=9, mtime=0)).decode("ascii")
    return "\n".join(text[i:i + DATA_LINE] for i in range(0, len(text), DATA_LINE))


def _data_block(cls: str, data: Any) -> str:
    return f'<script type="{DATA_TYPE}" class="{cls}">\n{_packed(data)}\n</script>'


def estate_data(html: str, kind: str = "map") -> Any:
    """The model the first estate map (``kind="map"``) or page of sequences
    (``kind="sequence"``) in ``html`` carries for its script, decoded as the
    browser decodes it; None when ``html`` has none. For tests and tools: the
    page carries it compressed (gzip, then base64), because a large estate's
    model is most of its page's weight."""
    m = re.search(r'<script type="' + re.escape(DATA_TYPE) + '" class="' + _DATA_CLASS[kind] + r'">(.*?)</script>', html, re.S)
    if not m:
        return None
    return json.loads(gzip.decompress(base64.b64decode("".join(m.group(1).split()), validate=True)).decode("utf-8"))


def _date(d: Any, months: list[str]) -> str:
    parts = str(d).split("-")
    if estatecheck.day(d) is None or len(parts) == 1 or len(months) < 12:
        return str(d)
    return " ".join([*([str(int(parts[2]))] if len(parts) == 3 else []), months[int(parts[1]) - 1], parts[0]])


#: A map of no more boxes than this opens its lists, and prints them whole; a
#: larger one folds them to its places and layers, and prints them to the
#: depth the diagram had open (emPaperCut in kit.js).
LIST_OPEN = 80
#: An answer to who supports a box that more boxes than this give is written
#: once in the lists, and named at each box.
SUPPORT_OFTEN = 10


def _fold(head: str, body: str, is_open: bool) -> str:
    """``body`` folded under ``head``; the page's own print rules open every
    fold on paper."""
    return f'<details{" open" if is_open else ""}><summary>{head}</summary>{body}</details>'


def _is_long(pm: Mapping[str, Any]) -> bool:
    """Whether the places hold more boxes than `LIST_OPEN`: what is inside
    them, not counting the layers and sections it is set out in."""
    return sum(1 for p in pm["places"] for b in _boxes(p) if b.get("kind") not in ("place", "layer", "env")) > LIST_OPEN


def _read_first(pm: Mapping[str, Any]) -> str:
    """What the map says of itself, its sources and its limits: what its lists
    are to be read with."""
    t = pm["text"]
    out = [f"<p>{_e(pm['about'])}</p>"] if pm.get("about") else []
    for k in ("limits", "sources"):
        if pm.get(k):
            out.append(f'<p class="pk-em-lhead">{_e(t[k])}</p><ul>{"".join(f"<li>{_e(x)}</li>" for x in pm[k])}</ul>')
    return "".join(out)


def _undrawn(pm: Mapping[str, Any]) -> str:
    """The integrations left off the drawing, as the script lists them."""
    t = pm["text"]
    gone = pm.get("skipped") or []
    if not gone:
        return ""
    states = {s["id"]: s.get("short") or s.get("label") or s["id"] for s in pm["states"]}

    def end(e: Mapping[str, Any] | None) -> str:
        return _e((e or {}).get("name", "")) + ("" if (e or {}).get("drawn") else f" ({_e(t['undrawnEnd'])})")
    rows = []
    for g in gone:
        when = ", ".join(states.get(s, s) for s in g.get("in") or [])
        rows.append(f'<li><strong>{_e(g.get("label") or g["id"])}</strong>{_planned(g, t)}'
                    f' <span class="pk-em-lsub">({end(g.get("from"))} {_ARROW.get(str(g.get("direction")), "→")} {end(g.get("to"))})</span>'
                    + (f'<span class="pk-em-lmeta">{_e(g["summary"])}</span>' if g.get("summary") else "")
                    + (f'<span class="pk-em-lmeta">{_e(t["inStates"])}: {_e(when)}</span>' if when else "")
                    + "</li>")
    return (f'<p class="pk-em-lhead">{_e(t["undrawn"])} ({len(gone)})</p><p class="pk-em-lnote">{_e(t["undrawnWhy"])}</p>'
            f'<ul class="pk-em-lundrawn">{"".join(rows)}</ul>')


def _sent(h: Mapping[str, Any], sent: bool, t: Mapping[str, Any]) -> str:
    """What is sent to a step's box, or that the model records none; nothing
    for the step a path starts at (`estatecheck.steps`)."""
    words = f"{_e(t['sent'])}: {_e(h['data'])}" if h.get("data") else _e(t["sentUnknown"])
    return f'<span class="pk-em-lmeta">{words}</span>' if sent else ""


def _known(h: Mapping[str, Any], t: Mapping[str, Any]) -> str:
    """How we know a step, in words."""
    ev = (t.get("evidence") or {}).get(h.get("ev") or "unknown")
    return f'<span class="pk-em-lmeta">{_e(t["howWeKnow"])}: {_e(ev)}</span>' if ev else ""


def _step_items(f: Mapping[str, Any], said: Callable[[Mapping[str, Any], str | None, bool], str]) -> str:
    """A flow's steps as list items, those inside a step in a list of their
    own in it, each holding what ``said`` gives for the step, the box it comes
    from and whether anything is sent to it. A step in no known order has a
    dash in place of a number, and the next takes the number after the last
    one given, as the drawing has it."""
    rows: list[list[str]] = []
    count, skipped = 0, False
    for num, h, prev, sent in estatecheck.steps(f):
        words = said(h, prev, sent)
        if "." in num:
            rows[-1].append(f"<li>{words}</li>")
        elif h.get("loose"):
            rows.append([f'<li class="pk-em-lloose">{words}'])
            skipped = True
        else:
            count += 1
            at = f' value="{count}"' if skipped else ""
            rows.append([f"<li{at}>{words}"])
            skipped = False
    return "".join(first + (f'<ol>{"".join(inner)}</ol>' if inner else "") + "</li>" for first, *inner in rows)


def _planned(f: Mapping[str, Any], t: Mapping[str, Any]) -> str:
    return f' <span class="pk-em-ltag">{_e(t["tagPlanned"])}</span>' if f.get("planned") else ""


def _support_words(answer: Mapping[str, Any], t: Mapping[str, Any]) -> str:
    """A box's support in one line: its supporters in tier order."""
    if not answer["by"]:
        return str(t["supportFirst"].get(answer["kind"], ""))
    return f"{t['supportedBy']}: " + "; ".join(
        (f"{s['tier']}: " if s.get("tier") else "") + str(s["name"])
        + (f" ({t['supportKind'].get(s['kind'], s['kind'])})" if s.get("kind") else "") for s in answer["by"])


def _support_lines(pm: Mapping[str, Any]) -> tuple[dict[Any, str], str]:
    """What the lists say of each answer in use, and the key to those given by
    more than `SUPPORT_OFTEN` boxes: each is written once, before the boxes,
    under a number its boxes name, since on a large map the same line at every
    box would add a lot to the page."""
    t = pm["text"]
    uses = Counter(b["sup"] for p in pm["places"] for b in _boxes(p) if b.get("sup"))
    lines: dict[Any, str] = {}
    rows: list[str] = []
    for sup, n in uses.items():
        words = _e(_support_words(_support_of(pm, {"sup": sup}), t))
        if n > SUPPORT_OFTEN and sup not in estatecheck.NO_SUPPORTER:
            name = _e(str(t["supportRow"]).replace("{n}", str(len(rows) + 1)))
            rows.append(f"<li><strong>{name}</strong> {words}</li>")
            words = name
        lines[sup] = f"<i>{words}</i>"
    key = f'<p class="pk-em-lhead">{_e(t["supportKey"])}</p><ul class="pk-em-lsupport">{"".join(rows)}</ul>' if rows else ""
    return lines, key


def _outline(pm: dict, seq_href: str | None = None) -> str:
    """What the map says of itself, its limits and its sources; every box as
    nested lists, place by place; every flow's steps; and the integrations not
    drawn: what a reader has with scripting off, on a phone and on paper. With
    ``seq_href`` each flow links to its sequence on that page. A map of more
    than `LIST_OPEN` boxes folds each place, each of its layers and the flows,
    and its figure is marked as long: paper then leaves out what is inside
    whatever the diagram has shut, where a diagram shows.

    A box's points in time are written only where they differ from those of
    the box it sits in (a box exists only where its parent does, so the rest
    would repeat its parent's line), and a note under the list's heading
    says so whenever one is left out. The diagram's script reads the model,
    never these lists; for paper it finds each box in them by its place (the
    only id they carry) and its order, which is the model's."""
    t = pm["text"]
    months = str(t.get("months") or DEFAULT_TEXT["months"]).split()
    states = {s["id"]: s.get("short") or s.get("label") or s["id"] for s in pm["states"]}
    layer_label = {lay["id"]: lay.get("label") or lay["id"] for lay in pm["layers"]}
    env_label = {e["id"]: e.get("label") or e["id"] for e in pm["envs"]}
    sw = pm.get("software") or {}

    def tags(n: dict) -> str:
        out = []
        if n.get("off"):
            out.append(t["tagOff"])
        if n.get("planned"):
            out.append(t["tagPlanned"])
        if n.get("envTag") in env_label:
            out.append(env_label[n["envTag"]])
        return "".join(f' <span class="pk-em-ltag">{_e(x)}</span>' for x in out)

    inherited = False
    support, support_key = _support_lines(pm)

    def line(n: dict, up: list[str] | None) -> str:
        nonlocal inherited
        bits = []
        if n.get("in") and n["in"] == up:
            inherited = True
        elif n.get("in"):
            bits.append(f'{_e(t["inStates"])}: {_e(", ".join(states.get(s, s) for s in n["in"]))}')
        for s in n.get("sw") or []:
            e = sw.get(s)
            if not e:
                continue
            name = " ".join(str(x) for x in (e.get("name"), e.get("version")) if x)
            dates = "; ".join(f"{t[k]} {_date(e[k], months)}" for k in ("eos", "eol", "ext", "extOffer") if e.get(k))
            bits.append(_e(name) + (f" ({_e(dates)})" if dates else ""))
        return "".join(f'<span class="pk-em-lmeta">{b}</span>' for b in bits) + support.get(n.get("sup"), "")

    def asks(n: dict) -> str:
        return "".join(f'<span class="pk-em-lmeta">{_e(t["toConfirm"])}: {_e(q)}</span>' for q in n.get("open_q") or [])

    def box(n: dict, up: list[str] | None) -> str:
        kind = n.get("kind")
        if kind == "layer":
            head = n.get("heading") or layer_label.get(n.get("layer"), n.get("layer"))
        elif kind == "env":
            head = n.get("label") or env_label.get(n.get("env"), n.get("env"))
        else:
            head = n.get("label") or n.get("id")
        sub = f' <span class="pk-em-lsub">{_e(n["sub"])}</span>' if n.get("sub") and kind != "place" else ""
        kids = "".join(box(c, n.get("in")) for c in n.get("children") or [])
        if kind == "layer":
            return "<li>" + _fold(f"<strong>{_e(head)}</strong>", f"{line(n, up)}<ul>{kids}</ul>", small) + "</li>"
        return (f'<li><strong>{_e(head)}</strong>{tags(n)}{sub}{line(n, up)}{asks(n)}'
                + (f"<ul>{kids}</ul>" if kids else "") + "</li>")

    small = not _is_long(pm)
    order = [pid for g in pm["geos"] for pid in g.get("places") or []]
    places = sorted(pm["places"], key=lambda p: order.index(p["id"]) if p["id"] in order else len(order))
    geo_of = {pid: g.get("label") for g in reversed(pm["geos"]) for pid in g.get("places") or []}

    def place(p: dict) -> str:
        where = " · ".join(str(x) for x in (p.get("sub"), geo_of.get(p["id"])) if x)
        kids = "".join(box(c, p.get("in")) for c in p.get("children") or [])
        head = (f'<strong>{_e(p.get("label") or p["id"])}</strong>{tags(p)}'
                + (f' <span class="pk-em-lsub">{_e(where)}</span>' if where else ""))
        rest = line(p, None) + asks(p)
        at = f'<li data-em-place="{_e(p["id"])}">'
        if not kids:
            return f"{at}{head}{rest}</li>"
        return at + _fold(head, f'{rest}<ul class="pk-em-llayers">{kids}</ul>', small) + "</li>"
    flows = ""
    if pm["flows"]:
        items = []
        names = _named(pm)

        def step(h: Mapping[str, Any], prev: str | None, sent: bool) -> str:
            return (_e(h.get("label") or names.get(str(h.get("node"))) or h.get("node"))
                    + (f' <span class="pk-em-lsub">({_e(t["noOrder"])})</span>' if h.get("loose") else "")
                    + (f' <span class="pk-em-lsub">{_e(h["detail"])}</span>' if h.get("detail") else "")
                    + (f' <span class="pk-em-lsub">({_e(t["seen"])}: {_e(h["seen"])})</span>' if h.get("seen") else "")
                    + _sent(h, sent, t) + _known(h, t))
        for f in pm["flows"]:
            seq = (f' <a class="pk-em-lseq" href="{_e(_hashed(seq_href, s=_first_state(pm["states"], f), f=f["id"]))}">'
                   f'{_e(t["seqOpen"])}</a>') if seq_href else ""
            items.append(f'<li><strong>{_e(f.get("kind") or "")}: {_e(f.get("label") or f["id"])}</strong>{_planned(f, t)}'
                         + (f' <span class="pk-em-lsub">{_e(f["summary"])}</span>' if f.get("summary") else "")
                         + seq + f"<ol>{_step_items(f, step)}</ol></li>")
        flows = _fold(f'<span class="pk-em-lhead">{_e(t["flows"])} ({len(items)})</span>', f'<ul class="pk-em-lflows">{"".join(items)}</ul>', small)
    listed = "".join(place(p) for p in places)
    note = f'<p class="pk-em-lnote">{_e(t["listInStates"])}</p>' if inherited and t.get("listInStates") else ""
    return (f'<div class="pk-em-list">{_read_first(pm)}{support_key}<p class="pk-em-lhead">{_e(t["listHint"])}</p>{note}'
            f'<ul class="pk-em-lplaces">{listed}</ul>{flows}{_undrawn(pm)}</div>')


def _prepared(model: Mapping[str, Any], src_prov: SrcProv | None) -> dict[str, Any]:
    """The model prepared and checked, with what it lacks reported on stderr."""
    pm, report = _report(model, src_prov)
    missing = _checked(report)
    for said in report["warnings"]:
        print(f"pagekit: estate map: {said}", file=sys.stderr)
    if missing:
        print("pagekit: estate map: no lifecycle entry for software " + ", ".join(missing), file=sys.stderr)
    for gone in pm.get("skipped") or []:
        print(f"pagekit: estate map: integration {gone['id']} not drawn: {gone['why']}", file=sys.stderr)
    return pm


def estatemap(model: Mapping[str, Any], *, src_prov: SrcProv | None = None, ident: str = "pk-estate",
              fill: bool = False, sequence_href: str | None = None) -> str:
    """One estate map, as a ``<figure class="pk-estate">``.

    ``model`` is the estate-map model (plain dicts: ``title``, ``states``,
    ``envs``, ``layers``, ``geos``, ``hosts``, ``places``, ``software``,
    ``thresholds``, ``provenance``, ``who_runs``, ``supported_by``,
    ``support_answers``, ``changes``, ``flows``, ``integrations``, ``text``, ``sources``, ``limits``, ``about``; the
    README gives each one's shape). It is prepared (`prepare_estate`, with ``src_prov``)
    and checked (`estate_report`) first: a model that would draw with
    something missing is refused, and what would draw with less than was
    written, software cited with no lifecycle entry and each integration left
    off the drawing are named on stderr.

    ``fill`` opens the diagram filling the window (the reader can go back to
    the page), which is what a page that is only the diagram wants. Only the
    first estate map on a page keeps its view in the page's address.

    ``sequence_href`` is the address of the page `estatemap_sequence_page`
    made from the same model (relative, or http or https; no ``#``): the
    flow list then links each flow to its sequence there. Without it, no
    link is drawn.

    The model travels compressed (`estate_data` reads it back) and the
    page's script opens it with the browser's ``DecompressionStream``; a
    browser without one shows ``text["cannotOpen"]`` in the figure and keeps
    the lists, which hold every box and flow."""
    seq = _link_base(sequence_href, "sequence_href")
    pm = _prepared(model, src_prov)
    t = pm["text"]
    cap = (f'<figcaption class="pk-em-cap"><strong>{_e(pm.get("title") or "")}</strong>'
           + (f' <span>{_e(pm["lede"])}</span>' if pm.get("lede") else "")
           + (f' <span class="pk-em-asof">{_e(pm["asof"])}</span>' if pm.get("asof") else "") + "</figcaption>")
    data = _data_block(_DATA_CLASS["map"], {**pm, "_prepared": True})
    attrs = ((' data-pk-fill="on"' if fill else "") + (" data-em-long" if _is_long(pm) else "") + (f' data-em-seq="{_e(seq)}"' if seq else "")
             + (f' data-em-fail="{_e(t["cannotOpen"])}"' if t.get("cannotOpen") else ""))
    label = _e(pm.get("title") or t["aboutTitle"])
    return (f'<figure class="pk-estate" id="{_e(ident)}" aria-label="{label}" data-pk-copy="off" '
            f'data-pk-motion="off" data-pk-link="off"{attrs}>{cap}{_outline(pm, seq)}{data}</figure>')


def estatemap_page(model: Mapping[str, Any], *, src_prov: SrcProv | None = None,
                   sequence_href: str | None = None, **page_args: Any) -> str:
    """A whole page that is one estate map, opening with the diagram filling
    the window. ``page_args`` go to `pagekit.page` (``brand``, ``lang``,
    ``published``, ``marking``…); the title and description come from the
    model unless given. ``sequence_href`` is as for `estatemap`."""
    from . import page
    page_args.setdefault("description", str(model.get("lede") or ""))
    return page(str(page_args.pop("title", None) or model.get("title") or ""),
                body=estatemap(model, src_prov=src_prov, fill=True, sequence_href=sequence_href),
                prose=False, **page_args)


# ── a page of the flows, each drawn as a sequence ───────────────────────────

#: What the address of the other page may not hold, and how one names its
#: scheme. The script holds the same rule (esLinkBase in kit.js), and one test
#: feeds both the same list.
_NOT_PLAIN = re.compile(r"[#\s\x00-\x1f\x7f-\x9f\ufeff]")
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def _link_base(href: str | None, name: str) -> str | None:
    """The address of another page, checked: relative, or http or https, and
    with no ``#`` (the view is added after one). None or empty: no link."""
    if not href:
        return None
    href = str(href)
    if _NOT_PLAIN.search(href):
        raise ValueError(f"{name} must have no '#', spaces or control characters: {href!r}")
    m = _SCHEME.match(href)
    if m and m.group(0).lower() not in ("http:", "https:"):
        raise ValueError(f"{name} must be relative, or http or https: {href!r}")
    return href


def _hashed(base: str, **view: Any) -> str:
    """``base`` with a view in its address: ``#s=…&f=…&n=…``, in that order."""
    bits = [f"{k}={urllib.parse.quote(str(v), safe='')}" for k, v in view.items() if v]
    return base + ("#" + "&".join(bits) if bits else "")


def _lives(n: Mapping[str, Any] | None, sid: str) -> bool:
    return not n or not n.get("in") or sid in n["in"]


def _first_state(states: Sequence[Mapping[str, Any]], f: Mapping[str, Any], box: Mapping[str, Any] | None = None) -> str:
    """The first point in time at which the flow exists and, when given, the
    box does too; else the flow's first; else the model's first."""
    order = [str(st["id"]) for st in states]
    for sid in order:
        if _lives(f, sid) and _lives(box, sid):
            return sid
    return next((sid for sid in order if _lives(f, sid)), order[0] if order else "")


def _hop_nodes(f: Mapping[str, Any]) -> Iterable[str]:
    for h in f.get("hops") or []:
        yield str(h.get("node"))
        for x in h.get("sub") or []:
            yield str(x.get("node"))


def _sequence_model(pm: dict) -> dict[str, Any]:
    """What the sequence page draws: every flow and integration, at every point
    in time, and only the boxes, sources and changes their steps name, each box
    with its name, the place it sits in and the points in time it exists at
    (its own within its parent's)."""
    where: dict[str, tuple[dict, dict]] = {}
    names = _named(pm)
    for place in pm["places"]:
        for b in _boxes(place):
            where[b["id"]] = (b, place)
    cited = {n for f in pm["flows"] for n in _hop_nodes(f)}
    boxes: dict[str, dict[str, Any]] = {}
    for bid in sorted(cited):
        if bid not in where:
            continue
        b, place = where[bid]
        one: dict[str, Any] = {"label": names[bid]}
        for k in ("icon", "kindLabel", "in"):
            if b.get(k):
                one[k] = b[k]
        if b is not place:
            one["place"] = place.get("label") or place["id"]
        boxes[bid] = one
    prov_ids = {p for f in pm["flows"] for h in f.get("hops") or [] for x in [h, *(h.get("sub") or [])]
                for p in x.get("prov") or []}
    out: dict[str, Any] = {k: pm[k] for k in ("title", "asof", "text", "flows") if k in pm}
    out["states"] = [{k: s[k] for k in ("id", "label", "short", "when") if k in s} for s in pm["states"]]
    if pm.get("skipped"):
        out["skipped"] = pm["skipped"]
    out.update(boxes=boxes, provenance={k: v for k, v in pm["provenance"].items() if k in prov_ids},
               changes=[{**c, "ids": [x for x in c["ids"] if x in cited]} for c in pm.get("changes") or [] if set(c.get("ids") or []) & cited])
    return out


def _sequence_outline(pm: dict, sm: dict, map_href: str | None) -> str:
    """Every flow's steps as lists, flows first and then integrations: what a
    reader has with scripting off. With ``map_href`` each step links to its
    box on the estate map."""
    t = pm["text"]
    states = {st["id"]: st.get("short") or st.get("label") or st["id"] for st in pm["states"]}
    boxes = sm["boxes"]

    def name(node: str | None) -> str:
        return str((boxes.get(node) or {}).get("label") or node or "")

    def step(f: Mapping[str, Any], h: Mapping[str, Any], prev: str | None, sent: bool) -> str:
        node = str(h.get("node"))
        words = _e(h.get("label") or name(node))
        if map_href:
            there = _hashed(map_href, s=_first_state(pm["states"], f, boxes.get(node)), f=f["id"], n=node)
            words = f'<a href="{_e(there)}">{words}</a>'
        route = f"{_e(name(prev))} {_ARROW.get(str(f.get('direction')), '→')} {_e(name(node))}" if prev and prev != node else _e(name(node))
        if h.get("loose"):
            route += f"; {_e(t['noOrder'])}"
        bits = [f' <span class="pk-em-lsub">({route})</span>', _sent(h, sent, t)]
        if h.get("detail"):
            bits.append(f'<span class="pk-em-lmeta">{_e(h["detail"])}</span>')
        if h.get("seen"):
            bits.append(f'<span class="pk-em-lmeta">{_e(t["seen"])}: {_e(h["seen"])}</span>')
        return f"{words}{''.join(bits)}{_known(h, t)}"

    def flow(f: dict) -> str:
        told = _step_items(f, lambda h, prev, sent: step(f, h, prev, sent))
        when = (f'<span class="pk-em-lmeta">{_e(t["inStates"])}: {_e(", ".join(states.get(x, x) for x in f["in"]))}</span>'
                if f.get("in") else "")
        head = _e(f.get("label") or f["id"]) if f.get("integ") else f"{_e(f.get('kind') or '')}: {_e(f.get('label') or f['id'])}"
        return (f'<li data-em-flow="{_e(f["id"])}"><strong>{head}</strong>{_planned(f, t)}'
                + (f' <span class="pk-em-lsub">{_e(f["summary"])}</span>' if f.get("summary") else "")
                + when + f"<ol>{told}</ol></li>")
    plain = [f for f in pm["flows"] if not f.get("integ")]
    integ = [f for f in pm["flows"] if f.get("integ")]
    parts = []
    for words, group in ((t["flows"], plain), (t["integrations"], integ)):
        if group:
            parts.append(f'<p class="pk-em-lhead">{_e(words)} ({len(group)})</p>'
                         f'<ul class="pk-em-lflows">{"".join(flow(f) for f in group)}</ul>')
    return f'<div class="pk-em-list">{"".join(parts) or "<p>" + _e(t["noFlows"]) + "</p>"}{_undrawn(pm)}</div>'


def estatemap_sequence(model: Mapping[str, Any], *, src_prov: SrcProv | None = None, ident: str = "pk-estate-seq",
                       map_href: str | None = None, fill: bool = False) -> str:
    """The flows and integrations of an estate map, each drawn as a sequence,
    as a ``<figure class="pk-estate pk-em-seqfig">``.

    It takes the same model as `estatemap` (prepared and checked the same
    way) and needs nothing more in it. The reader picks a point in time and
    a flow or integration (listed as the map lists them); the flow is drawn
    with a column for each box on its path, in the order the path first
    reaches it, and an arrow for each step, numbered and labelled as the map
    labels it, drawn by how we know it, with what is sent (a hop's ``data``, an
    integration's own by default, or that it is not recorded), its detail, how
    it was seen and the evidence meter. An arrow runs from each step's box to
    the next step's, so a path that goes aside and comes back needs a step
    back. A step with steps inside opens to show them under it.
    A flow that goes both ways has an arrowhead at each end, and one whose
    direction is not recorded has none; what it passes through in no recorded
    order is a ring on its column, with no arrow. A flow, or
    a box on its path, that does not exist at the point in time chosen is
    drawn as such. The first such figure on a page keeps the point in time
    and the flow in the page's address (``#s=…&f=…``) and opens at what it
    names.

    ``map_href`` is the address of the estate map page made from the same
    model (relative, or http or https; no ``#``): each column and step then
    links to its box on the map, with the flow drawn and its path opened
    (``#s=…&f=…&n=…``). Without it, no link is drawn. ``fill`` opens the
    figure filling the window. With scripting off every flow's steps show as
    lists; on paper and on a phone the chosen flow shows as a list of its
    steps. Its data travels compressed, as `estatemap`'s does."""
    pm = _prepared(model, src_prov)
    base = _link_base(map_href, "map_href")
    t = pm["text"]
    sm = _sequence_model(pm)
    cap = (f'<figcaption class="pk-em-cap"><strong>{_e(pm.get("title") or "")}</strong>'
           f' <span>{_e(t["seqTitle"])}</span>'
           + (f' <span class="pk-em-asof">{_e(pm["asof"])}</span>' if pm.get("asof") else "") + "</figcaption>")
    data = _data_block(_DATA_CLASS["sequence"], sm)
    attrs = ((' data-pk-fill="on"' if fill else "") + (f' data-em-map="{_e(base)}"' if base else "")
             + (f' data-em-fail="{_e(t["cannotOpen"])}"' if t.get("cannotOpen") else ""))
    label = _e(f'{pm["title"]}: {t["seqTitle"]}' if pm.get("title") else t["seqTitle"])
    return (f'<figure class="pk-estate pk-em-seqfig" id="{_e(ident)}" aria-label="{label}" data-pk-copy="off" '
            f'data-pk-motion="off" data-pk-link="off"{attrs}>{cap}{_sequence_outline(pm, sm, base)}{data}</figure>')


def estatemap_sequence_page(model: Mapping[str, Any], *, src_prov: SrcProv | None = None,
                            map_href: str | None = None, **page_args: Any) -> str:
    """A whole page of `estatemap_sequence`, opening filling the window as
    `estatemap_page` does. The title defaults to the model's title and the
    page's own words (``text["seqTitle"]``)."""
    from . import page
    words = _merge_text(model.get("text"), DEFAULT_TEXT)["seqTitle"]
    page_args.setdefault("description", str(model.get("lede") or ""))
    title = page_args.pop("title", None) or (f"{model['title']}: {words}" if model.get("title") else words)
    return page(str(title), body=estatemap_sequence(model, src_prov=src_prov, map_href=map_href, fill=True),
                prose=False, **page_args)
