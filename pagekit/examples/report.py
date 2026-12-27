#!/usr/bin/env python3
"""Build examples/report.html: the page of one report view.

The subject is an invented observatory that opens to the public on clear
nights: a web site, a booking service, the dome's controller and a disk of backups.
`VIEW` has the shape takestock writes (its docs/REPORT-VIEW.md), written out by
hand with something in every section the page has, so the probe can see each
one. Every name, address, date and figure is invented.

    python3 examples/report.py [-o OUT.html]

The page is built on demand and not kept in the repository (it is ignored).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
import pagekit  # noqa: E402


def row(name: str, verdict: str, **more: Any) -> dict:
    """One asset of the inventory, with the fields the page reads."""
    return {"name": name, "data_state": "in-transit", "protocol": "tls", "host": name.split(":")[0],
            "port": "443", "version": "", "source": "tls_scan", "verdict": verdict, "flags": [], "extra": {},
            "source_class": "private", "source_name": "TLS scan", "collected_at": "2041-03-02", "notes": "",
            "role": "", "disposition": "", "disposition_basis": "", "disposition_reason": "",
            "disposition_until": "", "effort": "", "effort_group": "", "usage_band": "", "usage_count": 0,
            "serial": "", "protocol_versions": [], "citations": [], "pqc_deadline": "", "standards_verdict": "",
            "standards_requirement": "", "standards_observed": "", "standards_citation": "", **more}


ROWS = [
    row("www.example.org:443", "acceptable", role="the public web site", protocol_versions=["TLSv1.2", "TLSv1.3"],
        source_class="public", flags=["quantum-vulnerable-kex"], pqc_deadline="2046", disposition="pqc-migrate",
        disposition_basis="proposed", disposition_reason="Its key exchange is **classical**.", effort="M",
        effort_group="pq", usage_band="high", usage_count=5200, citations=["tls/kex/x25519"],
        extra={"category": "web", "key_bits": 256}),
    row("booking.example.org:443", "weak", role="takes bookings for open nights", protocol_versions=["TLSv1.0"],
        source_class="public", flags=["weak-floor:tls1.0", "internet-facing"],
        notes="Still accepts `TLSv1.0`, which the baseline no longer allows.", disposition="wave-1",
        disposition_basis="decided", disposition_reason="The booking supplier has a date for it.", effort="S",
        usage_band="low", usage_count=310, citations=["tls/version/tls1.0"], serial="00:11:22"),
    row("dome.example.org:23", "weak", protocol="telnet", port="23", source="plaintext_scan",
        source_name="Port scan", flags=["plaintext:telnet"], notes="Anyone on the wireless could steer it.",
        disposition="accept-no-alternative", disposition_basis="decided", disposition_until="the dome motor is replaced",
        disposition_reason="The controller speaks nothing else.", effort="L", usage_band="unknown",
        role="turns the dome"),
    row("mail.example.org", "strong", protocol="dkim", port="", data_state="email-auth", source="mail_auth",
        source_class="public", source_name="DNS", standards_verdict="not met", standards_requirement="MAIL-3",
        standards_observed="p=none", standards_citation="Example Mail Standard, 4.2"),
    row("photographs, second copy", "unknown", protocol="", port="", data_state="at-rest", source="backup_log",
        source_name="Backup log", flags=["unverified-encryption:backup"]),
    row("visitor count", "n/a", protocol="", port="", data_state="discovery", host="", source="backup_log"),
]

GAPS = {"kinds": {"missing-export": ["Still to arrive", "Somebody promised to bring these."],
                  "unclassified": ["The rest", "Odds and ends."]},
        "impacts": {"changes-conclusion": ["Matters", ""], "unwritten": ["Not stated", ""]},
        "impact_unwritten": {"kind": "unwritten", "text": "Nobody has thought about it."},
        "natures": {"no-data": ["No record", "The cupboard was empty."],
                    "unstated": ["Not stated", "Could be anything."]},
        "nature_unstated": {"kind": "unstated", "text": "Could be anything."}}


def channel(name: str, kind: str, label: str, flows: int, worst: str, **more: Any) -> dict:
    return {"channel": name, "kind": kind, "kind_label": label, "kind_gloss": "", "flows": flows, "parties": flows,
            "sensitive_flows": 1, "uncertain_flows": 0, "inbound": 0, "outbound": flows, "worst_verdict": worst,
            "assets_measured": 1, "legs_declared": 2, "legs_unjoined": 0, "blind_spots": [], "data_requests": [],
            "note": "", **more}


EXECUTIVE = {
    "org": "Example Observatory", "observed": "2041-03-02T0915Z", "observed_human": "2 March 2041",
    "title": "Locks and keys at the observatory", "subtitle": "What one evening's look found",
    "warnings": {"degraded": False, "complete": False, "active_scan": True, "scans_measured": ["2041-02-27"],
                 "failed_collectors": []},
    "posture": {"total": 6, "graded": 4, "graded_share": 0.667, "weak": 2, "ungraded": 1,
                "by_verdict": {"weak": {"count": 2, "label": "graded weak"}, "acceptable": {"count": 1, "label": "at the baseline"},
                               "strong": {"count": 1, "label": "above the baseline"}, "unknown": {"count": 1, "label": "not graded"},
                               "n/a": {"count": 1, "label": "nothing to grade"}}},
    "lenses": [{"label": "In transit", "question": "Could a passer-by listen?", "facts": 3, "graded": 3, "applies": 3,
                "graded_share": 1.0, "not_applicable": 0, "below_baseline": 2},
               {"label": "At rest", "question": "Could a burglar read it?", "facts": 2, "graded": 0, "applies": 1,
                "graded_share": 0.0, "not_applicable": 1, "below_baseline": 0}],
    "depth": {"population": 5, "not_applicable": 1, "sentence": "Three of the five gave up the name of their cipher.",
              "assurance_sentence": "The key to the dome hangs on a nail.",
              "rows": [{"rung": 1, "label": "Spotted", "means": "Somebody saw it from the path", "count": 2, "share": 0.4},
                       {"rung": 2, "label": "Read", "means": "It gave the name of its cipher", "count": 3, "share": 0.6}]},
    "missing_encryption": {"measured": 1, "measured_by_protocol": {"telnet": 1}, "exposes": {"control": 1}, "no_alternative": 1,
                           "unverified": 1, "unverified_by_protocol": {"backup": 1}},
    "information_sharing": {
        "register": {"source": "Register of who we share with", "issued": "2040-11-01", "read_at": "2041-03-01"},
        "sensitivity_floor": "PRIVATE", "totals": {"flows": 4, "parties": 3, "inbound": 1, "outbound": 3, "sensitive_flows": 2,
                                                   "uncertain_flows": 1, "joined": 3, "parties_joined": 2},
        "matrix": [channel("Web", "measured", "Measured", 3, "weak", inbound=1, outbound=2),
                   channel("Courier", "unjoined", "Not matched", 1, "", legs_unjoined=1, data_requests=["R1"])],
        "requests": [{"id": "R1", "title": "How the plates are sent", "owner": "the plate archive", "asked": "2041-02-10",
                      "note": "One question, about *one* parcel a month.", "channels": ["Courier"], "flows": 1, "sensitive_flows": 1}],
        "headline": {"outbound_unmeasured_hop": {"flows": 1, "parties": 1, "sensitive_flows": 1, "channels": ["Courier"]},
                     "unmeasurable": {"flows": 1, "parties": 1, "sensitive_flows": 1, "channels": ["Courier"], "by_compliance": {"Unknown": 1}}},
        "by_external_category": {"Astronomy clubs": 2, "Other observatories": 1}, "by_information_type": {"Names and visit dates": 3},
        "kind_labels": {"measured": {"label": "Measured", "gloss": "the volunteers tried it"},
                        "unjoined": {"label": "Not matched", "gloss": "the courier was out"}}},
    "work": [{"label": "Wave 1", "findings": 1, "units": 1, "effort": {"S": 1}, "decided": 1, "proposed": 0, "deadline": "2041-09"},
             {"label": "Accept: no encrypted option", "findings": 1, "units": 1, "effort": {"L": 1}, "decided": 1, "proposed": 0}],
    "migration_horizon": {"findings": 2, "hardware": 1, "hardware_share": 0.5, "hardware_by_class": {"telnet": 1}, "software": 1,
                          "software_share": 0.5, "software_by_class": {"tls": 1}, "unknown": 0, "unknown_share": 0,
                          "unplaced": [{"class": "backup", "reason": "the log does not say"}],
                          "caveat": "The dome controller counts as a box."},
    "estate": {"declared_classes": 4, "dark_count": 1, "stale_declarations": 1,
               "reasons": [{"heading": "Too high to reach", "action": "Borrow a ladder.", "count": 1}]},
    "not_measured": [{"heading": "Still to arrive", "gloss": "Somebody promised to bring these.", "count": 2,
                      "impact_split": "1 matters", "nature_split": "1 with no record"}],
    "decisions": [{"kind": "ratify-dispositions", "ask": "Shall the web site wait until autumn?", "detail": "It is quiet then.",
                   "count": 1, "by_track": {"Post-quantum migration": 1}}],
}


def node(name: str, state: str, measured: int, **more: Any) -> dict:
    return {"id": name.lower(), "label": name, "detail": "", "note": "", "state": state, "matched": measured,
            "measured": measured, "below": 0, **more}


def unit(key: str, fix: str, track: str, label: str, cleared: int, basis: str, **more: Any) -> dict:
    return {"key": key, "track": track, "track_label": label, "is_work": True, "kind": fix, "fix": fix, "size": "S",
            "size_label": "S: hours", "patch_possible": True, "assets_cleared": cleared, "hosts": cleared,
            "finding_classes": {"weak-floor": cleared}, "leverage": {"connections": 310}, "actions": {"basis": basis, "upper_bound": cleared},
            "end_condition": {}, "sources": ["tls_scan"], **more}


REQUIREMENT = {"requirement": "MAIL-3", "title": "Turn away mail that fails its checks", "level": "must", "subjects": ["example.org"],
               "subject_count": 1, "subject_notes": {}, "reason": "It is set to watch and do nothing.", "reasons_differ": False, "reason_label": "",
               "detail": "", "details_differ": False, "source": "Example Mail Standard, 4.2", "citation": "", "citations_differ": False}

ARCHITECT = {
    "opening": {
        "context": {"finding_binding": {"hardware": 1, "software": 1, "unknown": 1}, "binding_caveat": "The motor has no maker any more.",
                    "partners": [{"name": "Example Bookings", "operates": ["The booking service"]}]},
        "picture": {"title": "From the gate to the dome", "edges": [
            {"frm": "Visitors", "to": "Web site", "label": "Read about open nights", "how_known_label": "Measured"}],
            "bands": [{"id": "out", "label": "Outside", "note": "past the gate", "nodes": [
                node("Booking service", "below-baseline", 2, below=1, detail="Takes names, dates and a contact for each party that visits")]},
                {"id": "in", "label": "Inside", "note": "", "nodes": [
                    node("Web site", "holding", 1), node("Dome controller", "below-baseline", 1, below=1),
                    node("Plate archive", "unmeasured", 0, note="Glass plates in a cupboard, listed on cards and never copied to a computer"),
                    node("Backup disk", "unmeasured", 0, matched=1, outline="dashed")]}],
            "legend": [{"state": "holding", "label": "Holds"}, {"state": "below-baseline", "label": "Below the baseline"},
                       {"state": "unmeasured", "label": "Not measured"}],
            "overlay": {"label": "Volunteers' accounts", "spans": ["Web site", "Backup disk"], "excludes_note": "Not the dome."},
            "caveats": ["The dome is drawn as it stood in March."]},
        "reading_guide": [{"key": "absence", "text": "Start with the dome: the rest depends on it."}],
        "keep_and_change": {"working": [{"evidence": "The site renews its own certificate", "measured": 2, "by_verdict": {"weak": 1}}],
                            "not_working": [{"evidence": "Doors left on the latch", "count": 2, "of": 4, "unit": "findings"}]}},
    "by_class": [{"state": "in-transit", "label": "Data in transit", "total": 3, "by_verdict": {"weak": 2, "acceptable": 1},
                  "internet_facing": 2, "public_evidence": 2},
                 {"state": "at-rest", "label": "Data at rest", "total": 1, "by_verdict": {"unknown": 1}, "internet_facing": 0, "public_evidence": 0}],
    "finding_classes": {"weak-floor": 1, "plaintext": 1},
    "lifecycle": {"by_migration_strategy": {"retire": 1}, "by_support_status": {"supported": 2, "unknown": 4}, "unpatchable": 1,
                  "support_derived": 2, "support_declared": 1, "declared_share": 0.5},
    "programme": [{"label": "Wave 1", "findings": 1, "units": 1, "shared_units": 0, "deadline": "2041-09", "decided": 1, "proposed": 0}],
    "remediation": {
        "totals": {"findings": 3, "units": 3, "kinds": 2, "unverified_units": 1, "work_units": 2, "unpatchable_units": 1},
        "order": {"principle": "Whatever faces the road comes first.", "sorted_by": "track", "note": "The `track` came from a rule."},
        "coverage": {"note": "The workshop was locked that evening.", "assets_with_a_track": 3, "assets_in_observation": 6, "dark_classes": 1,
                     "declared_classes": 4, "by_source": {"tls_scan": 2, "plaintext_scan": 1}},
        "integrity": [{"entry": "The entry for the backup disk", "detail": "has no id", "affected": 2, "inflated_units_by": 1}],
        "decision_owed": {"kinds": 1, "units_at_stake": 1, "work_units_now": 2, "work_units_if_each_is_one_change": 1,
                          "note": "The committee meets in April.", "cost": "Either way it takes an evening."},
        "axes": [{"axis": "Effort", "state": "modelled", "source": "`effort`", "note": "S, M, L or XL"},
                 {"axis": "Cost", "state": "not-modelled", "source": "", "note": "Ask the treasurer"}],
        "kinds": [{"fix": "Turn off `TLSv1.0`", "track_label": "Wave 1", "findings": 2, "units": 1, "hosts": 2, "sizes": {"S": 1},
                   "finding_classes": {"weak-floor": 2}, "connections": 310, "sources": ["tls_scan"], "grouping": {"basis": "ruled-shared"}},
                  {"fix": "Replace the controller", "track_label": "Accept: no encrypted option", "findings": 1, "units": 1, "hosts": 1,
                   "sizes": {"L": 1}, "finding_classes": {"plaintext": 1}, "connections": 0, "sources": ["plaintext_scan"],
                   "grouping": {"basis": "unverified", "upper_bound": 3}}],
        "rows": [unit("one", "Turn off `TLSv1.0`", "wave-1", "Wave 1", 2, "ruled-shared"),
                 unit("two", "Offer a hybrid key exchange", "pqc-migrate", "Post-quantum migration", 1, "single-asset"),
                 unit("three", "Replace the controller", "accept-no-alternative", "Accept: no encrypted option", 1, "single-asset",
                      is_work=False, patch_possible=False, end_condition={"text": "Until the dome motor is replaced"})]},
    "declared_infrastructure": [{"name": "Web site", "crypto": ["TLS"], "collect": "tls_scan"}],
    "no_control": {
        "levers": [{"name": "Talk to them", "means": "Ring up and ask", "applies": "Someone the volunteers know"}],
        "classes": [{"name": "Two-person firm", "means": "Knows the observatory", "test": "Answers the telephone"}],
        "passive": {"name": "Waiting", "means": "The firm may bring it in anyway.", "why_not_a_lever": "Nobody asked for it."},
        "counts": {"declared": 1, "carrying_flows": 1, "measured": 1},
        "rows": [{"name": "Example Bookings", "tier_label": "keeps names", "uses": ["Bookings"], "why": "It holds visitors' names.",
                  "carries": {"flows": 2, "parties": 1, "sensitive": 1}, "measured": {"assets": 1, "worst": "weak"}, "lookups": 40,
                  "pq_roadmap": "unrecorded", "supplier_class": "small", "class_label": "Two-person firm", "class_reason": "Two people.",
                  "lever_gap": "Who to ring", "levers": [
                      {"lever": "talk", "name": "Talk to them", "basis": "proposed", "scope": "the booking form",
                       "window_name": "Before the season opens", "window_basis": "assumed", "window_detail": "the first open night is in May",
                       "operated_by": "Example Bookings", "reason": "They have offered."},
                      {"lever": "leave", "name": "Use another", "available": False, "unavailable_reason": "There is no other."}]}],
        "register": [{"supplier": "Example Bookings", "tier_label": "keeps names", "lever_name": "Talk to them",
                      "window_name": "Before the season opens", "window_basis": "assumed", "window_detail": "", "basis": "proposed",
                      "scope": "", "operated_by": ""}],
        "register_note": "Only the booking form can be hurried.",
        "gaps": [{"label": "Example Bookings", "kind": "no date", "detail": "Nobody wrote down when it started.", "names": ["Example Bookings"]}],
        "undeclared": {"count": 1, "of_organisations": 2, "loudest": [{"name": "Example Weather", "lookups": 900}]},
        "handoff": [{"ask": "TLS 1.2 or later", "because": "One form still allows 1.0", "names": ["Example Bookings"]}]},
    "shared_keys": {"keys": 1, "assets": 2},
    "standards_conformance": {
        "standard": {"name": "Example Mail Standard", "short": "EMS", "version": "2", "issuer": "Example Standards Body", "deadline": "2041-12",
                     "replaces": "EMS 1", "deadline_note": "Both are accepted until then.", "classification_ceiling": "PRIVATE",
                     "applies_to": "invented bodies"},
        "domains": ["example.org"], "counts": {"pass": 1, "fail": 1, "not-measured": 1}, "failing": [REQUIREMENT],
        "unmeasurable": [{**REQUIREMENT, "requirement": "MAIL-7", "title": "Encrypt mail on the way", "reason": "no-instrument",
                          "reason_label": "nobody had the password", "detail": "ask the secretary",
                          "subject_notes": {"example.org": "asked for"}}],
        "met": [{**REQUIREMENT, "requirement": "MAIL-1", "title": "Say who may send", "level": "should", "citation": "Example Mail Standard, 2.1"}]},
}

VIEW: dict[str, Any] = {
    "format": "takestock-report-view", "version": 1,
    "observation": {"timestamp": "2041-03-02T0915Z", "org": "Example Observatory", "tool": "takestock 0.1.0", "target": "targets/observatory.yaml",
                    "degraded": True, "active_scan": True, "failed_collectors": ["mail_auth"], "complete": False,
                    "carried_scan": {"measured": ["2041-02-27"]},
                    "derived_from": {"observation": "2041-03-01T2000Z", "readers": ["backup_log"], "reread": "2041-03-02T0915Z",
                                     "rereads": [{"at": "2041-03-02T0915Z", "readers": ["backup_log"], "collected": {"backup_log": "2041-02-20"}}]},
                    "disposition_set": {"state": "as-observed", "observed": "sha256:0a1b2c", "rendered": "sha256:0a1b2c",
                                        "rendered_at": "2041-03-02T1000Z", "headline": "", "note": ""}},
    "rows": ROWS,
    "summary": {"total_assets": 6, "by_verdict": {"weak": 2, "acceptable": 1, "strong": 1, "unknown": 1, "n/a": 1},
                "gaps": ["The log for the `second copy` stops in January", "Nobody has said how the plates are sent"],
                "gap_kinds": ["missing-export", "unclassified"], "gap_required": [True, False],
                "gap_impacts": ["The second copy may be readable by anyone who picks it up.", ""],
                "gap_impact_kinds": ["changes-conclusion", "unwritten"], "gap_harvests": ["The log, from *whoever changes the disk*", ""],
                "gap_natures": ["no-data", "unstated"], "flows": {"channels": [], "by_asset": {}}},
    "diff": {"coverage_lost": [{"source": "mail_auth", "reason": "the collector failed"}]},
    "stages": {"executive": EXECUTIVE, "architect": ARCHITECT,
               "engineer": {"rows": 6, "work_unit_assets": {
                   "one": ["booking.example.org:443", "www.example.org:443"], "two": ["www.example.org:443"]}}},
    "evidence": {
        "rows": [{"k": "probe", "cmd": ["openssl s_client -connect www.example.org:443"], "raw": ["tls/www.txt"], "fix": "tls",
                  "fl": {"flows": 2, "parties": 1, "sensitive_flows": 1, "channels": ["Web"], "not_shown": 1, "data_requests": ["R1"],
                         "shown": [{"party": "Example Astronomy Club", "direction": "inbound", "classification": "PRIVATE", "certain": False}]}},
                 *({"k": "probe", "cmd": [], "raw": [], "fix": "", "fl": None} for _ in ROWS[1:])],
        "kinds": {"probe": "The service answered for itself."}, "states": {"researched": "Looked into", "unresearched": "Not looked into"},
        "fixes": {"tls": {"state": "researched", "protocol": "tls", "port": "443", "verdict": "Turn off what is old", "gloss": "it can be",
                          "switch": "Yes:\n- in the server's settings\n- or in front of it", "breaks": "Browsers from before 2014",
                          "why": "", "note": "How a browser talks to a site in private.", "cite": "[A guide](https://www.example.org/tls)"},
                  "": {"state": "unresearched", "why": "Nobody has looked."}},
        "standards": {"status_notes": {}, "cites": {
            "tls/kex/x25519": [{"control": "4.1", "document": "Example baseline", "index": "https://www.example.org/baseline",
                                "publisher": "Example Standards Body", "checked": "2041-01-05", "status": "", "note": "Allows it *for now*."}],
            "tls/version/tls1.0": [{"control": "", "document": "Example baseline", "index": "", "status": "", "note": ""}]}},
        "raw_verified": True},
    "labels": {"verdicts": ["weak", "acceptable", "strong", "pqc", "unknown", "n/a"],
               "tracks": {"wave-1": "Wave 1", "pqc-migrate": "Post-quantum migration", "accept-no-alternative": "Accept: no encrypted option"},
               "basis_decided": "decided",
               "sources": {"tls_scan": "TLS scan", "plaintext_scan": "Port scan", "mail_auth": "Mail records",
                           "backup_log": "Backup log"},
               "end_conditions": {"until_template": "Accepted until {until}", "until_note": "The committee looks again then.",
                                  "open_text": "Accepted for good", "open_note": "No date was set.",
                                  "acceptance_tracks": ["accept-no-alternative"]},
               "same_fact": "Also in the table of mail rules.", "gaps": GAPS},
    "markdown": [list(path) for path in pagekit.reportview.HTML_FIELDS],
}

MONTHS = [f"2040-{m:02d}" for m in range(3, 13)] + ["2041-01", "2041-02"]
CLEAR = (14, 12, 9, 7, 6, 8, 11, 13, 16, 18, 21, 19)
OPENED = (8, 8, 5, 4, 2, 4, 6, 9, 9, 11, 12, 12)


def seasons() -> str:
    """A section of the caller's own, with a chart: how the sky treated the volunteers."""
    rows = "".join(f'<tr><td>{m}</td><td class="num">{c}</td><td class="num">{o}</td></tr>' for m, c, o in zip(MONTHS, CLEAR, OPENED, strict=True))
    return ("<h2>Clear nights</h2><p>Summer is the busy season. The volunteers opened on about half the nights "
            "they could have, and cloud kept July to two.</p>"
            + pagekit.report_chart(MONTHS, [{"name": name, "tone": tone, "points": [{"month": m, "value": v}
                                                                                    for m, v in zip(MONTHS, counts, strict=True)]}
                                            for name, tone, counts in (("clear", "secondary", CLEAR), ("open to visitors", "primary", OPENED))],
                                   label="Clear nights and open nights in each month", top=24)
            + pagekit.report_key([("secondary", "nights without cloud"), ("primary", "nights the dome was open")])
            + pagekit.report_fold("Night by night count", '<table class="exectable"><thead><tr><th>Month</th><th class="num">Clear</th>'
                                  f'<th class="num">Open</th></tr></thead><tbody>{rows}</tbody></table>', "night-counts"))


def build(view: dict[str, Any] | None = None, **more: Any) -> str:
    more.setdefault("sections", {"architect:keys": seasons()})
    return pagekit.report_page(
        view or VIEW, brand={"name": "Example Observatory", "name_te_reo": "Te Whare Mātai Whetū Tauira"},
        bodies=[{"name": "the TLS scan", "what": "A program knocked on each door in turn and wrote down the reply."},
                {"name": "the backup log", "what": "What the backup program wrote each time the disk was changed."}],
        stamp={"grading": "the example baseline of January 2041"}, **more)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", type=Path, default=HERE / "report.html")
    args = ap.parse_args()
    args.out.write_text(build(), encoding="utf-8")
    probs = pagekit.check(args.out.read_text(encoding="utf-8"))
    print(f"wrote {args.out}" + ("" if not probs else "; " + "; ".join(probs)))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
