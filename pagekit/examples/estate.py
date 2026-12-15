#!/usr/bin/env python3
"""Build examples/estate.html: an estate map of an invented organisation,
and examples/estate-sequence.html: its flows, each drawn as a sequence.

The subject is an invented ferry company's computing: three server rooms of
its own, two cloud tenancies and the services it subscribes to, across five
hosting geographies, at three points in time as it moves out of one room, with
the people who use it as a band across the top. It is large on purpose, so
the probe drives the map at scale: a dozen columns, boxes nested four deep,
and about sixty flows and integrations. Every name, date and figure is invented; product
names are of common public software, with versions and support dates made up
for the sample. Each page opens filling the window, and each links to the
other: the map's flow list to a flow's sequence, and each column and step of
a sequence to its box on the map. The browser probe drives every control.

    python3 examples/estate.py [-o OUT.html] [--sequence OUT.html]

The pages are built on demand and not kept in the repository (they are
ignored).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
import pagekit  # noqa: E402

#: The services we subscribe to in the second region, each a column of its own.
SERVICES = {
    "roster": ("Crew rosters", "Who sails when"),
    "fuel": ("Fuel cards", "Fuel bought at each port"),
    "weather": ("Weather feed", "Forecasts for each crossing"),
    "mail": ("Email", "Mail for every staff member"),
    "charts": ("Chart updates", "Notices to mariners"),
    "catering": ("Catering orders", "Food and drink on board"),
}

#: The register most of them come from. A document, whatever a tool or a guess
#: says of the integration that cites it.
REGISTER = {"title": "Interface register", "date": "2029-12-01", "ev": "records"}

#: Everything that talks to something else: each service's app and its
#: workbook with the booking API, the timetable, monitoring and the rest, as
#: an invented interface register would list them.
_ENDS = ["booking-api", "timetable", "monitoring", "checkin", "ticket-app", "files"]
MANY = [{"id": f"i-{pid}-{k}", "label": f"{SERVICES[pid][0]} to {end.replace('-', ' ')}",
         "from": {"node": f"{pid}-{'sheet' if k % 2 else 'app'}", "name": SERVICES[pid][0]},
         "to": {"node": end, "name": end.replace("-", " ").capitalize()},
         "via": ["fw-1"] if k % 3 == 0 else [], "data": "Records each day", "how": "File" if k % 2 else "Web API",
         "when": "Daily", "ev": ("records", "measured", "inferred")[k % 3],
         "source": REGISTER}
        for pid in SERVICES for k, end in enumerate(_ENDS)]
MANY += [{"id": f"o-{pid}-{k}", "label": f"{end.replace('-', ' ').capitalize()} to {SERVICES[pid][0].lower()}",
          "from": {"node": end, "name": end.replace("-", " ").capitalize()},
          "to": {"node": f"{pid}-app", "name": SERVICES[pid][0]}, "data": "Changes as they happen", "how": "Web API",
          "ev": "records", "source": REGISTER}
         for pid in SERVICES for k, end in enumerate(_ENDS[:3])]

#: A long account of what one step moves, as a careful register writes it.
LONG = ("The sailing, its date and its fare class; each passenger's name, age band and any help they need to board; the vehicle's length, "
        "height and registration; the payment reference from the card service (never the card's number); and the address the ticket "
        "goes to, with the code booking/confirm/v3?sailing={sailing}&passengers={passengers}&vehicle={vehicle}&reference={reference}")

BRAND = {
    "name": "Example Ferries",
    "palette": {"primary": "#1f5f8b", "secondary": "#16324f", "accent": "#3f7d4e",
                "attention": "#a4461c", "neutral": "#585b60", "divider": "#c4c7cc"},
}


def box(id_: str, label: str, sub: str = "", icon: str = "server", states: list[str] | None = None, **more: object) -> dict:
    """A box; ``states`` lists the points in time it exists at (all, if not given)."""
    out: dict = {"id": id_, "label": label, "icon": icon, **more}
    if sub:
        out["sub"] = sub
    if states:
        out["in"] = states
    return out


MODEL: dict = {
    "title": "Where our systems run",
    "lede": "Our two server rooms, our cloud tenancy and the services we subscribe to, as we move out of the depot room.",
    "states": [
        {"id": "now", "short": "Now", "when": "2030", "label": "Where we are now",
         "summary": "Two rooms of our own, one tenancy, two services."},
        {"id": "move", "short": "Moving", "when": "2031", "label": "While we move",
         "summary": "The depot room's work moves to the tenancy; the maintenance log service starts."},
        {"id": "after", "short": "After", "when": "2032", "label": "Once we have moved",
         "summary": "The depot room is closed."},
    ],
    "envs": [
        {"id": "prod", "label": "Production", "short": "Prod"},
        {"id": "test", "label": "Test", "short": "Test", "c": "accent"},
        {"id": "dev", "label": "Development", "short": "Dev", "c": "attn"},
    ],
    "layers": [
        {"id": "room", "label": "Building and power", "desc": "Rooms, power and cooling"},
        {"id": "net", "label": "Network", "desc": "Switches, firewalls and links"},
        {"id": "compute", "label": "Servers and storage", "desc": "Physical hosts and storage"},
        {"id": "platform", "label": "Platforms", "desc": "Hypervisors, databases and clusters"},
        {"id": "app", "label": "Applications", "desc": "What staff and customers use"},
        {"id": "iface", "label": "Interfaces", "desc": "Queues and interfaces between applications", "within": "app"},
        {"id": "people", "label": "Users", "desc": "Passengers, crew, office staff and partners"},
    ],
    "geos": [
        {"id": "harbour", "label": "Harbour city", "places": ["wharf"]},
        {"id": "inland", "label": "Inland town", "places": ["depot"]},
        {"id": "region", "label": "Cloud region", "places": ["tenancy", "ticketing", "maintlog"]},
        {"id": "island", "label": "Island port", "places": ["island"]},
        {"id": "region-2", "label": "Second cloud region", "places": ["tenancy-2", *SERVICES]},
    ],
    "hosts": [
        {"id": "own", "label": "Our own rooms", "sub": "We run the rooms", "places": ["wharf", "depot"]},
        {"id": "cloud", "label": "Public cloud provider", "sub": "Tenancy in one region", "places": ["tenancy"]},
        {"id": "vendors", "label": "Service vendors", "sub": "We subscribe", "places": ["ticketing", "maintlog"]},
        {"id": "hut", "label": "Our own hut", "places": ["island"]},
        {"id": "cloud-2", "label": "Public cloud provider", "sub": "Recovery tenancy", "places": ["tenancy-2"]},
        {"id": "vendors-2", "label": "Service vendors", "sub": "We subscribe", "places": list(SERVICES)},
    ],
    "places": [
        {"id": "users", "label": "People", "sub": "Passengers, crew, office staff and partners", "icon": "people", "band": "top",
         "layers": {"people": [
             box("u-pass", "Passengers", "Book online or at the terminal", "people"),
             box("u-crew", "Crew", "Rosters and checklists on tablets", "people"),
             box("u-office", "Office staff", "Laptops in the terminal building", "people"),
             box("u-partners", "Partners", "Fuel, catering and chart suppliers", "people", children=[
                 box("u-fuel", "Fuel supplier", "Card files each week", "people"),
                 box("u-charts", "Chart supplier", "Updates each month", "people")]),
         ]}},
        {"id": "wharf", "label": "Wharf server room", "sub": "Main room, beside the terminal", "short": "Beside the terminal", "icon": "site",
         "prov": ["p-design"],   # what a box here cites when nothing nearer around it does
         "zones": [{"id": "rack-a", "label": "Rack A"}, {"id": "rack-b", "label": "Rack B"}],
         "ground": [box("wharf-access", "Door access control", "Card readers on both doors", "id", sw=["access-fw"])],
         "layers": {
             "room": [box("wharf-ups", "Uninterruptible power", "Two units, 40 minutes", "mon", sw=["ups-fw"]),
                      box("wharf-cooling", "Cooling", "Two units, one spare", "mon", minor=True)],
             "net": [box("core-sw", "Core switch", "Pair, stacked", "net", sw=["switch-os"], src=["Network scan, Feb 2030"]),
                     box("fw-1", "Edge firewall", "Pair, active and standby", "fw", sw=["fw-os"], src=["Network scan, Feb 2030"], prov=["p-design"],
                         facts=[["Rules", "Reviewed each quarter"], ["Interfaces", "6"]])],
             "compute": [box("host-a1", "Host A1", "32 cores, 512 GB", zone="rack-a", sw=["firmware-x"], children=[
                             box("phys/vm-db", "Database server", "Runs on this host", "db", view="physical", alt="vm-db")]),
                         box("host-a2", "Host A2", "32 cores, 512 GB", zone="rack-a", sw=["firmware-x"]),
                         box("host-b1", "Host B1", "16 cores, 256 GB", zone="rack-b", sw=["firmware-x"]),
                         box("host-b2", "Host B2", "Spare, powered off", zone="rack-b", off=True, minor=True),
                         box("san", "Shared storage", "Two shelves, 80 TB", "storage", below=True, sw=["storage-os"]),
                         box("mon-agent", "Monitoring agent", "On every host", "mon", sw=["agent"],
                             perPlace={"wharf": {}, "depot": {"sub": "On the depot hosts"}})],
             "platform": [
                 {"id": "wharf-prod", "kind": "env", "env": "prod", "label": "Production", "children": [
                     box("hv-cluster", "Hypervisor cluster", "Three hosts", "virt", zone="rack-a", sw=["hv"], children=[
                         box("vm-db", "Database server", "Booking data", "db", sw=["linux", "postgres"], view="logical",
                             facts=[["Size", "1.2 TB"], ["Backups", "Nightly, kept 35 days"]],
                             open_q=["Whether the nightly copy is tested by a restore."]),
                         box("vm-app", "Application server", "Booking API", "vm", sw=["linux", "java"]),
                     ]),
                     box("k8s", "Container cluster", "Three nodes", "cluster", zone="rack-b", sw=["k8s"], prov=["p-scan"], children=[
                         box(f"ns-{ns}", f"Namespace {ns}", what, "ns", children=[
                             box(f"ns-{ns}/{w}", w, "Two copies running", "container") for w in work])
                         for ns, what, work in (("booking", "Booking services", ("api", "worker", "cache")),
                                                ("ops", "Operations tools", ("dashboards", "alerts")))]),
                     box("backup-agent", "Backup agent", "Copies each night", "storage", zone="rack-a",
                         perPlace={"wharf": {}, "depot": {}, "island": {"sub": "Copies each week"}}),
                 ]},
                 {"id": "wharf-test", "kind": "env", "env": "test", "label": "Test", "children": [
                     box("vm-test", "Test server", "Copies of production", "vm", zone="rack-b", sw=["linux"]),
                 ]},
             ],
             "app": [
                 {"id": "wharf-app-prod", "kind": "env", "env": "prod", "label": "Production", "children": [
                     box("booking-api", "Booking API", "Takes bookings from the ticketing service", "app",
                         chg={"move": "Moves to the new runtime"}, role="Checks seats and records each booking.",
                         prov=["p-design"]),
                     box("timetable", "Timetable app", "Sailings and fares", "app", prov=["p-design"]),
                 ]},
                 {"id": "wharf-app-dev", "kind": "env", "env": "dev", "label": "Development", "children": [
                     box("booking-dev", "Booking API (development)", "Built nightly", "app", envTag="dev"),
                 ]},
             ],
             "iface": [box("queue", "Message queue", "Bookings in, confirmations out", "pipe", sw=["queue"])],
         }},
        {"id": "island", "label": "Island hut", "sub": "A small room at the island port", "icon": "site",
         "zones": [{"id": "shelf", "label": "One shelf"}],
         "layers": {
             "room": [box("island-ups", "Uninterruptible power", "One unit", "mon")],
             "net": [box("island-link", "Radio link", "To the wharf room", "net",
                         open_q=["How much the link carries at the busiest sailing.", "Whether a second link is needed."])],
             "compute": [box("island-host", "Island host", "8 cores", sw=["firmware-x"])],
             "platform": [{"id": "island-test", "kind": "env", "env": "test", "children": [
                 box("island-vm", "Check-in server", "Copies of production", "vm", sw=["linux"])]}],
             "app": [box("checkin", "Check-in kiosk", "Two kiosks on the quay", "app")],
         }},
        {"id": "depot", "label": "Depot server room", "sub": "Workshop building", "icon": "site", "in": ["now", "move"],
         "chg": {"move": "Emptied a rack at a time"},
         "ground": [box("depot-gen", "Standby generator", "Tested monthly", "mon")],
         "layers": {
             "room": [box("depot-ups", "Uninterruptible power", "One unit", "mon", sw=["ups-fw"])],
             "net": [box("depot-sw", "Depot switch", "Single", "net", sw=["switch-os"])],
             "compute": [box("depot-host", "Depot host", "16 cores", sw=["firmware-x"]),
                         # Enough for a count of two digits in a narrow heading.
                         *(box(f"depot-tape-{i}", f"Tape drive {i}", "For the film archive", "storage", minor=True) for i in range(1, 14))],
             "platform": [{"id": "depot-prod", "kind": "env", "env": "prod", "label": "Production", "children": [
                 box("depot-vm", "Parts server", "Spare parts stock", "vm", sw=["linux"])]}],
             "app": [box("file-server", "Workshop file server", "Manuals and drawings", "storage", sw=["linux"],
                         fate="Retired once the files move to the tenancy's file storage.", states=["now"])],
         }},
        {"id": "tenancy", "label": "Cloud tenancy", "sub": "One subscription, two networks", "icon": "cloud",
         "layers": {
             "net": [box("vnet", "Virtual network", "Two subnets", "net")],
             "platform": [
                 box("files", "File storage", "Replaces the workshop file server", "storage", states=["move", "after"]),
                 {"id": "tenancy-prod", "kind": "env", "env": "prod", "label": "Production", "children": [
                     box(f"grp-{g}", label, f"{n} machines", "group", children=[
                         box(f"vm-{g}-{i}", f"{label} {i}", "Linux", "vm", sw=["linux"]) for i in range(1, n + 1)])
                     for g, label, n in (("web", "Web server", 6), ("job", "Batch server", 4), ("rep", "Report server", 3))]},
                          box("logs", "Log store", "Thirty days", "db", sw=["logstore"])],
             "app": [box("monitoring", "Monitoring", "Alerts to the on-call phone", "mon"),
                     box("booking-logical", "Booking platform", "API, database and queue together", "app", logical=True,
                         alt="booking-api"),
                     box("reports", "Reports", "Weekly sailings report", "app", states=["after"], planned=True),
                     box("status-page", "Status page", "Sailing notices for passengers", "app", minor=True)],
         },
         "groupings": {"app": {
             "purpose": {"label": "Purpose", "minorLast": True,
                         "groups": [{"id": "watch", "label": "Watching", "members": ["status-page", "monitoring", "reports"]},
                                    {"id": "sell", "label": "Selling", "members": ["booking-logical"]}]},
             "team": {"label": "Team", "note": "Our reading of who uses each.",
                      "groups": [{"id": "ops", "label": "Operations team", "members": ["monitoring"]},
                                 {"id": "office", "label": "Office team", "members": ["reports", "booking-logical", "status-page"]}]},
         }}},
        {"id": "ticketing", "label": "Ticketing service", "sub": "Online and at the terminal", "icon": "saas",
         "layerLabels": {"app": "The service"},
         "layers": {"app": [box("ticket-app", "Ticketing", "Customers book here", "saas", prov=["p-contract"])]}},
        {"id": "maintlog", "label": "Maintenance log service", "sub": "Starts while we move", "icon": "saas",
         "planned": True,
         "layers": {"app": [box("maint-app", "Maintenance log", "Repairs to the vessels", "saas", ["move", "after"],
                              chg={"move": "Starts with one vessel"})]}},
        {"id": "tenancy-2", "label": "Recovery tenancy", "sub": "A copy in the second region", "icon": "cloud",
         "layers": {"platform": [box("files-2", "File storage copy", "Kept in step each hour", "storage")],
                    "app": [box("booking-standby", "Booking API standby", "Started if the wharf room is lost", "app")]}},
        *({"id": pid, "label": label, "sub": "We subscribe", "short": "", "icon": "saas",
           "layers": {"app": [box(f"{pid}-app", label, what, "saas"),
                              box(f"{pid}-sheet", f"{label} workbook", "A spreadsheet we keep beside it", "engine")]}}
          for pid, (label, what) in SERVICES.items()),
    ],
    "software": {
        "fw-os": {"name": "Firewall OS", "version": "9", "eos": "2030-12-31", "eol": "2031-03-31", "src": "Vendor notice"},
        "switch-os": {"name": "Switch OS", "version": "16", "eol": "2031-01-31"},
        "k8s": {"name": "Kubernetes", "version": "1.40", "eol": "2031-03-28", "url": "https://example.org/releases/k8s"},
        "hv": {"name": "Hypervisor", "version": "8", "eos": "2031-04-30", "eol": "2033-04-30"},
        "linux": {"name": "Debian", "version": "14", "eos": "2033-01-31", "url": "https://example.org/releases/debian"},
        "queue": {"name": "Message broker", "version": "5", "eos": "2032-09-30"},
        "postgres": {"name": "PostgreSQL", "version": "24", "eol": "2036-11-13", "url": "https://example.org/releases/postgresql"},
        "java": {"name": "Java runtime", "version": "29", "eos": "2029-09-30", "eol": "2030-09-30", "ext": "2034-09-30",
                 "extNote": "bought with the booking platform"},
        "storage-os": {"name": "Storage OS", "version": "11", "eol": "2031-02-28", "extOffer": "2034-06-30",
                       "extOfferNote": "sold by the year"},
        "logstore": {"name": "Log store", "version": "3", "eos": "2035-01-31"},
        "agent": {"name": "Monitoring agent", "version": "7", "eos": "2034-02-28"},
        "firmware-x": {"name": "Host firmware", "version": "2.4"},
        "ups-fw": {"name": "UPS firmware", "version": "4"},
        "access-fw": {"name": "Door controller firmware", "version": "3", "eol": "2031-05-31"},
    },
    "thresholds": {"red": "2031-06-30", "amber": "2033-06-30"},
    "provenance": {
        "p-scan": {"title": "Network scan", "ev": "measured", "when": "2030-02-10", "by": "Our scanner",
                   "where": "The scanner's results share, folder for February",
                   "history": [{"when": "2029-08-10", "what": "First scan of the wharf room"}]},
        "p-design": {"title": "Booking system design", "ev": "records", "when": "2029-11-01", "link": "https://example.org/designs/booking"},
        "p-contract": {"title": "Ticketing contract", "ev": "records", "when": "2029-06-15"},
        "p-guess": {"title": "Our reading of the workshop's file shares", "ev": "inferred", "when": "2030-01-20"},
    },
    "who_runs": {
        "wharf": {"by": "us", "who": "Our infrastructure team"},
        "depot": {"by": "us", "who": "Our infrastructure team"},
        "island": {"by": "shared", "who": "The islanders, with our crew", "only": True},
        "fw-1": {"by": "supplier", "who": "Network support partner", "ev": "records"},
        "tenancy": {"by": "shared", "who": "Our cloud team, with the provider"},
        "ticketing": {"by": "supplier", "who": "Ticketing vendor"},
        "maintlog": {"by": "supplier", "who": "Maintenance log vendor"},
    },
    "support_answers": {
        "duty-first": [{"tier": "Tier 1", "name": "Duty engineer", "kind": "us"},
                       {"tier": "Tier 2", "name": "Infrastructure team", "kind": "us", "prov": ["p-design"]},
                       {"tier": "Tier 3", "name": "Systems support partner", "kind": "supplier", "ev": "records",
                        "source": {"title": "Support agreement", "date": "2029-07-01"}}],
        "switches": [{"name": "The switch maker", "kind": "maker", "ev": "inferred"}],
        "workshop": [{"name": "Workshop crew", "kind": "us"}],
    },
    "supported_by": {
        "hv-cluster": "duty-first", "vm-db": "duty-first", "vm-app": "unknown", "core-sw": "switches",
        "fw-1": [{"name": "Network support partner", "kind": "supplier", "prov": ["p-scan"]}],
        # What runs on the cluster has no answer of its own, and takes none from it.
        "k8s": [{"tier": "Tier 1", "name": "Systems support partner", "kind": "supplier"}],
        "host-a1": "duty-first", "host-b2": "none", "depot-host": "workshop", "wharf-cooling": "unknown",
    },
    "changes": [
        {"when": "2030-03-02", "what": "Edge firewall rules reviewed and trimmed.", "ids": ["fw-1"]},
        {"when": "2030-05-18", "what": "Host B2 powered off and kept as a spare.", "ids": ["host-b2"]},
    ],
    "flows": [
        {"id": "booking", "kind": "Flow", "label": "A ticket is booked",
         "summary": "From the ticketing service to the booking data, through the wharf room.",
         "hops": [
             {"node": "ticket-app", "label": "Customer books", "ev": "records", "prov": ["p-contract"]},
             {"node": "fw-1", "label": "Through the edge firewall", "data": "The sailing, the passengers' names and a payment reference",
              "ev": "measured", "prov": ["p-contract", "p-scan"],
              "seen": "The scan found the ticketing service's addresses in the firewall's allowed list",
              "detail": "Only the ticketing service's addresses are let in.",
              "sub": [{"node": "core-sw", "label": "Core switch", "data": "The same request", "ev": "measured", "prov": ["p-scan"]},
                      {"node": "queue", "label": "Onto the queue", "ev": "records", "prov": ["p-design"]}]},
             {"node": "booking-api", "label": "Booking API checks seats", "data": LONG, "ev": "records", "prov": ["p-design"]},
             {"node": "vm-db", "label": "Recorded in the booking data", "ev": "inferred", "prov": ["p-guess"]},
         ]},
        {"id": "repair", "kind": "Flow", "label": "A repair is logged", "in": ["move", "after"],
         "summary": "A repair noted on a vessel reaches the drawings it needs.",
         "hops": [
             {"node": "maint-app", "label": "Engineer logs the repair", "ev": "records"},
             {"node": "files", "label": "Drawings fetched from file storage", "ev": "inferred", "prov": ["p-guess"],
              "sub": [{"node": "vnet", "label": "Over the virtual network", "ev": "inferred", "prov": ["p-guess"]}]},
         ]},
    ],
    "integrations": [*MANY,
        {"id": "fares", "label": "Fares to ticketing", "from": {"node": "timetable", "name": "Timetable app"},
         "to": {"node": "ticket-app", "name": "Ticketing", "data": "The fares ticketing sells, and the sailings they are for"},
         "via": [{"node": "fw-1", "ev": "measured", "prov": ["p-scan"]}], "data": "Sailings and fares", "how": "Web API",
         "when": "Hourly", "ev": "records", "source": REGISTER},
        {"id": "alerts", "label": "Booking alerts to monitoring", "from": {"node": "booking-api", "name": "Booking API"},
         "to": {"node": "monitoring", "name": "Monitoring"}, "data": "Errors and timings", "how": "Agent", "ev": "measured",
         "source": REGISTER},
        {"id": "chart-files", "label": "Chart files, and orders for them", "from": {"node": "u-charts", "name": "Chart supplier", "ev": "records"},
         "to": {"node": "charts-app", "name": "Chart updates"}, "via": [{"node": "fw-1", "ev": "measured"}, {"node": "core-sw", "ev": "inferred"}],
         "direction": "both", "order": "unknown", "data": "Charts in, orders out", "how": "File transfer", "ev": "records",
         "source": REGISTER},
        {"id": "manuals", "label": "Manuals to the crew's tablets", "from": {"node": "timetable"}, "via": ["file-server"],
         "to": {"node": "u-crew", "name": "Crew"}, "data": "Manuals for each vessel", "ev": "records"},
        {"id": "island-sync", "label": "Check-in counts and the timetable", "from": {"node": "checkin"}, "to": {"node": "timetable"},
         "direction": "unknown", "planned": True, "in_states": ["move", "after"], "note": "Named in a plan with nothing more said."},
        {"id": "harbour-times", "label": "Sailing times to the harbour office", "from": {"node": "timetable", "name": "Timetable app"},
         "to": {"name": "Harbour office"}, "data": "Sailings", "how": "Email", "when": "Daily", "ev": "records",
         "source": REGISTER},
    ],
    "sources": ["Network scan, February 2030", "Booking system design, November 2029", "Interface register, December 2029"],
    "limits": ["The scan reached the wharf room only; the depot room is from records.",
               "Support dates are as the vendors published them when read."],
    "about": "An invented company's estate, to show the estate map. Every name, date and figure is made up.",
}


SOURCES = {"Network scan, Feb 2030": "p-scan"}


def build(sequence_href: str | None = "estate-sequence.html") -> str:
    return pagekit.estatemap_page(MODEL, src_prov=SOURCES, sequence_href=sequence_href, brand=BRAND,
                                  byline="Invented content", meta=["Sample"],
                                  footer="Example Ferries · invented content for showing the estate map")


def build_sequence(map_href: str | None = "estate.html") -> str:
    return pagekit.estatemap_sequence_page(MODEL, src_prov=SOURCES, map_href=map_href, brand=BRAND,
                                           byline="Invented content", meta=["Sample"],
                                           footer="Example Ferries · invented content for showing the estate map")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", type=Path, default=HERE / "estate.html")
    ap.add_argument("--sequence", type=Path, help="where the page of sequences goes (beside the map by default)")
    args = ap.parse_args()
    seq = args.sequence or args.out.with_name(args.out.stem + "-sequence.html")
    bad = 0
    for dest, text in ((args.out, build(seq.name)), (seq, build_sequence(args.out.name))):
        dest.write_text(text, encoding="utf-8")
        probs = pagekit.check(dest.read_text(encoding="utf-8"))
        print(f"wrote {dest}" + ("" if not probs else "; " + "; ".join(probs)))
        bad += len(probs)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
