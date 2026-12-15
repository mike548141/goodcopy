"""What an estate map's model asks for that the map would not draw.

`written` reads a model as its author wrote it and `drawn` as it was
prepared. Each gives two lists: errors, for what would vanish (a box
at a misspelt point in time, a layer with no row, two flows of one id), and
warnings, for what would draw with less than the author wrote (a key the map
does not read, a link to a box that is not there). `pagekit.check_estate`
raises on the errors; `pagekit.estate_report` gives both.
"""
from __future__ import annotations

import datetime as dt
import math
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any

EVIDENCE = ("measured", "records", "inferred", "unknown")
RUN_BY = ("us", "supplier", "shared")
SUPPORT_KINDS = ("us", "supplier", "maker")
#: What a box's support can say in place of supporters.
NO_SUPPORTER = ("unknown", "none")
DIRECTIONS = ("one", "both", "unknown")
ORDERS = ("given", "unknown")

_BOX = {"id", "label", "sub", "icon", "children", "in", "kind", "kindLabel", "envTag", "zone", "below", "role", "fate", "chg",
        "sw", "facts", "prov", "src", "ev", "perPlace", "alt", "view", "open_q", "minor", "logical", "planned", "off",
        "about", "url", "urlText", "supported_by"}
#: Every key the map reads, by the kind of thing that carries it. A key
#: starting with an underscore is the author's own and is never reported.
KEYS: dict[str, set[str]] = {
    "model": {"title", "lede", "asof", "states", "envs", "layers", "geos", "hosts", "places", "software", "thresholds",
              "provenance", "who_runs", "supported_by", "support_answers", "changes", "flows", "integrations", "sources", "limits", "about", "text"},
    "state": {"id", "label", "short", "when", "summary"},
    "environment": {"id", "label", "short", "c"},
    "layer": {"id", "label", "desc", "within"},
    "geography": {"id", "label", "places"},
    "host": {"id", "label", "sub", "places"},
    "place": (_BOX - {"children", "zone", "below", "perPlace", "minor", "logical"})
    | {"short", "band", "zones", "ground", "layers", "groupings", "layerLabels"},
    "zone": {"id", "label"},
    "section": _BOX | {"env"},
    "box": _BOX,
    "grouping": {"label", "note", "minorLast", "groups"},
    "group": {"id", "label", "members"},
    "software entry": {"name", "version", "eos", "eol", "ext", "extNote", "extOffer", "extOfferNote", "note", "about", "url",
                       "src", "conf"},
    "provenance entry": {"title", "ev", "when", "by", "link", "where", "history"},
    "who_runs entry": {"by", "who", "ev", "only"},
    "supporter": {"tier", "name", "kind", "ev", "prov", "source"},
    "change": {"when", "what", "ids"},
    "flow": {"id", "kind", "label", "summary", "in", "hops", "planned", "direction", "order"},
    "hop": {"node", "label", "data", "ev", "prov", "detail", "seen", "sub"},
    "integration": {"id", "label", "from", "to", "via", "data", "how", "when", "note", "ev", "source", "in_states", "planned",
                    "direction", "order"},
    "integration end": {"node", "name", "data", "detail", "ev", "prov"},
    "integration via": {"node", "name", "data", "ev", "prov"},
    "integration source": {"title", "date", "link", "ev"},
    "supporter's source": {"title", "date", "link", "ev"},
}


def day(value: Any) -> dt.date | None:
    """A date written ``YYYY``, ``YYYY-MM`` or ``YYYY-MM-DD`` (a missing part
    is the first), or None for anything else."""
    parts = str(value).split("-")
    if not 1 <= len(parts) <= 3 or not all(p.isascii() and p.isdigit() for p in parts) or len(parts[0]) != 4 or any(len(p) > 2 for p in parts[1:]):
        return None
    try:
        return dt.date(int(parts[0]), int(parts[1]) if len(parts) > 1 else 1, int(parts[2]) if len(parts) > 2 else 1)
    except ValueError:
        return None


def steps(flow: Mapping[str, Any]) -> Iterable[tuple[str, Mapping[str, Any], str | None, bool]]:
    """A flow's steps as every telling reads them, those inside a step after
    it: its place in the model (``2``, ``2.1``), the hop, the box it comes from
    (None where the path starts, and at a step in no known order), and whether
    anything is sent to it, which is so of every step but the one the path
    starts at. The script holds the same rule (emSteps and emSent in kit.js)."""
    prev: str | None = None
    for i, h in enumerate(flow.get("hops") or [], 1):
        loose = bool(h.get("loose"))
        at = None if loose else prev
        yield str(i), h, at, loose or at is not None
        for j, s in enumerate(h.get("sub") or [], 1):
            yield f"{i}.{j}", s, at, at is not None
            at = str(s.get("node"))
        if not loose:
            prev = str(h.get("node"))


def _few(items: Iterable[Any]) -> str:
    items = [str(x) for x in items]
    return ", ".join(items[:6]) + (f" and {len(items) - 6} more" if len(items) > 6 else "")


def _twice(ids: Iterable[Any]) -> list[str]:
    return [str(k) for k, n in Counter(str(i) for i in ids).items() if n > 1]


def _not_numbers(x: Any, at: str) -> Iterable[str]:
    if isinstance(x, float) and not math.isfinite(x):
        yield at
    elif isinstance(x, Mapping):
        for k, v in x.items():
            yield from _not_numbers(v, f"{at}.{k}" if at else str(k))
    elif isinstance(x, (list, tuple)):
        for i, v in enumerate(x):
            yield from _not_numbers(v, f"{at}[{i}]")


class _Reader:
    """Collects errors, warnings and the keys met."""

    def __init__(self, model: Mapping[str, Any]) -> None:
        self.m = model
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.unread: Counter[tuple[str, str]] = Counter()
        self.states = [str(s.get("id")) for s in model.get("states") or []]
        self.envs = {str(e.get("id")) for e in model.get("envs") or []}
        self.layers = [str(lay.get("id")) for lay in model.get("layers") or []]
        self.places = {str(p.get("id")) for p in model.get("places") or []}
        self.answers = model.get("support_answers") or {}
        self.given: set[str] = set()
        #: Each source written out where it is used, by what names it: the
        #: strengths it is cited at, and whether every citer gives it its own.
        self.cited: dict[tuple[str, ...], set[str]] = {}
        self.unrated: set[tuple[str, ...]] = set()

    def keys(self, kind: str, thing: Any) -> None:
        if isinstance(thing, Mapping):
            self.unread.update((kind, str(k)) for k in thing if str(k) not in KEYS[kind] and not str(k).startswith("_"))

    def when(self, what: str, states: Any) -> None:
        for s in states or []:
            if str(s) not in self.states:
                self.errors.append(f"{what}: exists at a point in time the model does not have: {s}")

    def word(self, what: str, value: Any, allowed: tuple[str, ...], name: str) -> None:
        if value and value not in allowed:
            self.warnings.append(f"{what}: {name} {value!r} is not one of {', '.join(allowed)}")

    def words(self, what: str, thing: Any) -> None:
        if isinstance(thing, Mapping) and isinstance(thing.get("data"), (Mapping, list, tuple)):
            self.errors.append(f"{what}: what is sent must be words: {thing['data']!r}")

    def source(self, kind: str, what: str, src: Any, ev: Any) -> None:
        """A source written out where it is used; ``ev`` is its citer's."""
        self.keys(kind, src)
        if not isinstance(src, Mapping) or not src.get("title"):
            return
        self.word(f"{what}, its source", src.get("ev"), EVIDENCE, "evidence")
        key = tuple(str(src.get(k) or "") for k in ("title", "date", "link"))
        self.cited.setdefault(key, set()).add(str(src.get("ev") or ev or "unknown"))
        if not src.get("ev"):
            self.unrated.add(key)

    # ── who supports a thing ──
    def support(self, what: str, value: Any, named: bool = False) -> None:
        """One answer: a word, the name of an answer, or supporters in tier order."""
        if isinstance(value, str):
            if value in self.answers and not named:
                self.given.add(value)
            elif value not in NO_SUPPORTER:
                self.errors.append(f"{what}: names no answer in support_answers: {value!r}")
            return
        if not isinstance(value, (list, tuple)) or not value:
            self.errors.append(f"{what}: gives no supporter: list them, or write unknown or none")
            return
        for s in value:
            if not isinstance(s, Mapping) or not str(s.get("name") or "").strip():
                self.errors.append(f"{what}: a supporter has no name")
                continue
            self.keys("supporter", s)
            self.source("supporter's source", f"{what}, {s['name']}", s.get("source"), s.get("ev"))
            self.word(f"{what}, {s['name']}", s.get("ev"), EVIDENCE, "evidence")
            self.word(f"{what}, {s['name']}", s.get("kind") or "not given", SUPPORT_KINDS, "kind")
        for tier in _twice(s["tier"] for s in value if isinstance(s, Mapping) and s.get("tier")):
            self.warnings.append(f"{what}: two supporters are both {tier}")

    def supports(self) -> None:
        for name, value in self.answers.items():
            if name in NO_SUPPORTER:
                self.errors.append(f"support_answers: {name} is a word of its own, so no answer can have that name")
            self.support(f"support answer {name}", value, named=True)
        for bid, value in (self.m.get("supported_by") or {}).items():
            self.support(f"supported_by {bid}", value)
        idle = [name for name in self.answers if name not in self.given]
        if idle:
            self.warnings.append(f"support_answers: given by no box: {_few(idle)}")

    # ── boxes ──
    def box(self, b: Mapping[str, Any], kind: str, zones: set[str] | None, per_place: bool) -> None:
        what = f"{kind} {b.get('id') or b.get('env') or b.get('label')}"
        self.keys(kind, b)
        self.when(what, b.get("in"))
        self.word(what, b.get("ev"), EVIDENCE, "evidence")
        if "supported_by" in b:
            self.support(f"{what}: supported_by", b["supported_by"])
        for s in b.get("chg") or {}:
            if str(s) not in self.states:
                self.warnings.append(f"{what}: changes at a point in time the model does not have: {s}")
        if b.get("envTag") and str(b["envTag"]) not in self.envs:
            self.warnings.append(f"{what}: its envTag names no environment: {b['envTag']}")
        if kind == "section" and str(b.get("env")) not in self.envs:
            self.warnings.append(f"{what}: names no environment: {b.get('env')}")
        if b.get("zone") and zones is not None and str(b["zone"]) not in zones:
            self.warnings.append(f"{what}: its place has no zone {b['zone']}")
        if b.get("perPlace"):
            if not per_place or kind == "section":
                self.errors.append(f"{what}: perPlace is read only on a box directly in a layer, or directly in an environment "
                                   "section there")
            for target, over in b["perPlace"].items():
                if str(target) not in self.places:
                    self.errors.append(f"{what}: perPlace names no place: {target}")
                if over:
                    self.keys("box", over)
                    self.when(f"{what} in {target}", over.get("in"))
                    if "supported_by" in over:
                        self.support(f"{what} in {target}: supported_by", over["supported_by"])
        inner = kind == "section" and per_place
        for c in b.get("children") or []:
            self.box(c, "section" if c.get("kind") == "env" else "box", zones if inner else None, inner and c.get("kind") != "env")

    def place(self, p: Mapping[str, Any]) -> None:
        pid = str(p.get("id"))
        self.box({k: v for k, v in p.items() if k != "children"}, "place", None, False)
        zones = {str(z.get("id")) for z in p.get("zones") or []}
        for z in p.get("zones") or []:
            self.keys("zone", z)
        for lid, boxes in (p.get("layers") or {}).items():
            if str(lid) not in self.layers and boxes:
                self.errors.append(f"place {pid}: its {len(boxes)} boxes under {lid!r} have no layer of that id to be drawn in")
            # A box copied into another place may be in a zone of that place.
            for b in boxes or []:
                section = b.get("kind") == "env"
                self.box(b, "section" if section else "box", None if b.get("perPlace") else zones, True)
        for g in p.get("ground") or []:
            self.box(g, "box", None, False)
        for lid, modes in (p.get("groupings") or {}).items():
            kids = [c for k, v in (p.get("layers") or {}).items() if str(k) == str(lid) for c in v or []]
            if not kids:
                self.warnings.append(f"place {pid}: groups the boxes of a layer it has none in: {lid}")
                continue
            for mode, spec in (modes or {}).items():
                self.keys("grouping", spec)
                for g in (spec or {}).get("groups") or []:
                    self.keys("group", g)
                    here = {str(c.get("id")) for c in kids}
                    copies = {str(b.get("id")) for q in self.m.get("places") or [] for v in (q.get("layers") or {}).values()
                              for b in v or [] if pid in (b.get("perPlace") or {})}
                    lost = [x for x in g.get("members") or [] if str(x) not in here | copies and str(x).removeprefix(f"{pid}/") not in copies]
                    if lost:
                        self.warnings.append(f"place {pid}: grouping {mode}, group {g.get('id')} names no box of that layer: {_few(lost)}")
        for lid in p.get("layerLabels") or {}:
            if str(lid) not in self.layers:
                self.warnings.append(f"place {pid}: labels a layer the model does not have: {lid}")

    # ── the rest ──
    def frame(self) -> None:
        m = self.m
        for kind, key in (("state", "states"), ("environment", "envs"), ("layer", "layers"), ("geography", "geos"), ("host", "hosts"),
                          ("change", "changes"), ("flow", "flows"), ("integration", "integrations")):
            for x in m.get(key) or []:
                self.keys(kind, x)
        self.keys("model", {k: v for k, v in m.items() if k not in ("skipped",)})
        for x in _twice(self.states):
            self.errors.append(f"two states have the id {x}")
        for x in _twice(self.layers):
            self.errors.append(f"two layers have the id {x}")
        host = {str(lay.get("id")): str(lay["within"]) for lay in m.get("layers") or [] if lay.get("within")}
        for lid, up in host.items():
            if up not in self.layers:
                self.errors.append(f"layer {lid}: sits within a layer the model does not have: {up}")
            path, at = [lid], up
            while at in host and at not in path:
                path.append(at)
                at = host[at]
            if at in path and at == lid:
                self.errors.append(f"layer {lid}: sits within itself: {' in '.join([*path, at])}")
        for kind, key in (("geography", "geos"), ("host", "hosts")):
            listed: dict[str, str] = {}
            for g in m.get(key) or []:
                for pid in map(str, g.get("places") or []):
                    if pid not in self.places:
                        self.warnings.append(f"{kind} {g.get('id')}: names no place: {pid}")
                    elif pid in listed:
                        self.warnings.append(f"place {pid}: in two of the model's {key}, {listed[pid]} and {g.get('id')}; drawn in the first")
                    listed.setdefault(pid, str(g.get("id")))
        for e in m.get("envs") or []:
            c = str(e.get("c") or "a")
            if not (c[0].isalpha() and c.replace("-", "").isalnum() and c == c.lower()):
                self.warnings.append(f"environment {e.get('id')}: its colour must name one of the page's colour tokens: {c}")

    def dates(self) -> None:
        for sid, s in (self.m.get("software") or {}).items():
            self.keys("software entry", s)
            for k in ("eos", "eol", "ext", "extOffer"):
                if (s or {}).get(k) and day(s[k]) is None:
                    self.warnings.append(f"software {sid}: its {k} is not a date, so it is read as not known: {s[k]}")
        th = self.m.get("thresholds") or {}
        for k in ("red", "amber"):
            if th.get(k) and not (k == "red" and th[k] == "today") and day(th[k]) is None:
                self.errors.append(f"thresholds: {k} is not a date{' or today' if k == 'red' else ''}: {th[k]}")

    def flows(self) -> None:
        m = self.m
        for x in _twice([f.get("id") for f in m.get("flows") or []] + [f"int:{i.get('id')}" for i in m.get("integrations") or []]):
            kind = "integrations" if x.startswith("int:") else "flows"
            self.errors.append(f"two {kind} have the id {x.removeprefix('int:')}, so only one could be chosen")
        for f in m.get("flows") or []:
            what = f"flow {f.get('id')}"
            self.when(what, f.get("in"))
            self.word(what, f.get("direction"), DIRECTIONS, "direction")
            self.word(what, f.get("order"), ORDERS, "order")
            for h in (x for hop in f.get("hops") or [] for x in [hop, *(hop.get("sub") or [])]):
                self.keys("hop", h)
                self.words(f"{what}, hop to {h.get('node')}", h)
                self.word(f"{what}, hop to {h.get('node')}", h.get("ev"), EVIDENCE, "evidence")
        for i in m.get("integrations") or []:
            what = f"integration {i.get('id')}"
            self.when(what, i.get("in_states"))
            self.word(what, i.get("direction"), DIRECTIONS, "direction")
            self.word(what, i.get("order"), ORDERS, "order")
            self.source("integration source", what, i.get("source"), i.get("ev"))
            self.keys("integration end", i.get("from"))
            self.keys("integration end", i.get("to"))
            for part in (i, i.get("from"), i.get("to"), *(v for v in i.get("via") or [] if isinstance(v, Mapping))):
                self.word(what, (part or {}).get("ev"), EVIDENCE, "evidence")
                self.words(what, part)
            for v in i.get("via") or []:
                self.keys("integration via", v)

    def sources(self) -> None:
        for pid, p in (self.m.get("provenance") or {}).items():
            self.keys("provenance entry", p)
            self.word(f"provenance {pid}", (p or {}).get("ev"), EVIDENCE, "evidence")
        for bid, r in (self.m.get("who_runs") or {}).items():
            self.keys("who_runs entry", r)
            self.word(f"who_runs {bid}", (r or {}).get("by"), RUN_BY, "by")
            self.word(f"who_runs {bid}", (r or {}).get("ev"), EVIDENCE, "evidence")


def written(model: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """Errors and warnings in a model as its author wrote it."""
    r = _Reader(model)
    r.errors += [f"not a number: {at}" for at in _not_numbers(model, "")]
    r.frame()
    for p in model.get("places") or []:
        r.place(p)
    r.dates()
    r.flows()
    r.sources()
    r.supports()
    for src, strengths in r.cited.items():
        if len(strengths) > 1 and src in r.unrated:
            named = [e for e in EVIDENCE if e in strengths] + sorted(strengths - set(EVIDENCE))
            r.warnings.append(f"source {' · '.join(x for x in src[:2] if x)}: cited as {' and as '.join(named)}, so it is listed at each: "
                              "give it an ev of its own")
    for (kind, key), n in sorted(r.unread.items()):
        a_kind = f"{'an' if kind[0] in 'aeiou' else 'a'} {kind}"
        r.warnings.append(f"the map does not read {key!r} on {a_kind} ({n} {'carries' if n == 1 else 'carry'} it)")
    return r.errors, r.warnings


def _there(n: Mapping[str, Any], sid: str) -> bool:
    return "in" not in n or sid in n["in"]


def _fills(n: Mapping[str, Any], sid: str) -> bool:
    return any(_fills(c, sid) if c.get("kind") in ("layer", "env") else _there(c, sid) for c in n.get("children") or [])


def drawn(pm: Mapping[str, Any], boxes: Mapping[str, Mapping[str, Any]]) -> tuple[list[str], list[str]]:
    """Errors and warnings in a prepared model; ``boxes`` is every box by id."""
    errors: list[str] = []
    warnings: list[str] = []
    prov = pm["provenance"]
    order = [str(s["id"]) for s in pm["states"]]
    unsaid: list[str] = []
    for f in pm["flows"]:
        what = f"integration {f['id'][4:]}" if f.get("integ") else f"flow {f.get('id')}"
        away: dict[str, list[str]] = {}
        for num, h, _, sent in steps(f):
            if sent and not h.get("data"):
                unsaid.append(f"{what} step {num}")
            elif h.get("data") and not sent:
                warnings.append(f"{what}: step {num} starts the path, so what is sent to it is never shown: {h['data']}")
            if h.get("node") not in boxes:
                errors.append(f"{what}: hop {num} names no box: {h.get('node')}")
            else:
                for sid in order:
                    if _there(f, sid) and not _there(boxes[h["node"]], sid):
                        away.setdefault(sid, []).append(f"{num} ({h['node']})")
            for p in h.get("prov") or []:
                if p not in prov:
                    errors.append(f"{what}: hop {num} cites provenance with no entry: {p}")
        if f.get("in") == []:
            warnings.append(f"{what}: exists at no point in time, so it is never shown")
        for sid, gone in away.items():
            warnings.append(f"{what}: at {sid} its path passes through what is not there then: step {_few(gone)}")
    if unsaid:
        warnings.append(f"what is sent is not recorded at {len(unsaid)} step{'s' if len(unsaid) > 1 else ''}, and the page says so: {_few(unsaid)}")
    for b in boxes.values():
        for p in b.get("prov") or []:
            if p not in prov:
                errors.append(f"box {b['id']}: cites provenance with no entry: {p}")
        if b.get("alt") and b["alt"] not in boxes:
            warnings.append(f"box {b['id']}: its alt names no box: {b['alt']}")
        if b.get("in") == [] and b.get("kind") != "layer":
            warnings.append(f"box {b['id']}: exists at no point in time that what it sits in does, so it is never drawn")
    for p in pm["places"]:
        if p.get("in") == []:
            continue
        ground = [c for c in p.get("children") or [] if c.get("ground")]
        layers = {"children": [c for c in p.get("children") or [] if c.get("kind") == "layer"]}
        bare = [sid for sid in order if _there(p, sid) and not _fills(layers, sid)]
        if ground and not any(_fills(layers, sid) for sid in order if _there(p, sid)):
            errors.append(f"place {p['id']}: has ground boxes and no box in a layer, so it takes no column and they are never drawn")
        elif not any(_fills(layers, sid) for sid in order if _there(p, sid)):
            warnings.append(f"place {p['id']}: has no box in a layer, so it takes no column")
        lost = [sid for sid in bare if any(_there(g, sid) for g in ground)]
        if lost and len(lost) < len([sid for sid in order if _there(p, sid)]):
            warnings.append(f"place {p['id']}: takes no column at {_few(lost)}, where it has only ground boxes")
        if ground and p.get("band") == "top":
            errors.append(f"place {p['id']}: a band across the top has no card, so its ground boxes are never drawn")
    for name, by in (pm.get("support_answers") or {}).items():
        errors += [f"support answer {name}: cites provenance with no entry: {p}" for s in by for p in s.get("prov") or [] if p not in prov]
    for bid in pm.get("who_runs") or {}:
        if bid not in boxes:
            errors.append(f"who_runs names no box: {bid}")
    for c in pm.get("changes") or []:
        lost_ids = [x for x in c.get("ids") or [] if x not in boxes]
        if lost_ids:
            warnings.append(f"change {c.get('when')}: names no box: {_few(lost_ids)}")
    return errors, warnings
