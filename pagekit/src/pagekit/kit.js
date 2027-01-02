/* pagekit — reader features for any HTML deliverable.
 *
 * Every feature attaches to plain semantic HTML (a <table> with a <thead> and
 * <tbody>, headings, <details>, <section class="pk-part">), so a page gets
 * them by including this script, whatever produced its markup. Every feature
 * is an enhancement: with scripting off, or on paper, the page shows
 * everything (two figures print what the reader had chosen instead: a long
 * estate map, and a page of sequences).
 *
 * Built to run inside the locked-down frames that SharePoint, OneDrive and
 * Teams preview a file in: no storage, no history writes, no pop-ups, no
 * print dialog from script. Each of those is tried, never relied on.
 *
 * Opt a table out with  data-pk="off"  (on the table or any ancestor).
 * Change a table's preview with  data-pk-preview="5"  or  "all".
 *
 * A page carries the core (everything outside a fence) and only the features
 * it uses: each optional feature, and each part features share, sits between
 * a  pk:feature NAME  line and a  pk:end NAME  line, and the build leaves
 * out the ones a page does not use (pagekit.FEATURES says which needs which).
 * So the core never calls into a feature: a feature lends its behaviour
 * through on() and the core asks for it through fire(), which does nothing
 * when the feature is not there. A test holds that no part of this file uses
 * a name defined only in a feature it does not need.
 */
(function () {
"use strict";
var doc = document, root = doc.documentElement;
/* A page built by pagekit itself (as opposed to an older page the features
 * were added to) owns its in-page links; an older page keeps its own, unless
 * its build made it into parts (pagekit.mark_parts), when a link has to show
 * the part it points into. */
var OWN = !!doc.getElementById("pk-main") || doc.querySelectorAll(".pk-part").length > 1;
/* Inside someone else's viewer (SharePoint, OneDrive and Teams show a file in
 * a frame), the viewer can take over in-page links before this script sees
 * them: measured on SharePoint Online (November 2026), a click on a part's link
 * scrolled to where the hidden part sat and wrote the link into the viewer's
 * own address bar. So in a frame, in-page links stop being plain "#" links
 * (the target moves to data-pk-href) and this script follows them itself. */
var FRAMED = (function () { try { return window.self !== window.top; } catch (e) { return true; } })();

function each(list, fn) { Array.prototype.forEach.call(list, fn); }
function storeGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function storeSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
function setHash(id) {
  try { history.replaceState(null, "", "#" + id); } catch (e) {}
}

/* The features this copy of the kit carries, written in by the build. */
var KIT = "@PK-KIT@";
/* What a feature lends the core, by moment: "table" (each table, at load),
 * "start" (before the panel is built), "built" (after it), "open" (make a
 * node visible), "shown" (something hidden just showed), "find" (the reader
 * is about to use find-in-page), "print" and "unprint", "frame" and
 * "relayout" (pinned copies follow the page), "inpane" (a control inside the
 * side pane). Handlers run in the order the features sit in this file. */
var hooks = {};
function on(name, fn) { (hooks[name] = hooks[name] || []).push(fn); }
function fire(name, arg) { (hooks[name] || []).forEach(function (fn) { fn(arg); }); }

/* Tables that are pictures, controls or already managed are left alone:
 * anything opted out and anything in a figure, plus whatever the page names in
 * <meta name="pk-skip" content="selectors"> (pagekit.set_skip): an older
 * page's own layout tables, or tables that manage their own cells. */
var SKIP = '[data-pk="off"], figure';
(function () {
  var m = doc.querySelector('meta[name="pk-skip"]'), s = m && m.getAttribute("content");
  if (!s) return;
  try { doc.querySelector(s); SKIP += ", " + s; } catch (e) {}
})();
function skipped(t) { return !!(t.closest && t.closest(SKIP)); }
function byId(id) {
  if (!id) return null;
  try { return doc.getElementById(decodeURIComponent(id)); } catch (e) { return doc.getElementById(id); }
}
function targetOf(h) { return h && h.length > 1 && h.charAt(0) === "#" ? byId(h.slice(1)) : null; }

var LOCKED = FRAMED && String(window.origin) === "null";

/* The bottom edge of whatever is pinned across the top of the window (a
 * contents bar, the parts bar on a narrow screen), so nothing hides under it. */
function stickyTop() {
  var v = parseFloat(getComputedStyle(root).getPropertyValue("--pk-sticky-top"));
  if (!isNaN(v)) return v;
  var bottom = 0;
  each(doc.querySelectorAll("nav.toc, [data-pk-sticky], .pk-rail"), function (n) {
    var pos = getComputedStyle(n).position;
    if (pos !== "sticky" && pos !== "fixed") return;
    var r = n.getBoundingClientRect();
    if (r.width < innerWidth * 0.5) return;
    if (r.top <= 1 && r.bottom > bottom) bottom = r.bottom;
  });
  return bottom;
}
/* The same edge as it will be once the page has scrolled to a target. */
function stickyHeight() {
  var h = 0;
  each(doc.querySelectorAll("nav.toc, [data-pk-sticky], .pk-rail"), function (n) {
    var pos = getComputedStyle(n).position;
    if (pos !== "sticky" && pos !== "fixed") return;
    var r = n.getBoundingClientRect();
    if (r.width < innerWidth * 0.5) return;
    if (r.height > h) h = r.height;
  });
  return h;
}

/* Once a frame: whatever is pinned to the top follows the page, then the
 * panel marks where the reader is. A relayout makes pinned copies re-measure. */
var pending = false;
function floatAll() {
  if (pending) return;
  pending = true;
  requestAnimationFrame(function () {
    pending = false;
    if (hooks.frame) fire("frame", stickyTop());
    spy();
  });
}
function rebuildAll() { fire("relayout"); floatAll(); }

/* ── 3. The panel: contents, search and controls, down the left ────────────
 * A strip of section names across the top grows into two tiers on a long
 * document and crowds the words, so every page with sections gets one panel
 * on the left instead: a search over the whole document, the light and dark
 * switch, one expand/collapse control, and the contents. Only the current
 * section's sub-sections are listed under it, so the list stays short. It is
 * written for a laptop or desktop screen; on a smaller one it opens from a
 * Contents button.
 *
 * A page made of <section class="pk-part"> shows one part at a time, chosen
 * here; the other parts stay reachable by links, search, find and print. Any
 * other page scrolls, and the panel follows the reader down it. */
var PANEL_MIN = 1100;
var parts = [], current = null, allMode = false, live = null, allBtn = null;
var UNTIL_FOUND = "onbeforematch" in doc.documentElement;
var panel = null, navList = null, tier = [], foldBtn = null, results = null, query = null;

function partOf(el) { return el && el.closest ? el.closest(".pk-part") : null; }
function conceal(p) { if (UNTIL_FOUND) p.setAttribute("hidden", "until-found"); else p.hidden = true; }

/* Words from separate elements (a section number, then its title) are kept
 * apart: "02 Background", not "02Background". Reading-time notes and
 * controls inside a heading are not part of its name. */
function words(el) {
  var c = el.cloneNode(true);
  each(c.querySelectorAll(".len, button, .sr-only, .pk-sr, script, style"), function (n) { n.parentNode.removeChild(n); });
  var out = [];
  (function walk(n) {
    if (n.nodeType === 3) out.push(n.nodeValue);
    else { out.push(" "); each(n.childNodes, walk); out.push(" "); }
  })(c);
  return out.join("").replace(/\s+/g, " ").trim();
}
/* "Part 2 · How the service runs" → ["2", "How the service runs"]. */
function split(label) {
  var m = label.match(/^Part\s+([0-9A-Z]+)\s*[·:.\-–—]\s*(.+)$/i) ||
          label.match(/^(\d+(?:\.\d+)*|[A-Z])\s*[·.:]?\s+(.{3,})$/);
  return m ? [m[1], m[2]] : ["", label];
}
function before(a, b) { return !!(a.compareDocumentPosition(b) & 4); }
function idFor(el, hint) {
  if (!el.id) el.id = "pk-" + hint;
  return el.id;
}
var OUTSIDE = ".pk-panel, .pk-float, .pk-partnav, .pk-tablist, .pk-pane, .pk-copymenu, .pk-toast, nav, header, footer, figure, .pane, .toolbar, script, style";
/* A page can keep a region out of the panel's contents (data-pk-nav="off": a
 * tree of folds is not sub-sections) and out of the panel's search
 * (data-pk-find="off": text the page keeps hidden for its own script). */
/* Folds that are not the page's own: the panel's, and those in an estate
 * map's lists, which can run to thousands of lines. */
var FOLD_OFF = ".pk-panel, .pk-estate";
var NAV_OFF = '[data-pk-nav="off"]', FIND_OFF = '[data-pk-find="off"]';

/* The entries, read from what the page already says about itself: its parts;
 * else its own contents bar; else its h2 headings; else its panel titles. */
function gather() {
  if (parts.length >= 2) {
    /* A part titled "Part 2 · Costs" keeps its own number; when any part does,
     * a part without one goes unnumbered rather than out of step. */
    var ent = parts.map(function (p) {
      var t = p.getAttribute("data-pk-title") || words(p.querySelector("h2") || p);
      return { p: p, t: t, m: t.match(/^Part\s+([0-9A-Z]+)\s*[·:.\-–—]\s*(.+)$/i) };
    });
    /* A part carrying data-pk-group starts a group of parts, which runs to the
     * next part that carries one; the numbers run on across groups. */
    var own = ent.some(function (x) { return x.m; });
    return ent.map(function (x, i) {
      return { el: x.p, num: x.m ? x.m[1] : (own ? "" : String(i + 1)), title: x.m ? x.m[2] : x.t, part: x.p,
               group: (x.p.getAttribute("data-pk-group") || "").trim() };
    });
  }
  var list = [], toc = doc.querySelector("nav.toc");
  if (toc) {
    var links = toc.querySelectorAll(".parts a[href^='#']");
    if (!links.length) links = toc.querySelectorAll("a[href^='#']");
    each(links, function (a) {
      var el = byId(a.getAttribute("href").slice(1)), sp = split(words(a));
      if (!el) return;
      var grp = toc.querySelector('.grp[data-part="' + el.id + '"]'), kids = null;
      if (grp) {
        kids = [];
        each(grp.querySelectorAll("a[href^='#']"), function (c) {
          var t = byId(c.getAttribute("href").slice(1));
          if (t) kids.push({ el: t, title: words(c) });
        });
      }
      list.push({ el: el, num: sp[0], title: sp[1], kids: kids });
    });
    if (list.length >= 2) return list;
    list = [];
  }
  var hs = [].filter.call(doc.querySelectorAll("h2"), function (h) {
    return !h.closest(OUTSIDE) && !h.closest(NAV_OFF) && !h.classList.contains("pk-part-title") && words(h);
  });
  if (hs.length < 2) hs = [].filter.call(doc.querySelectorAll("details > summary"), function (s) {
    return !s.closest(OUTSIDE) && !s.closest(NAV_OFF) && !s.parentNode.parentNode.closest("details") && words(s);
  });
  return hs.length >= 2 ? hs.map(function (h) { var sp = split(words(h)); return { el: h, num: sp[0], title: sp[1] }; }) : [];
}

/* A section's sub-sections: its own list where the page gave one, else the
 * h3 headings and panel titles between it and the next section. */
function kidsOf(i) {
  var e = tier[i];
  if (e.kids) return e.kids;
  var from = e.el, to = tier[i + 1] ? tier[i + 1].el : null, out = [];
  var scope = e.part || doc;
  each(scope.querySelectorAll("h3, h2, details > summary"), function (h) {
    if (h === from || h.closest(OUTSIDE) || h.closest(NAV_OFF) || h.classList.contains("pk-part-title")) return;
    if (!e.part) {
      if (h.tagName === "H2" && !e.part) return;
      if (!(from.contains(h) || before(from, h))) return;
      if (to && !before(h, to)) return;
    }
    if (h.tagName === "SUMMARY" && h.querySelector("h2, h3")) return;
    var t = words(h);
    if (t) out.push({ el: h, title: t });
  });
  if (e.part) {
    var h2 = out.filter(function (o) { return o.el.tagName === "H2"; });
    if (h2.length >= 2) out = h2;
  }
  e.kids = out.slice(0, 40);
  return e.kids;
}

var ICON = {
  search: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20.5 20.5 16 16"/></svg>',
  moon: '<svg class="pk-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20.5 13.2A8.5 8.5 0 1 1 10.8 3.5a6.6 6.6 0 0 0 9.7 9.7z"/></svg>',
  sun: '<svg class="pk-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.2"/><path d="M12 2v2.4M12 19.6V22M4.9 4.9l1.7 1.7M17.4 17.4l1.7 1.7M2 12h2.4M19.6 12H22M4.9 19.1l1.7-1.7M17.4 6.6l1.7-1.7"/></svg>',
  menu: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 6.5h17M3.5 12h17M3.5 17.5h17"/></svg>',
  shut: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M11.5 6 5.5 12l6 6M18.5 6l-6 6 6 6"/></svg>',
  open: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12.5 6l6 6-6 6M5.5 6l6 6-6 6"/></svg>'
};

function el(tag, cls, html) {
  var n = doc.createElement(tag);
  if (cls) n.className = cls;
  if (html) n.innerHTML = html;
  return n;
}
function clip(t, n) { return t.length <= n ? t : t.slice(0, n).replace(/\s+\S*$/, "") + "…"; }
function esc(t) { return String(t).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
function num(el, a) { var v = parseFloat(el.getAttribute(a)); return isNaN(v) ? null : v; }
function boxOf(svg) {
  var vb = svg.viewBox && svg.viewBox.baseVal;
  return vb && vb.width ? { w: vb.width, h: vb.height } : null;
}

function buildPanel() {
  if (root.getAttribute("data-pk-panel") === "off") return;
  tier = gather();
  if (tier.length < 2) return;
  panel = el("aside", "pk-panel");
  panel.id = "pk-panel";
  panel.setAttribute("aria-label", "Contents, search and page controls");
  var top = el("div", "pk-ptop");
  var box = el("label", "pk-search", ICON.search);
  query = el("input");
  query.type = "search";
  query.placeholder = "Search this document";
  query.setAttribute("aria-label", "Search this document");
  query.setAttribute("autocomplete", "off");
  box.appendChild(query);
  top.appendChild(box);
  var tools = el("div", "pk-tools");
  var folds = doc.querySelectorAll("details");
  if ([].some.call(folds, function (d) { return !d.closest(FOLD_OFF); })) {
    foldBtn = el("button", "pk-tool pk-foldall");
    foldBtn.type = "button";
    foldBtn.addEventListener("click", function () {
      var open = !allFoldsOpen();
      each(doc.querySelectorAll("details"), function (d) { if (!d.closest(FOLD_OFF)) d.open = open; });
      foldLabel();
    });
    tools.appendChild(foldBtn);
  }
  var th = el("button", "pk-tool pk-themebtn", ICON.moon + ICON.sun);
  th.type = "button";
  th.setAttribute("data-pk-theme", "");
  tools.appendChild(th);
  var fold = el("button", "pk-tool pk-slimbtn", ICON.shut);
  fold.type = "button";
  fold.title = "Fold the panel away";
  fold.setAttribute("aria-label", "Fold the panel away to a narrow bar");
  fold.addEventListener("click", function () { slim(true); });
  tools.appendChild(fold);
  top.appendChild(tools);
  panel.appendChild(top);
  panel.appendChild(slimBar());
  results = el("div", "pk-results");
  results.hidden = true;
  results.setAttribute("aria-live", "polite");
  panel.appendChild(results);
  var nav = el("nav", "pk-nav");
  nav.setAttribute("aria-label", "Contents");
  /* Parts in groups get one list per group, named by the group's label, which
   * shows above it; a part before the first label sits in a list of its own. */
  var grouped = tier.some(function (e) { return e.group; }), gn = 0;
  navList = null;
  tier.forEach(function (e, i) {
    if (!navList || (grouped && e.group)) {
      navList = el("ol", "pk-l1");
      if (grouped) {
        var g = nav.appendChild(el("div", "pk-g"));
        if (e.group) {
          var lab = g.appendChild(el("p", "pk-glabel"));
          lab.id = "pk-glabel-" + (++gn);
          lab.textContent = e.group;
          navList.setAttribute("aria-labelledby", lab.id);
        }
        g.appendChild(navList);
      } else nav.appendChild(navList);
    }
    var li = el("li", "pk-i1"), a = el("a", "pk-a1");
    a.href = "#" + idFor(e.el, "s" + (i + 1));
    if (e.num) a.appendChild(el("span", "pk-pn")).textContent = e.num;
    a.appendChild(el("span", "pk-pt")).textContent = e.title;
    li.appendChild(a);
    e.li = li;
    e.a = a;
    navList.appendChild(li);
  });
  panel.appendChild(nav);
  if (parts.length >= 2) {
    allBtn = el("button", "pk-btn pk-allbtn");
    allBtn.type = "button";
    allBtn.addEventListener("click", function () {
      if (allMode) showPart(current || parts[0], { scroll: "top" });
      else { showAll(); scrollToEl(doc.getElementById("pk-main") || parts[0]); }
    });
    panel.appendChild(allBtn);
  }
  doc.body.appendChild(panel);
  var opener = el("button", "pk-navbtn", ICON.menu + "<span>Contents</span>");
  opener.type = "button";
  opener.setAttribute("aria-controls", "pk-panel");
  opener.setAttribute("aria-expanded", "false");
  opener.addEventListener("click", function () { drawer(!root.classList.contains("pk-drawer")); });
  doc.body.appendChild(opener);
  var scrim = el("div", "pk-scrim");
  scrim.addEventListener("click", function () { drawer(false); });
  doc.body.appendChild(scrim);
  root.classList.add("pk-paneled");
  panel.addEventListener("click", function (e) {
    var a = e.target.closest ? e.target.closest("a[data-pk-href], a[href^='#']") : null;
    if (!a) return;
    e.preventDefault();
    var id = linkTarget(a).slice(1), t = byId(id);
    if (t) go(t, id);
    if (innerWidth < PANEL_MIN) drawer(false);
  });
  query.addEventListener("input", function () { clearTimeout(query._t); query._t = setTimeout(search, 120); });
  query.addEventListener("keydown", function (e) {
    if (e.key === "Escape") { query.value = ""; search(); }
    if (e.key === "Enter") { var f = results.querySelector("a"); if (f) f.click(); }
  });
  foldLabel();
  tame(panel);
  mark(true);
  if (storeGet("pagekit-panel") === "slim") slim(true, true);
}

/* Folded away, the panel is a narrow bar down the left holding the same
 * controls as icons; a click on the bar, or its open button, brings the panel
 * back. Laptop and desktop only: a smaller screen already hides it. The choice
 * is remembered where the browser allows (not inside a file viewer). */
var slimFold = null;
function slimBar() {
  var bar = el("div", "pk-slimbar");
  function tool(cls, html, label, fn) {
    var b = el("button", "pk-tool " + cls, html);
    b.type = "button";
    b.title = label;
    b.setAttribute("aria-label", label);
    if (fn) b.addEventListener("click", function (e) { e.stopPropagation(); fn(); });
    bar.appendChild(b);
    return b;
  }
  tool("pk-slimopen", ICON.open, "Open the panel", function () { slim(false); });
  tool("pk-slimsearch", ICON.search, "Search this document", function () {
    slim(false);
    try { query.focus({ preventScroll: true }); } catch (e) {}
  });
  if (foldBtn) slimFold = tool("pk-slimfold", "", "", function () { foldBtn.click(); });
  tool("pk-themebtn", ICON.moon + ICON.sun, "Light or dark", null).setAttribute("data-pk-theme", "");
  bar.addEventListener("click", function (e) { if (!e.target.closest("button")) slim(false); });
  return bar;
}
function slim(on, quiet) {
  root.classList.toggle("pk-slim", on);
  if (!quiet) storeSet("pagekit-panel", on ? "slim" : "open");
  /* The page's width changes, so pinned headings and wide tables re-measure
   * once the panel has finished moving. */
  setTimeout(rebuildAll, 220);
}

function drawer(on) {
  root.classList.toggle("pk-drawer", on);
  var b = doc.querySelector(".pk-navbtn");
  if (b) b.setAttribute("aria-expanded", on ? "true" : "false");
  if (on && query) try { query.focus({ preventScroll: true }); } catch (e) {}
}

function allFoldsOpen() {
  return ![].some.call(doc.querySelectorAll("details"), function (d) { return !d.open && !d.closest(FOLD_OFF); });
}
/* One control that says what it will do next, rather than two buttons of
 * which one always does nothing. */
function foldLabel() {
  if (!foldBtn) return;
  var open = allFoldsOpen();
  foldBtn.innerHTML = '<span aria-hidden="true">' + (open ? "−" : "+") + "</span> " + (open ? "Collapse all" : "Expand all");
  foldBtn.setAttribute("aria-label", open ? "Collapse every section" : "Expand every section");
  if (slimFold) {
    slimFold.innerHTML = '<span aria-hidden="true">' + (open ? "−" : "+") + "</span>";
    slimFold.title = open ? "Collapse all" : "Expand all";
    slimFold.setAttribute("aria-label", foldBtn.getAttribute("aria-label"));
  }
}

/* Which section, and which sub-section, the reader is in; only that section
 * lists its sub-sections. */
var curI = -1, spyList = [];
function mark(force) {
  if (!tier.length) return;
  var i = 0, line = stickyTop() + 120;
  if (parts.length >= 2) i = allMode ? -1 : parts.indexOf(current);
  else {
    /* At the foot of the page the last sections can never scroll up to the
     * line, so there the last one on screen is the one being read. */
    var foot = pageYOffset + innerHeight >= doc.documentElement.scrollHeight - 2;
    tier.forEach(function (e, k) {
      var r = e.el.getBoundingClientRect();
      if ((r.height || r.width) && r.top <= (foot ? innerHeight * 0.85 : line)) i = k;
    });
  }
  if (i !== curI || force) {
    curI = i;
    tier.forEach(function (e, k) {
      var on = k === i;
      e.li.classList.toggle("pk-cur", on);
      if (on) e.a.setAttribute("aria-current", "true"); else e.a.removeAttribute("aria-current");
      var old = e.li.querySelector(".pk-l2");
      if (old && !on) e.li.removeChild(old);
      if (on && !old) {
        var ks = kidsOf(k);
        if (ks.length >= 2) {
          var ol = el("ol", "pk-l2");
          ks.forEach(function (c, n) {
            var li = el("li"), a = el("a");
            a.href = "#" + idFor(c.el, (e.el.id || "s" + k) + "-" + (n + 1));
            a.textContent = c.title;
            li.appendChild(a);
            ol.appendChild(li);
            c.a = a;
          });
          e.li.appendChild(ol);
          tame(ol);
        }
      }
    });
    spyList = i >= 0 ? (tier[i].kids || []) : [];
    keepInView(i >= 0 ? tier[i].a : null);
  }
  var here = null;
  spyList.forEach(function (c) { var r = c.el.getBoundingClientRect(); if (r.height && r.top <= line) here = c; });
  if (!here && spyList.length) here = null;
  spyList.forEach(function (c) { if (c.a) c.a.classList.toggle("pk-here", c === here); });
  if (here && here.a) keepInView(here.a);
}
function keepInView(a) {
  if (!a || !panel || panel.scrollHeight <= panel.clientHeight) return;
  var r = a.getBoundingClientRect(), p = panel.getBoundingClientRect();
  if (r.top < p.top + 90 || r.bottom > p.bottom - 20) panel.scrollTop += r.top - p.top - p.height / 3;
}
function spy() { if (!searching()) mark(false); }
function searching() { return results && !results.hidden; }

/* ── 4. Search the whole document ─────────────────────────────────────────
 * Finds the words anywhere in the file, including parts not on screen, rows
 * a long table is not showing and closed sections; a result opens whatever
 * holds it. */
var BLOCKS = "p, li, td, th, dd, dt, h1, h2, h3, h4, summary, figcaption, caption, blockquote, pre";
var blocks = null;
function index() {
  if (blocks) return blocks;
  blocks = [].filter.call(doc.querySelectorAll(BLOCKS), function (b) {
    return !b.closest(OUTSIDE) && !b.closest(FIND_OFF) && !b.querySelector(BLOCKS) && b.textContent.trim();
  });
  return blocks;
}
function sectionOf(b) {
  var p = partOf(b);
  if (p && parts.length) return tier[parts.indexOf(p)];
  var found = null;
  tier.forEach(function (e) { if (e.el === b || e.el.contains(b) || before(e.el, b)) found = e; });
  return found;
}
function search() {
  var q = query.value.trim().toLowerCase();
  results.innerHTML = "";
  if (q.length < 2) { results.hidden = true; panel.classList.remove("pk-finding"); mark(true); return; }
  results.hidden = false;
  panel.classList.add("pk-finding");
  var hits = [], LIMIT = 80;
  index().some(function (b) {
    var t = b.textContent.replace(/\s+/g, " "), at = t.toLowerCase().indexOf(q);
    if (at < 0) return false;
    hits.push({ b: b, t: t, at: at });
    return hits.length > LIMIT;
  });
  var more = hits.length > LIMIT;
  if (more) hits.length = LIMIT;
  results.appendChild(el("p", "pk-rcount")).textContent = hits.length
    ? (more ? "More than " + LIMIT + " matches; the first " + LIMIT + ":" : hits.length + (hits.length === 1 ? " match" : " matches"))
    : "No matches";
  var lastSec = {}, ol = null;
  hits.forEach(function (h, n) {
    var s = sectionOf(h.b);
    if (s !== lastSec) {
      lastSec = s;
      results.appendChild(el("p", "pk-rsec")).textContent = s ? ((s.num ? s.num + "  " : "") + s.title) : "Introduction";
      ol = results.appendChild(el("ol", "pk-rlist"));
    }
    var a = el("a");
    a.href = "#" + idFor(h.b, "hit-" + n + "-" + Math.random().toString(36).slice(2, 7));
    var from = Math.max(0, h.at - 50), to = Math.min(h.t.length, h.at + q.length + 70);
    a.appendChild(doc.createTextNode((from ? "…" : "") + h.t.slice(from, h.at)));
    a.appendChild(el("mark")).textContent = h.t.slice(h.at, h.at + q.length);
    a.appendChild(doc.createTextNode(h.t.slice(h.at + q.length, to) + (to < h.t.length ? "…" : "")));
    a.addEventListener("click", function (e) {
      e.preventDefault();
      e.stopPropagation();
      go(h.b, h.b.id, true);
      if (innerWidth < PANEL_MIN) drawer(false);
    });
    ol.appendChild(el("li")).appendChild(a);
  });
}

function say(text) { if (live) { live.textContent = ""; setTimeout(function () { live.textContent = text; }, 30); } }

function scrollToEl(t) {
  var y = t.getBoundingClientRect().top + pageYOffset - stickyHeight() - 16;
  try { scrollTo({ top: Math.max(0, y), behavior: "instant" }); } catch (e) { scrollTo(0, Math.max(0, y)); }
}

function label(all) {
  if (allBtn) allBtn.textContent = all ? "Show one part at a time" : "Show all parts on one page";
}

function showPart(p, opts) {
  opts = opts || {};
  allMode = false;
  root.classList.remove("pk-all");
  root.classList.add("pk-one");
  parts.forEach(function (q) { if (q === p) q.removeAttribute("hidden"); else conceal(q); });
  heroFor(p !== parts[0]);
  current = p;
  label(false);
  fire("shown");
  rebuildAll();
  mark(true);
  if (!opts.quiet) say("Showing part " + (parts.indexOf(p) + 1) + " of " + parts.length + ": " + (p.getAttribute("data-pk-title") || ""));
  if (opts.hash !== false) setHash(p.id);
  if (opts.scroll !== false) {
    var main = doc.getElementById("pk-main") || p;
    if (main.getBoundingClientRect().top < 0 || opts.scroll === "top") scrollToEl(main);
    if (opts.focus) { var h = p.querySelector(".pk-part-title"); if (h) { h.setAttribute("tabindex", "-1"); try { h.focus({ preventScroll: true }); } catch (e) {} } }
  }
}

function showAll() {
  allMode = true;
  root.classList.remove("pk-one");
  root.classList.add("pk-all");
  parts.forEach(function (q) { q.removeAttribute("hidden"); });
  heroFor(false);
  label(true);
  fire("shown");
  rebuildAll();
  mark(true);
}

/* The title block (div.pk-hero: a kicker, the h1, a lead, anything else the
 * page puts there) introduces the whole document, so one part at a time it
 * shows whole only with the first part. Past the first part it is the h1
 * alone, on one line, so the page keeps its title on screen and for a screen
 * reader; the rest is hidden "until found", so find-in-page still reaches it,
 * and reaching it shows the first part. Every part shown, or on paper, it is
 * whole. */
var heroAway = [];
function initHero() {
  var hero = doc.querySelector(".pk-hero");
  if (!hero || partOf(hero)) return;
  var n = hero.querySelector("h1");
  if (!n) heroAway = [hero];
  for (; n && n !== hero; n = n.parentNode)
    each(n.parentNode.children, function (s) {
      if (s !== n && !s.hasAttribute("hidden") && !/^(SCRIPT|STYLE|TEMPLATE)$/.test(s.tagName)) heroAway.push(s);
    });
  heroAway.forEach(function (s) {
    s.classList.add("pk-heroaway");
    s.addEventListener("beforematch", function () { if (!allMode && current !== parts[0]) showPart(parts[0], { scroll: false, quiet: true, hash: false }); });
  });
}
function heroFor(later) {
  root.classList.toggle("pk-later", later);
  heroAway.forEach(function (s) { if (later) conceal(s); else s.removeAttribute("hidden"); });
}

function initParts() {
  parts = [].slice.call(doc.querySelectorAll(".pk-part"));
  if (parts.length < 2) { parts = []; return; }
  initHero();
  live = el("div", "pk-sr");
  live.setAttribute("aria-live", "polite");
  doc.body.appendChild(live);
  parts.forEach(function (p, i) {
    var nav2 = el("nav", "pk-partnav");
    nav2.setAttribute("aria-label", "Next and previous part");
    [[parts[i - 1], "pk-prev", "← Previous part"], [parts[i + 1], "pk-next", "Next part →"]].forEach(function (x) {
      if (!x[0]) return;
      var a = el("a", x[1], "<small></small><b></b>");
      a.href = "#" + x[0].id;
      a.firstChild.textContent = x[2];
      a.lastChild.textContent = x[0].getAttribute("data-pk-title") || "";
      nav2.appendChild(a);
    });
    p.appendChild(nav2);
    p.addEventListener("beforematch", function () { if (!allMode && current !== p) showPart(p, { scroll: false, quiet: true, hash: false }); });
  });
}

/* ── 5. In-page links that always land ────────────────────────────────────
 * A link into a closed fold, a collapsed table or a part not on screen opens
 * what holds the target, then scrolls it clear of anything pinned at the top.
 * On a pagekit page the script does the scrolling itself, because some
 * previewers take over in-page links (SharePoint's does, measured). */
function reveal(t) {
  var d = t.closest ? t.closest("details") : null;
  if (t.tagName === "SUMMARY") d = t.parentNode;
  while (d) { d.open = true; d = d.parentElement ? d.parentElement.closest("details") : null; }
  var p = partOf(t);
  if (!p && parts.length && heroAway.some(function (s) { return s.contains(t); })) p = parts[0];
  if (p && parts.length && !allMode && p !== current) showPart(p, { scroll: false, hash: false, quiet: false });
  /* Then a tab, then a long table holding it: showing a tab can fold a table
   * that could not be measured while the tab was hidden, so the table opens
   * last. */
  fire("open", t);
}

function go(t, id, flash) {
  reveal(t);
  if (parts.length && t.classList.contains("pk-part")) { showPart(t, { scroll: "top", focus: true }); return; }
  requestAnimationFrame(function () {
    scrollToEl(t.tagName === "SUMMARY" ? t.parentNode : t);
    if (!t.hasAttribute("tabindex") && !/^(A|BUTTON|INPUT|SELECT|TEXTAREA|SUMMARY)$/.test(t.tagName)) {
      t.setAttribute("tabindex", "-1");
      t.setAttribute("data-pk-landed", "");
    }
    try { t.focus({ preventScroll: true }); } catch (e) {}
    if (flash) { t.classList.remove("pk-flash"); void t.offsetWidth; t.classList.add("pk-flash"); }
    if (id) setHash(id);
    floatAll();
  });
}

function tame(scope) {
  if (!FRAMED) return;
  each((scope || doc).querySelectorAll('a[href^="#"]'), function (a) {
    var h = a.getAttribute("href");
    if (h.length < 2) return;
    /* A page's own contents bar keeps its links as written: the page's own
     * script may read them, and the panel stands in for the bar on screen.
     * The click handler below still follows them. */
    if (a.closest("nav.toc")) return;
    a.setAttribute("data-pk-href", h);
    a.removeAttribute("href");
    a.setAttribute("role", "link");
    if (!a.hasAttribute("tabindex")) a.tabIndex = 0;
  });
}
function linkTarget(a) { return a.getAttribute("data-pk-href") || a.getAttribute("href") || ""; }

/* ── 6. Light and dark ────────────────────────────────────────────────────
 * A sun and a moon, the switch most sites use, so nobody has to be taught it.
 * The moon shows in light, the sun in dark: the icon
 * is the scheme you will get. Pinned heading copies carry colours, so a
 * change of scheme rebuilds them; a composed page's parts each scope their
 * own stylesheet, so the scheme is mirrored onto each part as well. */
function mirrorTheme() {
  var t = root.getAttribute("data-theme");
  each(doc.querySelectorAll("[data-pk-scoped]"), function (n) {
    if (t) n.setAttribute("data-theme", t); else n.removeAttribute("data-theme");
  });
}
function watchScheme() {
  mirrorTheme();
  try { new MutationObserver(function () { mirrorTheme(); rebuildAll(); themeLabels(); }).observe(root, { attributes: true, attributeFilter: ["data-theme"] }); } catch (e) {}
  try { var mq = matchMedia("(prefers-color-scheme: dark)");
    if (mq.addEventListener) mq.addEventListener("change", rebuildAll); else mq.addListener(rebuildAll); } catch (e) {}
}
function themeLabels() {
  var dark = root.getAttribute("data-theme") === "dark";
  each(doc.querySelectorAll("[data-pk-theme]"), function (b) {
    b.setAttribute("aria-label", dark ? "Switch to light mode" : "Switch to dark mode");
    b.title = dark ? "Light mode" : "Dark mode";
  });
}
function initTheme() {
  if (!root.getAttribute("data-theme")) {
    var dark = false;
    try { dark = matchMedia("(prefers-color-scheme: dark)").matches; } catch (e) {}
    root.setAttribute("data-theme", dark ? "dark" : "light");
  }
  each(doc.querySelectorAll("[data-pk-theme]"), function (btn) {
    btn.hidden = false;
    if (!btn.querySelector("svg")) btn.innerHTML = ICON.moon + ICON.sun;
    btn.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      storeSet("pagekit-theme", next);
    });
  });
  themeLabels();
}

/* pk:feature tabs */
/* ── 12. Tabs within a section ────────────────────────────────────────────
 * A <div class="pk-tabs"> holding two or more <section class="pk-tab"> shows
 * one pane at a time under a row of tabs: options side by side in a decision
 * paper, say. A tab is named by its pane's data-pk-title, else by the pane's
 * first heading, which the tab then stands in for on screen. The tabs follow
 * the usual pattern for tabs: Left and Right move between them (Home and End
 * to the ends) and the pane follows. A pane not shown is hidden "until found"
 * where the browser offers it, so find-in-page still reaches it; elsewhere
 * the find shortcut shows every pane. Search, links and print reach every
 * pane. With scripting off, or on paper, every pane shows under its heading. */
var tabGroups = [];
function tabOf(n) { return n && n.closest ? n.closest(".pk-tabs > .pk-tab") : null; }
function selectTab(g, i, opts) {
  opts = opts || {};
  g.every = false;
  g.box.classList.remove("pk-tabs-every");
  g.panes.forEach(function (p, k) {
    var picked = k === i;
    g.tabs[k].setAttribute("aria-selected", picked ? "true" : "false");
    g.tabs[k].tabIndex = picked ? 0 : -1;
    if (picked) p.removeAttribute("hidden"); else conceal(p);
  });
  g.current = i;
  if (opts.focus) try { g.tabs[i].focus(); } catch (e) {}
  if (opts.hash) setHash(g.panes[i].id);
  fire("shown");
  rebuildAll();
}
/* Every pane at once, each under its own heading: for find-in-page where
 * the browser cannot reveal a hidden match. A tab click returns to one. */
function everyTab(g) {
  g.every = true;
  g.box.classList.add("pk-tabs-every");
  g.panes.forEach(function (p, k) { p.removeAttribute("hidden"); g.tabs[k].setAttribute("aria-selected", "false"); });
  fire("shown");
  rebuildAll();
}
/* Opens the pane holding n, and any pane holding that, outward. */
function openTabHolding(n) {
  var p = tabOf(n);
  while (p) {
    tabGroups.forEach(function (g) {
      var i = g.panes.indexOf(p);
      if (i >= 0 && !g.every && i !== g.current) selectTab(g, i);
    });
    p = tabOf(p.parentElement);
  }
}
function initTabs() {
  each(doc.querySelectorAll(".pk-tabs"), function (box, gi) {
    var panes = [].filter.call(box.children, function (c) { return c.classList.contains("pk-tab"); });
    if (panes.length < 2 || box.querySelector(":scope > .pk-tablist")) return;
    var list = el("div", "pk-tablist"), g = { box: box, panes: panes, tabs: [], current: 0, every: false };
    list.setAttribute("role", "tablist");
    var name = box.getAttribute("aria-label") || box.getAttribute("data-pk-title");
    if (name) list.setAttribute("aria-label", name);
    panes.forEach(function (p, k) {
      var h = p.querySelector("h2, h3, h4, h5"), own = p.getAttribute("data-pk-title");
      var b = el("button");
      b.type = "button";
      b.setAttribute("role", "tab");
      b.id = "pk-tabbtn-" + (gi + 1) + "-" + (k + 1);
      b.textContent = own || (h ? words(h) : "") || "Tab " + (k + 1);
      /* The tab names the pane on screen, so a heading it was named from is
       * kept for screen readers, every-pane view and paper only. */
      if (!own && h && h === p.firstElementChild) h.classList.add("pk-tabhead");
      idFor(p, "tab-" + (gi + 1) + "-" + (k + 1));
      b.setAttribute("aria-controls", p.id);
      p.setAttribute("role", "tabpanel");
      p.setAttribute("aria-labelledby", b.id);
      if (!p.hasAttribute("tabindex")) p.tabIndex = 0;
      b.addEventListener("click", function () { selectTab(g, k, { hash: true }); });
      p.addEventListener("beforematch", function () { if (!g.every && g.current !== k) selectTab(g, k); });
      list.appendChild(b);
      g.tabs.push(b);
    });
    list.addEventListener("keydown", function (e) {
      var n = g.tabs.length, i = g.tabs.indexOf(e.target), j = -1;
      if (i < 0) return;
      if (e.key === "ArrowRight") j = (i + 1) % n;
      else if (e.key === "ArrowLeft") j = (i + n - 1) % n;
      else if (e.key === "Home") j = 0;
      else if (e.key === "End") j = n - 1;
      if (j < 0) return;
      e.preventDefault();
      selectTab(g, j, { focus: true, hash: true });
    });
    box.insertBefore(list, panes[0]);
    box.classList.add("pk-tabbed");
    tabGroups.push(g);
    selectTab(g, 0);
  });
}
on("start", initTabs);
on("open", openTabHolding);
on("find", function () { if (!UNTIL_FOUND) tabGroups.forEach(function (g) { if (!g.every) everyTab(g); }); });
/* pk:end tabs */

/* pk:feature level-filter */
/* ── 13. Show items by level ──────────────────────────────────────────────
 * A container marked data-pk-filter="must, should, could" gets a row of
 * buttons above it: All, then one per level in the order given, each named
 * by the page ("must = Must have") or else by its key. Each item inside the
 * container that carries data-pk-levels="must should" names its levels (one
 * word each); a level's button shows only the items naming it, and an item
 * naming several shows under each. An item naming no level always shows.
 * Items are cards in a grid, blocks in a list, list items or table rows. The
 * buttons say which is pressed (aria-pressed) and a count says how many show
 * ("12 of 40 shown"), to a screen reader as well. A link, a search result or
 * the find shortcut reaching an item not shown goes back to All. With
 * scripting off, or on paper, every item shows. */
var levelSets = [];
function levelSpec(spec) {
  return spec.split(",").map(function (x) {
    var at = x.indexOf("="), key = (at < 0 ? x : x.slice(0, at)).trim().toLowerCase().replace(/\s+/g, "-");
    var name = at < 0 ? "" : x.slice(at + 1).trim();
    return key ? { key: key, label: name || key.charAt(0).toUpperCase() + key.slice(1) } : null;
  }).filter(Boolean);
}
function pickLevel(s, key) {
  var shown = 0, first = null;
  s.key = key;
  s.items.forEach(function (it) {
    var on = !key || !it.levels.length || it.levels.indexOf(key) >= 0;
    it.el.classList.toggle("pk-lvl-out", !on);
    if (on) { shown++; if (!first) first = it.el; }
  });
  s.btns.forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-pk-level") === key ? "true" : "false"); });
  s.count.textContent = key ? shown + " of " + s.items.length + " shown" : "All " + s.items.length + " shown";
  /* Rows picked in a long table that shows only its first rows: open it, so
   * the rows picked are on screen. */
  if (key && first && first.tagName === "TR" && first.closest("table.pk-collapsed")) fire("open", first);
  fire("shown");
  rebuildAll();
}
function initLevels() {
  each(doc.querySelectorAll("[data-pk-filter]"), function (box, si) {
    var levels = levelSpec(box.getAttribute("data-pk-filter") || "");
    if (!levels.length || box.getAttribute("data-pk-filter") === "off" || box.hasAttribute("data-pk-filter-done")) return;
    var items = [].filter.call(box.querySelectorAll("[data-pk-levels]"), function (n) {
      return n.parentElement.closest("[data-pk-filter]") === box;
    }).map(function (n) {
      return { el: n, levels: n.getAttribute("data-pk-levels").toLowerCase().split(/[\s,]+/).filter(Boolean) };
    });
    if (!items.length) return;
    box.setAttribute("data-pk-filter-done", "");
    var s = { box: box, items: items, btns: [], key: "" };
    var bar = el("div", "pk-levelbar"), row = el("div", "pk-levelbtns");
    var name = box.getAttribute("data-pk-filter-label") || box.getAttribute("aria-label") || "Show by level";
    row.setAttribute("role", "group");
    row.setAttribute("aria-label", name);
    if (!box.id) box.id = "pk-levels-" + (si + 1);
    [{ key: "", label: box.getAttribute("data-pk-filter-all") || "All" }].concat(levels).forEach(function (l) {
      var b = el("button", "pk-btn pk-levelbtn"), n = l.key ? items.filter(function (it) { return it.levels.indexOf(l.key) >= 0; }).length : items.length;
      b.type = "button";
      b.setAttribute("data-pk-level", l.key);
      b.setAttribute("aria-controls", box.id);
      b.appendChild(doc.createTextNode(l.label + " "));
      b.appendChild(el("span", "pk-levn")).textContent = String(n);
      b.addEventListener("click", function () { pickLevel(s, l.key); });
      row.appendChild(b);
      s.btns.push(b);
    });
    s.count = el("span", "pk-levelcount");
    s.count.setAttribute("aria-live", "polite");
    bar.appendChild(row);
    bar.appendChild(s.count);
    /* Above the container: above its table, or the table's scroll box, when
     * the items are rows. */
    var at = box.closest("table") || box, p = at.parentElement;
    if (at !== box && p && p.children.length === 1 && /(auto|scroll)/.test(getComputedStyle(p).overflowX)) at = p;
    at.parentNode.insertBefore(bar, at);
    levelSets.push(s);
    pickLevel(s, "");
  });
}
function levelsHolding(t) {
  if (!t || !t.closest || !t.closest(".pk-lvl-out")) return;
  levelSets.forEach(function (s) { if (s.key && s.box.contains(t)) pickLevel(s, ""); });
}
on("start", initLevels);
on("open", levelsHolding);
on("find", function () { levelSets.forEach(function (s) { if (s.key) pickLevel(s, ""); }); });
/* pk:end level-filter */

/* pk:feature long-tables */
/* ── 1. Long tables show their first rows ─────────────────────────────────
 * A table whose rows are taller than one screen shows its first PREVIEW
 * rows, with a button that says how many more there are. Height, not a row
 * count, is the test: ten short rows fit on a screen and gain nothing from a
 * click, while six rows of long prose may not. A table that cannot be
 * measured yet (in a closed fold, or a part not on screen) is decided when
 * it first shows. The cut never splits a cell that spans rows. Find-in-page,
 * printing and links into a hidden row all open the table first. */
var PREVIEW = 3, MIN_ROWS = 6, seq = 0;
var longTables = [], undecided = [];

function rowsOf(t) {
  var out = [];
  each(t.tBodies, function (tb) { each(tb.rows, function (r) { out.push(r); }); });
  return out;
}

function tooTall(t) {
  var h = 0;
  each(t.tBodies, function (b) { h += b.getBoundingClientRect().height; });
  return h > Math.max(innerHeight, 600);
}

function setOpen(rec, open, keepPlace) {
  rec.open = open;
  rec.table.classList.toggle("pk-collapsed", !open);
  rec.btn.setAttribute("aria-expanded", open ? "true" : "false");
  rec.btn.textContent = open
    ? "Show the first " + rec.cut + " rows only"
    : "Show all " + rec.total.toLocaleString("en-NZ") + " rows";
  rec.note.textContent = open ? "" : "Showing " + rec.cut + " of " + rec.total.toLocaleString("en-NZ") + " rows.";
  if (!open && keepPlace) {
    var top = rec.box.getBoundingClientRect().top;
    if (top < 0) rec.box.scrollIntoView({ block: "start" });
  }
  floatAll();
}

function hiddenNow(t) {
  return !t.getClientRects().length || t.closest("details:not([open])") ||
    t.closest(".pk-part[hidden], .pk-tab[hidden]");
}

function initLong(t) {
  if (skipped(t) || t.hasAttribute("data-pk-done")) return;
  var rows = rowsOf(t), want = t.getAttribute("data-pk-preview");
  if (want === "all") return;
  var preview = parseInt(want, 10) || PREVIEW;
  if (rows.length < Math.max(MIN_ROWS, preview + 2)) return;
  if (!want) {
    /* Chrome lays out a closed fold's content at zero size rather than not at
     * all, and a part hidden "until found" keeps its old boxes, so "has a
     * box" is not "can be measured": ask about the fold and the part. */
    if (hiddenNow(t)) { if (undecided.indexOf(t) < 0) undecided.push(t); return; }
    if (!tooTall(t)) return;
  }
  var cut = preview;
  for (var i = 0; i < cut && i < rows.length; i++)
    each(rows[i].cells, function (c) { if (c.rowSpan > 1) cut = Math.max(cut, i + c.rowSpan); });
  if (rows.length - cut < 2) return;
  t.setAttribute("data-pk-done", "");
  rows.forEach(function (r, n) { if (n >= cut) r.classList.add("pk-more"); });
  rows[cut - 1].classList.add("pk-edge");
  /* The control sits after the table's scroll wrapper, so it stays in view
   * when a wide table is scrolled sideways. */
  var p = t.parentElement, box = t;
  if (p && p.children.length === 1 && /(auto|scroll)/.test(getComputedStyle(p).overflowX)) box = p;
  var bar = doc.createElement("div");
  bar.className = "pk-morebar";
  var btn = doc.createElement("button");
  btn.type = "button";
  btn.className = "pk-morebtn";
  btn.setAttribute("aria-controls", [].map.call(t.tBodies, function (b) {
    if (!b.id) b.id = "pk-tb" + (++seq);
    return b.id;
  }).join(" "));
  var note = doc.createElement("span");
  note.className = "pk-morenote";
  note.setAttribute("aria-live", "polite");
  bar.appendChild(btn);
  bar.appendChild(note);
  box.parentNode.insertBefore(bar, box.nextSibling);
  var rec = { table: t, box: box, btn: btn, note: note, cut: cut, total: rows.length, open: false };
  btn.addEventListener("click", function () { setOpen(rec, !rec.open, true); });
  longTables.push(rec);
  setOpen(rec, false, false);
  initTools(rec, rows);
}

/* ── 1b. Filter and sort a long table ─────────────────────────────────────
 * A table long enough to fold to its first rows also gets a filter box above
 * it and sortable column headings. The filter matches the words in a row,
 * ignoring case and macrons, shows every matching row (the fold opens while a
 * filter is set) and says how many match. A heading is a button: ascending,
 * then descending, then the table's own order again, said to a screen reader
 * through aria-sort. Numbers sort as numbers (thousands separators and a
 * trailing % allowed), everything else in New Zealand English order with
 * numbers inside words compared as numbers, and empty cells last either way.
 * Not on a table with more than one body or heading row, or whose cells span
 * rows or whose headings span columns, where moving a row would break the
 * rows around it; off with data-pk-tools="off". On paper every row prints. */
function plain(s) { return String(s).normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase(); }
function toolsFit(t, rows) {
  if (t.closest('[data-pk-tools="off"]') || t.tBodies.length !== 1 || !t.tHead || t.tHead.rows.length !== 1) return false;
  var spans = false;
  each(t.tHead.rows[0].cells, function (c) { if (c.colSpan > 1 || c.rowSpan > 1) spans = true; });
  rows.forEach(function (r) { each(r.cells, function (c) { if (c.rowSpan > 1) spans = true; }); });
  return !spans;
}
function sortKey(text) {
  var s = text.replace(/[\s,]/g, "").replace(/%$/, "");
  return /^[-+]?(\d+\.?\d*|\.\d+)$/.test(s) ? parseFloat(s) : null;
}
var COLLATE = window.Intl && Intl.Collator ? new Intl.Collator("en-NZ", { numeric: true, sensitivity: "base" }) : null;
function initTools(rec, rows) {
  var t = rec.table;
  if (!toolsFit(t, rows)) return;
  var body = t.tBodies[0], original = rows.slice();
  /* Cells joined by a space: a filter matches words a reader can see, never
   * the end of one cell run into the start of the next. */
  var words = original.map(function (r) {
    return plain([].map.call(r.cells, function (c) { return c.textContent; }).join(" ").replace(/\s+/g, " "));
  });
  var tools = el("div", "pk-tabletools"), box = el("input", "pk-filter"), count = el("span", "pk-filtercount");
  box.type = "search";
  box.placeholder = "Filter these " + rec.total.toLocaleString("en-NZ") + " rows";
  box.setAttribute("aria-label", "Filter the rows of this table");
  count.setAttribute("aria-live", "polite");
  tools.appendChild(box);
  tools.appendChild(count);
  rec.box.parentNode.insertBefore(tools, rec.box);
  var wasOpen = null, timer = null;
  function filter() {
    var q = plain(box.value.trim()), shown = 0;
    original.forEach(function (r, i) {
      var hit = !q || words[i].indexOf(q) >= 0;
      r.classList.toggle("pk-filtered", !hit);
      if (hit) shown++;
    });
    if (q) {
      if (wasOpen === null) wasOpen = rec.open;
      if (!rec.open) setOpen(rec, true, false);
      rec.btn.parentNode.hidden = true;
      count.textContent = shown.toLocaleString("en-NZ") + " of " + rec.total.toLocaleString("en-NZ") + " rows match";
    } else {
      rec.btn.parentNode.hidden = false;
      if (wasOpen !== null && wasOpen !== rec.open) setOpen(rec, wasOpen, false);
      wasOpen = null;
      count.textContent = "";
    }
    rebuildAll();
  }
  box.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(filter, 120); });
  rec.clearFilter = function () { if (box.value) { box.value = ""; filter(); } };
  var heads = [].slice.call(t.tHead.rows[0].cells), state = { col: -1, dir: 0 };
  heads.forEach(function (th, col) {
    if (!th.textContent.trim()) return;
    var b = el("button", "pk-sortbtn"), mark = el("span", "pk-sortmark");
    b.type = "button";
    mark.setAttribute("aria-hidden", "true");
    while (th.firstChild) b.appendChild(th.firstChild);
    b.appendChild(mark);
    th.appendChild(b);
    th.setAttribute("data-pk-col", String(col));
    th.setAttribute("aria-sort", "none");
    b.addEventListener("click", function () { sortBy(col); });
  });
  function sortBy(col) {
    var dir = state.col === col ? (state.dir + 1) % 3 : 1;
    state = { col: col, dir: dir };
    var order = original.slice();
    if (dir) {
      var vals = order.map(function (r) { return r.cells[col] ? cellText(r.cells[col]) : ""; });
      var nums = vals.map(sortKey);
      var numeric = vals.every(function (v, i) { return !v || nums[i] !== null; }) && nums.some(function (n) { return n !== null; });
      var idx = order.map(function (r, i) { return i; });
      idx.sort(function (a, b) {
        var va = vals[a], vb = vals[b];
        if (!va || !vb) return !va && !vb ? a - b : (!va ? 1 : -1);
        var d = numeric ? nums[a] - nums[b] : (COLLATE ? COLLATE.compare(va, vb) : (va < vb ? -1 : va > vb ? 1 : 0));
        return (dir === 2 ? -d : d) || a - b;
      });
      order = idx.map(function (i) { return original[i]; });
    }
    order.forEach(function (r) { body.appendChild(r); });
    order.forEach(function (r, n) {
      r.classList.toggle("pk-more", n >= rec.cut);
      r.classList.toggle("pk-edge", n === rec.cut - 1);
    });
    heads.forEach(function (th, i) {
      if (th.hasAttribute("data-pk-col"))
        th.setAttribute("aria-sort", i === col && dir ? (dir === 1 ? "ascending" : "descending") : "none");
    });
    rebuildAll();
  }
}
function retryUndecided() {
  var wait = undecided;
  undecided = [];
  wait.forEach(initLong);
}

function openTableHolding(el) {
  if (!el || !el.closest) return;
  var hid = el.closest("tr.pk-filtered");
  if (hid) longTables.forEach(function (r) { if (r.table.contains(hid) && r.clearFilter) r.clearFilter(); });
  var t = el.closest("table.pk-collapsed");
  if (!t) return;
  longTables.forEach(function (r) { if (r.table === t) setOpen(r, true, false); });
}
function openAllTables() { longTables.forEach(function (r) { if (!r.open) setOpen(r, true, false); }); }
var shutForPrint = [];
on("table", initLong);
on("shown", retryUndecided);
on("open", openTableHolding);
on("find", openAllTables);
on("print", function () {
  shutForPrint = longTables.filter(function (r) { return !r.open; });
  shutForPrint.forEach(function (r) { setOpen(r, true, false); });
});
on("unprint", function () {
  shutForPrint.forEach(function (r) { setOpen(r, false, false); });
  shutForPrint = [];
});
/* pk:end long-tables */

/* pk:feature cells */
function cellText(c) {
  var k = cleanCell(c);
  each(k.querySelectorAll("br"), function (b) { b.replaceWith(" "); });
  return k.textContent.replace(/\s+/g, " ").trim();
}
/* A cell as the reader sees it, without the page's own controls. */
function cleanCell(c) {
  var k = c.cloneNode(true);
  each(k.querySelectorAll(".pk-sortmark"), function (n) { n.remove(); });
  each(k.querySelectorAll(".pk-sortbtn"), function (n) { n.replaceWith.apply(n, [].slice.call(n.childNodes)); });
  each(k.querySelectorAll("button, script, style, svg, .pk-sr, .sr-only, [aria-hidden=true], [hidden]"), function (n) { n.remove(); });
  return k;
}
/* pk:end cells */

/* pk:feature pinned-headings */
/* ── 2. Table headings stay in view ────────────────────────────────────────
 * When a table's own heading row has scrolled off the top and the table is
 * still on screen, a copy of the heading row is pinned to the top, matched
 * column for column and following any sideways scroll. A copy, not CSS
 * `position: sticky`, because sticky cannot escape the sideways-scroll
 * wrapper that wide tables need. The copy is hidden from screen readers,
 * which already have the real heading row. */
var floats = [];

var COPY = ["backgroundColor", "color", "fontWeight", "fontSize", "fontFamily",
  "textAlign", "paddingTop", "paddingRight", "paddingBottom", "paddingLeft",
  "borderBottomWidth", "borderBottomStyle", "borderBottomColor", "lineHeight",
  "verticalAlign", "letterSpacing", "textTransform", "whiteSpace"];

function initFloat(t) {
  if (skipped(t) || !t.tHead || !t.tHead.rows.length) return;
  var p = t.parentElement, scroller = null;
  if (p && /(auto|scroll)/.test(getComputedStyle(p).overflowX)) scroller = p;
  var shell = doc.createElement("div");
  shell.className = "pk-float";
  shell.setAttribute("aria-hidden", "true");
  var copy = doc.createElement("table");
  copy.className = t.className.replace(/\bpk-\S+/g, "").trim();
  shell.appendChild(copy);
  doc.body.appendChild(shell);
  var rec = { table: t, scroller: scroller, shell: shell, copy: copy, built: 0 };
  if (scroller) scroller.addEventListener("scroll", function () { place(rec, stickyTop()); }, { passive: true });
  floats.push(rec);
}

function build(rec) {
  var head = rec.table.tHead, ths = head.querySelectorAll("th, td");
  var clone = head.cloneNode(true);
  each(clone.querySelectorAll("[id]"), function (n) { n.removeAttribute("id"); });
  if (clone.id) clone.removeAttribute("id");
  var cells = clone.querySelectorAll("th, td");
  each(ths, function (th, i) {
    var cs = getComputedStyle(th), w = th.getBoundingClientRect().width, c = cells[i];
    COPY.forEach(function (k) { c.style[k] = cs[k]; });
    if (cs.backgroundColor === "rgba(0, 0, 0, 0)" || cs.backgroundColor === "transparent")
      c.style.backgroundColor = getComputedStyle(doc.body).backgroundColor;
    c.style.width = c.style.minWidth = c.style.maxWidth = w + "px";
    c.style.boxSizing = "border-box";
  });
  each(clone.querySelectorAll("button"), function (b) { b.tabIndex = -1; });
  rec.copy.innerHTML = "";
  rec.copy.appendChild(clone);
  rec.copy.style.width = rec.table.getBoundingClientRect().width + "px";
  rec.built = rec.table.getBoundingClientRect().width;
}

/* A table in a closed section is not on screen, yet both engines still lay it
 * out and report a box for it (the section's contents are hidden, not
 * removed), so its box alone would pin its heading over whatever is there. */
function place(rec, top) {
  var t = rec.table, r = t.getBoundingClientRect(), hh = t.tHead.getBoundingClientRect().height;
  var show = r.width > 0 && r.top < top && r.bottom - hh * 2 > top && t.getClientRects().length &&
    !t.closest(".pk-part[hidden], .pk-tab[hidden], details:not([open])");
  if (!show) { if (rec.shell.style.display !== "none") rec.shell.style.display = "none"; return; }
  if (Math.abs(rec.built - r.width) > 0.5 || !rec.copy.firstChild) build(rec);
  var clip = rec.scroller ? rec.scroller.getBoundingClientRect() : r;
  rec.shell.style.display = "block";
  rec.shell.style.top = top + "px";
  rec.shell.style.left = clip.left + "px";
  rec.shell.style.width = clip.width + "px";
  rec.copy.style.transform = "translateX(" + (r.left - clip.left) + "px)";
}
/* A heading clicked in a pinned copy sorts the real table. */
function sortFromCopy(e) {
  var b = e.target && e.target.closest ? e.target.closest(".pk-float .pk-sortbtn") : null;
  if (!b) return;
  var th = b.closest("th, td"), shell = b.closest(".pk-float");
  floats.forEach(function (f) {
    if (f.shell !== shell) return;
    var real = f.table.querySelector('th[data-pk-col="' + th.getAttribute("data-pk-col") + '"] .pk-sortbtn');
    if (real) real.click();
  });
}
on("table", initFloat);
on("built", function () { doc.addEventListener("click", sortFromCopy); });
on("frame", function (top) { floats.forEach(function (f) { place(f, top); }); });
on("relayout", function () { floats.forEach(function (f) { f.built = -1; }); });
/* pk:end pinned-headings */

/* pk:feature charts */
/* ── 7. Charts draw themselves when they come into view ───────────────────
 * Bars rise from their baseline, timeline bars grow left to right in date
 * order, and the bars inside table cells fill, each once, when the reader
 * scrolls the figure onto the screen (or opens the part or fold holding it),
 * not at page load, when nobody is looking at it.
 *
 * Nothing is marked up for it: a bar chart is found as rects standing on a
 * long horizontal line, a timeline as rects laid over a grid of long vertical
 * lines. Read from the attributes, so a figure in a hidden part is found too.
 * Off with  data-pk-motion="off"  on the figure, or on <html> for the page.
 * Never runs when the reader's system asks for reduced motion, without
 * IntersectionObserver, or on paper: those show the finished figure. */
var motion = [];
function rectsOf(svg) {
  var out = [];
  each(svg.querySelectorAll("rect"), function (r) {
    if (r.hasAttribute("transform") || r.closest("[transform*=rotate], [transform*=matrix]")) return;
    var x = num(r, "x") || 0, y = num(r, "y") || 0, w = num(r, "width"), h = num(r, "height");
    if (w > 0 && h > 0) out.push({ el: r, x: x, y: y, w: w, h: h });
  });
  return out;
}
function lines(svg) {
  var out = [];
  each(svg.querySelectorAll("line"), function (l) {
    var x1 = num(l, "x1"), x2 = num(l, "x2"), y1 = num(l, "y1"), y2 = num(l, "y2");
    if (x1 !== null && x2 !== null && y1 !== null && y2 !== null) out.push({ el: l, x1: x1, x2: x2, y1: y1, y2: y2 });
  });
  return out;
}
/* Labels and marks that belong to a bar (its value, its range whisker) wait
 * until the bar has arrived, so nothing floats over empty space. */
function labelsOver(svg, test) {
  var got = [];
  each(svg.querySelectorAll("text, line, circle"), function (el) {
    if (el.classList.contains("pk-bar") || el.classList.contains("pk-tbar")) return;
    var x, y;
    if (el.tagName === "line") {
      var lx1 = num(el, "x1"), lx2 = num(el, "x2");
      if (lx1 === null || lx2 === null || Math.abs(lx2 - lx1) > 40) return;
      x = (lx1 + lx2) / 2; y = Math.min(num(el, "y1"), num(el, "y2"));
    }
    else if (el.tagName === "circle") { x = num(el, "cx"); y = num(el, "cy"); }
    else { x = num(el, "x"); y = num(el, "y"); }
    if (x === null || y === null) return;
    if (test(x, y)) got.push(el);
  });
  return got;
}
function asBarChart(svg, box) {
  var bases = {};
  lines(svg).forEach(function (l) {
    if (Math.abs(l.y1 - l.y2) < 0.5 && Math.abs(l.x2 - l.x1) > box.w * 0.5) bases[Math.round(l.y1)] = true;
  });
  var groups = {};
  rectsOf(svg).forEach(function (r) {
    var b = Math.round(r.y + r.h);
    if (bases[b] && r.w < box.w * 0.25) (groups[b] = groups[b] || []).push(r);
  });
  var best = null;
  Object.keys(groups).forEach(function (k) {
    var g = groups[k], hs = {};
    g.forEach(function (r) { hs[Math.round(r.h)] = 1; });
    if (g.length >= 3 && Object.keys(hs).length >= 2 && (!best || g.length > best.bars.length)) best = { base: +k, bars: g };
  });
  if (!best) return false;
  /* A stacked bar is one column: the segments above the one on the baseline
   * share its x and width, and the whole column rises from the baseline. */
  var all = rectsOf(svg), base = best.base, vb = svg.viewBox.baseVal, step = Math.min(90, 700 / best.bars.length);
  best.bars.sort(function (a, b) { return a.x - b.x; });
  best.bars.forEach(function (r, i) {
    var d = i * step;
    all.forEach(function (s) {
      if (Math.abs(s.x - r.x) > 0.5 || Math.abs(s.w - r.w) > 0.5 || s.y + s.h > base + 0.5) return;
      s.el.classList.add("pk-bar");
      s.el.style.setProperty("--pk-d", d + "ms");
      if (vb.x || vb.y) s.el.style.transformBox = "fill-box";
      else s.el.style.transformOrigin = "0 " + base + "px";
    });
    labelsOver(svg, function (x, y) { return x >= r.x - 4 && x <= r.x + r.w + 4 && y < base; })
      .forEach(function (el) { el.classList.add("pk-mlab"); el.style.setProperty("--pk-d", (d + 650) + "ms"); });
  });
  return true;
}
function asTimeline(svg, box) {
  var vs = lines(svg).filter(function (l) { return Math.abs(l.x1 - l.x2) < 0.5 && Math.abs(l.y2 - l.y1) > box.h * 0.4; });
  if (vs.length < 6) return false;
  var x0 = Math.min.apply(null, vs.map(function (l) { return l.x1; }));
  var x1 = Math.max.apply(null, vs.map(function (l) { return l.x1; }));
  var span = x1 - x0;
  var bars = rectsOf(svg).filter(function (r) { return r.h <= 48 && r.x >= x0 - 2 && r.x + r.w <= x1 + 2 && r.w < span * 0.98; });
  if (bars.length < 3) return false;
  bars.forEach(function (r) {
    var d = Math.round((r.x - x0) / span * 900);
    r.el.classList.add("pk-tbar");
    r.el.style.setProperty("--pk-d", d + "ms");
    labelsOver(svg, function (x, y) { return x >= r.x - 2 && x <= r.x + r.w + 2 && y >= r.y && y <= r.y + r.h + 2; })
      .forEach(function (el) { el.classList.add("pk-mlab"); el.style.setProperty("--pk-d", (d + 450) + "ms"); });
  });
  /* Links between bars and the milestones on them follow once the bars are
   * drawn, so no arrow points at a bar that is not there yet. */
  each(svg.querySelectorAll("path, polyline, circle"), function (el) {
    if (el.classList.contains("pk-mlab") || el.closest("defs, marker")) return;
    el.classList.add("pk-mlab");
    el.style.setProperty("--pk-d", "1300ms");
  });
  return true;
}
function landed(el) { el.classList.add("pk-in"); }
function initMotion() {
  var reduce = false;
  try { reduce = matchMedia("(prefers-reduced-motion: reduce)").matches; } catch (e) {}
  if (reduce || !("IntersectionObserver" in window) || root.getAttribute("data-pk-motion") === "off") return;
  var io = new IntersectionObserver(function (es) {
    es.forEach(function (e) {
      var seen = e.intersectionRect.height, room = e.rootBounds ? e.rootBounds.height : innerHeight;
      if (e.isIntersecting && (e.intersectionRatio >= 0.3 || seen >= room * 0.5)) { landed(e.target); io.unobserve(e.target); }
    });
  }, { threshold: [0, 0.1, 0.2, 0.3, 0.5] });
  each(doc.querySelectorAll("svg"), function (svg) {
    if (svg.closest('[data-pk-motion="off"], .pk-panel, button, .pk-float')) return;
    var box = boxOf(svg);
    if (!box) return;
    try {
      if (asBarChart(svg, box) || asTimeline(svg, box)) { svg.classList.add("pk-mo"); motion.push(svg); io.observe(svg); }
    } catch (e) { svg.classList.remove("pk-mo"); }
  });
  each(doc.querySelectorAll("table"), function (t) {
    if (t.closest('[data-pk-motion="off"], .pk-float')) return;
    var fills = t.querySelectorAll(".cbarfill");
    if (!fills.length) return;
    each(fills, function (f, i) { f.style.setProperty("--pk-d", Math.min(i, 12) * 40 + "ms"); });
    t.classList.add("pk-mo");
    motion.push(t);
    io.observe(t);
  });
}
on("built", initMotion);
on("print", function () { motion.forEach(landed); });
/* pk:end charts */

/* pk:feature pane */
/* The pane down the right holds whatever a control opens in it: an
 * identifier's whole entry, or a picture to copy. A control inside it that is
 * not its close button is handed to whichever feature put it there. */
var pane = null, paneFrom = null;
function paneShow(head, body, foot, label, from) {
  if (!pane) {
    pane = el("aside", "pk-pane");
    pane.setAttribute("role", "dialog");
    pane.setAttribute("aria-modal", "false");
    pane.tabIndex = -1;
    doc.body.appendChild(pane);
    pane.addEventListener("click", function (e) {
      var x = e.target.closest ? e.target.closest(".pk-paneclose, .pk-inpane") : null;
      if (!x) return;
      e.preventDefault();
      if (x.classList.contains("pk-paneclose")) closePane(); else fire("inpane", x);
    });
  }
  pane.innerHTML = '<div class="pk-panehead">' + head +
    '<button type="button" class="pk-paneclose" aria-label="Close">×</button></div>' +
    '<div class="pk-panebody">' + body + "</div>" + (foot ? '<div class="pk-panefoot">' + foot + "</div>" : "");
  pane.setAttribute("aria-label", label);
  if (from) paneFrom = from;
  root.classList.add("pk-paneopen");
  pane.scrollTop = 0;
  try { pane.focus({ preventScroll: true }); } catch (e) {}
  return pane;
}
function closePane() {
  root.classList.remove("pk-paneopen");
  if (paneFrom) try { paneFrom.focus({ preventScroll: true }); } catch (e) {}
  paneFrom = null;
}
/* A click outside the pane, or Escape, closes it, whatever opened it. */
function initPane() {
  doc.addEventListener("click", function (e) {
    if (!pane || !root.classList.contains("pk-paneopen") || !e.target.closest) return;
    if (e.target.closest(".pk-pane, a.pk-ref[data-pk-ref], .pk-copymenu")) return;
    closePane();
  }, true);
  doc.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && root.classList.contains("pk-paneopen")) closePane();
  });
}
on("built", initPane);
/* pk:end pane */

/* pk:feature cards */
/* ── 8. Identifiers explain themselves ────────────────────────────────────
 * An identifier the page's build linked (a.pk-ref, with its entry in the
 * page's #pk-refdata block) shows a short card when the pointer rests on it or
 * it takes keyboard focus: what it is, its level and its name. A click opens
 * the whole entry in a pane down the right, with a link to its source; an
 * identifier whose entry is on this page goes there instead. Ctrl- or
 * Cmd-click follows the link as written. */
var refData = {}, tip = null, tipFor = null, tipT = 0;
function refOf(a) { return refData[a.getAttribute("data-pk-ref")]; }
function chip(l) { return l ? '<span class="pk-lvl">' + esc(l.toUpperCase()) + "</span>" : ""; }
function inPage(a) { var h = a.getAttribute("data-pk-href") || a.getAttribute("href") || ""; return h.charAt(0) === "#"; }
function showTip(a) {
  var r = refOf(a);
  if (!r) return;
  if (!tip) { tip = el("div", "pk-tip"); tip.setAttribute("role", "tooltip"); tip.id = "pk-tip"; doc.body.appendChild(tip); }
  tip.innerHTML = '<div class="pk-tiphead"><b>' + esc(r.k || a.getAttribute("data-pk-ref")) + "</b>" + chip(r.l) +
    '<span class="pk-tipsrc">' + esc(r.n || "") + "</span></div>" +
    (r.t || r.s ? '<div class="pk-tipbody">' + esc(clip(r.t || r.s, 240)) + "</div>" : "") +
    (r.m ? '<div class="pk-tipmeta">' + esc(clip(r.m, 160)) + "</div>" : "") +
    '<div class="pk-tiphint">' + (inPage(a) ? "Click to go to it on this page" : r.k ? "Click for the whole meaning" : "Click for the full description") + "</div>";
  tip.style.display = "block";
  var b = a.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
  var left = Math.max(8, Math.min(b.left, innerWidth - w - 8)), top = b.bottom + 8;
  if (top + h > innerHeight - 8 && b.top - h - 8 > 8) top = b.top - h - 8;
  tip.style.left = left + "px";
  tip.style.top = top + "px";
  a.setAttribute("aria-describedby", "pk-tip");
  tipFor = a;
}
function hideTip() {
  clearTimeout(tipT);
  if (tip) tip.style.display = "none";
  if (tipFor) tipFor.removeAttribute("aria-describedby");
  tipFor = null;
}
function paragraphs(t) {
  return String(t).split(/\n\s*\n/).map(function (p) { return "<p>" + linkIds(esc(p.trim())) + "</p>"; }).join("");
}
/* Identifiers inside an entry (its related requirements, say) open their own
 * entry in turn, where this page carries it. */
function linkIds(h) {
  var ids = Object.keys(refData).filter(function (k) { return k.indexOf("term:") !== 0; });
  if (!ids.length) return h;
  var rx = new RegExp("\\b(" + ids.map(function (i) { return i.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }).join("|") + ")\\b", "g");
  return h.replace(rx, '<button type="button" class="pk-ref pk-inpane" data-pk-ref="$1">$1</button>');
}
function openPane(a) {
  var id = a.getAttribute("data-pk-ref"), r = refData[id];
  if (!r) return;
  hideTip();
  var body = "";
  if (r.t) body += '<p class="pk-panetitle">' + esc(r.t) + "</p>";
  if (r.s) body += paragraphs(r.s);
  (r.f || []).forEach(function (f) { body += '<h3 class="pk-panelab">' + esc(f[0]) + "</h3>" + paragraphs(f[1]); });
  if (r.m && r.k) body += '<p class="pk-tipmeta">' + esc(r.m) + "</p>";
  var src = r.u ? '<a class="pk-panesrc">' + (r.x ? "Open it at the source" : r.k ? "See it in the list of terms" : "Read it in full in its own document") + " ↗</a>" : "";
  var name = r.k || id;
  paneShow('<span class="pk-paneid">' + esc(name) + "</span>" + chip(r.l) + '<span class="pk-tipsrc">' + esc(r.n || "") + "</span>",
    body, src, name + (r.t ? ": " + r.t : ""), a.classList.contains("pk-inpane") ? null : a);
  var out = pane.querySelector(".pk-panesrc");
  /* Only a relative or http(s) address: the build refuses any other scheme,
   * and the page holds to that whatever its data says. */
  if (out && /^[\s\x00-\x20]*[a-z][a-z0-9+.\-]*:/i.test(r.u || "") && !/^[\s\x00-\x20]*https?:/i.test(r.u)) { out.remove(); out = null; }
  if (out) {
    out.setAttribute("href", r.u);
    if (r.x) { out.target = "_blank"; out.rel = "noopener"; }
  }
}
function initRefs() {
  var block = doc.getElementById("pk-refdata");
  if (!block) return;
  try { refData = JSON.parse(block.textContent); } catch (e) { return; }
  each(doc.querySelectorAll("a.pk-ref[data-pk-ref]"), function (a) {
    if (a.title) { a.setAttribute("data-pk-title", a.title); a.removeAttribute("title"); }
  });
  doc.addEventListener("mouseover", function (e) {
    var a = e.target.closest ? e.target.closest("a.pk-ref[data-pk-ref]") : null;
    if (!a || a.closest(".pk-pane")) return;
    clearTimeout(tipT);
    tipT = setTimeout(function () { showTip(a); }, 220);
  });
  doc.addEventListener("mouseout", function (e) {
    var a = e.target.closest ? e.target.closest("a.pk-ref[data-pk-ref]") : null;
    if (a && !(e.relatedTarget && a.contains(e.relatedTarget))) hideTip();
  });
  doc.addEventListener("focusin", function (e) {
    var a = e.target.closest ? e.target.closest("a.pk-ref[data-pk-ref]") : null;
    if (a && !a.closest(".pk-pane")) showTip(a); else hideTip();
  });
  addEventListener("scroll", hideTip, { passive: true });
  doc.addEventListener("click", function (e) {
    var a = e.target.closest ? e.target.closest("a.pk-ref[data-pk-ref]") : null;
    if (!a) return;
    if (a.closest(".pk-pane") || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || inPage(a)) return;
    e.preventDefault();
    openPane(a);
  }, true);
  doc.addEventListener("keydown", function (e) { if (e.key === "Escape") hideTip(); });
}
on("built", initRefs);
on("inpane", openPane);
/* pk:end cards */

/* pk:feature clipboard */
/* What copying out shares: the copy command, a notice that says what was
 * copied, the copy icon, and the places no copy button goes. */
var COPY_OFF = '[data-pk-copy="off"], [data-pk="off"], .pk-panel, .pk-pane, .pk-float, .pk-copymenu, button, a';
var toast = null, toastT = 0;
ICON.copy = '<svg class="pk-svg" viewBox="0 0 24 24" aria-hidden="true"><rect x="8.5" y="8.5" width="11" height="12" rx="2"/><path d="M15.5 8.5V5.5a2 2 0 0 0-2-2h-7a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h2"/></svg>';
function notify(msg) {
  if (!toast) { toast = el("div", "pk-toast"); toast.setAttribute("role", "status"); doc.body.appendChild(toast); }
  toast.textContent = msg;
  toast.classList.add("pk-on");
  clearTimeout(toastT);
  toastT = setTimeout(function () { toast.classList.remove("pk-on"); }, 3200);
}
/* The copy command, carrying what we choose. It needs a selection in some
 * browsers, so a throwaway one is made and the focus put back after. */
function copyAs(flavours) {
  var done = false, back = doc.activeElement, hold = el("span", "pk-sr");
  hold.textContent = "copy";
  doc.body.appendChild(hold);
  function grab(e) {
    Object.keys(flavours).forEach(function (k) { e.clipboardData.setData(k, flavours[k]); });
    e.preventDefault();
    done = true;
  }
  doc.addEventListener("copy", grab, true);
  try {
    var s = getSelection(), r = doc.createRange();
    r.selectNodeContents(hold); s.removeAllRanges(); s.addRange(r);
    doc.execCommand("copy");
    s.removeAllRanges();
  } catch (e) {}
  doc.removeEventListener("copy", grab, true);
  hold.remove();
  try { if (back) back.focus({ preventScroll: true }); } catch (e) {}
  return done;
}
/* pk:end clipboard */

/* pk:feature copy-out */
/* ── 9. Take a copy of a table or a diagram ──────────────────────────────
 * A small copy button sits at the top right of every table and diagram, shown
 * when the pointer is over it or the button has keyboard focus. Its menu:
 *   a table:   Copy table (pastes as a table into Word, Excel or an email:
 *              HTML for documents, tab-separated text for spreadsheets),
 *              Save as CSV;
 *   a diagram: Copy as picture (PNG), Copy as SVG (for drawing tools),
 *              Save as PNG, Save as SVG.
 * Pictures and SVG are always taken in the light scheme, at twice the screen
 * size, with the styles each shape is drawn with written into it, so they
 * look the same pasted anywhere.
 *
 * Measured in SharePoint Online's file viewer (November 2026, Chrome 158): the
 * frame is sandboxed "allow-scripts allow-forms" with no clipboard permission,
 * so the browser's clipboard API is refused, downloads and pop-ups are
 * blocked, but the older copy command works (a table arrived as HTML and as
 * tab-separated text, macrons intact) and a diagram can still be drawn as a
 * picture. So: text and tables go by the copy command everywhere; a picture
 * goes by the clipboard API where a page is allowed it, and otherwise opens in
 * the pane, where the browser's own Copy image and Save image work; and the
 * Save items are not offered inside such a frame (a sandboxed frame has an
 * opaque origin, which is how it is recognised).
 * Off for one table or figure with  data-pk-copy="off". */
var copyMenu = null, copyFor = null, copyShown = null;
function saveAs(name, blob) {
  var a = el("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  doc.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000);
}
function nameFor(box) {
  var cap = box.querySelector && box.querySelector("figcaption, caption");
  var t = cap ? cap.textContent : "";
  if (!t) {
    var n = box, h = null;
    while (n && !h) {
      var p = n.previousElementSibling;
      while (p && !/^H[1-4]$/.test(p.tagName)) p = p.previousElementSibling;
      h = p; n = n.parentElement;
    }
    t = h ? h.textContent : (doc.title || "copy");
  }
  return t.normalize("NFKD").replace(/[̀-ͯ]/g, "").replace(/[^A-Za-z0-9]+/g, " ").trim().slice(0, 60).replace(/ /g, "-") || "copy";
}

/* A table as rows of plain cells, with spans filled so every row lines up. */
function grid(t) {
  var rows = [], taken = [];
  each(t.rows, function (tr, y) {
    if (tr.closest("table") !== t || tr.classList.contains("pk-filtered") || tr.classList.contains("pk-lvl-out")) return;
    var row = rows[y] = rows[y] || [], x = 0;
    each(tr.cells, function (c) {
      while (row[x] !== undefined) x++;
      var txt = cellText(c);
      for (var dy = 0; dy < c.rowSpan; dy++)
        for (var dx = 0; dx < c.colSpan; dx++) {
          var r = rows[y + dy] = rows[y + dy] || [];
          r[x + dx] = dy || dx ? "" : txt;
        }
      x += c.colSpan;
    });
  });
  return rows.filter(Boolean);
}
function tableHtml(t) {
  var out = doc.createElement("table");
  out.setAttribute("style", "border-collapse:collapse;font-family:Calibri,Aptos,Arial,sans-serif;font-size:11pt");
  each(t.rows, function (tr) {
    if (tr.closest("table") !== t || tr.classList.contains("pk-filtered") || tr.classList.contains("pk-lvl-out")) return;
    var r = out.insertRow(-1);
    each(tr.cells, function (c) {
      var n = doc.createElement(c.tagName === "TH" ? "th" : "td"), k = cleanCell(c);
      each(k.querySelectorAll("*"), function (x) {
        if (x.tagName === "A") {
          var h = x.getAttribute("href") || "";
          if (!/^https?:/i.test(h)) { x.replaceWith.apply(x, [].slice.call(x.childNodes)); return; }
        }
        [].slice.call(x.attributes).forEach(function (at) { if (at.name !== "href") x.removeAttribute(at.name); });
      });
      while (k.firstChild) n.appendChild(k.firstChild);
      if (c.colSpan > 1) n.colSpan = c.colSpan;
      if (c.rowSpan > 1) n.rowSpan = c.rowSpan;
      n.setAttribute("style", "border:1px solid #9aa0a6;padding:4px 7px;vertical-align:top;text-align:left" +
        (c.tagName === "TH" ? ";background:#eef1f4;font-weight:bold" : ""));
      r.appendChild(n);
    });
  });
  return '<meta charset="utf-8">' + out.outerHTML;
}
function copyTable(t) {
  var rows = grid(t);
  var tsv = rows.map(function (r) { return r.map(function (v) { return (v || "").replace(/\t/g, " "); }).join("\t"); }).join("\n") + "\n";
  if (copyAs({ "text/html": tableHtml(t), "text/plain": tsv }))
    notify("Table copied (" + rows.length + " rows). Paste it into Word, Excel or an email.");
  else notify("This browser would not copy the table. Select it and use Copy instead.");
}
function saveCsv(t) {
  var csv = grid(t).map(function (r) {
    return r.map(function (v) { v = v || ""; return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }).join(",");
  }).join("\r\n") + "\r\n";
  saveAs(nameFor(t) + ".csv", new Blob(["﻿" + csv], { type: "text/csv;charset=utf-8" }));
}

/* A diagram as a standalone SVG: each shape carries the styles it is drawn
 * with, read in the light scheme (the switch happens and is undone inside one
 * task, so the reader never sees it). Labels a chart holds back until it is
 * seen are copied as finished. */
var PAINT = ["fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-opacity", "stroke-dasharray",
  "stroke-linecap", "stroke-linejoin", "opacity", "font-family", "font-size", "font-weight", "font-style",
  "text-anchor", "dominant-baseline", "letter-spacing", "text-decoration", "visibility", "marker-start",
  "marker-mid", "marker-end", "paint-order"];
function standalone(svg) {
  var was = root.getAttribute("data-theme");
  if (was !== "light") { root.setAttribute("data-theme", "light"); mirrorTheme(); }
  var b = svg.getBoundingClientRect(), vb = boxOf(svg);
  var w = b.width || (vb && vb.w) || 600, h = b.height || (vb && vb.h) || 400;
  var k = svg.cloneNode(true), from = [svg].concat([].slice.call(svg.querySelectorAll("*")));
  var to = [k].concat([].slice.call(k.querySelectorAll("*")));
  from.forEach(function (o, i) {
    var cs = getComputedStyle(o), st = [];
    PAINT.forEach(function (p) {
      if (p === "opacity" && o.classList.contains("pk-mlab")) return;
      var v = cs.getPropertyValue(p);
      if (v && v !== "normal" && v !== "none" || p === "fill" || p === "stroke") st.push(p + ":" + v);
    });
    if (cs.display === "none") st.push("display:none");
    to[i].setAttribute("style", st.join(";"));
    to[i].removeAttribute("class");
  });
  var bg = getComputedStyle(doc.body).backgroundColor;
  if (was !== "light") { if (was) root.setAttribute("data-theme", was); else root.removeAttribute("data-theme"); mirrorTheme(); }
  k.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  k.setAttribute("width", Math.round(w));
  k.setAttribute("height", Math.round(h));
  if (!k.getAttribute("viewBox")) k.setAttribute("viewBox", "0 0 " + Math.round(w) + " " + Math.round(h));
  k.removeAttribute("aria-hidden");
  return { text: new XMLSerializer().serializeToString(k), w: w, h: h, bg: /rgba\(0, 0, 0, 0\)|transparent/.test(bg) ? "#fff" : bg };
}
function picture(svg) {
  var s = standalone(svg);
  return new Promise(function (ok, no) {
    var im = new Image();
    im.onload = function () {
      var scale = Math.min(2, 8000 / Math.max(s.w, s.h)), c = el("canvas");
      c.width = Math.round(s.w * scale); c.height = Math.round(s.h * scale);
      var x = c.getContext("2d");
      x.fillStyle = s.bg; x.fillRect(0, 0, c.width, c.height);
      x.drawImage(im, 0, 0, c.width, c.height);
      try { c.toBlob(function (bl) { bl ? ok(bl) : no(new Error("no picture")); }, "image/png"); } catch (e) { no(e); }
    };
    im.onerror = function () { no(new Error("the diagram would not draw")); };
    im.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(s.text);
  });
}
/* Where a page may not put a picture on the clipboard, the picture opens in
 * the pane, and the browser's own menu on it copies or saves it. */
function picturePane(svg, from) {
  picture(svg).then(function (bl) {
    var r = new FileReader();
    r.onload = function () {
      var p = paneShow('<span class="pk-paneid">Picture of this diagram</span>',
        '<p>Right-click the picture and choose <b>Copy image</b>, or <b>Save image as</b>. ' +
        "The viewer this page is open in does not let a page put a picture on the clipboard or save a file itself.</p>" +
        '<img class="pk-copyimg" alt="">', "", "Picture of this diagram", from);
      var im = p.querySelector(".pk-copyimg");
      im.src = r.result;
      im.alt = svg.getAttribute("aria-label") || (svg.querySelector("title") || {}).textContent || "The diagram";
    };
    r.readAsDataURL(bl);
  }, function () { notify("This diagram could not be turned into a picture."); });
}
function copyPicture(svg, from) {
  var made;
  try {
    if (LOCKED || !navigator.clipboard || !window.ClipboardItem) throw new Error("no clipboard");
    made = navigator.clipboard.write([new ClipboardItem({ "image/png": picture(svg) })]);
  } catch (e) { picturePane(svg, from); return; }
  /* Playwright's WebKit has been seen to leave the request unanswered, so after a
   * few seconds without an answer the picture opens in the pane anyway. */
  var settled = false, late = setTimeout(function () { if (!settled) { settled = true; picturePane(svg, from); } }, 3000);
  made.then(function () { if (settled) return; settled = true; clearTimeout(late);
    notify("Picture copied. Paste it into a document, a slide or an email."); },
    function () { if (settled) return; settled = true; clearTimeout(late); picturePane(svg, from); });
}
function copySvg(svg) {
  if (copyAs({ "text/plain": standalone(svg).text })) notify("SVG copied. Paste it into a drawing tool, or into a file ending .svg.");
  else notify("This browser would not copy the SVG.");
}

function closeCopyMenu() {
  if (!copyMenu) return;
  copyMenu.remove();
  copyMenu = null;
  if (copyFor) { copyFor.btn.setAttribute("aria-expanded", "false"); copyFor.btn.classList.remove("pk-on"); }
  copyFor = null;
}
function openCopyMenu(rec) {
  closeCopyMenu();
  var items = rec.kind === "table"
    ? [["Copy table", "For Word, Excel or an email", function () { copyTable(rec.target); }],
       !LOCKED && ["Save as CSV", "A file for a spreadsheet", function () { saveCsv(rec.target); }]]
    : [[LOCKED ? "Picture to copy or save" : "Copy as picture", "PNG, for a document, slide or email", function () { copyPicture(rec.target, rec.btn); }],
       ["Copy as SVG", "For a drawing tool", function () { copySvg(rec.target); }],
       !LOCKED && ["Save as PNG", "A picture file", function () {
         picture(rec.target).then(function (bl) { saveAs(nameFor(rec.box) + ".png", bl); }, function () { notify("This diagram could not be turned into a picture."); }); }],
       !LOCKED && ["Save as SVG", "A file for a drawing tool", function () {
         saveAs(nameFor(rec.box) + ".svg", new Blob([standalone(rec.target).text], { type: "image/svg+xml" })); }]];
  copyMenu = el("div", "pk-copymenu");
  copyMenu.setAttribute("role", "menu");
  copyMenu.setAttribute("aria-label", rec.btn.getAttribute("aria-label"));
  items.filter(Boolean).forEach(function (it) {
    var b = el("button", "pk-copyitem", "<b></b><span></span>");
    b.type = "button";
    b.setAttribute("role", "menuitem");
    b.firstChild.textContent = it[0];
    b.lastChild.textContent = it[1];
    b.addEventListener("click", function (e) { e.stopPropagation(); closeCopyMenu(); it[2](); });
    copyMenu.appendChild(b);
  });
  doc.body.appendChild(copyMenu);
  var r = rec.btn.getBoundingClientRect(), w = copyMenu.offsetWidth;
  copyMenu.style.left = Math.max(8, Math.min(r.right - w, innerWidth - w - 8)) + scrollX + "px";
  copyMenu.style.top = r.bottom + 4 + scrollY + "px";
  rec.btn.setAttribute("aria-expanded", "true");
  rec.btn.classList.add("pk-on");
  copyFor = rec;
  copyMenu.firstChild.focus({ preventScroll: true });
}
/* The button lives just after what it copies, so the keyboard reaches it
 * straight after the table or figure, and is placed over its top right corner
 * whenever it is shown. */
/* Where the button's positioning box sits is measured, not worked out:
 * offsetParent can name a table cell that does not position anything. */
function placeCopy(rec) {
  var b = rec.box.getBoundingClientRect(), btn = rec.btn;
  btn.style.left = "0px";
  btn.style.top = "0px";
  var z = btn.getBoundingClientRect();
  var right = Math.min(b.right, innerWidth - 4), x = right - btn.offsetWidth / 2 - 6;
  /* The first point down the box's right edge where the box itself is on
   * top: below any bar or marking fixed over the top of the screen. */
  var top = Math.max(b.top, 0) + 6, stop = Math.min(b.bottom, innerHeight) - 40;
  btn.style.visibility = "hidden";
  while (top < stop) {
    var ok = [2, btn.offsetHeight - 2].every(function (dy) {
      var hit = doc.elementFromPoint(x, top + dy);
      return !hit || hit === rec.box || rec.box.contains(hit);
    });
    if (ok) break;
    top += 8;
  }
  btn.style.visibility = "";
  btn.style.left = Math.round(right - btn.offsetWidth - 6 - z.left) + "px";
  btn.style.top = Math.round(top - z.top) + "px";
}
/* One button shows at a time: the one for the innermost table or diagram
 * under the pointer (a table can sit inside a figure that is a diagram). */
var copyRecs = [], copyHideT = 0;
function showCopy(rec) {
  clearTimeout(copyHideT);
  copyRecs.forEach(function (r) { if (r !== rec && r !== copyFor) r.btn.classList.remove("pk-on"); });
  if (copyShown !== rec || !rec.btn.classList.contains("pk-on")) placeCopy(rec);
  rec.btn.classList.add("pk-on");
  copyShown = rec;
}
function hideCopy() {
  clearTimeout(copyHideT);
  copyHideT = setTimeout(function () {
    copyRecs.forEach(function (r) { if (r !== copyFor) r.btn.classList.remove("pk-on"); });
    copyShown = null;
  }, 250);
}
function hoverCopy(e) {
  var t = e.target;
  if (!t || !t.closest || t.closest(".pk-copymenu")) return;
  for (var n = t; n && n !== doc.body; n = n.parentElement) if (n.__pkCopy) { showCopy(n.__pkCopy); return; }
  if (copyShown) hideCopy();
}
function addCopy(kind, target, box) {
  if (box.hasAttribute("data-pk-copy-done")) return;
  box.setAttribute("data-pk-copy-done", "");
  var btn = el("button", "pk-copybtn", ICON.copy);
  btn.type = "button";
  btn.setAttribute("aria-haspopup", "menu");
  btn.setAttribute("aria-expanded", "false");
  btn.setAttribute("aria-label", kind === "table" ? "Copy this table" : "Copy this diagram");
  btn.title = kind === "table" ? "Copy or save this table" : "Copy or save this diagram";
  var rec = { kind: kind, target: target, box: box, btn: btn };
  box.parentNode.insertBefore(btn, box.nextSibling);
  box.__pkCopy = btn.__pkCopy = rec;
  copyRecs.push(rec);
  btn.addEventListener("focus", function () { showCopy(rec); });
  btn.addEventListener("blur", hideCopy);
  btn.addEventListener("click", function (e) {
    e.stopPropagation();
    if (copyFor === rec) closeCopyMenu(); else { placeCopy(rec); openCopyMenu(rec); }
  });
}
function bigSvg(svg) {
  if (svg.closest(COPY_OFF) || (svg.parentElement && svg.parentElement.closest("svg"))) return false;
  var vb = boxOf(svg), r = svg.getBoundingClientRect();
  var w = r.width || (vb && vb.w) || num(svg, "width") || 0, h = r.height || (vb && vb.h) || num(svg, "height") || 0;
  return w >= 200 && h >= 90;
}
function initCopy() {
  each(doc.querySelectorAll("table"), function (t) {
    if (t.closest(COPY_OFF) || (t.parentElement && t.parentElement.closest("table")) || t.rows.length < 2) return;
    if (![].some.call(t.rows, function (r) { return r.cells.length >= 2; })) return;
    var p = t.parentElement, box = t;
    if (p && p.children.length === 1 && /(auto|scroll)/.test(getComputedStyle(p).overflowX)) box = p;
    addCopy("table", t, box);
  });
  var svgs = [].filter.call(doc.querySelectorAll("svg"), bigSvg);
  svgs.forEach(function (svg) {
    var f = svg.closest("figure");
    /* The whole figure, unless it holds other drawings or a table of its own,
     * whose buttons would then sit where this one does. */
    var box = f && svgs.filter(function (s) { return f.contains(s); }).length === 1 &&
      !f.querySelector("[data-pk-copy-done]") ? f : svg;
    addCopy("diagram", svg, box);
  });
  doc.addEventListener("click", function (e) { if (copyMenu && !copyMenu.contains(e.target)) closeCopyMenu(); });
  doc.addEventListener("mouseover", hoverCopy, { passive: true });
  root.addEventListener("mouseleave", hideCopy);
  doc.addEventListener("keydown", function (e) {
    if (!copyMenu) return;
    var items = [].slice.call(copyMenu.querySelectorAll("button")), at = items.indexOf(doc.activeElement);
    if (e.key === "Escape") { var b = copyFor && copyFor.btn; closeCopyMenu(); if (b) b.focus(); e.stopPropagation(); }
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      items[(at + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length].focus();
    }
    else if (e.key === "Tab") closeCopyMenu();
  }, true);
  addEventListener("resize", closeCopyMenu);
  /* Opening a section can move everything below it (a long table inside it
   * folds to its first rows), so a button on show is put back in its place. */
  function replace() { if (copyShown) requestAnimationFrame(function () { if (copyShown) placeCopy(copyShown); }); }
  doc.addEventListener("toggle", replace, true);
  addEventListener("resize", replace);
}
on("built", initCopy);
/* pk:end copy-out */

/* pk:feature copy-blocks */
/* ── 11. Copy a code or message block ─────────────────────────────────────
 * A block a reader will want to paste somewhere else carries a labelled copy
 * button above its top right corner, always visible: every <pre> code or text
 * box ("Copy code"), every .pk-message block such as a draft message ("Copy
 * message"), and any element naming its own label with data-pk-copy-label.
 * The copy goes by the copy command, which works inside SharePoint's,
 * OneDrive's and Teams' viewers where the clipboard API is refused: plain text
 * for code, plain text and formatted HTML for a message, so it pastes into an
 * email keeping its paragraphs. Where even that is refused, the block's text
 * is selected for the reader's own Ctrl+C. Off for a block, or everything
 * inside an element, with data-pk-copy="off". */
var BLOCKCOPY = 'pre, .pk-message, [data-pk-copy-label]';
var BLOCKCOPY_OFF = COPY_OFF + ', .pane, .toolbar, [role="dialog"], figure, table, header, nav';
function blockLabel(b) {
  var own = b.getAttribute("data-pk-copy-label");
  if (own) return own;
  return b.tagName === "PRE" ? "Copy code" : "Copy message";
}
function blockFlavours(b) {
  if (b.tagName === "PRE") return { "text/plain": b.textContent.replace(/\n$/, "") };
  var k = b.cloneNode(true);
  each(k.querySelectorAll("button, script, style, .pk-sr, .sr-only, [aria-hidden=true], [hidden]"), function (n) { n.remove(); });
  return { "text/plain": (b.innerText || b.textContent).replace(/\n{3,}/g, "\n\n").trim(), "text/html": k.innerHTML.trim() };
}
function selectBlock(b) {
  try { var s = getSelection(), r = doc.createRange(); r.selectNodeContents(b); s.removeAllRanges(); s.addRange(r); } catch (e) {}
}
function addBlockCopy(b) {
  var label = blockLabel(b), wrap = el("div", "pk-blockwrap"), bar = el("div", "pk-blockbar");
  var btn = el("button", "pk-blockcopy", ICON.copy + "<span>" + esc(label) + "</span>");
  btn.type = "button";
  b.parentNode.insertBefore(wrap, b);
  bar.appendChild(btn);
  wrap.appendChild(bar);
  wrap.appendChild(b);
  b.setAttribute("data-pk-copy-done", "");
  var span = btn.querySelector("span"), back = null;
  btn.addEventListener("click", function () {
    if (copyAs(blockFlavours(b))) {
      span.textContent = "Copied";
      notify("Copied to the clipboard");
    } else {
      selectBlock(b);
      span.textContent = label;
      notify("Press Ctrl+C (⌘C on a Mac) to copy the selected text");
      return;
    }
    clearTimeout(back);
    back = setTimeout(function () { span.textContent = label; }, 2000);
  });
}
function initBlockCopy() {
  each(doc.querySelectorAll(BLOCKCOPY), function (b) {
    if (b.closest(BLOCKCOPY_OFF) || b.hasAttribute("data-pk-copy-done") || !b.parentNode) return;
    if (b.parentElement && b.parentElement.closest(BLOCKCOPY)) return;
    if (!b.textContent.trim()) return;
    addBlockCopy(b);
  });
}
on("built", initBlockCopy);
/* pk:end copy-blocks */

/* pk:feature section-links */
/* ── 10. A link to any section ────────────────────────────────────────────
 * A link icon beside every heading and fold title that has an id (the build
 * gives each one an id made from its words), shown when the pointer is on the
 * heading or the icon has keyboard focus. A click copies a link to that
 * section: as a titled link for a document or an email, and as the address
 * for anywhere else. A link that arrives opens whatever holds the section.
 *
 * Inside a SharePoint, OneDrive or Teams viewer the page cannot see its own
 * web address (measured on SharePoint Online, November 2026: the page runs as
 * about:srcdoc inside a blob: frame, with no referrer), so it cannot make a
 * whole link there. A page whose build gave it its published address
 * (<meta name="pk-home">) links from that; otherwise the reader is given the
 * section's tag to add to the file's own link. SharePoint passes a tag on
 * its address through to the page (seen in the same measurement).
 * Off for one heading, or everything inside an element, with
 * data-pk-link="off". */
ICON.link = '<svg class="pk-svg" viewBox="0 0 24 24" aria-hidden="true"><path d="M10.6 13.4a4.2 4.2 0 0 0 6 0l3.2-3.2a4.2 4.2 0 0 0-6-6l-1.4 1.4"/><path d="M13.4 10.6a4.2 4.2 0 0 0-6 0l-3.2 3.2a4.2 4.2 0 0 0 6 6l1.4-1.4"/></svg>';
/* Not on the page's furniture (its own side panes, toolbars and dialogs, as
 * search leaves them out too), nor on a heading inside a figure, which labels
 * part of a picture rather than a section. */
var LINK_OFF = '[data-pk-link="off"], .pk-panel, .pk-pane, .pk-float, .pk-copymenu, .pk-partnav, header, nav, ' +
  'button, a, .pane, .toolbar, [role="dialog"], figure';
function homeOf() {
  var m = doc.querySelector('meta[name="pk-home"]');
  return m && /^https?:\/\//i.test(m.content) ? m.content.split("#")[0] : "";
}
function sectionUrl(id) {
  var home = homeOf();
  if (home) return home + "#" + encodeURIComponent(id);
  if (LOCKED) return "";
  return location.href.split("#")[0] + "#" + encodeURIComponent(id);
}
function copyLink(h) {
  var id = h.id, url = sectionUrl(id), name = clip(h.textContent.replace(/\s+/g, " ").trim(), 80);
  if (!url) {
    notify(copyAs({ "text/plain": "#" + id })
      ? "Copied #" + id + ". This viewer hides the file's own address: add #" + id + " to the end of the file's link to point at this section."
      : "This browser would not copy the link.");
    return;
  }
  if (!LOCKED && !homeOf()) setHash(id);
  /* Built through the DOM: a link checker reading a page may take any link
   * written as text, scripts included, as one of the page's own. */
  var link = el("a");
  link.setAttribute("href", url);
  link.textContent = name;
  var ok = copyAs({ "text/html": link.outerHTML, "text/plain": url });
  notify(!ok ? "This browser would not copy the link."
    : location.protocol === "file:" && !homeOf()
      ? "Link to \u201c" + name + "\u201d copied. It points at this copy of the file, on this computer."
      : "Link to \u201c" + name + "\u201d copied.");
}
function initLinks() {
  each(doc.querySelectorAll("h2[id], h3[id], h4[id], summary[id]"), function (h) {
    if (h.closest(LINK_OFF) || h.querySelector(".pk-linkbtn")) return;
    var b = el("button", "pk-linkbtn", ICON.link);
    b.type = "button";
    b.setAttribute("aria-label", "Copy a link to this section");
    b.title = "Copy a link to this section";
    b.addEventListener("click", function (e) { e.preventDefault(); e.stopPropagation(); copyLink(h); });
    b.addEventListener("keydown", function (e) { if (e.key === " " || e.key === "Enter") e.stopPropagation(); });
    h.appendChild(b);
  });
}
on("built", initLinks);
/* pk:end section-links */

/* pk:feature map */
/* ── 13. A map shows a place's detail when asked ─────────────────────────
 * A <figure class="pk-map"> (built by pagekit.geomap) holds a drawing with a
 * dot and label per place, then a list of each place's detail. With the
 * script running, the list leaves the page's flow: pointing at a dot or its
 * label shows that place's detail beside it, and selecting it (click, tap,
 * Enter or Space) keeps it open until it is selected again, another place
 * is, the reader selects elsewhere or presses Escape. A link to a detail
 * opens it. With scripting off, on paper or on a phone (where the map is
 * too small to point at), the list shows under the map. */
var maps = [];
function mapPlace(m, pt) {
  var fig = m.fig, li = doc.getElementById(pt.getAttribute("aria-controls"));
  if (!li) return;
  li.hidden = false;
  var r = fig.getBoundingClientRect(), d = pt.querySelector(".pk-map-dot").getBoundingClientRect();
  var x = d.left - r.left + d.width / 2, y = d.top - r.top + d.height / 2, w = li.offsetWidth, h = li.offsetHeight;
  var left = pt.getAttribute("data-side") === "left" ? x + 18 : x - 18 - w;
  if (left < 0) left = x + 18;
  if (left + w > r.width) left = Math.max(0, x - 18 - w);
  li.style.left = left + "px";
  li.style.top = Math.min(Math.max(0, y - h / 2), Math.max(0, r.height - h)) + "px";
}
function mapShow(m, pt, pin) {
  if (m.open && m.open !== pt) mapHide(m);
  mapPlace(m, pt);
  pt.setAttribute("aria-expanded", "true");
  m.open = pt;
  m.pinned = !!pin;
}
function mapHide(m) {
  if (!m.open) return;
  var li = doc.getElementById(m.open.getAttribute("aria-controls"));
  if (li) li.hidden = true;
  m.open.setAttribute("aria-expanded", "false");
  m.open = null;
  m.pinned = false;
}
function mapToggle(m, pt) { if (m.open === pt && m.pinned) mapHide(m); else mapShow(m, pt, true); }
function initMaps() {
  each(doc.querySelectorAll("figure.pk-map"), function (fig) {
    var list = fig.querySelector(".pk-map-list");
    if (!list || fig.classList.contains("pk-map-on")) return;
    var m = { fig: fig, list: list, open: null, pinned: false };
    each(list.children, function (li) { li.hidden = true; });
    fig.classList.add("pk-map-on");
    each(fig.querySelectorAll(".pk-map-pt[data-pk-place]"), function (pt) {
      pt.addEventListener("mouseenter", function () { if (!m.pinned) mapShow(m, pt, false); });
      pt.addEventListener("mouseleave", function () { if (!m.pinned && m.open === pt) mapHide(m); });
      pt.addEventListener("click", function () { mapToggle(m, pt); });
      pt.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); mapToggle(m, pt); }
      });
    });
    maps.push(m);
  });
  if (!maps.length) return;
  doc.addEventListener("click", function (e) {
    var t = e.target.closest ? e.target : null, a = t && t.closest('a[href^="#"], a[data-pk-href]'), to = null;
    if (a) try { to = doc.getElementById(decodeURIComponent(linkTarget(a).slice(1))); } catch (x) {}
    maps.forEach(function (m) {
      /* A click elsewhere closes the open detail, but not the click on a link
       * that has just opened one (inside a viewer's frame the kit follows the
       * link before this runs). */
      if (m.open && !(t && t.closest(".pk-map-pt, .pk-map-list")) && !(to && m.list.contains(to))) mapHide(m);
    });
  });
  doc.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    maps.forEach(function (m) { var pt = m.open; if (pt) { mapHide(m); try { pt.focus(); } catch (x) {} } });
  });
  addEventListener("resize", function () { maps.forEach(function (m) { if (m.open) mapPlace(m, m.open); }); });
}
/* A link into a place's detail opens it, pinned. */
function openMapHolding(n) {
  var li = n && n.closest ? n.closest(".pk-map-list > li") : null;
  if (!li) return;
  maps.forEach(function (m) {
    if (!m.list.contains(li)) return;
    var pt = m.fig.querySelector('.pk-map-pt[aria-controls="' + li.id + '"]');
    if (pt) mapShow(m, pt, true);
  });
}
on("built", initMaps);
on("open", openMapHolding);
on("print", function () { maps.forEach(function (m) { each(m.list.children, function (li) { li.hidden = false; }); }); });
on("unprint", function () {
  maps.forEach(function (m) { each(m.list.children, function (li) { li.hidden = !(m.open && m.open.getAttribute("aria-controls") === li.id); }); });
});
/* pk:end map */

/* pk:feature filter-table */
/* ── 15. Choose the rows of a table by what they hold ─────────────────────
 * A div.pk-ft (pagekit.filter_table) says in data-pk-ft which fields its rows
 * can be filtered by, each with the values found in it, and each row says in
 * data-pk-v which of those it has, by their places: "0|2 5" is the first value
 * of the first field and two values of the second. The controls are made here,
 * so a page without scripting shows no control that does nothing. A row shows
 * when it has every value chosen and the words searched for. A link marked
 * data-pk-pick (a count in a crosstab) puts its own values in place of
 * whatever was chosen, then lands on the table as any link does. A search
 * result or a link into a row not shown, and the find shortcut, clear the
 * filters. Headings sort as a long table's do, blank and unknown cells last. Names and
 * values are only ever written as text. */
var ftTables = [];
var FT_ORDER = window.Intl && Intl.Collator ? new Intl.Collator("en-NZ", { numeric: true, sensitivity: "base" }) : null;
function ftFold(s) { return String(s).normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/\s+/g, " ").trim(); }
function ftFill(text, fields) {
  return text.replace(/\{(\w+)\}/g, function (all, k) { return fields.hasOwnProperty(k) ? fields[k].toLocaleString("en-NZ") : all; });
}
function ftShow(f) {
  var q = ftFold(f.box.value), shown = 0;
  f.rows.forEach(function (r) {
    var hit = (!q || r.words.indexOf(q) >= 0) && f.keys.every(function (k, i) { return k.pick < 0 || r.has[i].indexOf(k.pick) >= 0; });
    r.tr.classList.toggle("pk-filtered", !hit);
    if (hit) shown++;
  });
  var said = [ftFill(shown === f.rows.length ? f.words.rows_all : f.words.rows_some, { n: f.rows.length, shown: shown })];
  f.keys.forEach(function (k) {
    if (k.sel) k.sel.value = k.pick < 0 ? "" : String(k.pick);
    else if (k.pick >= 0) said.push(k.label + ": " + k.values[k.pick]);
  });
  f.count.textContent = said.join(" · ");
  rebuildAll();
}
function ftClear(f) {
  f.box.value = "";
  f.keys.forEach(function (k) { k.pick = -1; });
  ftShow(f);
}
function ftSet(f) { return !!f.box.value || f.keys.some(function (k) { return k.pick >= 0; }); }
function ftControl(bar, name, control) {
  var label = el("label", "pk-ft-ctl");
  label.appendChild(el("span")).textContent = name;
  label.appendChild(control);
  bar.appendChild(label);
}
/* The places of cells in order: numbers by the rank the page gives each, then
 * words, and cells with nothing in them or nothing known last either way. */
function ftOrder(cells, down) {
  return cells.map(function (c, i) { return i; }).sort(function (i, j) {
    var a = cells[i], b = cells[j], d;
    if (a.none || b.none) return a.none - b.none || i - j;
    if (a.rank !== null && b.rank !== null) d = a.rank - b.rank;
    else if (a.rank !== null || b.rank !== null) d = a.rank !== null ? -1 : 1;
    else d = FT_ORDER ? FT_ORDER.compare(a.text, b.text) : a.text < b.text ? -1 : a.text > b.text ? 1 : 0;
    return (down ? -d : d) || i - j;
  });
}
function ftSort(f, col) {
  f.dir = f.col === col ? (f.dir + 1) % 3 : 1;
  f.col = col;
  var order = f.rows;
  if (f.dir) order = ftOrder(f.rows.map(function (r) {
    var c = r.tr.cells[col], n = c.getAttribute("data-pk-rank");
    return { none: !!c.querySelector(".pk-ft-unk, .pk-ft-blank"), rank: n === null ? null : Number(n), text: cellText(c) };
  }), f.dir === 2).map(function (i) { return f.rows[i]; });
  order.forEach(function (r) { f.body.appendChild(r.tr); });
  f.heads.forEach(function (th, i) { th.setAttribute("aria-sort", i === col && f.dir ? (f.dir === 1 ? "ascending" : "descending") : "none"); });
  rebuildAll();
}
function initFilterTables() {
  each(doc.querySelectorAll(".pk-ft[data-pk-ft]"), function (box) {
    var t = box.querySelector("table"), data = JSON.parse(box.getAttribute("data-pk-ft"));
    if (!t || !t.tHead || box.querySelector(".pk-ft-bar")) return;
    var f = { el: box, body: t.tBodies[0], words: data.words, col: -1, dir: 0, heads: [].slice.call(t.tHead.rows[0].cells),
      keys: data.keys.map(function (k) { return { key: k.key, label: k.label, values: k.values, ids: k.ids || k.values, counts: k.counts, pick: -1 }; }) };
    f.rows = [].map.call(f.body.rows, function (tr) {
      return { tr: tr, words: ftFold([].map.call(tr.cells, cellText).join(" ")),
        has: (tr.getAttribute("data-pk-v") || "").split("|").map(function (v) { return v.split(" ").map(Number); }) };
    });
    var bar = el("div", "pk-ft-bar"), clear = el("button", "pk-btn");
    f.box = el("input");
    f.box.type = "search";
    f.box.addEventListener("input", function () { ftShow(f); });
    ftControl(bar, f.words.search, f.box);
    f.keys.forEach(function (k) {
      if (!k.counts) return;
      k.sel = el("select");
      k.sel.appendChild(new Option(f.words.any, ""));
      k.values.forEach(function (v, i) { k.sel.appendChild(new Option(v + " (" + k.counts[i].toLocaleString("en-NZ") + ")", String(i))); });
      k.sel.addEventListener("change", function () { k.pick = k.sel.value === "" ? -1 : Number(k.sel.value); ftShow(f); });
      ftControl(bar, k.label, k.sel);
    });
    clear.type = "button";
    clear.textContent = f.words.clear;
    clear.addEventListener("click", function () { ftClear(f); });
    bar.appendChild(clear);
    f.count = el("p", "pk-ft-count");
    f.count.setAttribute("role", "status");
    box.insertBefore(f.count, box.firstChild);
    box.insertBefore(bar, f.count);
    f.heads.forEach(function (th, i) {
      var b = el("button", "pk-sortbtn"), mark = el("span", "pk-sortmark");
      b.type = "button";
      mark.setAttribute("aria-hidden", "true");
      while (th.firstChild) b.appendChild(th.firstChild);
      b.appendChild(mark);
      th.appendChild(b);
      th.setAttribute("data-pk-col", String(i));
      th.setAttribute("aria-sort", "none");
      b.addEventListener("click", function () { ftSort(f, i); });
    });
    ftTables.push(f);
    ftShow(f);
  });
}
function ftPick(e) {
  if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  var a = e.target && e.target.closest ? e.target.closest("a[data-pk-pick]") : null;
  if (!a) return;
  ftTables.forEach(function (f) {
    if (f.el !== targetOf(linkTarget(a))) return;
    var picks = JSON.parse(a.getAttribute("data-pk-pick")), found = f.keys.map(function (k) {
      var mine = picks.filter(function (p) { return p[0] === k.key; })[0];
      return mine ? k.ids.indexOf(mine[1]) : -1;
    });
    if (found.filter(function (n) { return n >= 0; }).length !== picks.length) return;
    f.box.value = "";
    f.keys.forEach(function (k, i) { k.pick = found[i]; });
    ftShow(f);
  });
}
on("start", initFilterTables);
on("built", function () {
  doc.addEventListener("click", ftPick);
  /* In a viewer's frame a link has no address of its own, and Enter on one
   * makes no click. */
  doc.addEventListener("keydown", function (e) { if (e.key === "Enter" && e.target.hasAttribute && e.target.hasAttribute("data-pk-href")) ftPick(e); });
});
on("open", function (t) {
  if (!t || !t.closest || !t.closest(".pk-ft tr.pk-filtered")) return;
  ftTables.forEach(function (f) { if (f.el.contains(t)) ftClear(f); });
});
on("find", function () { ftTables.forEach(function (f) { if (ftSet(f)) ftClear(f); }); });
/* pk:end filter-table */

/* pk:feature flow-diagram */
/* ── 16. Follow a flow through its diagram ────────────────────────────────
 * A figure.pk-ch-flow (pagekit.flow_diagram) holds the drawing, its key, a table
 * of its paths and, as JSON, what each flow's line in a list says. The drawing
 * comes hidden from a screen reader with nothing in it to press. Here its boxes
 * and ribbons become buttons (one tab stop, arrow keys between them) that say
 * what they are when pointed at, and the key's states become buttons too. Any of
 * them, selected, picks its flows out from end to end and lists them under the
 * drawing. Flows are known by their places: data-pk-f="0 3" is the first and the
 * fourth. Every value is only ever written as text. */
var flCount = 0;
function flInit(fig) {
  var src = fig.querySelector(".pk-fl-data"), svg = fig.querySelector(".pk-fl-svg");
  if (!src || !svg || fig.querySelector(".pk-fl-panel")) return;
  var D = JSON.parse(src.textContent), W = D.words, cur = null, keys = [];
  var all = function (q) { return [].slice.call(svg.querySelectorAll(q)); };
  var items = all(".pk-fl-n").concat(all(".pk-fl-r")), bands = all(".pk-fl-b");
  function put(tag, cls, text, into) { var n = el(tag, cls); if (text !== undefined) n.textContent = text; if (into) into.appendChild(n); return n; }
  function digits(n) { return n.toLocaleString("en-NZ"); }
  function many(n) { return (n === 1 ? W.flow : W.flows).replace("{n}", digits(n)); }
  function ids(e) { return e.getAttribute("data-pk-f").split(" ").map(Number); }
  function states(list) {
    return D.states.map(function (name, s) {
      var n = list.filter(function (i) { return D.flows[i].s === s; }).length;
      return n ? name + ": " + digits(n) : "";
    }).filter(Boolean).join("; ");
  }
  /* Whose flows these are, the first few by name. */
  function whose(list, most) {
    var found = [];
    list.forEach(function (i) { [].concat(D.flows[i].n).forEach(function (n) { if (n && found.indexOf(n) < 0) found.push(n); }); });
    found.sort();
    return found.length > most ? found.slice(0, most).concat(W.more.replace("{n}", digits(found.length - most))) : found;
  }

  var hover = put("div", "pk-fl-tip"), panel = put("div", "pk-fl-panel"), head = put("div", "pk-fl-phead", "", panel);
  var title = put("p", "", W.hint, head), clear = put("button", "pk-btn", W.clear, head), body = put("div", "pk-tablewrap", undefined, panel);
  hover.hidden = clear.hidden = true;
  hover.setAttribute("aria-hidden", "true");
  title.setAttribute("role", "status");
  clear.type = "button";
  var how = put("p", "pk-sr", W.keys), box = svg.parentNode;
  do { how.id = "pk-fl-keys-" + (++flCount); } while (doc.getElementById(how.id));
  box.parentNode.insertBefore(how, box);
  box.parentNode.insertBefore(panel, box.nextSibling);
  fig.appendChild(hover);

  function tell(e, x, y) {
    var list = ids(e);
    hover.textContent = "";
    put("p", "pk-fl-tipname", e.getAttribute("data-pk-name") + ": " + many(list.length), hover);
    if (list.length === 1) {
      var dl = put("dl", "", undefined, hover);
      D.columns.forEach(function (name, i) {
        var v = [].concat(D.flows[list[0]].c[i]);
        put("dt", "", name, dl);
        put("dd", "", v.slice(0, 3).concat(v.length > 3 ? W.more.replace("{n}", digits(v.length - 3)) : []).join("; "), dl);
      });
    } else {
      if (D.states.length) put("p", "", states(list), hover);
      var ul = put("ul", "", undefined, hover);
      whose(list, 6).forEach(function (n) { put("li", "", n, ul); });
      put("p", "", W.select, hover);
    }
    move(x, y);
  }
  function move(x, y) {
    hover.hidden = false;
    var r = fig.getBoundingClientRect(), left = x - r.left + 16, top = y - r.top + 16;
    if (left + hover.offsetWidth > r.width) left = Math.max(0, x - r.left - hover.offsetWidth - 16);
    if (y + 16 + hover.offsetHeight > innerHeight) top = y - r.top - hover.offsetHeight - 16;
    hover.style.left = left + "px";
    hover.style.top = top + "px";
  }
  function hide() { hover.hidden = true; }

  function select(list, name, who) {
    var on = {};
    hide();
    if (cur === who) who = null;
    cur = who;
    (who ? list : []).forEach(function (i) { on[i] = true; });
    svg.classList.toggle("pk-fl-sel", !!who);
    bands.forEach(function (b) { b.classList.toggle("pk-fl-on", !!on[b.getAttribute("data-pk-f")]); });
    items.forEach(function (e) {
      e.classList.toggle("pk-fl-dim", !!who && !ids(e).some(function (i) { return on[i]; }));
      e.setAttribute("aria-pressed", String(e === who));
    });
    keys.forEach(function (k) { k.setAttribute("aria-pressed", String(k === who)); });
    title.textContent = who ? name + ": " + many(list.length) : W.hint;
    clear.hidden = !who;
    body.textContent = "";
    if (!who) return;
    var t = put("table", "", undefined, body), tr = t.createTHead().insertRow(-1), rows = put("tbody", "", undefined, t);
    /* A column of sentences is given the room to be read as sentences. */
    var room = D.columns.map(function (c, k) {
      var most = Math.max.apply(null, list.map(function (i) { var v = [].concat(D.flows[i].c[k]); return v.length > 3 ? 0 : v.join("; ").length; }));
      return most > 80 ? "pk-fl-long" : most > 20 ? "pk-fl-mid" : "";
    });
    D.columns.forEach(function (c) { put("th", "", c, tr).scope = "col"; });
    list.forEach(function (i) {
      var line = rows.insertRow(-1);
      D.flows[i].c.forEach(function (v, k) {
        var td = line.insertCell(-1), d;
        td.className = room[k];
        v = [].concat(v);
        if (v.length > 3) {
          d = put("details", "", undefined, td);
          put("summary", "", W.listed.replace("{n}", digits(v.length)), d);
          put("div", "", v.join("; "), d);
        } else td.textContent = v.join("; ");
      });
    });
  }
  function pick(e) { select(ids(e), e.getAttribute("data-pk-name"), e); }
  function stop(e) { items.forEach(function (x) { x.setAttribute("tabindex", x === e ? "0" : "-1"); }); }
  function reach(i) { var e = items[(i + items.length) % items.length]; stop(e); e.focus(); }

  svg.removeAttribute("aria-hidden");
  svg.setAttribute("role", "group");
  svg.setAttribute("aria-describedby", how.id);
  var by = fig.getAttribute("aria-labelledby"), cap = fig.querySelector("figcaption");
  if (by) svg.setAttribute("aria-labelledby", by); else if (cap) svg.setAttribute("aria-label", cap.textContent);
  svg.querySelector(".pk-fl-heads").setAttribute("aria-hidden", "true");
  items.forEach(function (e, i) {
    var list = ids(e);
    e.setAttribute("role", "button");
    e.setAttribute("aria-pressed", "false");
    e.setAttribute("aria-label", [e.getAttribute("data-pk-name") + ": " + many(list.length), states(list), whose(list, 6).join("; ")].filter(Boolean).join(". "));
    e.addEventListener("pointermove", function (v) { if (v.pointerType !== "mouse") return; if (hover.hidden || hover.pkFor !== e) { hover.pkFor = e; tell(e, v.clientX, v.clientY); } else move(v.clientX, v.clientY); });
    e.addEventListener("pointerleave", hide);
    e.addEventListener("focus", function () {
      stop(e);
      if (!e.matches(":focus-visible")) return;
      var r = e.getBoundingClientRect();
      hover.pkFor = e;
      tell(e, r.left + Math.min(r.width, 60), r.top + Math.min(r.height, 30));
    });
    e.addEventListener("blur", hide);
    e.addEventListener("click", function () { pick(e); });
    e.addEventListener("keydown", function (v) {
      var k = v.key, to = k === "ArrowRight" || k === "ArrowDown" ? i + 1 : k === "ArrowLeft" || k === "ArrowUp" ? i - 1 : k === "Home" ? 0 : k === "End" ? items.length - 1 : null;
      if (v.metaKey || v.ctrlKey || v.altKey) return;
      if (to !== null) reach(to);
      else if (k === "Enter" || k === " ") pick(e);
      else if (k === "Escape") { hide(); if (cur) select([], "", cur); }
      else return;
      v.preventDefault();
    });
  });
  stop(items[0]);
  each(fig.querySelectorAll(".pk-fl-key > [data-pk-state]"), function (li) {
    var b = el("button", "pk-fl-state"), s = Number(li.getAttribute("data-pk-state")), list = [];
    D.flows.forEach(function (f, i) { if (f.s === s) list.push(i); });
    b.type = "button";
    b.setAttribute("aria-pressed", "false");
    while (li.firstChild) b.appendChild(li.firstChild);
    li.appendChild(b);
    b.disabled = !list.length;
    b.addEventListener("click", function () { select(list, D.states[s], b); });
    keys.push(b);
  });
  clear.addEventListener("click", function () { var was = cur; select([], "", cur); if (was) was.focus(); });
  svg.addEventListener("click", function (v) { if (v.target === svg && cur) select([], "", cur); });
}
on("start", function () { each(doc.querySelectorAll(".pk-ch-flow"), flInit); });
/* pk:end flow-diagram */

/* pk:feature estate-map */
/* ── 14. An estate map: what runs where, layer by layer ───────────────────
 * pagekit.estatemap writes a <figure class="pk-estate"> holding the model as
 * JSON and the same boxes as nested lists. Here the lists make way for an
 * interactive diagram: a column of controls, the grid (one column per place,
 * grouped under its geography; one row per layer, the model's last layer at
 * the top) and a side panel for a box's detail, a flow's steps or the
 * sources. Each figure keeps its own state object (E below), as maps do.
 *
 * Rows, cells, environment sections, boxes and geographies each fold. A flow
 * is shown in three steps: open what it passes through, mark the box that
 * stands for each step on screen, then hand the marked steps to a view;
 * "overlay" draws lines and numbered dots over the grid. Only the first
 * estate map on a page writes its view into the address (s, f and n). The
 * same figure class, holding script.pk-es-data instead, is the page of
 * flows drawn as sequences (below), which reuses the map's parts. */
var estates = [];
var EM_SVG = "http://www.w3.org/2000/svg";
var EM_EVIDENCE = { unknown: 0, inferred: 1, records: 2, measured: 3 };
var EM_SEV = ["none", "ok", "unknown", "amber", "ext", "red"];
/* Every table keyed by something the model or the address says has no
 * prototype, so a name such as "constructor" is only ever a key; emOf reads
 * a table that came as plain JSON, its own keys only. */
function emDict(from) {
  var d = Object.create(null);
  if (from) Object.keys(from).forEach(function (k) { d[k] = from[k]; });
  return d;
}
function emOf(table, key) { return table && Object.prototype.hasOwnProperty.call(table, key) ? table[key] : undefined; }

/* Icons drawn on one square viewBox, stroked in the text's colour. */
var EM_ICONS = {
  place: '<path d="M2 10l10-6.5L22 10"/><path d="M4 9v11.5h16V9"/><path d="M9.5 20.5v-6h5v6"/>',
  cloud: '<path d="M7.2 19h9.9a4.2 4.2 0 0 0 .5-8.4 5.8 5.8 0 0 0-11.1 1.5A3.5 3.5 0 0 0 7.2 19z"/>',
  saas: '<rect x="2.5" y="4" width="19" height="16" rx="2.2"/><path d="M2.5 8.6h19"/><circle cx="5.6" cy="6.3" r=".5"/><circle cx="8" cy="6.3" r=".5"/>',
  server: '<rect x="4" y="2.8" width="16" height="5.4" rx="1.2"/><rect x="4" y="9.4" width="16" height="5.4" rx="1.2"/><rect x="4" y="16" width="16" height="5.4" rx="1.2"/><path d="M7.2 5.5h2.6M7.2 12.1h2.6M7.2 18.7h2.6"/>',
  storage: '<ellipse cx="12" cy="5.6" rx="7.6" ry="2.6"/><ellipse cx="12" cy="12" rx="7.6" ry="2.6"/><ellipse cx="12" cy="18.4" rx="7.6" ry="2.6"/>',
  db: '<ellipse cx="12" cy="5.4" rx="7.4" ry="2.7"/><path d="M4.6 5.4v13.2M19.4 5.4v13.2"/><path d="M4.6 18.6a7.4 2.7 0 0 0 14.8 0"/>',
  net: '<rect x="2.4" y="8.2" width="19.2" height="7.6" rx="1.6"/><path d="M5.8 12h1.4M9.2 12h1.4M12.6 12h1.4M16 12h1.4"/>',
  fw: '<rect x="3" y="4" width="18" height="16" rx=".8"/><path d="M3 9.4h18M3 14.6h18M9.5 4v5.4M15 4v5.4M12 9.4v5.2M6.5 14.6V20M17.5 14.6V20"/>',
  virt: '<rect x="7.4" y="2.8" width="13.8" height="10.2" rx="1.2"/><rect x="2.8" y="11" width="13.8" height="10.2" rx="1.2"/>',
  vm: '<rect x="3" y="3" width="18" height="18" rx="2.4"/><rect x="8.2" y="8.2" width="7.6" height="7.6" rx=".8"/>',
  cluster: '<circle cx="7.4" cy="7.4" r="3.2"/><circle cx="16.6" cy="7.4" r="3.2"/><circle cx="7.4" cy="16.6" r="3.2"/><circle cx="16.6" cy="16.6" r="3.2"/>',
  container: '<path d="M3 7.6l9-4.2 9 4.2v8.8l-9 4.2-9-4.2z"/><path d="M3 7.6l9 4.2 9-4.2M12 11.8v8.8"/>',
  app: '<rect x="3" y="3" width="18" height="18" rx="3.2"/><path d="M9.6 9l-3 3 3 3M14.4 9l3 3-3 3"/>',
  people: '<circle cx="12" cy="7.8" r="3.6"/><path d="M4.8 20.4c.9-4 3.7-6.2 7.2-6.2s6.3 2.2 7.2 6.2"/>',
  id: '<circle cx="7.6" cy="12" r="4.2"/><path d="M11.8 12h9.4M18 12v3.2M21.2 12v2.4"/>',
  pipe: '<path d="M3 8.2h15.4l-3.2-3.2M21 15.8H5.6l3.2 3.2"/>',
  mon: '<path d="M3.6 17.2a8.4 8.4 0 0 1 16.8 0"/><path d="M12 17.2l4.4-5.4"/><path d="M3 20.4h18"/>',
  mail: '<rect x="2.6" y="5.2" width="18.8" height="13.6" rx="1.2"/><path d="M2.8 6.4l9.2 6.8 9.2-6.8"/>',
  group: '<path d="M2.8 6.2h6.6l2.2 2.4h9.6v10.8H2.8z"/>',
  ns: '<rect x="3" y="3" width="18" height="18" rx="2.4" stroke-dasharray="3.4 2.6"/><rect x="8.4" y="8.4" width="7.2" height="7.2" rx="1"/>',
  engine: '<rect x="3" y="3" width="18" height="18" rx="1.8"/><path d="M3 9h18M3 15h18M9.4 3v18"/>'
};
EM_ICONS.site = EM_ICONS.place;
EM_ICONS.host = EM_ICONS.server;

/* ── building elements ── */
/* A drawing made here keeps its own size whatever the page says of its
 * drawings (.pk-svg): the size it is given, or the one its rule sets. */
function emMk(tag, cls, attrs, kids) {
  var svg = tag.charAt(0) === "@", n = svg ? doc.createElementNS(EM_SVG, tag.slice(1)) : doc.createElement(tag);
  if (tag === "@svg") {
    cls = cls ? "pk-svg " + cls : "pk-svg";
    ["width", "height"].forEach(function (k) { if (attrs && attrs[k]) n.style.setProperty("--pk-svg-" + k.charAt(0), attrs[k] + "px"); });
  }
  if (cls) n.setAttribute("class", cls);
  for (var k in attrs || {}) {
    var val = attrs[k];
    if (val === null || val === undefined || val === false) continue;
    if (k === "text") n.textContent = String(val);
    else if (k.slice(0, 2) === "--") n.style.setProperty(k, val);
    else n.setAttribute(k, val === true ? "" : String(val));
  }
  return emAdd(n, kids);
}
function emAdd(n, kids) {
  (kids || []).forEach(function (k) {
    if (k === null || k === undefined || k === false || k === "") return;
    if (Array.isArray(k)) emAdd(n, k);
    else n.appendChild(k.nodeType ? k : doc.createTextNode(String(k)));
  });
  return n;
}
function emBtn(cls, attrs, kids) { attrs = attrs || {}; attrs.type = "button"; return emMk("button", cls, attrs, kids); }
function emTF(b) { return b ? "true" : "false"; }
function emChev() { return emMk("span", "pk-em-chev", { "aria-hidden": "true" }); }
function emIcon(name) {
  var s = emMk("@svg", null, { viewBox: "0 0 24 24", "aria-hidden": "true", focusable: "false" });
  // An icon the kit has no drawing for falls back to a group's, and says so.
  s.setAttribute("data-icon", emOf(EM_ICONS, name) ? name : "group");
  s.innerHTML = emOf(EM_ICONS, name) || EM_ICONS.group;
  return s;
}
function emWord(E, k) { return E.T[k] || ""; }
function emQ(E, k) { return E.shell.querySelector('[data-em="' + k + '"]'); }
function emAria(b, k, on) { if (b) b.setAttribute("aria-" + k, emTF(on)); }
function emPress(b, on) { emAria(b, "pressed", on); }
function emOn(t, type, fn, opts) { if (t) t.addEventListener(type, fn, opts || false); }
function emLegendDim(E, k, on) {
  var b = emQ(E, k), next = b && b.nextElementSibling;
  if (next && next.classList.contains("pk-em-legend")) next.classList.toggle("pk-em-dim", !on);
}
function emPlace(g, e, row, col) { e.style.gridRow = String(row); e.style.gridColumn = col; g.appendChild(e); }

/* ── the model, indexed ── */
function emKids(n) { return n.children || []; }
function emIndex(E) {
  var stack = E.D.places.map(function (p) { return [p, null]; });
  while (stack.length) {
    var top = stack.pop(), n = top[0];
    E.byId[n.id] = n;
    if (top[1]) E.parent[n.id] = top[1];
    emKids(n).forEach(function (kid) { stack.push([kid, n.id]); });
  }
}
function emModel(fig, D) {
  ["states", "layers", "envs", "flows", "places", "geos", "hosts"].forEach(function (k) { D[k] = D[k] || []; });
  D.software = emDict(D.software);
  var E = { fig: fig, D: D, T: D.text || {}, TH: D.thresholds || {}, first: !estates.length,
    ident: fig.id || "pk-estate-" + (estates.length + 1), order: D.states.map(function (s) { return s.id; }),
    byId: emDict(), parent: emDict(), layers: emDict(), envs: emDict(), flows: emDict(), places: emDict(), alt: emDict(), prov: emDict(D.provenance), answers: emDict(D.support_answers),
    log: D.changes || [], meters: [], popFrom: null, regroup: [], modes: [], modeName: emDict(), arriving: true, seqHref: esLinkBase(fig, "data-em-seq") };
  E.cut = emCutoffs(E.TH);
  D.layers.forEach(function (l) { E.layers[l.id] = l; });
  D.envs.forEach(function (x, i) {
    E.envs[x.id] = x;
    /* The same rule as _TOKEN in estatemap.py: the name of a token, never a value. */
    x.colour = /^[a-z][a-z0-9-]*$/.test(x.c || "") ? "var(--" + x.c + ")" : "var(--em-c" + (1 + i % 6) + ")";
  });
  D.flows.forEach(function (f) { E.flows[f.id] = f; });
  D.places.forEach(function (p) { E.places[p.id] = p; });
  emIndex(E);
  for (var id in E.byId) {
    var to = E.byId[id].alt;
    if (to && E.byId[to]) { E.alt[id] = to; if (!E.alt[to]) E.alt[to] = id; }
  }
  emGroupSetup(E);
  E.v = { at: E.order[0] || "", marks: true, owners: false, wires: false, mode: E.modes[0] || null,
    rows: emDict(), envs: emDict(), geoFold: emDict(), open: emDict(), query: "", flow: null, view: "overlay", sub: emDict(),
    pane: null, rail: true, full: fig.getAttribute("data-pk-fill") === "on", touched: false };
  return E;
}

/* ── another way to group a layer's boxes ── */
function emGroupSetup(E) {
  for (var id in E.byId) {
    var n = E.byId[id];
    if (!n.groupings) continue;
    n.listed = emKids(n).slice();
    E.regroup.push(n);
    for (var k in n.groupings) if (E.modes.indexOf(k) === -1) { E.modes.push(k); E.modeName[k] = n.groupings[k].label || k; }
  }
}
function emApplyGrouping(E) {
  E.regroup.forEach(function (n) {
    var spec = E.v.mode ? emOf(n.groupings, E.v.mode) : null, pool = emDict(), placed = emDict(), out = [];
    n.listed.forEach(function (kid) { pool[kid.id] = kid; E.parent[kid.id] = n.id; });
    if (spec) (spec.groups || []).forEach(function (g) {
      var members = [];
      (g.members || []).forEach(function (m) { if (pool[m]) members.push(pool[m]); });
      if (!members.length) return;
      var gid = n.id + "/" + E.v.mode + "/" + g.id;
      var made = E.byId[gid] || (E.byId[gid] = { id: gid, icon: "group", kindLabel: E.T.groupKind, made: true });
      made.label = g.label;
      made.role = spec.note || "";
      made.children = members;
      E.parent[gid] = n.id;
      members.forEach(function (m) { placed[m.id] = true; E.parent[m.id] = gid; });
      out.push(made);
    });
    n.listed.forEach(function (kid) { if (!placed[kid.id]) out.push(kid); });
    n.children = out;
  });
}

/* ── points in time ── */
function emLives(n, sid) { return !n.in || n.in.indexOf(sid) !== -1; }
/* How a box differs at the point in time shown: gone; or new, changed or
 * leaving, of which more than one can hold. */
function emGone(E, n) {
  var i = E.order.indexOf(E.v.at);
  return !emLives(n, E.v.at) && i > 0 && emLives(n, E.order[i - 1]);
}
function emDeltas(E, n) {
  var i = E.order.indexOf(E.v.at), out = [];
  if (!emLives(n, E.v.at)) return emGone(E, n) ? ["gone"] : out;
  if (i > 0 && !emLives(n, E.order[i - 1])) out.push("new");
  if (emOf(n.chg, E.v.at)) out.push("chg");
  if (i + 1 < E.order.length && !emLives(n, E.order[i + 1])) out.push("go");
  return out;
}
function emVisible(E, n) { return emLives(n, E.v.at) || (E.v.marks && emGone(E, n)); }

/* ── support dates, compared as times at midnight UTC ── */
/* A date written YYYY, YYYY-MM or YYYY-MM-DD, a missing part being the first;
 * null for anything else (day() in estatecheck.py reads the same). */
function emDayNum(s) {
  var p = /^(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?$/.exec(String(s === undefined || s === null ? "" : s));
  if (!p || !+p[1]) return null;
  var m = p[2] === undefined ? 1 : +p[2], d = p[3] === undefined ? 1 : +p[3], t = new Date(0);
  t.setUTCFullYear(+p[1], m - 1, d);
  return t.getUTCMonth() === m - 1 && t.getUTCDate() === d ? t.getTime() : null;
}
function emCutoffs(TH) {
  var red;
  if (!TH.red || TH.red === "today") {
    var d = new Date();
    d.setMonth(d.getMonth() + (+TH.redWindowMonths || 0));
    red = Date.UTC(d.getFullYear(), d.getMonth(), d.getDate());
  } else red = emDayNum(TH.red);
  if (TH.amber) return { red: red, amber: emDayNum(TH.amber) };
  var later = new Date(red);
  later.setUTCFullYear(later.getUTCFullYear() + 2);
  return { red: red, amber: later.getTime() };
}
/* The end of ordinary support decides: eol (security fixes end), else eos
 * (full support ends). Ended by the red date is red, unless an extension held
 * (ext) runs past it. One that could be bought (extOffer) covers nothing.
 * pagekit.support_band answers the same for a caller's own table. */
function emSwBand(E, id) {
  var s = E.D.software[id], end = s ? emDayNum(s.eol || s.eos) : null;
  if (end === null) return "unknown";
  if (end > E.cut.red) return end < E.cut.amber ? "amber" : "ok";
  var held = emDayNum(s.ext);
  return held !== null && held > E.cut.red ? "ext" : "red";
}
/* Counted by band: a box's own software ("own"), what is inside it ("inside"),
 * or both. */
function emTally(E, n, part) {
  var t = { ok: 0, unknown: 0, amber: 0, ext: 0, red: 0, worst: 0 };
  function bump(band, k) { t[band] += k; var s = EM_SEV.indexOf(band); if (k && s > t.worst) t.worst = s; }
  if (part !== "inside") (n.sw || []).forEach(function (id) { bump(emSwBand(E, id), 1); });
  if (part !== "own") emKids(n).forEach(function (kid) {
    if (!emLives(kid, E.v.at)) return;
    var u = emTally(E, kid);
    EM_SEV.slice(1).forEach(function (band) { bump(band, u[band]); });
  });
  t.band = EM_SEV[t.worst];
  return t;
}
function emTallyWords(E, t) {
  var parts = [];
  ["red", "ext", "amber", "unknown", "ok"].forEach(function (band) { if (t[band]) parts.push(t[band] + " " + (E.TH[band + "Text"] || "")); });
  return parts.join("; ") || E.TH.noneText || "";
}
function emAlertDot(E, band) {
  if (!emAlert(band)) return null;
  var say = (E.TH.sectText || {})[band] || "";
  return emMk("span", "pk-em-dot pk-em-" + band, { role: "img", "aria-label": say, title: say });
}

/* ── finding ── */
function emHay(E, n) {
  var bits = ["label", "sub", "role", "kindLabel"].map(function (k) { return k === "sub" ? emSub(E, n) : n[k]; });
  (n.sw || []).forEach(function (id) { var s = E.D.software[id]; bits.push(s ? s.name + " " + (s.version || "") : id); });
  (n.facts || []).forEach(function (f) { bits.push(f[0], f[1]); });
  return bits.filter(Boolean).join(" ").toLowerCase();
}
/* A box's sub-line; a group made by regrouping names the members that exist
 * at the point in time shown, in the order the group lists them. */
function emSub(E, n) {
  if (!n.made) return n.sub;
  return n.children.filter(function (m) { return emLives(m, E.v.at); }).map(function (m) { return m.label; }).join(", ");
}
function emSearch(E, n) {
  var q = E.v.query, deep = false;
  emKids(n).forEach(function (kid) { deep = emSearch(E, kid) || deep; });
  n.hit = emHit(E, n, q, E.v.at);
  n.deep = deep;
  n.holds = deep || n.hit;
  return n.holds;
}
function emHit(E, n, q, sid) { return !!q && n.kind !== "layer" && n.kind !== "env" && emLives(n, sid) && emHay(E, n).indexOf(q) !== -1; }
/* How many boxes are marked; with none, the points in time that have one. */
function emSayFound(E) {
  var q = E.v.query, say = "", n = 0;
  if (q) {
    each(E.grid.querySelectorAll(".pk-em-match"), function (e) { if (!(E.byId[e.getAttribute("data-id")] || {}).made) n += 1; });
    say = emWord(E, "foundCount").replace("{n}", n);
    if (!n) {
      var at = E.D.states.filter(function (s) {
        if (s.id === E.v.at) return false;
        for (var id in E.byId) if (!E.byId[id].made && emHit(E, E.byId[id], q, s.id)) return true;
        return false;
      });
      say = emWord(E, "foundNone") + (at.length ? " " + emWord(E, "foundElsewhere").replace("{states}", esStates(E, at.map(function (s) { return s.id; }))) : "");
    }
  }
  emSay(emQ(E, "found"), q + "\n" + say, [say]);
}

/* ── what is open ── */
function emOpen(E, n) {
  var o = E.v.open;
  if (Object.prototype.hasOwnProperty.call(o, n.id)) return o[n.id];
  return n.kind === "layer" ? !!E.v.rows[n.layer] : n.kind === "env" ? !!E.v.envs[n.env] : false;
}
function emShowsInside(E, n) { return emOpen(E, n) || !!(E.v.query && n.deep); }
function emOpenAncestors(E, id) { for (var c = E.parent[id]; c; c = E.parent[c]) E.v.open[c] = true; }
function emLayerNodes(E, lid) {
  var out = [];
  for (var id in E.byId) if (E.byId[id].kind === "layer" && E.byId[id].layer === lid) out.push(E.byId[id]);
  return out;
}
function emLayerWords(E, ln) { return ln.heading || (E.layers[ln.layer] || {}).label || ln.layer; }

/* ── who runs it ── */
/* Who runs a box passes down to what is inside it, unless the entry is for
 * that box only. Who supports it never does: a box has its own answer, which
 * goes before who runs it, or none. */
function emOwner(E, n) { for (var c = n; c; c = E.byId[E.parent[c.id]]) if (c.run && (c === n || !c.run.only)) return c.run; return null; }
function emSupport(E, n) {
  var by = (n.sup && E.answers[n.sup]) || [];
  return n.sup ? { kind: by.length ? by[0].kind || "" : n.sup, by: by } : null;
}
function emRunClass(E, n, cls) {
  var s = emSupport(E, n), r = emRunWord(s ? s.kind : (emOwner(E, n) || {}).by);
  if (r) cls.push(r);
}
/* Only a word the page has a look for reaches a class name. */
function emRunWord(r) { return ["us", "supplier", "shared", "maker", "unknown", "none"].indexOf(r) === -1 ? "" : "pk-em-run-" + r; }
function emSupporter(s) { return (s.tier ? s.tier + ": " : "") + s.name; }
function emOwnerLine(E, n) {
  var s = emSupport(E, n);
  if (s) return emMk("span", "pk-em-runby " + emRunWord(s.kind),
    { text: s.by.length ? emSupporter(s.by[0]) + (s.by.length > 1 ? " +" + (s.by.length - 1) : "") : emOf(E.T.supportFirst, s.kind) || s.kind });
  if (!n.run) return null;
  return emMk("span", "pk-em-runby " + emRunWord(n.run.by), { text: n.run.who || emOf(E.T.runBy, n.run.by) || "" });
}

/* ── a box ── */
function emTagEls(E, n, deltas) {
  var out = [], T = E.T;
  function add(kind, word, title) { out.push(emMk("span", "pk-em-tag pk-em-t-" + kind, { title: title || null, text: word || "" })); }
  if (E.v.marks) deltas.forEach(function (d) {
    if (d === "new") add("new", T.tagNew);
    if (d === "chg") add("chg", T.tagChanged, emOf(n.chg, E.v.at));
    if (d === "go") add("go", T.tagLeaving);
    if (d === "gone") add("gone", T.tagGone);
  });
  if (n.off) add("off", T.tagOff);
  if (n.planned) add("plan", T.tagPlanned);
  var env = E.envs[n.envTag];
  if (env) out.push(emMk("span", "pk-em-tag pk-em-t-env", { "--c": env.colour, text: env.short || env.label }));
  return out;
}
/* A box's i takes the look of the box's own software: a filled disc (red), a
 * square (covered only by an extension held), a thick ring (amber), a thin or
 * a dashed one, so no two rest on colour alone. One of the first three inside
 * it adds a small arrow pointing down on the i's edge, with the look of the
 * worst of it, so the two never read as one. */
function emAlert(band) { return band === "red" || band === "ext" || band === "amber"; }
function emInMark(band) {
  if (!emAlert(band)) return null;
  return emMk("span", "pk-em-in pk-em-" + band, { "aria-hidden": "true" },
    [emMk("@svg", null, { viewBox: "0 0 10 10" }, [emMk("@path", null, { d: "M5 1.6V8M2.2 5.3L5 8.1L7.8 5.3" })])]);
}
function emMarkOf(E, n) {
  var own = emTally(E, n, "own"), inside = emTally(E, n, "inside"), say = [];
  if (own.worst || !inside.worst) say.push(emTallyWords(E, own));
  if (inside.worst) say.push(emWord(E, "inside") + ": " + emTallyWords(E, inside));
  return { cls: "pk-em-info" + (own.worst ? " pk-em-" + own.band : ""), any: own.worst || inside.worst,
    words: say.join(". "), kids: ["i", emInMark(inside.band)] };
}
function emInfo(E, n) {
  var m = emMarkOf(E, n);
  return emBtn(m.cls, { "data-k": "i:" + n.id, title: m.words, "aria-label": emWord(E, "detailFor") + " " + n.label }, m.kids);
}
function emBoxEl(E, n) {
  if (!emVisible(E, n)) return null;
  var kids = emKids(n).filter(function (k) { return emVisible(E, k); });
  if (n.made && !kids.length) return null;
  var deltas = emDeltas(E, n), open = kids.length > 0 && emShowsInside(E, n), cls = ["pk-em-node"];
  if (kids.length && !open) cls.push("pk-em-shut");
  deltas.forEach(function (d) { cls.push("pk-em-is-" + d); });
  if (n.minor) cls.push("pk-em-minor");
  if (n.logical) cls.push("pk-em-logical");
  emRunClass(E, n, cls);
  if (E.v.query) cls.push(n.hit ? "pk-em-match" : n.holds ? "pk-em-hasmatch" : "pk-em-nomatch");
  var live = kids.filter(function (k) { return emLives(k, E.v.at); }).length, sub = emSub(E, n);
  var name = emMk("span", "pk-em-t", null, [emTagEls(E, n, deltas), n.label,
    live > 1 && !n.logical ? emMk("span", "pk-em-cnt", { text: "×" + live }) : null]);
  var head = emMk("div", "pk-em-nh", null, [
    emBtn("pk-em-tog", { "data-k": "t:" + n.id, disabled: !kids.length, "aria-expanded": emTF(open),
      "aria-label": emWord(E, open ? "foldBox" : "openBox") + " " + n.label }, [emChev()]),
    emMk("span", "pk-em-ico", null, [emIcon(n.icon)]),
    emMk("span", "pk-em-txt", null, [name, sub ? emMk("span", "pk-em-s", { text: sub }) : null]),
    emInfo(E, n)]);
  var box = emMk("div", cls.join(" "), { "data-id": n.id }, [head, emOwnerLine(E, n)]);
  if (open) box.appendChild(emMk("div", "pk-em-kids", null, kids.map(function (k) { return emBoxEl(E, k); })));
  return box;
}

/* ── a cell: one place's boxes on one layer ── */
function emZoned(p) { return !!p.zones && p.zones.length > 1; }
function emFillZones(E, body, list, p) {
  var col = emDict(), piles = [], under = [];
  if (emZoned(p)) p.zones.forEach(function (z, i) { col[z.id] = i; });
  list.forEach(function (x) {
    var e = emBoxEl(E, x);
    if (!e) return;
    if (x.below) under.push(e);
    else if (x.zone in col) (piles[col[x.zone]] || (piles[col[x.zone]] = [])).push(e);
    else body.appendChild(e);
  });
  piles.forEach(function (els, i) { if (els) body.appendChild(emMk("div", "pk-em-zstack", { style: "grid-column:" + (i + 1) }, els)); });
  under.forEach(function (e) { body.appendChild(e); });
}
function emCount(E, n) {
  var c = 0;
  emKids(n).forEach(function (k) {
    if (k.kind === "env") c += emCount(E, k);
    else if (k.kind !== "layer" && emLives(k, E.v.at)) c += 1;
  });
  return c;
}
function emSectHead(E, n, open, words) {
  return emBtn("pk-em-sh", { "data-fold": n.id, "data-k": "f:" + n.id, "aria-expanded": emTF(open) },
    [emChev(), words, emAlertDot(E, emTally(E, n).band), emMk("span", "pk-em-n", { text: emCount(E, n) || "" })]);
}
function emEnvEl(E, x, p) {
  var kids = emKids(x).filter(function (k) { return emVisible(E, k); });
  if (!kids.length) return null;
  var env = E.envs[x.env] || { label: x.label || x.env, colour: "var(--em-c1)" }, zg = emZoned(p) ? " pk-em-zg" : "";
  var open = emOpen(E, x) || !!(E.v.query && x.holds), body = emMk("div", "pk-em-sb" + zg);
  if (open) emFillZones(E, body, kids, p);
  return emMk("section", "pk-em-env" + (open ? "" : " pk-em-folded") + zg, { "data-env": x.env, "--c": env.colour },
    [emSectHead(E, x, open, x.label || env.label), body]);
}
function emCellEl(E, ln, p, words) {
  var open = emOpen(E, ln) || !!(E.v.query && ln.holds), zg = emZoned(p) ? " pk-em-zg" : "", cls = ["pk-em-cell"];
  if (!open) cls.push("pk-em-folded");
  if (p.planned) cls.push("pk-em-planned");
  if (zg) cls.push("pk-em-zg");
  emRunClass(E, ln, cls);
  var body = emMk("div", "pk-em-sb" + zg);
  var cell = emMk("div", cls.join(" "), { "data-cell": ln.id }, [emSectHead(E, ln, open, words || emLayerWords(E, ln)), emOwnerLine(E, ln), body]);
  if (!open) return cell;
  var loose = [];
  emKids(ln).forEach(function (x) {
    if (!emVisible(E, x)) return;
    if (x.kind === "layer") { var inner = emCellEl(E, x, p); inner.classList.add("pk-em-sublayer"); body.appendChild(inner); }
    else if (x.kind === "env") { var sect = emEnvEl(E, x, p); if (sect) body.appendChild(sect); }
    else loose.push(x);
  });
  emFillZones(E, body, loose, p);
  if (!body.firstChild) body.appendChild(emMk("div", "pk-em-empty", { text: emWord(E, "nothingHere") }));
  return cell;
}
/* The line under a place's name: its short form where it has one (an empty
 * short means none), else its sub-line; the sub-line leads its detail. */
/* A place's ground boxes show when it is open, or when one of them is found. */
function emGroundOpen(E, p) { return emOpen(E, p) || emGroundFound(E, p); }
function emGroundFound(E, p) { return !!E.v.query && emKids(p).some(function (c) { return c.ground && c.holds; }); }
function emPlaceLine(p) { return Object.prototype.hasOwnProperty.call(p, "short") ? p.short : p.sub; }
function emPlaceEl(E, p) {
  var deltas = emDeltas(E, p), ground = emKids(p).filter(function (c) { return c.ground && emVisible(E, c); });
  var open = ground.length > 0 && emGroundOpen(E, p), cls = ["pk-em-place"];
  if (p.planned) cls.push("pk-em-planned");
  deltas.forEach(function (d) { cls.push("pk-em-is-" + d); });
  if (E.v.query && p.hit) cls.push("pk-em-match");
  emRunClass(E, p, cls);
  if (ground.length && !open) cls.push("pk-em-shut");
  var head = emMk("div", "pk-em-ph2", null, [
    ground.length ? emBtn("pk-em-tog", { "data-k": "t:" + p.id, "aria-expanded": emTF(open),
      "aria-label": emWord(E, open ? "foldBox" : "openBox") + " " + p.label }, [emChev()]) : null,
    emMk("span", "pk-em-ico", null, [emIcon(p.icon || "place")]),
    emMk("span", "pk-em-txt", null, [emMk("span", "pk-em-pt", null, [emTagEls(E, p, deltas), p.label]),
      emPlaceLine(p) ? emMk("span", "pk-em-s", { text: emPlaceLine(p) }) : null, emOwnerLine(E, p)]),
    emInfo(E, p)]);
  var card = emMk("div", cls.join(" "), { "data-id": p.id }, [head]);
  if (open) card.appendChild(emMk("div", "pk-em-kids", null, ground.map(function (c) { return emBoxEl(E, c); })));
  return card;
}

/* ── the grid: plan the columns, then the rows, then lay both out ── */
/* A place takes a column only at a point in time where one of its layers
 * shows a box (a gone box counts while changes are shown); otherwise it is
 * left out, and so is its share of its geography and host. */
function emHolds(E, n) {
  return emKids(n).some(function (k) {
    if (k.kind === "layer" || k.kind === "env" || k.made) return emHolds(E, k);
    return emVisible(E, k);
  });
}
function emPlaceShown(E, p) {
  return emVisible(E, p) && emKids(p).some(function (k) { return k.kind === "layer" && emHolds(E, k); });
}
/* A place marked band "top" (who uses the estate, say) takes no column: each
 * of its layers is a row of its own across the top of the grid. */
function emBand(p) { return p.band === "top"; }
function emColWide(E, p) {
  return emKids(p).some(function (c) {
    if (!emVisible(E, c)) return false;
    return c.ground ? emGroundOpen(E, p) : emOpen(E, c) || !!(E.v.query && c.holds);
  });
}
/* One track of a place's column. A folded place split into zones shares one
 * folded column's width and share of the spare room between its zones. */
function emTrack(wide, parts) {
  var least = wide ? (parts > 1 ? "--em-zone-w" : "--em-col-w") : "--em-col-min", lo = "var(" + least + ")", share = 1;
  if (parts > 1 && !wide) { lo = "calc(" + lo + " / " + parts + ")"; share = +(1 / parts).toFixed(4); }
  else if (wide && parts === 1) share = 1.5;
  return "minmax(" + lo + ", " + share + "fr)";
}
function emColumns(E) {
  var cols = [], spans = [], geoOf = emDict(), tracks = [], at = [], next = 2;
  E.D.geos.forEach(function (g) {
    var here = [];
    /* A place two geographies name is drawn once, in the first. */
    (g.places || []).forEach(function (id) {
      var p = E.places[id];
      if (p && !(id in geoOf) && !emBand(p) && emPlaceShown(E, p)) { geoOf[id] = g.id; here.push(p); }
    });
    if (!here.length) return;
    spans.push({ geo: g, first: cols.length, count: here.length });
    here.forEach(function (p) { cols.push(p); });
  });
  E.D.places.forEach(function (p) { if (!(p.id in geoOf) && !emBand(p) && emPlaceShown(E, p)) cols.push(p); });
  cols.forEach(function (p) {
    var parts = Math.max(1, (p.zones || []).length), wide = emColWide(E, p);
    at.push({ start: next, end: next + parts });
    for (var k = 0; k < parts; k += 1) tracks.push(emTrack(wide, parts));
    next += parts;
  });
  return { cols: cols, spans: spans, geoOf: geoOf, tracks: tracks, at: at };
}
function emCols(plan, i, n) { return plan.at[i].start + " / " + plan.at[i + (n || 1) - 1].end; }
function emLayerOf(E, p, lid) {
  var found = null;
  emKids(p).forEach(function (c) { if (!found && c.kind === "layer" && c.layer === lid && emVisible(E, c)) found = c; });
  return found;
}
function emRowLabel(E, lay, cells) {
  var anyOpen = false, total = 0, worst = 0;
  cells.forEach(function (ln) {
    if (!ln) return;
    if (emOpen(E, ln)) anyOpen = true;
    if (emLives(ln, E.v.at)) total += emCount(E, ln);
    worst = Math.max(worst, emTally(E, ln).worst);
  });
  return emBtn("pk-em-rowlab" + (anyOpen ? "" : " pk-em-folded"),
    { "data-row": lay.id, "data-k": "r:" + lay.id, "aria-expanded": emTF(anyOpen), title: lay.desc || null },
    [emMk("span", "pk-em-rl", null, [emChev(), emMk("span", "pk-em-rt", { text: lay.label }), emAlertDot(E, EM_SEV[worst])]),
      emMk("span", "pk-em-n", { text: String(total) })]);
}
/* Every row the grid draws, top to bottom, as { label, cells }; a row with no
 * label still gets a cover in the label column, so boxes scrolled sideways
 * pass under it. */
function emRowsOf(E, plan) {
  var v = E.v, cols = plan.cols, out = [], across = "2 / " + (plan.tracks.length ? "-1" : "3");
  E.D.places.forEach(function (p) {
    var named = false;
    if (!emBand(p) || !emPlaceShown(E, p)) return;
    emKids(p).forEach(function (ln) {
      if (ln.kind !== "layer" || !emVisible(E, ln) || !emHolds(E, ln)) return;
      var cell = emCellEl(E, ln, p, p.sub || p.label);
      cell.classList.add("pk-em-band");
      if (!named) {   /* a band has no card: its first heading carries an i for the place */
        named = true;
        cell.insertBefore(emMk("div", "pk-em-bandh" + (v.query && p.hit ? " pk-em-match" : ""), { "data-id": p.id }, [cell.firstChild, emInfo(E, p)]), cell.firstChild);
      }
      out.push({ label: emRowLabel(E, E.layers[ln.layer] || { id: ln.layer, label: emLayerWords(E, ln) }, [ln]), cells: [{ el: cell, col: across }] });
    });
  });
  for (var li = E.D.layers.length - 1; li >= 0; li -= 1) {
    var lay = E.D.layers[li];
    if (lay.within) continue;
    var lns = cols.map(function (p) { return emLayerOf(E, p, lay.id); });
    if (!lns.some(Boolean)) continue;
    out.push({ label: emRowLabel(E, lay, lns), cells: lns.map(function (ln, ci) {
      return { el: ln ? emCellEl(E, ln, cols[ci]) : emMk("div", "pk-em-cell pk-em-blank"), col: emCols(plan, ci) };
    }) });
  }
  if (cols.some(function (p) { return (p.zones || []).length; })) {
    var zc = [];
    cols.forEach(function (p, ci) {
      (p.zones || []).forEach(function (z, k) { zc.push({ el: emMk("div", "pk-em-zlab", { text: z.label }), col: String(plan.at[ci].start + k) }); });
    });
    out.push({ label: emMk("div", "pk-em-glab", { text: emWord(E, "zones") }), cells: zc });
  }
  /* A place found, or with a ground box found, shows whether or not its geography is folded. */
  var shown = cols.filter(function (p) { return !v.geoFold[plan.geoOf[p.id]] || !!(v.query && p.hit) || emGroundFound(E, p); });
  if (shown.length) {
    var pc = [];
    cols.forEach(function (p, ci) { if (shown.indexOf(p) !== -1) pc.push({ el: emPlaceEl(E, p), col: emCols(plan, ci) }); });
    out.push({ label: emMk("div", "pk-em-glab", { text: emWord(E, "places") }), cells: pc });
  }
  var hostAt = emDict(), bars = [], ci = 0;
  E.D.hosts.forEach(function (h) { (h.places || []).forEach(function (id) { if (!(id in hostAt)) hostAt[id] = h; }); });
  while (ci < cols.length) {
    var h = shown.indexOf(cols[ci]) !== -1 ? hostAt[cols[ci].id] : null, run = 1;
    while (h && ci + run < cols.length && hostAt[cols[ci + run].id] === h && shown.indexOf(cols[ci + run]) !== -1) run += 1;
    if (h) bars.push({ el: emMk("div", "pk-em-host", null, [h.label, h.sub ? emMk("span", null, { text: h.sub }) : null]), col: emCols(plan, ci, run) });
    ci += run;
  }
  if (!plan.spans.length) { if (bars.length) out.push({ label: null, cells: bars }); return out; }
  var allShut = plan.spans.every(function (s) { return v.geoFold[s.geo.id]; });
  var hosting = emBtn("pk-em-glab pk-em-geoall" + (allShut ? " pk-em-folded" : ""),
    { "data-geoall": "1", "data-k": "ga", "aria-expanded": emTF(!allShut), title: emWord(E, allShut ? "geoAllOpen" : "geoAllClose") || null },
    [emChev(), emWord(E, "hosting")]);
  if (bars.length) out.push({ label: hosting, cells: bars });
  out.push({ label: bars.length ? null : hosting, cells: plan.spans.map(function (s) {
    var shut = !!v.geoFold[s.geo.id];
    return { el: emBtn("pk-em-geo" + (shut ? " pk-em-folded" : ""),
      { "data-geo": s.geo.id, "data-k": "g:" + s.geo.id, "aria-expanded": emTF(!shut), title: emWord(E, shut ? "geoOpen" : "geoClose") || null },
      [emChev(), s.geo.label]), col: emCols(plan, s.first, s.count) };
  }) });
  return out;
}
function emFocusKey(E) { var a = doc.activeElement; return a && E.shell.contains(a) ? a.getAttribute("data-k") : null; }
function emFocusBack(E, key) {
  if (!key) return;
  each(E.shell.querySelectorAll("[data-k]"), function (e) {
    if (key && e.getAttribute("data-k") === key) { key = null; try { e.focus({ preventScroll: true }); } catch (x) {} }
  });
}
function emDraw(E) {
  var v = E.v, g = E.grid, back = emFocusKey(E);
  if (v.query) E.D.places.forEach(function (p) { emSearch(E, p); });
  g.classList.toggle("pk-em-searching", !!v.query);
  g.classList.toggle("pk-em-showchg", v.marks);
  g.classList.toggle("pk-em-who", v.owners);
  emPopClose(E);
  g.textContent = "";
  var plan = emColumns(E);
  g.style.setProperty("grid-template-columns", ["var(--em-lab-w)"].concat(plan.tracks).join(" "));
  emRowsOf(E, plan).forEach(function (row, i) {
    emPlace(g, row.label || emMk("div", "pk-em-glab", { "aria-hidden": "true" }), i + 1, "1");
    row.cells.forEach(function (c) { emPlace(g, c.el, i + 1, c.col); });
  });
  emSyncControls(E);
  if (v.pane === "flow") emFlowPane(E, true);
  else if (v.pane === "about") emAboutPane(E);
  else if (v.pane) emBoxPane(E, v.pane, true);
  emShowFlowNow(E);
  emSayFound(E);
  emHashWrite(E);
  emFocusBack(E, back);
}
/* A status line is written only when its words change, so a screen reader
 * says it once. */
function emSay(box, key, kids) {
  if (!box || box.getAttribute("data-was") === key) return;
  box.setAttribute("data-was", key);
  box.textContent = "";
  emAdd(box, kids);
}
function emSyncControls(E) {
  var v = E.v, st = E.D.states[E.order.indexOf(v.at)] || {};
  emSay(emQ(E, "statebox"), v.at, [emMk("b", null, { text: st.label || st.short || "" }), st.when ? " · " + st.when : "", st.summary ? " · " + st.summary : ""]);
  each(E.shell.querySelectorAll("[data-em-state]"), function (b) { emPress(b, b.getAttribute("data-em-state") === v.at); });
  each(E.shell.querySelectorAll("[data-em-layer]"), function (b) {
    emPress(b, emLayerNodes(E, b.getAttribute("data-em-layer")).some(function (n) { return emOpen(E, n); }));
  });
  each(E.shell.querySelectorAll("[data-em-env]"), function (b) { emPress(b, !!v.envs[b.getAttribute("data-em-env")]); });
  emFlowChoices(E);
}

/* ── folding ── */
function emRowToggle(E, lid) {
  var v = E.v, lns = emLayerNodes(E, lid), opening = !lns.some(function (n) { return emOpen(E, n); }), host = (E.layers[lid] || {}).within;
  v.rows[lid] = opening;
  lns.forEach(function (n) { delete v.open[n.id]; });
  if (opening && host) { v.rows[host] = true; emLayerNodes(E, host).forEach(function (n) { delete v.open[n.id]; }); }
  emDraw(E);
}
function emEnvToggle(E, eid) {
  var v = E.v;
  v.envs[eid] = !v.envs[eid];
  for (var id in E.byId) {
    var n = E.byId[id];
    if (n.kind !== "env" || n.env !== eid) continue;
    delete v.open[id];
    if (v.envs[eid]) for (var c = E.parent[id]; c && E.byId[c].kind === "layer"; c = E.parent[c]) v.open[c] = true;
  }
  emDraw(E);
}

/* ── flows: choose, open the path, mark it, then a view draws it ── */
function emFlowOn(E, f) { return emLives(f, E.v.at); }
/* A flow's name in a chooser, as the map and the sequences both list it. */
function emFlowName(X, f) {
  return (f.kind && !f.integ ? f.kind + ": " : "") + (f.label || f.id) + (f.planned ? " (" + emWord(X, "tagPlanned") + ")" : "");
}
function emFlowChoices(E) {
  var v = E.v, sel = emQ(E, "flow");
  if (v.flow && !(E.flows[v.flow] && emFlowOn(E, E.flows[v.flow]))) { v.flow = null; if (v.pane === "flow") emPaneHide(E); }
  if (!sel) return;
  var live = E.D.flows.filter(function (f) { return emFlowOn(E, f); }), sig = live.map(function (f) { return f.id; }).join("\n");
  if (sel.getAttribute("data-was") !== sig) {
    var integ = [];
    sel.textContent = "";
    sel.appendChild(emMk("option", null, { value: "", text: emWord(E, "noFlow") }));
    live.forEach(function (f) {
      if (f.integ) integ.push(f);
      else sel.appendChild(emMk("option", null, { value: f.id, text: emFlowName(E, f) }));
    });
    if (integ.length) sel.appendChild(emMk("optgroup", null, { label: emWord(E, "integrations") + " (" + integ.length + ")" },
      integ.map(function (f) { return emMk("option", null, { value: f.id, text: emFlowName(E, f) }); })));
    sel.setAttribute("data-was", sig);
  }
  sel.value = v.flow || "";
  if (E.seqLink) {
    E.seqLink.hidden = !v.flow;
    E.seqLink.setAttribute("href", esHref(E.seqHref, { s: v.at, f: v.flow }));
  }
}
function emHopKey(f, i) { return f.id + "~" + i; }
/* A flow's steps as every drawing reads them. An open step keeps its own row
 * and its inside steps follow it: the first of those comes from the step
 * before the open one, and the next step outside comes from the open one's
 * box. A step passed through at no known place in the order ("loose") comes
 * from nowhere and leads nowhere, and has no number. Each is { hop, key (its
 * place in the model), num (as shown), prev (the step it comes from), inner,
 * open, loose }. */
function emSteps(E, f) {
  var out = [], prev = null, count = 0;
  (f.hops || []).forEach(function (hop, i) {
    if (!hop.loose) count += 1;
    var key = String(i + 1), num = hop.loose ? "–" : String(count), open = !!(hop.sub && E.v.sub[emHopKey(f, i)]);
    var step = { hop: hop, i: i, j: -1, key: key, num: num, prev: hop.loose ? null : prev, inner: false, open: open, loose: !!hop.loose };
    out.push(step);
    if (open) {
      var from = step.prev;
      hop.sub.forEach(function (s, j) {
        out.push(from = { hop: s, i: i, j: j, key: key + "." + (j + 1), num: num + "." + (j + 1), prev: from, inner: true, open: false, loose: false });
      });
    }
    if (!hop.loose) prev = step;
  });
  return out;
}
/* What is sent to a step's box, or that the model records none. The step a
 * path starts at has no arrow to it, so nothing is said there. */
function emSent(X, s) {
  if (!s.prev && !s.loose) return null;
  var data = s.hop.data;
  return emMk("span", "pk-em-sent" + (data ? "" : " pk-em-none"), null, data ? [emMk("b", null, { text: emWord(X, "sent") + ":" }), " ", String(data)] : [emWord(X, "sentUnknown")]);
}
/* The control that opens and closes the steps inside a step. */
function emDrill(X, f, s, where) {
  return emBtn("pk-em-drill", { "data-drill": emHopKey(f, s.i), "data-k": where + ":" + s.key, "aria-expanded": emTF(s.open),
    text: s.open ? emWord(X, "closeHop") : emWord(X, s.hop.sub.length === 1 ? "openHopOne" : "openHop").replace("{n}", s.hop.sub.length) });
}
function emSpot(E, id) {
  var found = null;
  each(E.grid.querySelectorAll("[data-id], [data-fold]"), function (e) {
    if (found) return;
    if (e.getAttribute("data-fold") === id) found = e;
    else if (e.getAttribute("data-id") === id) found = e.querySelector(":scope > .pk-em-nh") || e;
  });
  return found;
}
function emOnScreen(e) { return !!e && e.getClientRects().length > 0; }
/* The box that stands for an id on screen: its own, or the nearest open box holding it. */
function emNearest(E, id) {
  for (var c = id; c; c = E.parent[c]) { var e = emSpot(E, c); if (emOnScreen(e)) return { id: c, el: e }; }
  return null;
}
function emBoxAt(e, origin) {
  var b = e.getBoundingClientRect();
  return { x: b.left - origin.left, y: b.top - origin.top, w: b.right - b.left, h: b.bottom - b.top };
}
function emLayer(E, extra) {
  return emMk("@svg", "pk-em-flowlayer" + (extra ? " " + extra : ""), { width: E.grid.scrollWidth, height: E.grid.scrollHeight, "aria-hidden": "true" });
}
/* The arrowheads of a flow's line: at its end, at both ends for a flow that
 * goes both ways, at neither where which way it goes is not recorded. */
function emHeads(f, id) { return f.direction === "unknown" ? {} : { end: id, start: f.direction === "both" ? id : null }; }
function emStroke(svg, d, cls, width, heads) {
  heads = heads || {};
  var p = emMk("@path", "pk-em-fl " + cls, { d: d, "marker-end": heads.end ? "url(#" + heads.end + ")" : null,
    "marker-start": heads.start ? "url(#" + heads.start + ")" : null });
  if (width) p.style.strokeWidth = width + "px";
  svg.appendChild(p);
  return p;
}
/* A curve from one box's side to another's: out right and in left when the
 * second lies to the right, the mirror when it lies left, and a loop out past
 * both right edges when they share a column. */
function emCurve(a, b) {
  var ay = a.y + Math.min(a.h / 2, 16), by = b.y + Math.min(b.h / 2, 16), ax, bx, pull;
  if (b.x >= a.x + a.w - 10) {
    ax = a.x + a.w; bx = b.x - 2; pull = Math.max(40, (bx - ax) / 2);
    return "M" + ax + " " + ay + " C" + (ax + pull) + " " + ay + " " + (bx - pull) + " " + by + " " + bx + " " + by;
  }
  if (b.x + b.w <= a.x + 10) {
    ax = a.x; bx = b.x + b.w + 2; pull = Math.max(40, (ax - bx) / 2);
    return "M" + ax + " " + ay + " C" + (ax - pull) + " " + ay + " " + (bx + pull) + " " + by + " " + bx + " " + by;
  }
  var edge = Math.max(a.x + a.w, b.x + b.w) + 50;
  return "M" + (a.x + a.w) + " " + ay + " C" + edge + " " + ay + " " + edge + " " + by + " " + (b.x + b.w + 2) + " " + by;
}
/* An integration's line: down from the upper box to the lower one, or side to side. */
function emWireCurve(a, b) {
  if (b.y < a.y) { var t = a; a = b; b = t; }
  var ax = a.x + a.w / 2, ay = a.y + a.h, bx = b.x + b.w / 2, by = b.y;
  if (by - ay > 4) {
    var mid = (ay + by) / 2;
    return { d: "M" + ax + " " + ay + " C" + ax + " " + mid + " " + bx + " " + mid + " " + bx + " " + by, x: (ax + bx) / 2, y: mid };
  }
  /* Side by side: over the top, clear of the words in what lies between. */
  var top = Math.min(a.y, b.y), up = 14 + Math.min(16, Math.abs(bx - ax) / 100);
  return { d: "M" + ax + " " + a.y + " C" + ax + " " + (top - up) + " " + bx + " " + (top - up) + " " + bx + " " + b.y, x: (ax + bx) / 2, y: top - up * 0.75 };
}
/* One of the four levels: what is not one of them, or not given, is unknown. */
function emEv(ev) { return emOf(EM_EVIDENCE, ev) === undefined ? "unknown" : ev; }
function emLevel(ev) { return EM_EVIDENCE[emEv(ev)]; }
function emDrawWires(E) {
  emLegendDim(E, "integ", E.v.wires);
  if (!E.v.wires) { emSay(emQ(E, "integsay"), "", []); return; }
  var pairs = [], byKey = emDict(), origin = E.grid.getBoundingClientRect(), total = 0, away = 0, folded = 0;
  E.D.flows.forEach(function (f) {
    if (!f.integ || !emFlowOn(E, f)) return;
    total += 1;
    var from = E.byId[f.from], to = E.byId[f.to];
    if (!from || !to || !emLives(from, E.v.at) || !emLives(to, E.v.at)) { away += 1; return; }
    var a = emNearest(E, f.from), b = emNearest(E, f.to);
    if (!(a && b) || a.el === b.el) { folded += 1; return; }
    var key = [a.id, b.id].sort().join("|"), pair = byKey[key];
    if (!pair) { pair = byKey[key] = { a: a, b: b, count: 0, ev: emEv(f.ev) }; pairs.push(pair); }
    pair.count += 1;
    if (emLevel(f.ev) < emLevel(pair.ev)) pair.ev = emEv(f.ev);   /* no surer than the least sure of them */
  });
  var svg = emLayer(E, "pk-em-integlayer"), counts = [];
  pairs.forEach(function (pair) {
    var w = emWireCurve(emBoxAt(pair.a.el, origin), emBoxAt(pair.b.el, origin));
    var width = Math.min(6, 1.5 + 1.3 * Math.log(pair.count) / Math.LN2);
    emStroke(svg, w.d, "pk-em-halo", width + 4);
    emStroke(svg, w.d, "pk-em-integ " + pair.ev, width);
    if (pair.count > 1) counts.push(emMk("@text", "pk-em-integn", { x: w.x + 6, y: w.y, text: "×" + pair.count }));
  });
  svg.setAttribute("data-lines", String(pairs.length));
  E.grid.appendChild(svg);
  /* Over the lines and the words: the drawing says a count nowhere else. */
  if (counts.length) E.grid.appendChild(emAdd(emLayer(E, "pk-em-integlayer pk-em-counts"), counts));
  var say = emWord(E, "integCount").replace("{n}", total - away - folded).replace("{m}", total);
  if (folded) say += " " + emWord(E, "integFolded").replace("{n}", folded);
  if (away) say += " " + emWord(E, "integAway").replace("{n}", away);
  emSay(emQ(E, "integsay"), say, [say]);
}
function emRevealPath(E, f) { emSteps(E, f).forEach(function (s) { if (E.byId[s.hop.node]) emOpenAncestors(E, s.hop.node); }); }
function emUnmark(E) {
  each(E.grid.querySelectorAll(".pk-em-flowlayer, .pk-em-stepdot"), function (e) { e.parentNode.removeChild(e); });
  each(E.grid.querySelectorAll(".pk-em-path, .pk-em-hop"), function (e) { e.classList.remove("pk-em-path", "pk-em-hop"); });
}
/* The steps there at this point in time, each with what stands for it on
 * screen. One whose way in passes through something not there comes from the
 * last step before that which is ("gap"). */
function emMarkPath(E, f) {
  var marked = [], of = emDict();
  emSteps(E, f).forEach(function (s) {
    var n = E.byId[s.hop.node];
    if (!n || !emLives(n, E.v.at)) return;
    var spot = emNearest(E, s.hop.node);
    if (!spot) return;
    var box = spot.el.classList.contains("pk-em-nh") ? spot.el.parentNode : spot.el;
    box.classList.add("pk-em-hop");
    for (var c = box; c && c !== E.grid; c = c.parentNode) if (c.matches && c.matches(".pk-em-node, .pk-em-place")) c.classList.add("pk-em-path");
    var from = s.prev, gap = false;
    for (; from && !of[from.key]; from = from.prev) gap = gap || !emLives(E.byId[from.hop.node] || {}, E.v.at);
    marked.push(of[s.key] = { num: s.num, hop: s.hop, id: spot.id, el: spot.el, from: from ? of[from.key] : null, gap: gap, inner: s.inner });
  });
  return marked;
}
function emOverlay(E, f, marked) {
  var origin = E.grid.getBoundingClientRect(), svg = emLayer(E, ""), headId = E.ident + "-head", dots = [], at = emDict();
  var marker = emMk("@marker", null, { id: headId, viewBox: "0 0 12 12", refX: 10, refY: 6, markerWidth: 8, markerHeight: 8, orient: "auto-start-reverse" },
    [emMk("@path", "pk-em-arrow", { d: "M1 1L11 6L1 11Z" })]);
  svg.appendChild(emMk("@defs", null, null, [marker]));
  marked.forEach(function (s) {
    var dot = at[s.id];
    s.r = emBoxAt(s.el, origin);
    if (!dot) { dot = at[s.id] = { r: s.r, nums: [], ev: "measured" }; dots.push(dot); }
    dot.nums.push(s.num);
    if (emLevel(s.hop.ev) < emLevel(dot.ev)) dot.ev = emEv(s.hop.ev);
    if (!s.from || s.from.el === s.el) return;
    var d = emCurve(s.from.r, s.r);
    emStroke(svg, d, "pk-em-halo");
    emStroke(svg, d, s.gap ? "pk-em-gap" : emEv(s.hop.ev), s.inner ? 1.8 : 0, s.gap ? null : emHeads(f, headId));
  });
  E.grid.appendChild(svg);
  dots.forEach(function (dot) {
    E.grid.appendChild(emMk("div", "pk-em-stepdot pk-em-" + dot.ev,
      { style: "left:" + (dot.r.x - 12) + "px;top:" + (dot.r.y - 9) + "px", text: dot.nums.join(", ") }));
  });
}
/* Views of a drawn flow, by name; each takes the flow and its marked steps. */
var EM_FLOW_VIEWS = { overlay: emOverlay };
function emShowFlowNow(E) {
  emUnmark(E);
  var f = E.v.flow ? E.flows[E.v.flow] : null;
  E.grid.classList.toggle("pk-em-flowing", !!f);
  emLegendDim(E, "flow", !!f);
  if (f) (EM_FLOW_VIEWS[E.v.view] || emOverlay)(E, f, emMarkPath(E, f));
  emDrawWires(E);
  E.grid.classList.toggle("pk-em-lined", !!E.grid.querySelector(":scope > .pk-em-flowlayer"));
}
function emPickFlow(E, id) {
  var v = E.v;
  v.flow = id && E.flows[id] ? id : null;
  if (v.flow) { emRevealPath(E, E.flows[v.flow]); v.pane = "flow"; }
  else if (v.pane === "flow") emPaneHide(E);
  emDraw(E);
}

/* ── how we know: a three-bar meter, and the popover it opens ── */
function emEvWord(E, ev) { return emOf(E.T.evidence, ev || "unknown") || ev || ""; }
function emBars() { return [emMk("i"), emMk("i"), emMk("i")]; }
/* The hint names the first source cited of the strength shown, and where none
 * has it no source at all: the meter still opens them all. "lent" says whose
 * they are when the box has none of its own. */
function emMeter(E, ev, ids, node, seen, lent) {
  var slot = E.meters.length, hint = emEvWord(E, ev);
  var lead = (ids || []).map(function (id) { return E.prov[id]; }).filter(function (p) { return p && emEv(p.ev) === emEv(ev); })[0];
  E.meters.push({ ev: ev, ids: ids || [], node: node, seen: seen || "", lent: lent || "" });
  if (lead) hint += " · " + (lead.when ? emDay(E, lead.when) + " · " : "") + (lead.title || "");
  if (lent) hint += " · " + lent;
  return emBtn("pk-em-conf pk-em-l" + emLevel(ev),
    { "data-pop": "m" + slot, "aria-expanded": "false", title: hint, "aria-label": emWord(E, "howWeKnow") + ": " + emEvWord(E, ev) }, emBars());
}
function emOutLink(url, words) {
  if (!/^https?:\/\//i.test(url || "")) return null;
  var a = emMk("a", null, { target: "_blank", rel: "noopener noreferrer", text: (words || "") + " ↗" });
  a.setAttribute("href", url);
  /* A viewer's frame may open nothing, and says nothing: there the address shows too, to copy. */
  return FRAMED ? emMk("span", "pk-em-out", null, [a, emMk("span", "pk-em-addr", { text: url })]) : a;
}
function emLogFor(E, id) {
  var out = [];
  E.log.forEach(function (entry) { if (entry.ids && entry.ids.indexOf(id) !== -1) out.push(entry); });
  return out;
}
function emInitial(s) { s = String(s || ""); return s.charAt(0).toUpperCase() + s.slice(1); }
function emClamp(x, lo, hi) { return Math.max(lo, Math.min(hi, x)); }
function emPopOpen(E, btn) {
  var m = E.meters[+btn.getAttribute("data-pop").slice(1)], again = !E.pop.hidden && E.popFrom === btn;
  emPopClose(E);
  if (!m || again) return;
  var shut = emBtn("pk-em-x", { "data-popclose": "1", "aria-label": emWord(E, "close"), text: "×" });
  var cited = m.ids.map(function (id) { return E.prov[id] && { id: id, p: E.prov[id] }; }).filter(Boolean);
  var unrated = cited.length && emEv(m.ev) === "unknown";
  var kids = [shut,
    emMk("p", "pk-em-poph", null, [emMk("span", "pk-em-conf pk-em-l" + emLevel(m.ev), { "aria-hidden": "true" }, emBars()), emInitial(emEvWord(E, m.ev))]),
    emMk("p", "pk-em-m", { text: unrated ? emWord(E, "unratedSource") : emOf(E.T.evidenceMeaning, m.ev || "unknown") || "" }),
    m.seen ? emMk("p", "pk-em-seen", { text: m.seen }) : null,
    m.lent && cited.length ? emMk("p", "pk-em-lent", { text: emInitial(m.lent) + ":" }) : null];
  /* The heading is the strength the model states, or else that of the strongest source cited; each source says its own
   * wherever the heading does not say it already. */
  cited.forEach(function (c) {
    var id = c.id, p = c.p, kind = cited.length > 1 || emEv(p.ev) !== emEv(m.ev)
      ? emMk("span", "pk-em-kind", null, [emMk("i", "pk-em-conf pk-em-l" + emLevel(p.ev), { "aria-hidden": "true" }, emBars()), emInitial(emEvWord(E, emEv(p.ev)))]) : null;
    var when = p.when ? emWord(E, "collected") + " " + emDay(E, p.when) + (p.by ? " · " + p.by : "") : p.by || "";
    var where = p.link ? emMk("span", null, null, [emOutLink(p.link, E.T.openSource)])
      : p.where ? emMk("span", null, { text: p.where })
      : p.ev !== "inferred" ? emMk("span", null, { text: emWord(E, "notPublished") }) : null;
    var past = (p.history || []).length ? emMk("ul", null, null, p.history.map(function (c) { return emMk("li", null, { text: emDay(E, c.when) + ": " + c.what }); })) : null;
    kids.push(emMk("div", "pk-em-ps", null, [emMk("b", null, { text: p.title || id }), kind, when ? emMk("span", null, { text: when }) : null, where, past]));
  });
  var log = m.node ? emLogFor(E, m.node) : [];
  if (log.length) kids.push(emMk("div", "pk-em-ps", null, [emMk("b", null, { text: emWord(E, "changeHistory") }),
    emMk("ul", null, null, log.map(function (c) { return emMk("li", null, { text: emDay(E, c.when) + ": " + c.what }); }))]));
  E.pop.textContent = "";
  emAdd(E.pop, kids);
  E.pop.hidden = false;
  emAria(btn, "expanded", true);
  E.popFrom = btn;
  var b = btn.getBoundingClientRect(), pw = E.pop.offsetWidth, ph = E.pop.offsetHeight, below = b.bottom + 6;
  E.pop.style.left = emClamp(b.right - pw, 8, innerWidth - pw - 8) + "px";
  E.pop.style.top = (below + ph <= innerHeight - 8 ? below : Math.max(8, b.top - ph - 6)) + "px";
  shut.focus();
}
function emPopClose(E) {
  if (E.pop.hidden) return;
  E.pop.hidden = true;
  var btn = E.popFrom;
  E.popFrom = null;
  if (!btn) return;
  emAria(btn, "expanded", false);
  if (E.shell.contains(btn)) try { btn.focus({ preventScroll: true }); } catch (x) {}
}

/* ── the side panel: a box, a flow, or the sources ── */
function emDay(E, d) {
  if (!d) return emWord(E, "notKnown");
  if (emDayNum(d) === null) return String(d);
  var names = String(E.T.months || "").split(/\s+/), bits = String(d).split("-"), out = [];
  if (bits[2]) out.push(String(+bits[2]));
  if (bits[1] && names[+bits[1] - 1]) out.push(names[+bits[1] - 1]);
  out.push(bits[0]);
  return out.join(" ");
}
function emPaneOpen(E, kind, title) {
  E.side.hidden = false;
  E.shell.classList.add("pk-em-paneled");
  E.side.querySelector(".pk-em-pk").textContent = kind || "";
  E.side.querySelector(".pk-em-ph").textContent = title || "";
  E.meters = [];
}
function emPaneFill(E, kids) { E.sideBody.textContent = ""; emAdd(E.sideBody, kids); }
function emPaneHide(E) {
  E.v.pane = null;
  E.side.hidden = true;
  E.shell.classList.remove("pk-em-paneled");
  emPopClose(E);
}
function emName(E, n) {
  if (n.kind === "layer") return emLayerWords(E, n);
  return n.label || (n.kind === "env" && (E.envs[n.env] || {}).label) || n.env || n.id;
}
function emGoBtn(E, id) { return emBtn("pk-em-nl", { "data-go": id, text: E.byId[id] ? emName(E, E.byId[id]) : id }); }
function emLabelled(word, value) { return emMk("p", null, null, [emMk("b", null, { text: (word || "") + ":" }), " ", value]); }
function emSubhead(words) { return emMk("p", "pk-em-ph3", { text: words || "" }); }
function emLogBlock(E, log) {
  return emMk("div", "pk-em-chlog", null, log.map(function (c) { return emMk("p", null, null, [emMk("b", null, { text: emDay(E, c.when) }), c.what]); }));
}
function emTrail(E, id) {
  var up = [];
  for (var c = E.parent[id]; c; c = E.parent[c]) {
    var n = E.byId[c];
    up.push(n.kind === "layer" ? { words: emName(E, n) } : { id: n.id });
  }
  return up.reverse();
}
/* The sources of a box, and what holds them: its own, or, when it has none,
 * those of the nearest thing around it that has ("from"). */
function emProvFor(E, n) {
  for (var c = n; c; c = E.byId[E.parent[c.id]]) if (c.prov && c.prov.length) return { ids: c.prov, from: c === n ? null : c };
  return { ids: [], from: null };
}
/* The strongest of the sources cited; one that does not say is not known. */
function emBestEvidence(E, ids) {
  var top = -1, name = null;
  ids.forEach(function (id) { var p = E.prov[id], lv = p ? emLevel(p.ev) : -1; if (lv > top) { top = lv; name = emEv(p.ev); } });
  return name;
}
function emSwCard(E, sid) {
  var s = E.D.software[sid], band = emSwBand(E, sid), T = E.T;
  var swBits = [emMk("b", null, { text: s ? [s.name, s.version].filter(Boolean).join(" ") : sid }), emMk("span", "pk-em-rw", { text: E.TH[band + "Text"] || "" })];
  if (s) {
    /* Only the dates given; with neither, that the end of support is not known. */
    var ends = ["eos", "eol"].filter(function (k) { return s[k]; });
    swBits.push(emMk("br"), (ends.length ? ends : ["eol"]).map(function (k) { return emWord(E, k) + ": " + emDay(E, s[k]); }).join(" · "));
    ["ext", "extOffer"].forEach(function (k) {
      if (s[k]) swBits.push(emMk("br"), emWord(E, k) + ": " + emDay(E, s[k]), s[k + "Note"] ? emMk("span", "pk-em-src", { text: " (" + s[k + "Note"] + ")" }) : null);
    });
    ["note", "about"].forEach(function (k) { if (s[k]) swBits.push(emMk("br"), emMk("span", "pk-em-src", { text: s[k] })); });
    if (s.url) swBits.push(emMk("br"), emOutLink(s.url, T.productPage));
    if (s.src) swBits.push(emMk("br"), emMk("span", "pk-em-src", { text: emWord(E, "source") + ": " + s.src + (s.conf ? " (" + s.conf + ")" : "") }));
  }
  return emMk("div", "pk-em-risk pk-em-" + band, null, swBits);
}
function emInsideRow(E, k) {
  var m = emMarkOf(E, k), first = [k.kind === "layer" ? emName(E, k) : emGoBtn(E, k.id)];
  if (k.off) first.push(" ", emMk("span", "pk-em-tag pk-em-t-off", { text: emWord(E, "tagOff") }));
  var sub = emSub(E, k);
  if (sub) first.push(emMk("br"), emMk("span", "pk-em-src", { text: sub }));
  var mark = m.any ? emMk("span", m.cls + " pk-em-sm", { title: m.words, "aria-label": m.words, role: "img" }, m.kids) : null;
  return emMk("tr", null, null, [emMk("td", null, null, first), emMk("td", "pk-em-mk", null, [mark])]);
}
/* A box drawn twice, once where it runs and once where it is used
 * (view "physical" and "logical", either side may say), links to its other
 * drawing in words for that direction; otherwise as the same thing, elsewhere. */
function emAltWords(E, n, other) {
  var opp = { physical: "logical", logical: "physical" }, view = n.view || opp[(other || {}).view] || "";
  return view === "physical" ? E.T.toLogical || "" : view === "logical" ? E.T.toPhysical || "" : "";
}
function emBoxPane(E, id, quiet) {
  var n = E.byId[id], T = E.T;
  if (!n) return;
  E.v.pane = id;
  var env = E.envs[n.envTag], out = [];
  emPaneOpen(E, (n.kindLabel || "") + (env ? " · " + env.label : ""), emName(E, n));
  var flow = E.v.flow && E.flows[E.v.flow];
  if (flow) out.push(emMk("p", null, null, [emBtn("pk-em-nl", { "data-back": "1", text: "← " + emWord(E, "backTo") + " " + flow.label })]));
  var trail = emTrail(E, id);
  if (trail.length) {
    var crumbs = emMk("p", "pk-em-crumbs");
    trail.forEach(function (t, i) { emAdd(crumbs, [i ? " › " : null, t.id ? emGoBtn(E, t.id) : t.words]); });
    out.push(crumbs);
  }
  out.push(emSubhead(T.acrossStates), emMk("div", "pk-em-statesrow", null, E.D.states.map(function (s) {
    return emMk("span", emLives(n, s.id) ? "pk-em-on" : null, { title: s.label || null, text: s.short || s.id });
  })));
  if (n.chg) E.D.states.forEach(function (s) { if (emOf(n.chg, s.id)) out.push(emLabelled(s.short || s.id, n.chg[s.id])); });
  var src = emProvFor(E, n), ev = n.ev || emBestEvidence(E, src.ids);
  var lent = src.from && emWord(E, "borrowed").replace("{name}", function () { return emName(E, src.from); });
  if (ev) out.push(emMk("p", "pk-em-howknow", null, [emWord(E, "howWeKnow") + ":", emMeter(E, ev, src.ids, n.id, "", lent), emMk("span", null, { text: emEvWord(E, ev) })]));
  if (n.sub && n.kind === "place") out.push(emMk("p", "pk-em-lead", { text: n.sub }));
  if (n.role) out.push(emMk("p", null, { text: n.role }));
  if (n.fate) out.push(emLabelled(T.fate, n.fate));
  if (n.about || n.url) out.push(emMk("div", "pk-em-product", null, [n.about ? emMk("p", null, { text: n.about }) : null,
    n.url ? emMk("p", null, null, [emOutLink(n.url, n.urlText || T.productPage)]) : null]));
  var run = emOwner(E, n);
  if (run) {
    var how = (emOf(T.runBy, run.by) || run.by || "") + (run.ev && run.ev !== "records" ? "; " + emEvWord(E, run.ev) : "");
    out.push(emLabelled(T.whoRuns, emMk("span", null, null, [(run.who || "") + " ", emMk("span", "pk-em-src", { text: "(" + how + ")" })])));
  }
  var sup = emSupport(E, n);
  if (sup && !sup.by.length) out.push(emMk("p", "pk-em-supby", { text: emOf(T.supportFirst, sup.kind) || sup.kind }));
  else if (sup) out.push(emMk("p", "pk-em-supby", null, [emMk("b", null, { text: emWord(E, "supportedBy") + ":" })]), emMk("ul", "pk-em-tiers", null, sup.by.map(function (s) {
    return emMk("li", null, null, [s.tier ? emMk("b", null, { text: s.tier }) : null, s.tier ? " " : null, s.name,
      s.kind ? emMk("span", "pk-em-src", { text: " (" + (emOf(T.supportKind, s.kind) || s.kind) + ")" }) : null, s.ev ? emMeter(E, s.ev, s.prov) : null]);
  })));
  var mine = n.sw || [], inside = emKids(n).filter(function (k) { return emLives(k, E.v.at); });
  if (mine.length || !inside.length) out.push(emSubhead(T.support));
  mine.forEach(function (sid) { out.push(emSwCard(E, sid)); });
  if (!mine.length && !inside.length) out.push(emMk("p", "pk-em-src", { text: emWord(E, "noLifecycle") }));
  if (n.facts && n.facts.length) out.push(emSubhead(T.detail), emMk("table", null, null, n.facts.map(function (f) {
    return emMk("tr", null, null, [emMk("th", null, { text: f[0] }), emMk("td", null, { text: f[1] })]);
  })));
  if (E.alt[n.id]) {
    var turn = emAltWords(E, n, E.byId[E.alt[n.id]]);
    out.push(turn ? emMk("p", null, null, [emBtn("pk-em-nl", { "data-go": E.alt[n.id], text: turn })]) : emLabelled(T.alsoDrawn, emGoBtn(E, E.alt[n.id])));
  }
  if (inside.length) out.push(emSubhead(emWord(E, "inside") + " (" + inside.length + ")"),
    emMk("table", null, null, inside.map(function (k) { return emInsideRow(E, k); })));
  if (n.src && n.src.length) out.push(emSubhead(T.sources), n.src.map(function (s) { return emMk("p", "pk-em-src", { text: s }); }));
  var log = emLogFor(E, n.id);
  if (log.length) out.push(emSubhead(T.changeHistory), emLogBlock(E, log));
  if (n.open_q && n.open_q.length) out.push(emSubhead(T.toConfirm), emMk("ul", "pk-em-asks", null, n.open_q.map(function (q) { return emMk("li", null, { text: q }); })));
  emPaneFill(E, out);
  if (!quiet) { E.side.querySelector(".pk-em-x").focus(); emHashWrite(E); }
}
/* One step of a flow's panel: a step whose box is not there says so. */
function emHopItem(E, s) {
  var sent = emSent(E, s), hop = s.hop, n = E.byId[hop.node], name = hop.label || (n ? emName(E, n) : hop.node || ""), away = n && !emLives(n, E.v.at), say = [s.loose && emWord(E, "noOrder"), away && emWord(E, "notNow")].filter(Boolean);
  return emMk("li", "pk-em-" + emEv(hop.ev) + (away ? " pk-em-away" : ""), { "data-hop": s.key }, [emMk("span", "pk-em-num", { text: s.num }),
    emBtn("pk-em-nl", { "data-step": hop.node || "", "data-k": "s:" + s.key, text: name }),
    emMeter(E, hop.ev, hop.prov, hop.node, hop.seen), say.length ? emMk("div", "pk-em-d pk-em-say", { text: emInitial(say.join("; ")) }) : null,
    sent ? emMk("div", "pk-em-d", null, [sent]) : null, hop.detail ? emMk("div", "pk-em-d", { text: hop.detail }) : null]);
}
function emFlowPane(E, quiet) {
  var f = E.flows[E.v.flow];
  if (!f) return;
  E.v.pane = "flow";
  emPaneOpen(E, (f.kind || "") + (f.planned ? " · " + emWord(E, "tagPlanned") : ""), f.label || f.id);
  var list = emMk("ol", "pk-em-path"), inner = null;
  emSteps(E, f).forEach(function (s) {
    var item = emHopItem(E, s);
    if (s.inner) { inner.appendChild(item); return; }
    list.appendChild(item);
    if (!s.hop.sub) return;
    item.appendChild(emDrill(E, f, s, "p"));
    if (s.open) item.appendChild(inner = emMk("ol", "pk-em-path"));
  });
  var asSeq = null;
  if (E.seqHref) {
    asSeq = emMk("a", "pk-em-seqlink", { text: emWord(E, "seqOpen") + " →" });
    asSeq.setAttribute("href", esHref(E.seqHref, { s: E.v.at, f: f.id }));
  }
  emPaneFill(E, [f.summary ? emMk("p", null, { text: f.summary }) : null, asSeq ? emMk("p", null, null, [asSeq]) : null, list]);
  if (!quiet) { E.side.querySelector(".pk-em-x").focus(); emHashWrite(E); }
}
function emAboutPane(E) {
  var D = E.D, out = [];
  E.v.pane = "about";
  emPaneOpen(E, "", E.T.aboutTitle);
  if (D.about) out.push(emMk("p", null, { text: D.about }));
  [["sources", D.sources], ["limits", D.limits]].forEach(function (part) {
    if (!part[1] || !part[1].length) return;
    out.push(emSubhead(E.T[part[0]]));
    part[1].forEach(function (s) { out.push(emMk("p", "pk-em-src", { text: s })); });
  });
  if (E.log.length) out.push(emSubhead(E.T.changeHistory), emLogBlock(E, E.log));
  emPaneFill(E, out);
  emHashWrite(E);
}
/* Closing the panel puts the reader back where they opened it from: the
 * flow's chooser, the button for the sources, or the box's i (or that of the
 * nearest thing still showing that holds it). */
function emPaneClose(E) {
  var was = E.v.pane, to = null;
  emPaneHide(E);
  emHashWrite(E);
  if (was === "flow" || was === "about") to = emQ(E, was);
  else for (var c = was; c && !to; c = E.parent[c]) to = emKeyed(E, "i:" + c) || emKeyed(E, "f:" + c);
  if (!emOnScreen(to)) to = emQ(E, "ctl");
  try { to.focus({ preventScroll: true }); } catch (x) {}
}
function emKeyed(E, key) {
  var found = null;
  each(E.grid.querySelectorAll("[data-k]"), function (e) { if (!found && e.getAttribute("data-k") === key && emOnScreen(e)) found = e; });
  return found;
}
/* A box in the middle of the view, or, when there is no room for all of it,
 * its top left corner clear of the row names and the line above: that is
 * where its name is. */
function emBring(E, box) {
  if (!box) return;
  try { box.scrollIntoView({ block: "center", inline: "center" }); } catch (x) { box.scrollIntoView(); }
  var r = box.getBoundingClientRect(), names = E.grid.querySelector(".pk-em-rowlab"), line = E.stage.querySelector(".pk-em-state");
  var left = r.left - 6 - (names || E.stage).getBoundingClientRect()[names ? "right" : "left"];
  var top = r.top - 6 - (line || E.stage).getBoundingClientRect()[line ? "bottom" : "top"];
  if (left < 0) E.stage.scrollLeft += left;
  if (top < 0) E.stage.scrollTop += top;
}
function emJump(E, id, open) {
  emOpenAncestors(E, id);
  emDraw(E);
  if (open) open();   /* its panel takes room from the map, so it opens before the box is brought into view */
  var found = null;
  each(E.grid.querySelectorAll("[data-id]"), function (e) { if (!found && e.getAttribute("data-id") === id) found = e; });
  if (!found) return;
  emBring(E, found);
  found.classList.add("pk-em-flash");
  setTimeout(function () { found.classList.remove("pk-em-flash"); }, 1500);
}

/* ── the view in the page's address: s (point in time), f (flow), n (box) ── */
function emHashWrite(E) {
  if (!E.first || E.arriving) return;   /* written once on arrival, when all the address names is open */
  var v = E.v, parts = ["s=" + encodeURIComponent(v.at)];
  if (v.flow) parts.push("f=" + encodeURIComponent(v.flow));
  if (v.pane && E.byId[v.pane]) parts.push("n=" + encodeURIComponent(v.pane));
  var want = parts.join("&"), have = location.hash.replace(/^#/, "");
  if (want !== have && (v.touched || /(?:^|&)s=/.test(have))) setHash(want);
}
function emHashRead() {
  var got = {}, text = location.hash.replace(/^#/, ""), pat = /(?:^|&)([sfn])=([^&]*)/g, m;
  while ((m = pat.exec(text))) { try { got[m[1]] = decodeURIComponent(m[2]); } catch (x) {} }
  return got;
}

/* ── the controls ── */
function emChip(attr, value, words, title, colour) {
  var a = { "aria-pressed": "false", title: title || null };
  a[attr] = value;
  if (colour) a["--c"] = colour;
  return emBtn("pk-em-chip", a, [emMk("span", "pk-em-cdot"), words]);
}
/* A short line in a flow's style, for a legend. */
function emKeyLine(cls) { return emMk("@svg", "pk-em-key", { width: 30, height: 10, "aria-hidden": "true" }, [emMk("@line", "pk-em-fl " + cls, { x1: 0, y1: 5, x2: 30, y2: 5 })]); }
/* The key to a flow's lines: how we know each step, then a step that is not there. */
function emFlowKey(X, away) {
  var ev = X.T.evidence || {};
  return ["measured", "records", "inferred", "unknown"].map(function (k) { return [emKeyLine(k), ev[k] || ""]; }).concat([[emKeyLine(away), emWord(X, "notNow")]]);
}
/* The integrations the model lists and the drawing cannot hold, since an end
 * of each has no box: folded beside the flows, on the map and the sequences. */
function emWay(f) { return f.direction === "both" ? " ↔ " : f.direction === "unknown" ? " — " : " → "; }
function emUndrawn(X) {
  var gone = X.D.skipped || [];
  if (!gone.length) return null;
  function end(e) { return e ? e.name + (e.drawn ? "" : " (" + emWord(X, "undrawnEnd") + ")") : ""; }
  return emMk("details", "pk-em-undrawn", null, [emMk("summary", null, { text: emWord(X, "undrawn") + " (" + gone.length + ")" }),
    emMk("p", "pk-em-hint", { text: emWord(X, "undrawnWhy") }),
    emMk("ul", null, null, gone.map(function (g) {
      return emMk("li", null, { "data-id-undrawn": g.id }, [emMk("b", null, { text: emFlowName(X, g) }), emMk("span", null, { text: end(g.from) + emWay(g) + end(g.to) }),
        g.summary ? emMk("span", null, { text: g.summary }) : null,
        g["in"] ? emMk("span", null, { text: emWord(X, "inStates") + ": " + esStates(X, g["in"]) }) : null]);
    }))]);
}
function emRail(E) {
  var T = E.T, D = E.D, TH = E.TH, ident = E.ident, out = [];
  function railSay(k) { return T[k] || ""; }
  function heading(k, forId) { out.push(emMk("p", "pk-em-h", null, [forId ? emMk("label", null, { "for": forId, text: railSay(k) }) : railSay(k)])); }
  function legend(rows) { out.push(emMk("div", "pk-em-legend", null, rows.map(function (r) { return emMk("span", null, null, r); }))); }
  function railTool(k, words, pressed) { out.push(emBtn("pk-em-tool", { "data-em": k, "aria-pressed": pressed === undefined ? null : emTF(pressed), text: words })); }
  function tag(kind, k) { return emMk("span", "pk-em-tag pk-em-t-" + kind, { text: railSay(k) }); }
  function railBand(band) { return emMk("span", "pk-em-info pk-em-" + band, { "aria-hidden": "true", text: "i" }); }
  out.push(emMk("div", "pk-em-top", null, [emMk("p", "pk-em-name", { text: D.title || "" }), D.lede ? emMk("p", "pk-em-lede", { text: D.lede }) : null,
    D.asof ? emMk("p", "pk-em-asof", { text: D.asof }) : null, emBtn("pk-em-tool", { "data-em": "fill", "aria-pressed": "false" })]));
  heading("state");
  out.push(emMk("div", "pk-em-steps", { role: "group", "aria-label": railSay("statesLabel") }, D.states.map(function (s) {
    return emBtn("pk-em-step", { "data-em-state": s.id, title: s.label || null }, [emMk("b", null, { text: s.short || s.label || s.id }), emMk("small", null, { text: s.when || "" })]);
  })));
  out.push(emMk("p", "pk-em-hint", { text: railSay("stateHint") }));
  railTool("chg", railSay("showChanges"), true);
  legend([[tag("new", "tagNew"), railSay("legendNew")], [tag("chg", "tagChanged"), railSay("legendChanged")],
    [tag("go", "tagLeaving"), railSay("legendLeaving")], [tag("gone", "tagGone"), railSay("legendGone")]]);
  if (E.modes.length) {
    heading("groupBy", ident + "-mode");
    out.push(emMk("select", null, { "data-em": "mode", id: ident + "-mode" }, E.modes.map(function (k) {
      return emMk("option", null, { value: k, text: E.modeName[k] });
    }).concat([emMk("option", null, { value: "", text: railSay("groupNone") })])));
  }
  heading("overlays");
  railTool("who", railSay("whoOverlay") || railSay("whoRuns"), false);
  var runs = T.runBy || {}, sups = emDict(), kinds = ["us", "supplier", "shared"];
  for (var k in E.byId) if (E.byId[k].sup) { sups = emDict(T.supportFirst); kinds.push("maker", "unknown", "none"); break; }
  legend(kinds.map(function (by) { return [emMk("span", "pk-em-swatch pk-em-run-" + by), [emOf(runs, by), sups[by]].filter(Boolean).join(" · ")]; }));
  if (D.flows.some(function (f) { return f.integ; })) { railTool("integ", railSay("allIntegrations"), false); legend([[emKeyLine("pk-em-integ records"), railSay("integHint")]]); out.push(emMk("p", "pk-em-hint", { "data-em": "integsay", role: "status" })); }
  if (D.flows.length) {
    heading("flows", ident + "-flow");
    out.push(emMk("select", null, { "data-em": "flow", id: ident + "-flow", title: railSay("flowLabel") || null }));
    if (E.seqHref) out.push(E.seqLink = emMk("a", "pk-em-seqlink", { hidden: true, text: railSay("seqOpen") + " →" }));
    legend(emFlowKey(E, "pk-em-gap"));
  }
  out.push(emUndrawn(E));
  heading("layers");
  var chips = [];
  for (var i = D.layers.length - 1; i >= 0; i -= 1) chips.push(emChip("data-em-layer", D.layers[i].id, D.layers[i].label, D.layers[i].desc, null));
  out.push(emMk("div", "pk-em-chips", { role: "group", "aria-label": railSay("layersLabel") }, chips));
  if (D.envs.length) {
    heading("environments");
    out.push(emMk("div", "pk-em-chips", { role: "group", "aria-label": railSay("envsLabel") }, D.envs.map(function (x) { return emChip("data-em-env", x.id, x.label, null, x.colour); })));
  }
  heading("find", ident + "-q");
  out.push(emMk("input", null, { type: "search", "data-em": "q", id: ident + "-q", placeholder: railSay("findPlaceholder"), "aria-label": railSay("findLabel") }));
  out.push(emMk("p", "pk-em-hint", { "data-em": "found", role: "status" }));
  out.push(emMk("div", "pk-em-row", null, [emBtn("pk-em-tool", { "data-em": "openall", text: railSay("openAll") }), emBtn("pk-em-tool", { "data-em": "foldall", text: railSay("foldAll") })]));
  heading("endOfSupport");
  legend([[railBand("red"), TH.redText || ""], [railBand("ext"), TH.extText || ""], [railBand("amber"), TH.amberText || ""], [railBand("ok"), TH.okText || ""],
    [railBand("unknown"), TH.unknownText || ""],
    [emMk("span", "pk-em-info", { "aria-hidden": "true" }, ["i", emInMark("red")]), TH.insideText || ""], [TH.groupText || ""]]);
  heading("aboutTitle");
  railTool("about", railSay("about"));
  return out;
}
function emBuild(E) {
  E.grid = emMk("div", "pk-em-grid");
  E.stage = emMk("div", "pk-em-main", null, [emMk("div", "pk-em-state", null, [emBtn("pk-em-ctltog", { "data-em": "ctl", "aria-expanded": "true" }),
    emMk("span", null, { "data-em": "statebox", role: "status" })]), E.grid]);
  E.sideBody = emMk("div", "pk-em-pbd");
  E.side = emMk("aside", "pk-em-panel", { hidden: true }, [emMk("div", "pk-em-phd", null, [
    emMk("div", null, null, [emMk("p", "pk-em-pk"), emMk("p", "pk-em-ph", { role: "heading", "aria-level": "2" })]),
    emBtn("pk-em-x", { "aria-label": emWord(E, "close"), text: "×" })]), E.sideBody]);
  E.pop = emMk("div", "pk-em-pop", { role: "dialog", "aria-label": emWord(E, "whereFrom"), hidden: true });
  E.shell = emMk("div", "pk-em-app", null, [emMk("div", "pk-em-ctl", null, emRail(E)), E.stage, E.side, E.pop]);
  E.fig.insertBefore(E.shell, E.fig.querySelector(".pk-em-list"));
  E.fig.classList.add("pk-em-on");
  emLegendDim(E, "who", false);
  emLegendDim(E, "integ", false);
}
function emFull(E, on) {
  var b = emQ(E, "fill");
  E.v.full = on;
  E.fig.classList.toggle("pk-em-filled", on);
  root.classList.toggle("pk-em-fill", on);
  emPress(b, on);
  b.textContent = emWord(E, on ? "leaveWindow" : "fillWindow");
}
function emRailShow(E, on) {
  var b = emQ(E, "ctl"), say = emWord(E, on ? "hideControls" : "showControls");
  E.v.rail = on;
  E.shell.classList.toggle("pk-em-noctl", !on);
  b.setAttribute("aria-expanded", emTF(on));
  b.setAttribute("aria-label", say);
  b.title = say;
  b.textContent = on ? "«" : "»";
}

/* ── what a click does: the named tools first, then by attribute ── */
var EM_TOOLS = {
  fill: function (E) { emFull(E, !E.v.full); },
  ctl: function (E) { emRailShow(E, !E.v.rail); },
  chg: function (E, b) { E.v.marks = !E.v.marks; emPress(b, E.v.marks); emLegendDim(E, "chg", E.v.marks); emDraw(E); },
  who: function (E, b) { E.v.owners = !E.v.owners; emPress(b, E.v.owners); emLegendDim(E, "who", E.v.owners); emDraw(E); },
  integ: function (E, b) { E.v.wires = !E.v.wires; emPress(b, E.v.wires); emShowFlowNow(E); },
  about: function (E) { emAboutPane(E); },
  openall: function (E) {
    var v = E.v;
    E.D.layers.forEach(function (l) { v.rows[l.id] = true; });
    E.D.envs.forEach(function (x) { v.envs[x.id] = true; });
    for (var id in v.open) if (E.byId[id] && (E.byId[id].kind === "layer" || E.byId[id].kind === "env")) delete v.open[id];
    v.geoFold = emDict();
    emDraw(E);
  },
  foldall: function (E) { E.v.rows = emDict(); E.v.envs = emDict(); E.v.open = emDict(); emDraw(E); }
};
var EM_ANYWHERE = [
  ["data-em-state", function (E, id) { E.v.at = id; emDraw(E); }],
  ["data-em-layer", emRowToggle],
  ["data-em-env", emEnvToggle],
  ["data-drill", function (E, key) { E.v.sub[key] = !E.v.sub[key]; emPickFlow(E, E.v.flow); }],
  ["data-back", function (E) { emFlowPane(E); }],
  ["data-step", function (E, id) { if (id) emJump(E, id); }],
  ["data-go", function (E, id) { emJump(E, id, function () { emBoxPane(E, id); }); }]
];
var EM_IN_GRID = [
  ["data-row", emRowToggle],
  ["data-geoall", function (E) {
    var fold = !E.D.geos.every(function (g) { return E.v.geoFold[g.id]; });
    E.D.geos.forEach(function (g) { E.v.geoFold[g.id] = fold; });
    emDraw(E);
  }],
  ["data-geo", function (E, id) { E.v.geoFold[id] = !E.v.geoFold[id]; emDraw(E); }],
  ["data-fold", function (E, id) {
    var n = E.byId[id];
    if (!n) return;
    E.v.open[id] = !(emOpen(E, n) || !!(E.v.query && n.holds));
    emDraw(E);
  }]
];
function emRoute(E, t, table) {
  for (var i = 0; i < table.length; i += 1) {
    var hit = t.closest("[" + table[i][0] + "]");
    if (hit) { table[i][1](E, hit.getAttribute(table[i][0])); return true; }
  }
  return false;
}
function emClick(E, e) {
  var t = e.target;
  if (!t || !t.closest) return;
  E.v.touched = true;
  var meter = t.closest("[data-pop]");
  if (meter) { e.preventDefault(); emPopOpen(E, meter); return; }
  if (t.closest("[data-popclose]")) { emPopClose(E); return; }
  if (!t.closest(".pk-em-pop")) emPopClose(E);
  var named = t.closest("[data-em]"), act = named && emOf(EM_TOOLS, named.getAttribute("data-em"));
  if (act) { act(E, named); return; }
  if (t.closest(".pk-em-x") && E.side.contains(t)) { emPaneClose(E); return; }
  if (emRoute(E, t, EM_ANYWHERE) || !E.grid.contains(t) || emRoute(E, t, EM_IN_GRID)) return;
  var holder = t.closest("[data-id]"), id = holder && holder.getAttribute("data-id"), n = id && E.byId[id];
  if (!n) return;
  if (t.closest(".pk-em-info")) { emBoxPane(E, id); return; }
  if (!t.closest(".pk-em-tog, .pk-em-txt")) return;
  var inner = emKids(n).filter(function (k) { return emVisible(E, k) && (n.kind !== "place" || k.ground); });
  if (!inner.length) { emBoxPane(E, id); return; }
  E.v.open[id] = !emShowsInside(E, n);
  emDraw(E);
}
/* ── paper: a long map's lists, to the depth the diagram had open ── */
/* Whether what sits directly in a box, layer or place shows its own list on
 * paper: where the drawing has it open. A place's layers always show; a box
 * a grouping has gathered shows where its group is open too. */
function emPaperOpen(E, n, held) {
  for (var g = E.byId[E.parent[held.id]]; g && g !== n; g = E.byId[E.parent[g.id]]) if (!emShowsInside(E, g)) return false;
  if (n.kind === "place") return !held.ground || emGroundOpen(E, n);
  return n.kind === "layer" || n.kind === "env" ? emOpen(E, n) || !!(E.v.query && n.holds) : emShowsInside(E, n);
}
function emListed(n) { return n.listed || emKids(n); }
function emHowMany(n) { return emListed(n).reduce(function (c, k) { return c + emHowMany(k); }, n.kind === "layer" || n.kind === "env" ? 0 : 1); }
/* Takes out of the printed list what is inside anything shut, and says how
 * many boxes that is. The list holds the model's boxes in the model's order;
 * where the two do not match, all of it prints. */
function emPaperWalk(E, n, item) {
  var ul = item.querySelector(":scope > ul, :scope > details > ul"), kids = emListed(n), cut = 0;
  if (!ul || ul.children.length !== kids.length) return 0;
  var inside = kids.reduce(function (c, kid, i) {
    if (emPaperOpen(E, n, kid)) return c + emPaperWalk(E, kid, ul.children[i]);
    ul.children[i].classList.add("pk-em-lcut");
    cut += emHowMany(kid);
    return c;
  }, 0);
  if (cut) ul.parentNode.insertBefore(emMk("span", "pk-em-lmeta pk-em-lpaper", { text: emWord(E, "paperInside").replace("{n}", cut) }), ul);
  return cut + inside;
}
/* A phone's styles hide the diagram, so it has no depth to print to: there
 * the list prints whole, as it does with scripting off. */
function emPaperCut(E) {
  emPaperWhole(E);
  var list = E.fig.hasAttribute("data-em-long") && E.fig.querySelector(".pk-em-list"), places = list && list.querySelector(".pk-em-lplaces"), cut = 0;
  if (!places || getComputedStyle(E.fig.querySelector(".pk-em-app")).display === "none") return;
  each(places.children, function (item) { var p = E.places[item.getAttribute("data-em-place")]; if (p) cut += emPaperWalk(E, p, item); });
  if (!cut) return;
  var head = places.previousElementSibling;   /* the list's heading, which says every box is there */
  while (head && !head.classList.contains("pk-em-lhead")) head = head.previousElementSibling;
  if (!head) return;
  head.classList.add("pk-em-lcut");
  if (emWord(E, "paperDepth")) list.insertBefore(emMk("p", "pk-em-lhead pk-em-lpaper", { text: emWord(E, "paperDepth") }), head);
}
function emPaperWhole(E) {
  each(E.fig.querySelectorAll(".pk-em-list .pk-em-lpaper"), function (x) { x.parentNode.removeChild(x); });
  each(E.fig.querySelectorAll(".pk-em-list .pk-em-lcut"), function (x) { x.classList.remove("pk-em-lcut"); });
}
function emKey(E, e) {
  if (e.key !== "Escape") return;
  if (!E.pop.hidden) { emPopClose(E); e.stopPropagation(); return; }
  if (E.v.pane) { emPaneClose(E); e.stopPropagation(); return; }
  if (E.v.full && !E.fig.hasAttribute("data-pk-fill")) emFull(E, false);
}
function emListen(E) {
  var mode = emQ(E, "mode"), pick = emQ(E, "flow"), find = emQ(E, "q"), wait = 0, frame = 0;
  var quiet = emPopClose.bind(null, E), redraw = emShowFlowNow.bind(null, E);
  emOn(E.shell, "click", emClick.bind(null, E));
  emOn(E.shell, "keydown", emKey.bind(null, E));
  emOn(mode, "change", function () { E.v.mode = mode.value || null; emApplyGrouping(E); emDraw(E); });
  emOn(pick, "change", function () { E.v.touched = true; emPickFlow(E, pick.value); });
  emOn(find, "input", function () {
    clearTimeout(wait);
    wait = setTimeout(function () { E.v.query = find.value.trim().toLowerCase(); emDraw(E); }, 150);
  });
  emOn(E.stage, "scroll", quiet, { passive: true });
  emOn(E.sideBody, "scroll", quiet, { passive: true });
  emOn(doc, "click", function (e) { if (!E.pop.hidden && !E.shell.contains(e.target)) quiet(); });
  if (window.ResizeObserver) new ResizeObserver(function () { cancelAnimationFrame(frame); frame = requestAnimationFrame(redraw); }).observe(E.stage);
  else addEventListener("resize", redraw);
}
function estateMap(fig, D) {
  var E = emModel(fig, D), asked = E.first ? emHashRead() : {};
  emBuild(E);
  emListen(E);
  if (asked.s && E.order.indexOf(asked.s) !== -1) E.v.at = asked.s;
  else if (asked.f && E.flows[asked.f]) E.v.at = E.order.filter(function (s) { return emLives(E.flows[asked.f], s); })[0] || E.v.at;
  emApplyGrouping(E);
  emFull(E, E.v.full);
  emRailShow(E, true);
  if (asked.f && E.flows[asked.f]) emPickFlow(E, asked.f);
  else emDraw(E);
  if (asked.n && E.byId[asked.n]) emJump(E, asked.n, function () { emBoxPane(E, asked.n, true); });
  E.arriving = false;
  emHashWrite(E);
  return E;
}
/* ── the flows, one at a time, as a sequence, on a page of their own ──────
 * pagekit.estatemap_sequence writes a <figure class="pk-estate pk-em-seqfig">
 * holding the flows and the boxes they name compressed (script.pk-es-data: gzip, base64) and
 * every flow's steps as lists. Here the lists give way to a column of
 * controls (the point in time, the flow, the evidence key) and the drawing:
 * a column per box on the path, in the order the path first reaches it, and
 * an arrow per step, laid out down the page as each label's measured height
 * allows, then the same steps as a list (which is what a phone and paper
 * show). A link to the map carries the map's own address (s, f and n). */
var ES = { min: 170, max: 250, gap: 22 };
/* The other page's address, held to the rule of _link_base in estatemap.py:
 * one test feeds both the same list. */
function esLinkBase(fig, attr) {
  var b = fig.getAttribute(attr) || "", scheme = /^[a-z][a-z0-9+.-]*:/i.exec(b);
  if (/[#\s\u0000-\u001f\u007f-\u009f\ufeff]/.test(b)) return "";
  return !scheme || /^https?:$/i.test(scheme[0]) ? b : "";
}
function esHref(base, view) {
  var bits = [];
  ["s", "f", "n"].forEach(function (k) { if (view[k]) bits.push(k + "=" + encodeURIComponent(view[k])); });
  return base + (bits.length ? "#" + bits.join("&") : "");
}
function esLives(n, sid) { return !n || !n["in"] || n["in"].indexOf(sid) !== -1; }
/* The point in time a link to the map opens at: the one chosen here when the
 * flow and the box both exist then; else the first at which both do; else
 * the flow's first. */
function esStateFor(S, f, node) {
  var box = node ? S.D.boxes[node] : null, i;
  if (esLives(f, S.v.at) && esLives(box, S.v.at)) return S.v.at;
  for (i = 0; i < S.order.length; i += 1) if (esLives(f, S.order[i]) && esLives(box, S.order[i])) return S.order[i];
  for (i = 0; i < S.order.length; i += 1) if (esLives(f, S.order[i])) return S.order[i];
  return S.v.at;
}
function esToMap(S, f, node, cls, kids, title) {
  if (!S.mapHref) return emMk("span", cls, null, kids);
  var a = emMk("a", cls, { title: title || null }, kids);
  a.setAttribute("href", esHref(S.mapHref, { s: esStateFor(S, f, node), f: f.id, n: node }));
  return a;
}
function esStates(S, ids) {
  return ids.map(function (id) { var st = S.D.states[S.order.indexOf(id)] || {}; return st.short || st.label || id; }).join(", ");
}
function esBox(S, id) { return S.D.boxes[id] || { label: id }; }
function esModel(fig, D) {
  D.states = D.states || [];
  D.flows = D.flows || [];
  D.boxes = emDict(D.boxes);
  var S = { fig: fig, D: D, T: D.text || {}, first: !estates.length, ident: fig.id || "pk-estate-" + (estates.length + 1),
    order: D.states.map(function (s) { return s.id; }), flows: emDict(), prov: emDict(D.provenance), log: D.changes || [],
    meters: [], popFrom: null, mapHref: esLinkBase(fig, "data-em-map") };
  D.flows.forEach(function (f) { S.flows[f.id] = f; });
  S.v = { at: S.order[0] || "", flow: null, sub: emDict(), full: fig.getAttribute("data-pk-fill") === "on", touched: false };
  return S;
}
function esFirst(S) {
  var live = S.D.flows.filter(function (f) { return esLives(f, S.v.at); });
  var pick = live.filter(function (f) { return !f.integ; })[0] || live[0] || S.D.flows[0];
  return pick ? pick.id : null;
}

/* ── the controls ── */
function esRail(S) {
  var D = S.D, out = [];
  S.back = S.mapHref ? emMk("a", "pk-es-back", { text: "← " + emWord(S, "toMap") }) : null;
  out.push(emMk("div", "pk-em-top", null, [S.back, emMk("p", "pk-em-name", { text: D.title || "" }), emMk("p", "pk-em-lede", { text: emWord(S, "seqTitle") }),
    D.asof ? emMk("p", "pk-em-asof", { text: D.asof }) : null, emBtn("pk-em-tool", { "data-em": "fill", "aria-pressed": "false" })]));
  out.push(emMk("p", "pk-em-h", { text: emWord(S, "state") }));
  out.push(emMk("div", "pk-em-steps", { role: "group", "aria-label": emWord(S, "statesLabel") }, D.states.map(function (s) {
    return emBtn("pk-em-step", { "data-em-state": s.id, title: s.label || null }, [emMk("b", null, { text: s.short || s.label || s.id }), emMk("small", null, { text: s.when || "" })]);
  })));
  out.push(emMk("p", "pk-em-h", null, [emMk("label", null, { "for": S.ident + "-flow", text: emWord(S, "flows") })]));
  out.push(emMk("select", null, { "data-em": "flow", id: S.ident + "-flow", title: emWord(S, "seqPick") || null }));
  out.push(emMk("div", "pk-em-legend", null, emFlowKey(S, "pk-es-offline").map(function (r) { return emMk("span", null, null, r); })));
  out.push(emUndrawn(S));
  out.push(emMk("p", "pk-em-hint", { text: emWord(S, "seqHint") + (S.mapHref ? " " + emWord(S, "seqHintMap") : "") }));
  return out;
}
function esFlowWords(S, f) {
  return emFlowName(S, f) + (esLives(f, S.v.at) ? "" : " (" + (S.T.notNow || "") + ")");
}
function esChoices(S) {
  var v = S.v, sel = emQ(S, "flow"), T = S.T;
  var live = S.D.flows.filter(function (f) { return esLives(f, v.at) || f.id === v.flow; });
  var sig = v.at + "\n" + live.map(function (f) { return f.id; }).join("\n");
  if (sel.getAttribute("data-was") !== sig) {
    var integ = [];
    sel.textContent = "";
    live.forEach(function (f) { if (f.integ) integ.push(f); else sel.appendChild(emMk("option", null, { value: f.id, text: esFlowWords(S, f) })); });
    if (integ.length) sel.appendChild(emMk("optgroup", null, { label: (T.integrations || "") + " (" + integ.length + ")" },
      integ.map(function (f) { return emMk("option", null, { value: f.id, text: esFlowWords(S, f) }); })));
    sel.setAttribute("data-was", sig);
  }
  sel.value = v.flow || "";
  each(S.shell.querySelectorAll("[data-em-state]"), function (b) { emPress(b, b.getAttribute("data-em-state") === v.at); });
  var f = v.flow && S.flows[v.flow];
  if (S.back) S.back.setAttribute("href", esHref(S.mapHref, f ? { s: esStateFor(S, f, null), f: f.id } : { s: v.at }));
}

/* ── the drawing ── */
function esHead(S, f) {
  var T = S.T, st = S.D.states[S.order.indexOf(S.v.at)] || {}, out = [
    emMk("p", "pk-es-kind", { text: [f.kind, f.planned && T.tagPlanned, !(f.hops || []).some(function (h) { return h.loose; }) && T.seqSteps].filter(Boolean).join(" · ") }),
    emMk("p", "pk-es-title", { role: "heading", "aria-level": "2", text: f.label || f.id }),
    /* Paper has no controls beside it, so there the title says when. */
    emMk("p", "pk-es-when", { text: emWord(S, "state") + ": " + [st.label || st.short || S.v.at, st.when].filter(Boolean).join(" · ") })];
  if (f.summary) out.push(emMk("p", "pk-es-sum", { text: f.summary }));
  if (!esLives(f, S.v.at)) out.push(emMk("p", "pk-es-note", { text: (T.flowNotNow || "").replace("{states}", esStates(S, f["in"] || [])) }));
  if (S.mapHref) {
    var a = emMk("a", "pk-es-tomap", { text: (T.toMapFlow || "") + " →" });
    a.setAttribute("href", esHref(S.mapHref, { s: esStateFor(S, f, null), f: f.id }));
    out.push(emMk("p", null, null, [a]));
  }
  return out;
}
/* A step's number, words (a link to its box on the map), evidence meter, and
 * for a step with steps inside, the control that opens and closes them. */
function esMsg(S, f, s, where) {
  var hop = s.hop;
  return [emMk("span", "pk-es-n", { text: s.num }),
    esToMap(S, f, hop.node, "pk-es-ml", [hop.label || esBox(S, hop.node).label], S.T.toMapBox),
    emMeter(S, hop.ev, hop.prov, hop.node, hop.seen), hop.sub ? emDrill(S, f, s, where) : null];
}
/* A step is drawn as not there when the flow, its box, or the box it comes
 * from is not there at the point in time chosen. */
function esAway(S, f, s) {
  return !esLives(f, S.v.at) || !esLives(esBox(S, s.hop.node), S.v.at) || !!(s.prev && !esLives(esBox(S, s.prev.hop.node), S.v.at));
}
function esDetail(S, s) {
  var hop = s.hop;
  return [emSent(S, s), hop.detail ? emMk("span", null, { text: hop.detail }) : null,
    hop.seen ? emMk("span", "pk-es-seen", { text: (S.T.seen || "") + ": " + hop.seen }) : null];
}
function esCanvas(S, f, steps) {
  var cols = [], colOf = emDict(), at = S.v.at, away = !esLives(f, at);
  /* In the order the path reaches them: the steps inside an open one come on the way to its own box. */
  steps.slice().sort(function (a, b) { return a.i - b.i || (b.inner - a.inner) || a.j - b.j; }).forEach(function (s) {
    var id = s.hop.node;
    if (!(id in colOf)) { colOf[id] = cols.length; cols.push(id); }
  });
  var n = cols.length, room = S.main.clientWidth - 36;
  var cw = Math.max(ES.min, Math.min(ES.max, Math.floor((room - (n - 1) * ES.gap) / Math.max(1, n))));
  var W = n * cw + (n - 1) * ES.gap, tall = 0;
  function left(i) { return i * (cw + ES.gap); }
  function cx(i) { return left(i) + cw / 2; }
  S.heads.style.width = S.body.style.width = W + "px";
  var heads = cols.map(function (id, i) {
    var box = esBox(S, id), off = !esLives(box, at);
    var e = esToMap(S, f, id, "pk-es-col" + (off || away ? " pk-es-off" : ""), [emMk("span", "pk-em-ico", null, [emIcon(box.icon || "group")]),
      emMk("span", "pk-es-ct", null, [emMk("b", null, { text: box.label }), (box.place || box.kindLabel) ? emMk("span", "pk-es-cp", { text: box.place || box.kindLabel }) : null,
        off ? emMk("span", "pk-em-tag pk-em-t-gone", { text: S.T.notNow || "" }) : null])], S.T.toMapBox);
    e.setAttribute("data-node", id);
    e.style.left = left(i) + "px";
    e.style.width = cw + "px";
    S.heads.appendChild(e);
    return e;
  });
  heads.forEach(function (e) { tall = Math.max(tall, e.offsetHeight); });
  heads.forEach(function (e) { e.style.height = tall + "px"; });
  S.heads.style.height = tall + "px";
  var y = 18, arrows = [];
  steps.forEach(function (s) {
    var hop = s.hop, b = colOf[hop.node], a = s.prev ? colOf[s.prev.hop.node] : b, ev = emEv(hop.ev), off = esAway(S, f, s);
    var x1 = cx(a), x2 = cx(b), side = a === b, x = side ? x2 + 14 : Math.min(x1, x2) + 10;
    var w = side ? cw + ES.gap - 24 : Math.abs(x2 - x1) - 20;
    var msg = emMk("div", "pk-es-msg " + ev + (off ? " pk-es-off" : ""), { "data-step": s.key, style: "left:" + x + "px;top:" + y + "px;width:" + w + "px" }, esMsg(S, f, s, "c"));
    S.body.appendChild(msg);
    var ay = y + msg.offsetHeight + 6;
    arrows.push({ x1: x1, x2: x2, y: ay, start: !s.prev, loose: s.loose, inner: s.inner, side: side, ev: ev, off: off });
    var det = esDetail(S, s);
    if (s.loose) det.unshift(emMk("span", "pk-es-loose", { text: emInitial(S.T.noOrder) }));
    y = ay + 12;
    if (det.some(Boolean)) {
      var d = emMk("div", "pk-es-det", { style: "left:" + x + "px;top:" + (ay + 8) + "px;width:" + w + "px" }, det);
      S.body.appendChild(d);
      y = ay + 8 + d.offsetHeight + 8;
    }
    y += 14;
  });
  var H = y + 8, svg = emMk("@svg", null, { width: W, height: H, "aria-hidden": "true" }), defs = emMk("@defs");
  ["measured", "records", "inferred", "unknown", "pk-es-offline"].forEach(function (c) {
    defs.appendChild(emMk("@marker", null, { id: S.ident + "-a-" + c, viewBox: "0 0 12 12", refX: 10, refY: 6, markerWidth: 8, markerHeight: 8, orient: "auto-start-reverse" },
      [emMk("@path", "pk-es-arrow " + c, { d: "M1 1L11 6L1 11Z" })]));
  });
  svg.appendChild(defs);
  cols.forEach(function (id, i) {
    svg.appendChild(emMk("@line", "pk-es-life" + (esLives(esBox(S, id), at) && !away ? "" : " pk-es-offline"), { x1: cx(i), y1: 0, x2: cx(i), y2: H }));
  });
  arrows.forEach(function (r) {
    var cls = r.off ? "pk-es-offline" : r.ev, d;
    /* Where the path starts, a disc; where it passes through at no known step, a ring. */
    if (r.start) { svg.appendChild(emMk("@circle", "pk-es-dot" + (r.loose ? " pk-es-pass" : "") + (r.off ? " pk-es-offline" : ""), { cx: r.x2, cy: r.y, r: 6 })); return; }
    if (r.side) d = "M" + r.x1 + " " + (r.y - 12) + " C" + (r.x1 + 46) + " " + (r.y - 12) + " " + (r.x1 + 46) + " " + r.y + " " + (r.x1 + 5) + " " + r.y;
    else d = "M" + (r.x1 + (f.direction !== "both" ? 0 : r.x2 > r.x1 ? 5 : -5)) + " " + r.y + " L" + (r.x2 + (r.x2 > r.x1 ? -5 : 5)) + " " + r.y;
    emStroke(svg, d, "pk-em-halo", 6);
    emStroke(svg, d, cls, r.inner ? 1.8 : 0, emHeads(f, S.ident + "-a-" + cls));
  });
  S.body.style.height = H + "px";
  S.body.insertBefore(svg, S.body.firstChild);
  S.body.setAttribute("data-cols", String(n));
}
function esList(S, f, steps) {
  var T = S.T, list = emMk("ol", "pk-em-path"), inner = null;
  steps.forEach(function (s) {
    var hop = s.hop, det = esDetail(S, s), here = esBox(S, hop.node), gone = !esLives(here, S.v.at), say = [s.loose && T.noOrder, gone && T.notNow];
    var route = s.prev && s.prev.hop.node !== hop.node ? esBox(S, s.prev.hop.node).label + emWay(f) + here.label : here.label;
    var item = emMk("li", "pk-em-" + emEv(hop.ev) + (esAway(S, f, s) ? " pk-es-off" : ""), { "data-step": s.key }, esMsg(S, f, s, "l").concat([
      emMk("div", "pk-em-d pk-es-route", { text: [route].concat(say).filter(Boolean).join(" · ") }),
      det.some(Boolean) ? emMk("div", "pk-em-d", null, det) : null,
      emMk("div", "pk-em-d pk-es-ev", { text: emWord(S, "howWeKnow") + ": " + emEvWord(S, hop.ev) })]));
    if (s.inner) { inner.appendChild(item); return; }
    list.appendChild(item);
    if (s.open) item.appendChild(inner = emMk("ol", "pk-em-path"));
  });
  return [emMk("p", "pk-em-ph3", { text: T.seqList || "" }), list];
}
function esDraw(S) {
  var f = S.v.flow ? S.flows[S.v.flow] : null, back = emFocusKey(S);
  emPopClose(S);
  S.meters = [];
  esChoices(S);
  [S.head, S.heads, S.body, S.list].forEach(function (e) { e.textContent = ""; });
  S.fig.classList.toggle("pk-es-has", !!f);
  if (!f) { S.head.appendChild(emMk("p", "pk-es-sum", { text: S.T.noFlows || "" })); esHashWrite(S); return; }
  emAdd(S.head, esHead(S, f));
  var steps = emSteps(S, f);
  esCanvas(S, f, steps);
  emAdd(S.list, esList(S, f, steps));
  esHashWrite(S);
  emFocusBack(S, back);
}
function esHashWrite(S) {
  if (!S.first) return;
  var parts = ["s=" + encodeURIComponent(S.v.at)];
  if (S.v.flow) parts.push("f=" + encodeURIComponent(S.v.flow));
  var want = parts.join("&"), have = location.hash.replace(/^#/, "");
  if (want !== have && (S.v.touched || /(?:^|&)[sf]=/.test(have))) setHash(want);
}
function esBuild(S) {
  S.head = emMk("div", "pk-es-head");
  S.heads = emMk("div", "pk-es-heads");
  S.body = emMk("div", "pk-es-body");
  S.canvas = emMk("div", "pk-es-canvas", null, [S.heads, S.body]);
  S.list = emMk("div", "pk-es-steps");
  /* Paper has no controls, so what is not drawn is said after the steps there. */
  var gone = emUndrawn(S);
  if (gone) gone.open = true;
  S.main = emMk("div", "pk-em-main pk-es-main", null, [S.head, S.canvas, S.list, gone && emMk("div", "pk-es-undrawn", null, [gone])]);
  S.pop = emMk("div", "pk-em-pop", { role: "dialog", "aria-label": emWord(S, "whereFrom"), hidden: true });
  S.shell = emMk("div", "pk-em-app", null, [emMk("div", "pk-em-ctl", null, esRail(S)), S.main, S.pop]);
  S.fig.insertBefore(S.shell, S.fig.querySelector(".pk-em-list"));
  S.fig.classList.add("pk-es-on");
}
function esListen(S) {
  var pick = emQ(S, "flow"), frame = 0, wide = 0;
  emOn(S.shell, "click", function (e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var meter = t.closest("[data-pop]");
    if (meter) { e.preventDefault(); emPopOpen(S, meter); return; }
    if (t.closest("[data-popclose]")) { emPopClose(S); return; }
    if (!t.closest(".pk-em-pop")) emPopClose(S);
    var st = t.closest("[data-em-state]"), drill = t.closest("[data-drill]");
    if (st) { S.v.touched = true; S.v.at = st.getAttribute("data-em-state"); esDraw(S); }
    else if (drill) { S.v.touched = true; S.v.sub[drill.getAttribute("data-drill")] = !S.v.sub[drill.getAttribute("data-drill")]; esDraw(S); }
    else if (t.closest('[data-em="fill"]')) emFull(S, !S.v.full);
  });
  emOn(S.shell, "keydown", function (e) {
    if (e.key !== "Escape") return;
    if (!S.pop.hidden) { emPopClose(S); e.stopPropagation(); }
    else if (S.v.full && !S.fig.hasAttribute("data-pk-fill")) emFull(S, false);
  });
  emOn(pick, "change", function () { S.v.touched = true; S.v.flow = pick.value || null; esDraw(S); });
  emOn(S.main, "scroll", function () { emPopClose(S); }, { passive: true });
  emOn(doc, "click", function (e) { if (!S.pop.hidden && !S.shell.contains(e.target)) emPopClose(S); });
  /* Columns share the width, so a change of width lays the drawing out again. */
  function redraw() { if (S.main.clientWidth !== wide) { wide = S.main.clientWidth; esDraw(S); } }
  if (window.ResizeObserver) new ResizeObserver(function () { cancelAnimationFrame(frame); frame = requestAnimationFrame(redraw); }).observe(S.main);
  else addEventListener("resize", redraw);
}
function estateSequence(fig, D) {
  var S = esModel(fig, D), asked = S.first ? emHashRead() : {};
  esBuild(S);
  esListen(S);
  if (asked.s && S.order.indexOf(asked.s) !== -1) S.v.at = asked.s;
  emFull(S, S.v.full);
  var want = asked.f && S.flows[asked.f] ? asked.f : null;
  if (want && !(asked.s && S.order.indexOf(asked.s) !== -1)) S.v.at = esStateFor(S, S.flows[want], null);
  S.v.flow = want || esFirst(S);
  esDraw(S);
  return S;
}
/* ── opening the model ──
 * The model travels as JSON, gzipped, then base64 (pagekit.estatemap), and
 * opens with the browser's own DecompressionStream, which needs no origin, so
 * it opens from a file and in a sandboxed viewer's frame alike. Opening is
 * asynchronous: every figure starts opening at once, and each is built in
 * page order as its model arrives, so the first on the page still keeps the
 * address. Until then a figure is marked pk-em-wait (its lists stay hidden on
 * a wide screen, so they do not flash before the diagram) and aria-busy. A
 * figure whose model cannot be opened (no DecompressionStream, or the data is
 * damaged) keeps its lists, which hold every box and flow, and says why above them,
 * in the words the page wrote for it. */
function emData(script) {
  return new Promise(function (done) {
    if (typeof DecompressionStream !== "function") throw new Error("this browser has no DecompressionStream");
    var bin = atob(script.textContent.replace(/\s+/g, "")), bytes = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
    done(new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text());
  }).then(JSON.parse);
}
function emFail(fig) {
  var words = fig.getAttribute("data-em-fail");
  fig.classList.add("pk-em-failed");
  if (words) fig.insertBefore(emMk("p", "pk-em-fail", { role: "note", text: words }), fig.querySelector(".pk-em-list"));
}
function initEstates() {
  var turn = Promise.resolve();
  each(doc.querySelectorAll("figure.pk-estate"), function (fig) {
    if (["pk-em-on", "pk-es-on", "pk-em-wait", "pk-em-failed"].some(function (c) { return fig.classList.contains(c); })) return;
    var esData = fig.querySelector("script.pk-es-data"), script = esData || fig.querySelector("script.pk-em-data");
    if (!script) return;
    var got = emData(script);
    got.then(null, function () {});   /* handled below, in page order; this keeps it from being reported unhandled meanwhile */
    fig.classList.add("pk-em-wait");
    fig.setAttribute("aria-busy", "true");
    function done() { fig.classList.remove("pk-em-wait"); fig.removeAttribute("aria-busy"); }
    turn = turn.then(function () { return got; }).then(function (D) {
      done();
      var E = esData ? estateSequence(fig, D) : estateMap(fig, D);
      if (E) estates.push(E);
    }, function () { done(); emFail(fig); }).then(null, function (x) {
      /* A fault in building is thrown where the page's error reporting sees
       * it, as it was before opening became asynchronous, and the next
       * figure is still built. */
      setTimeout(function () { throw x; });
    });
  });
}
on("built", initEstates);
on("print", function () { estates.forEach(emPaperCut); });
on("unprint", function () { estates.forEach(emPaperWhole); });
/* pk:end estate-map */

/* ── wiring ─────────────────────────────────────────────────────────────── */
function init() {
  root.classList.add("pk", "pk-js");
  root.setAttribute("data-pk-kit", KIT);
  each(doc.querySelectorAll("table"), function (t) {
    if (t.closest(".pk-float")) return;
    fire("table", t);
  });
  if (OWN) initParts();
  fire("start");
  buildPanel();
  fire("built");
  initTheme();
  watchScheme();
  tame(doc);
  if (parts.length) {
    var start = partOf(targetOf(location.hash));
    showPart(start || parts[0], { scroll: false, quiet: true, hash: false });
  }
  addEventListener("scroll", floatAll, { passive: true });
  addEventListener("resize", function () { rebuildAll(); if (innerWidth >= PANEL_MIN) drawer(false); });
  doc.addEventListener("toggle", function () { fire("shown"); rebuildAll(); foldLabel(); }, true);
  /* Find-in-page cannot search rows that are not drawn, or a part where the
   * browser cannot reveal hidden matches, so the shortcut opens them first:
   * the parts, then every tab, then the long tables, so a table that could
   * not be measured until its part or tab showed opens too. */
  doc.addEventListener("keydown", function (e) {
    if ((e.metaKey || e.ctrlKey) && !e.altKey && (e.key === "f" || e.key === "F")) {
      if (parts.length && !UNTIL_FOUND && !allMode) showAll();
      fire("find");
    }
    if (e.key === "Escape" && root.classList.contains("pk-drawer")) drawer(false);
  });
  function follow(e, a) {
    var id = linkTarget(a).slice(1), t = byId(id);
    if (!t) return;
    /* A page the kit was added to keeps its own links, except inside a
     * viewer's frame, where the browser cannot follow a "#" link in a
     * sandboxed document and the kit has to (measured in both engines). */
    if (!OWN && !FRAMED) { fire("open", t); return; }
    e.preventDefault();
    go(t, id);
  }
  doc.addEventListener("click", function (e) {
    if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    var a = e.target && e.target.closest ? e.target.closest('a[href^="#"], a[data-pk-href]') : null;
    if (!a || a.closest(".pk-panel") || (e.defaultPrevented && !a.hasAttribute("data-pk-href"))) return;
    follow(e, a);
  });
  doc.addEventListener("keydown", function (e) {
    if (e.key !== "Enter" || !e.target.hasAttribute || !e.target.hasAttribute("data-pk-href")) return;
    if (e.target.closest(".pk-panel")) { e.preventDefault(); e.target.click(); return; }
    follow(e, e.target);
  });
  function arrive() {
    var t = targetOf(location.hash);
    if (!t) return;
    if (OWN) go(t, location.hash.slice(1));
    /* A page the kit was added to keeps its own links. A link into a closed
     * fold needs nothing more (Chromium and WebKit open the fold themselves),
     * but a link to a fold's title, which is on screen already, opens nothing,
     * so the fold it names is opened here (measured in both engines). */
    else if (t.tagName === "SUMMARY" && t.parentNode && !t.parentNode.open) { reveal(t); }
    else if (t.closest && t.closest("table.pk-collapsed, .pk-tabs > .pk-tab[hidden], .pk-lvl-out")) { fire("open", t); try { t.scrollIntoView(); } catch (e) {} }
  }
  addEventListener("hashchange", arrive);
  if (location.hash) arrive();
  var was = null;
  addEventListener("beforeprint", function () {
    fire("print");
    if (parts.length && !allMode) { was = current; showAll(); }
  });
  addEventListener("afterprint", function () {
    fire("unprint");
    if (was) { showPart(was, { scroll: false, quiet: true }); was = null; }
  });
  floatAll();
}
if (doc.readyState === "loading") doc.addEventListener("DOMContentLoaded", init);
else init();
})();
