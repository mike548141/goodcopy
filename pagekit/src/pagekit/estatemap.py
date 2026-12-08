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
every box as nested lists, which is what shows with scripting off and on
paper. `estatemap_page()` returns a whole page that opens with the diagram
filling the window.
`estatemap_sequence()` and `estatemap_sequence_page()` draw the same model's
flows and integrations one at a time as a sequence (a column per box on the
path, an arrow per step), on a page of their own linked both ways with the
map's.

Before it renders, `prepare()` does the work any model needs (copies of a box
per place, layers folded inside others, which states each box exists in,
unique ids, integrations as flows, provenance from a box's sources, who runs
what) and `check()` refuses a model whose flows, provenance or ownership name
something that is not there. Every word a reader sees comes from the model's
``text``, with neutral English defaults (`DEFAULT_TEXT`).
"""
from __future__ import annotations

import base64
import copy
import gzip
import html as _html
import json
import re
import sys
import urllib.parse
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import TYPE_CHECKING, Any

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
    "overlays": "Overlays", "whoRuns": "Who runs it",
    "runBy": {"us": "We run it", "supplier": "A supplier runs it", "shared": "Run together"},
    "allIntegrations": "Draw every integration",
    "integHint": "one line for each pair of ends; ×n where there are several",
    "integrations": "Integrations", "integrationKind": "Integration",
    "integData": "Data", "integHow": "How", "integWhen": "When", "integThrough": "Through",
    "flows": "Flows", "noFlow": "No flow drawn", "flowLabel": "Choose a flow to draw",
    "evidence": {"measured": "read by a tool", "records": "from documents",
                 "inferred": "inferred, needs confirming", "unknown": "not known"},
    "evidenceMeaning": {"measured": "A tool read this from the system itself.",
                        "records": "Taken from documents: designs, contracts, registers.",
                        "inferred": "Worked out from other facts; it needs confirming.",
                        "unknown": "No source is recorded for this."},
    "layers": "Layers", "layersLabel": "Fold or open a layer",
    "environments": "Environments", "envsLabel": "Fold or open an environment",
    "find": "Find", "findPlaceholder": "Search names, products, versions…", "findLabel": "Find anything in the diagram",
    "openAll": "Open all layers", "foldAll": "Fold everything",
    "endOfSupport": "End of support", "about": "Sources and caveats", "aboutTitle": "About this diagram",
    "sources": "Sources", "limits": "Limits", "changeHistory": "Changes",
    "zones": "Zones", "places": "Places", "hosting": "Hosting",
    "geoOpen": "Show the places here and their hosts", "geoClose": "Fold to the geography",
    "geoAllOpen": "Show all places and their hosts", "geoAllClose": "Fold to the geographies",
    "howWeKnow": "How we know", "collected": "Collected", "openSource": "Open the source",
    "notPublished": "Not published", "whereFrom": "Source of this fact",
    "support": "Support", "eos": "End of support", "eol": "End of life", "ext": "Extended support until",
    "productPage": "Product page", "source": "Source", "noLifecycle": "No software lifecycle recorded.",
    "detail": "Detail", "acrossStates": "Across the points in time", "fate": "What happens to it",
    "alsoDrawn": "The same thing, drawn elsewhere", "toLogical": "Show it where it is used",
    "toPhysical": "Show where it runs", "toConfirm": "To confirm", "seen": "Seen",
    "inside": "Inside", "role": "What it does",
    "nothingHere": "Nothing here at this point.", "notKnown": "not known",
    "openHop": "Show the {n} steps inside", "closeHop": "Hide the steps inside",
    "backTo": "Back to", "close": "Close", "detailFor": "Detail for", "openBox": "Open", "foldBox": "Fold",
    "fillWindow": "Fill the window", "leaveWindow": "Back to the page",
    "hideControls": "Hide controls", "showControls": "Show controls",
    "listHint": "Every box in the diagram, place by place.", "inStates": "Exists at",
    "listInStates": "A box exists at the same points in time as the one it sits in, unless it says otherwise.",
    "months": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec",
    "seqOpen": "Show it as a sequence", "seqTitle": "Flows and integrations, step by step",
    "seqSteps": "The steps, in order", "seqList": "The steps as a list", "seqPick": "Choose a flow or integration",
    "seqHint": "Each column is a box the flow passes through, and each arrow is a step, drawn by how we know it.",
    "seqHintMap": "Select a column or a step to see it on the estate map.",
    "toMap": "Back to the estate map", "toMapFlow": "Show it on the estate map",
    "toMapBox": "Show this on the estate map", "onMap": "on the map",
    "notNow": "Not at this point", "flowNotNow": "Not at the point in time chosen. It exists at: {states}.",
    "noFlows": "There are no flows or integrations to show.",
    "cannotOpen": "This browser cannot open the interactive diagram. Everything it shows is in the lists below.",
}

#: How a support date colours a box's information mark (the box's own
#: software) and the arrow on it (what is inside the box). ``red`` is a date or
#: ``"today"`` (the reading day plus ``redWindowMonths``); a date before
#: ``amber`` (by default two years past the red date) is amber.
DEFAULT_THRESHOLDS: dict[str, Any] = {
    "red": "today", "redWindowMonths": 12,
    "redText": "past or near the end of support", "amberText": "support ends within the planning window",
    "okText": "supported", "unknownText": "support dates not known", "noneText": "no software recorded",
    "insideText": "something inside is red or amber: the arrow takes the colour of the worst of it",
    "groupText": "A dot beside a heading says something under it is red or amber.",
    "sectText": {"red": "Something here is past or near the end of support",
                 "amber": "Something here reaches the end of support within the planning window"},
}

EVIDENCE = ("measured", "records", "inferred", "unknown")
RUN_BY = ("us", "supplier", "shared")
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
    """Give a copied box, and everything inside it, ids of its own."""
    for b in _boxes(n):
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
            continue   # a copy for a place the model does not have: nowhere to draw it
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
    have = set(own) if parent is None else set(own) & set(parent)
    return [s for s in order if s in have]


def _inherit(n: dict, parent: list[str] | None, order: list[str]) -> None:
    eff = _states_in(n.get("in"), parent, order)
    if eff is None or eff == order:
        n.pop("in", None)
    else:
        n["in"] = eff
    for c in n.get("children") or ():
        _inherit(c, eff, order)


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
       third ``x~3``.
    5. Each integration becomes a flow ``int:<id>`` of kind Integration, its
       hops from → via… → to: a via hop is labelled with its box's own label
       after ``text["integThrough"]`` (no prefix when that is empty), a via
       naming either end is dropped, the last hop carries the data, how and
       when as its detail, and each distinct source is a provenance entry its
       hops cite. An integration with an end that names no box is not drawn:
       it is listed in the result's ``skipped`` (``{"id", "why"}``), which
       `estatemap` reports on stderr.
    6. Provenance from sources: ``src_prov`` maps a box's ``src`` strings to
       provenance ids (a mapping, or a function returning an id, a list of
       ids or None), added to the box's ``prov``.
    7. ``who_runs`` is attached to each box it names as ``run``.

    ``text`` and ``thresholds`` are filled from `DEFAULT_TEXT` and
    `DEFAULT_THRESHOLDS`. The result is marked prepared, so preparing it
    again changes nothing."""
    if model.get("_prepared"):
        return copy.deepcopy(dict(model))
    m = copy.deepcopy(dict(model))
    order = [str(s["id"]) for s in m.get("states") or []]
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
        for lid in layer_ids:   # bottom-up order, each inserted first: the upper layer ends up first
            host = within.get(lid)
            if lid not in nodes or not host:
                continue
            if host not in nodes:
                nodes[host] = {"id": f"{pid}:{host}", "kind": "layer", "layer": host, "children": []}
            nodes[host]["children"].insert(0, nodes.pop(lid))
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

    for place in tree:
        _inherit(place, None, order)

    seen: dict[str, int] = {}
    for place in tree:
        for b in _boxes(place):
            bid = str(b.get("id") or "box")
            if bid in seen:
                seen[bid] += 1
                b["id"] = f"{bid}~{seen[bid]}"
                seen[b["id"]] = 1
            else:
                seen[bid] = 1
                b["id"] = bid
    index = {b["id"]: b for place in tree for b in _boxes(place)}

    provenance = dict(m.get("provenance") or {})
    flows = list(m.get("flows") or [])
    text = _merge_text(m.get("text"), DEFAULT_TEXT)
    sources: dict[tuple, str] = {}
    skipped: list[dict[str, str]] = []
    for integ in m.get("integrations") or []:
        frm, to = integ.get("from") or {}, integ.get("to") or {}
        loose = [f"{end} {(e.get('node') or 'not given')}" for end, e in (("from", frm), ("to", to))
                 if not e.get("node") or e.get("node") not in index]
        if loose:
            skipped.append({"id": str(integ.get("id")), "why": "no box for its end: " + ", ".join(loose)})
            continue
        ev = integ.get("ev") or "records"
        src = integ.get("source") or {}
        pids: list[str] = []
        if src.get("title"):
            key = (src.get("title"), src.get("date"), src.get("link"))
            if key not in sources:
                n = len(sources) + 1
                while f"int-source-{n}" in provenance:
                    n += 1
                sources[key] = f"int-source-{n}"
                provenance[sources[key]] = {k: v for k, v in (("title", src.get("title")), ("ev", ev),
                                                              ("when", src.get("date")), ("link", src.get("link"))) if v}
            pids = [sources[key]]

        def hop(node: Any, label: Any, detail: Any = None, ev: str = ev, pids: list[str] = pids) -> dict[str, Any]:
            h: dict[str, Any] = {"node": node, "label": label or (index.get(node) or {}).get("label") or node, "ev": ev}
            if pids:
                h["prov"] = list(pids)
            if detail:
                h["detail"] = detail
            return h
        through = str(text.get("integThrough") or "")
        ends = (frm.get("node"), to.get("node"))
        hops = [hop(frm.get("node"), frm.get("name"))]
        for v in dict.fromkeys(integ.get("via") or []):
            if v in ends:
                continue
            name = (index.get(v) or {}).get("label") or v
            hops.append(hop(v, f"{through}: {name}" if through else name))
        last = to.get("detail") or "; ".join(str(integ[f]) for f in ("data", "how", "when") if integ.get(f))
        hops.append(hop(to.get("node"), to.get("name"), last))
        said = [f"{text[k]}: {integ[f]}." for k, f in (("integData", "data"), ("integHow", "how"), ("integWhen", "when"))
                if integ.get(f)]
        if integ.get("note"):
            said.append(str(integ["note"]))
        flow: dict[str, Any] = {"id": f"int:{integ['id']}", "kind": text["integrationKind"], "label": integ.get("label") or integ["id"],
                                "summary": " ".join(said), "from": frm.get("node"), "to": to.get("node"), "ev": ev,
                                "integ": True, "hops": hops}
        if integ.get("in_states"):
            flow["in"] = [s for s in order if s in set(integ["in_states"])]
        flows.append(flow)

    for b in index.values():
        extra = [x for s in b.get("src") or [] for x in _prov_for(str(s), src_prov)]
        if extra:
            b["prov"] = list(dict.fromkeys(list(b.get("prov") or []) + extra))
    who = dict(m.get("who_runs") or {})
    for bid, run in who.items():
        if bid in index:
            index[bid]["run"] = {k: run[k] for k in ("by", "who", "ev") if run.get(k)}

    out = {k: v for k, v in m.items() if k not in ("places", "integrations", "flows", "provenance", "text", "thresholds")}
    out.update(places=tree, flows=flows, provenance=provenance, text=text, who_runs=who, skipped=skipped,
               thresholds=_merge_text(m.get("thresholds"), DEFAULT_THRESHOLDS), _prepared=True)
    for k, default in (("states", []), ("envs", []), ("layers", []), ("geos", []), ("hosts", []), ("software", {}),
                       ("changes", []), ("sources", []), ("limits", []), ("about", "")):
        out.setdefault(k, default)
    for env in out["envs"]:
        if env.get("c") and not _TOKEN.match(str(env["c"])):
            env.pop("c")   # a colour names one of the page's tokens, never a value written into a style
    return out


def _layer_nodes(nodes: Iterable[dict]) -> Iterable[dict]:
    for n in nodes:
        for b in _boxes(n):
            if b.get("kind") == "layer":
                yield b


def check_estate(model: Mapping[str, Any], *, src_prov: SrcProv | None = None) -> list[str]:
    """Refuse a model the diagram would draw wrongly, naming every offending id.

    Raises `EstateModelError` when a flow's hop (or sub-hop) or an
    integration's ``via`` names no box, a provenance id cited by a box or a
    hop has no entry, or a ``who_runs`` id names no box. (An integration whose
    end names no box is left out and listed in ``skipped``, not refused: a
    register of integrations often reaches past what a diagram draws.)
    Returns the software ids that boxes cite with no lifecycle entry: a
    warning, not an error (their marks show as not known). ``src_prov`` is as for `prepare_estate`, so the provenance a box's
    sources point at is checked too."""
    pm = prepare_estate(model, src_prov=src_prov)
    index = {b["id"]: b for place in pm["places"] for b in _boxes(place)}
    prov = pm["provenance"]
    errors: list[str] = []

    def hops(f: dict) -> Iterable[tuple[str, dict]]:
        for i, h in enumerate(f.get("hops") or [], 1):
            yield str(i), h
            for j, s in enumerate(h.get("sub") or [], 1):
                yield f"{i}.{j}", s
    for f in pm["flows"]:
        what = f"integration {f['id'][4:]}" if f.get("integ") else f"flow {f.get('id')}"
        for num, h in hops(f):
            if h.get("node") not in index:
                errors.append(f"{what}: hop {num} names no box: {h.get('node')}")
            for p in h.get("prov") or []:
                if p not in prov:
                    errors.append(f"{what}: hop {num} cites provenance with no entry: {p}")
    for b in index.values():
        for p in b.get("prov") or []:
            if p not in prov:
                errors.append(f"box {b['id']}: cites provenance with no entry: {p}")
    for bid in pm.get("who_runs") or {}:
        if bid not in index:
            errors.append(f"who_runs names no box: {bid}")
    if errors:
        raise EstateModelError("\n".join(errors))
    sw = pm.get("software") or {}
    return sorted({s for b in index.values() for s in b.get("sw") or [] if s not in sw})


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
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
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
    try:
        if len(parts) == 3:
            return f"{int(parts[2])} {months[int(parts[1]) - 1]} {parts[0]}"
        if len(parts) == 2:
            return f"{months[int(parts[1]) - 1]} {parts[0]}"
    except (ValueError, IndexError):
        pass
    return str(d)


def _outline(pm: dict, seq_href: str | None = None) -> str:
    """Every box as nested lists, place by place, then every flow's steps:
    what a reader has with scripting off, and on paper. With ``seq_href``
    each flow links to its sequence on that page.

    A box's points in time are written only where they differ from those of
    the box it sits in (a box exists only where its parent does, so the rest
    would repeat its parent's line), and a note under the list's heading
    says so whenever one is left out. The diagram's script reads the model,
    never these lists."""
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
            dates = "; ".join(f"{t[k]} {_date(e[k], months)}" for k in ("eos", "eol", "ext") if e.get(k))
            bits.append(_e(name) + (f" ({_e(dates)})" if dates else ""))
        return "".join(f'<span class="pk-em-lmeta">{b}</span>' for b in bits)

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
        return (f'<li><strong>{_e(head)}</strong>{tags(n)}{sub}{line(n, up)}{asks(n)}'
                + (f"<ul>{kids}</ul>" if kids else "") + "</li>")

    order = [pid for g in pm["geos"] for pid in g.get("places") or []]
    places = sorted(pm["places"], key=lambda p: order.index(p["id"]) if p["id"] in order else len(order))
    geo_of = {pid: g.get("label") for g in pm["geos"] for pid in g.get("places") or []}

    def place(p: dict) -> str:
        where = " · ".join(str(x) for x in (p.get("sub"), geo_of.get(p["id"])) if x)
        kids = "".join(box(c, p.get("in")) for c in p.get("children") or [])
        return (f'<li><strong>{_e(p.get("label") or p["id"])}</strong>{tags(p)}'
                + (f' <span class="pk-em-lsub">{_e(where)}</span>' if where else "") + line(p, None) + asks(p)
                + (f"<ul>{kids}</ul>" if kids else "") + "</li>")
    flows = ""
    if pm["flows"]:
        items = []
        for f in pm["flows"]:
            steps = "".join(f'<li>{_e(h.get("label") or h.get("node"))}'
                            + (f' <span class="pk-em-lsub">{_e(h["detail"])}</span>' if h.get("detail") else "")
                            + (f' <span class="pk-em-lsub">({_e(t["seen"])}: {_e(h["seen"])})</span>' if h.get("seen") else "")
                            + (("<ol>" + "".join(f'<li>{_e(s.get("label") or s.get("node"))}</li>' for s in h["sub"]) + "</ol>")
                               if h.get("sub") else "") + "</li>" for h in f.get("hops") or [])
            seq = (f' <a class="pk-em-lseq" href="{_e(_hashed(seq_href, s=_first_state(pm["states"], f), f=f["id"]))}">'
                   f'{_e(t["seqOpen"])}</a>') if seq_href else ""
            items.append(f'<li><strong>{_e(f.get("kind") or "")}: {_e(f.get("label") or f["id"])}</strong>'
                         + (f' <span class="pk-em-lsub">{_e(f["summary"])}</span>' if f.get("summary") else "")
                         + seq + f"<ol>{steps}</ol></li>")
        flows = f'<p class="pk-em-lhead">{_e(t["flows"])}</p><ul class="pk-em-lflows">{"".join(items)}</ul>'
    listed = "".join(place(p) for p in places)
    note = f'<p class="pk-em-lnote">{_e(t["listInStates"])}</p>' if inherited and t.get("listInStates") else ""
    return (f'<div class="pk-em-list"><p class="pk-em-lhead">{_e(t["listHint"])}</p>{note}'
            f'<ul class="pk-em-lplaces">{listed}</ul>{flows}</div>')


def _prepared(model: Mapping[str, Any], src_prov: SrcProv | None) -> dict[str, Any]:
    """The model prepared and checked, with what it lacks reported on stderr."""
    pm = prepare_estate(model, src_prov=src_prov)
    missing = check_estate(pm)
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
    ``thresholds``, ``provenance``, ``who_runs``, ``changes``, ``flows``,
    ``integrations``, ``text``, ``sources``, ``limits``, ``about``; the
    README gives each one's shape). It is prepared (`prepare_estate`, with ``src_prov``)
    and checked (`check_estate`) first: a model that names what is not there is
    refused, and software cited with no lifecycle entry is named on stderr.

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
    the lists, which hold every fact."""
    seq = _link_base(sequence_href, "sequence_href")
    pm = _prepared(model, src_prov)
    t = pm["text"]
    cap = (f'<figcaption class="pk-em-cap"><strong>{_e(pm.get("title") or "")}</strong>'
           + (f' <span>{_e(pm["lede"])}</span>' if pm.get("lede") else "")
           + (f' <span class="pk-em-asof">{_e(pm["asof"])}</span>' if pm.get("asof") else "") + "</figcaption>")
    data = _data_block(_DATA_CLASS["map"], pm)
    attrs = ((' data-pk-fill="on"' if fill else "") + (f' data-em-seq="{_e(seq)}"' if seq else "")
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

_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def _link_base(href: str | None, name: str) -> str | None:
    """The address of another page, checked: relative, or http or https, and
    with no ``#`` (the view is added after one). None or empty: no link."""
    if not href:
        return None
    href = str(href)
    if "#" in href or any(c.isspace() or ord(c) < 32 for c in href):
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
    """What the sequence page draws: the flows, and only the boxes, sources
    and changes their steps name, each box with the place it sits in and the
    points in time it exists at (its own within its parent's)."""
    where: dict[str, tuple[dict, dict]] = {}
    for place in pm["places"]:
        for b in _boxes(place):
            where[b["id"]] = (b, place)
    cited = {n for f in pm["flows"] for n in _hop_nodes(f)}
    boxes: dict[str, dict[str, Any]] = {}
    for bid in sorted(cited):
        if bid not in where:
            continue
        b, place = where[bid]
        one: dict[str, Any] = {"label": b.get("label") or bid}
        for k in ("sub", "icon", "kindLabel", "in"):
            if b.get(k):
                one[k] = b[k]
        if b is not place:
            one["place"] = place.get("label") or place["id"]
        boxes[bid] = one
    prov_ids = {p for f in pm["flows"] for h in f.get("hops") or [] for x in [h, *(h.get("sub") or [])]
                for p in x.get("prov") or []}
    out: dict[str, Any] = {k: pm[k] for k in ("title", "lede", "asof", "states", "text", "flows") if k in pm}
    out.update(boxes=boxes, provenance={k: v for k, v in pm["provenance"].items() if k in prov_ids},
               changes=[c for c in pm.get("changes") or [] if set(c.get("ids") or []) & cited])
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

    def step(f: dict, h: dict, prev: str | None) -> str:
        node = str(h.get("node"))
        words = _e(h.get("label") or name(node))
        if map_href:
            there = _hashed(map_href, s=_first_state(pm["states"], f, boxes.get(node)), f=f["id"], n=node)
            words = f'<a href="{_e(there)}">{words}</a>'
        route = f"{_e(name(prev))} → {_e(name(node))}" if prev and prev != node else _e(name(node))
        bits = [f' <span class="pk-em-lsub">({route})</span>']
        if h.get("detail"):
            bits.append(f'<span class="pk-em-lmeta">{_e(h["detail"])}</span>')
        if h.get("seen"):
            bits.append(f'<span class="pk-em-lmeta">{_e(t["seen"])}: {_e(h["seen"])}</span>')
        ev = (t.get("evidence") or {}).get(h.get("ev") or "records")
        if ev:
            bits.append(f'<span class="pk-em-lmeta">{_e(t["howWeKnow"])}: {_e(ev)}</span>')
        return f"<li>{words}{''.join(bits)}"

    def flow(f: dict) -> str:
        rows, prev = [], None
        for h in f.get("hops") or []:
            inner = ""
            if h.get("sub"):
                at, subs = prev, []
                for x in h["sub"]:
                    subs.append(step(f, x, at) + "</li>")
                    at = str(x.get("node"))
                inner = f'<ol>{"".join(subs)}</ol>'
            rows.append(step(f, h, prev) + inner + "</li>")
            prev = str(h.get("node"))
        when = (f'<span class="pk-em-lmeta">{_e(t["inStates"])}: {_e(", ".join(states.get(x, x) for x in f["in"]))}</span>'
                if f.get("in") else "")
        head = _e(f.get("label") or f["id"]) if f.get("integ") else f"{_e(f.get('kind') or '')}: {_e(f.get('label') or f['id'])}"
        return (f'<li data-em-flow="{_e(f["id"])}"><strong>{head}</strong>'
                + (f' <span class="pk-em-lsub">{_e(f["summary"])}</span>' if f.get("summary") else "")
                + when + f'<ol>{"".join(rows)}</ol></li>')
    plain = [f for f in pm["flows"] if not f.get("integ")]
    integ = [f for f in pm["flows"] if f.get("integ")]
    parts = []
    for words, group in ((t["flows"], plain), (t["integrations"], integ)):
        if group:
            parts.append(f'<p class="pk-em-lhead">{_e(words)} ({len(group)})</p>'
                         f'<ul class="pk-em-lflows">{"".join(flow(f) for f in group)}</ul>')
    return f'<div class="pk-em-list">{"".join(parts) or "<p>" + _e(t["noFlows"]) + "</p>"}</div>'


def estatemap_sequence(model: Mapping[str, Any], *, src_prov: SrcProv | None = None, ident: str = "pk-estate-seq",
                       map_href: str | None = None, fill: bool = False) -> str:
    """The flows and integrations of an estate map, each drawn as a sequence,
    as a ``<figure class="pk-estate pk-em-seqfig">``.

    It takes the same model as `estatemap` (prepared and checked the same
    way) and needs nothing more in it. The reader picks a point in time and
    a flow or integration (listed as the map lists them); the flow is drawn
    with a column for each box on its path, in the order the path first
    reaches it, and an arrow for each step, numbered and labelled as the map
    labels it, drawn by how we know it, with its detail, how it was seen and
    the evidence meter. A step with steps inside opens into them. A flow, or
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
