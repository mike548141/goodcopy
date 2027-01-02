#!/usr/bin/env python3
"""Drive a pagekit page in real browser engines and report what broke.

Runs each page in Chromium (the engine of Chrome and Edge) and WebKit (the
engine of Safari), two ways each:

* **direct**, as if opened from disk or a mail attachment;
* **sandboxed**, inside a frame with the same lock-down the SharePoint,
  OneDrive and Teams file viewer uses (``sandbox="allow-scripts allow-forms"``,
  measured on SharePoint Online in November 2026): no storage, no
  pop-ups, no downloads, no print dialog from script, no history writes;
* **viewer**, sandboxed as above and with a script that takes over in-page
  links before the page sees them, as that viewer was measured to do;
* **srcdoc**, sandboxed and loaded as ``about:srcdoc``, the way the Teams
  file viewer loads a page (seen in the same measurement). Teams is reported to break
  in-page links there, but this mode did not reproduce a break when the link
  fix was switched off, so it proves the page runs in such a
  frame, not that Teams' own handling is covered. The **viewer** mode does
  reproduce SharePoint's: with the fix off, its link checks fail.

and at a laptop width and a phone width. It records every script error, then
exercises the features the page has (parts, long tables, pinned headings,
links into hidden places, charts that draw when seen, copying a table or a
diagram out and a link to a section (by real mouse clicks), tabs within a
section (by real clicks and keys), the title block one part at a time, an
estate map and a page of its flows as sequences,
showing items by level (by real clicks and keys), charts of counts, a table to
filter and the counts that link into it, flow diagrams and boxes in bands, defined terms, identifiers in a drawing
and links the page marks (pointed at, reached with Tab and clicked), a link arriving
into a closed section, the theme switch, reduced motion, print) and checks each did what
it should. Screenshots go to ``--shots``.

A page carries the kit's core and only the features it uses, so the probe
also loads it a second time with every feature put back, and fails if the
whole kit does something there that the page's own kit cannot: a feature the
page uses whose code was left out. Each feature the page carries must do there
what it does with the whole kit.

An estate figure is checked against the model the page carries, not only for
having drawn something: at every point in time the columns, the boxes in each
cell and in each box opened, and the change marks; every flow's and
integration's lines, step numbers, words, details, evidence and links; every
line between integrated boxes; every match a search finds. A figure that opens
filling the window is put back in the page, by its own control, while the page
beneath it is checked.

The page of a report view (`pagekit.report_page`) has a script of its own and no
kit, so it gets checks of its own, by real clicks and keys: the three parts, the
tabs, a group of the inventory opened down to the evidence under a row, the
filter, a requirement followed to its records, the picture's words inside their
boxes, and paper.

Needs Playwright (``python3 -m playwright``). On a machine whose browser
cache is newer than the library, pass the engines' paths with
``--chromium`` / ``--webkit``.

    python3 tools/probe.py PAGE.html [--shots DIR]
"""
from __future__ import annotations

import argparse
import glob
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pagekit  # noqa: E402

CACHE = Path.home() / "Library/Caches/ms-playwright"
SANDBOX = "allow-scripts allow-forms"

# A viewer that takes over in-page links before the page's own script sees
# them, as SharePoint Online's file viewer was measured to do: it
# scrolls to the target itself and records the link in its own address bar.
HIJACK = ("<script>addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a[href^=\"#\"]');"
          "if(!a)return;e.preventDefault();var t=document.getElementById(a.getAttribute('href').slice(1));"
          "if(t)t.scrollIntoView();},true);</script>")

HOST = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>html,body{margin:0;height:100%}
iframe{border:0;width:100%;height:100%;display:block}</style></head><body>
<iframe id="f" sandbox="@SANDBOX@"></iframe><script>
var s = @PAGE@, f = document.getElementById('f');
if (@SRCDOC@) f.srcdoc = s; else f.src = URL.createObjectURL(new Blob([s], {type: 'text/html'}));
</script></body></html>"""

# Each check runs in the page and returns [name, ok, detail]. They act on
# what the page has, so one probe serves any pagekit page.
CHECKS = r"""
async () => {
  const out = [], d = document, wait = ms => new Promise(r => setTimeout(r, ms));
  const shut = el => { const d = el.closest('details:not([open])'); if (!d) return false; const s = d.querySelector(':scope > summary'); return !(s && s.contains(el)); };
  const vis = el => !!(el && el.getClientRects().length && el.getBoundingClientRect().height > 0 && getComputedStyle(el).visibility !== 'hidden' && !el.closest('.pk-part[hidden]') && !shut(el));
  const inView = el => { const r = el.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight; };
  const add = (n, ok, det) => out.push([n, !!ok, det || '']);
  // Waits for a condition rather than a fixed time, so a loaded machine slows the probe, not fails it.
  const until = async (fn, ms = 2500) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { if (fn()) return true; await wait(60); } return !!fn(); };
  const hrefOf = a => a.getAttribute('href') || a.getAttribute('data-pk-href') || '';
  const LINKS = 'a[href^="#"], a[data-pk-href]';
  add('script ran', d.documentElement.classList.contains('pk-js'));
  const mk = d.getElementById('pk-mark-top');
  if (mk) { const mb = d.getElementById('pk-mark-bottom'), r1 = mk.getBoundingClientRect(), r2 = mb && mb.getBoundingClientRect();
    const meta = d.querySelector('meta[name="protective-marking"]');
    const first = [...d.querySelectorAll('header, main, #pk-main')].find(vis);
    add('marking at the top and bottom of the screen, and in the file', r1.top <= 0.5 && r2 && Math.abs(r2.bottom - innerHeight) <= 1
        && meta && meta.content === mk.textContent && (!first || first.getBoundingClientRect().top >= r1.bottom - 1),
        mk.textContent + ' · ' + getComputedStyle(mk).color); }
  const wm = d.getElementById('pk-watermark');
  if (wm) add('watermark lets clicks through', getComputedStyle(wm).pointerEvents === 'none', wm.textContent);
  add('charset utf-8', d.characterSet.toLowerCase() === 'utf-8', d.characterSet);
  const mac = (d.body.innerText.match(/[āēīōūĀĒĪŌŪ]/g) || []).length;
  add('macrons stored as single characters', !/\u0304/.test(d.body.textContent), mac + ' macron letters on screen');
  const moving = [...d.querySelectorAll('.pk-mo')].filter(vis);
  if (moving.length) {
    const m = moving.find(e => e.getBoundingClientRect().top > innerHeight) || moving[0];
    const below = m.getBoundingClientRect().top > innerHeight, early = m.classList.contains('pk-in');
    m.scrollIntoView({block: 'center', behavior: 'instant'}); await wait(2600);
    const bar = m.querySelector('.pk-bar, .pk-tbar, .cbarfill'), lab = m.querySelector('.pk-mlab');
    const done = bar && getComputedStyle(bar).transform === 'none' && (!lab || getComputedStyle(lab).opacity === '1');
    add('a chart draws when it comes into view', (!below || !early) && m.classList.contains('pk-in') && done,
        moving.length + ' moving; ' + (below ? (early ? 'drew before it was seen' : 'waited until seen') : 'in view at load'));
    scrollTo(0, 0); await wait(150);
  }
  const parts = [...d.querySelectorAll('.pk-part')];
  if (parts.length >= 2) {
    add('one part shown at load', parts.filter(vis).length === 1, parts.filter(vis).map(p => p.id).join());
    const links = [...d.querySelectorAll('.pk-panel .pk-a1')];
    links[1].click(); await wait(250);
    add('selector shows part 2 only', vis(parts[1]) && parts.filter(vis).length === 1 && links[1].getAttribute('aria-current') === 'true');
    const loud = d.querySelector('.pk-toast.pk-on');
    add('a part change is announced to screen readers only', !loud, loud ? 'shown on screen: ' + loud.textContent : '');
    // Parts not shown keep a box of no height; no margin may stack up above the part shown.
    const lastL = links[parts.length - 1]; lastL.click(); await wait(250);
    const box = parts[0].parentElement, bs = getComputedStyle(box);
    const room = parts[parts.length - 1].getBoundingClientRect().top - box.getBoundingClientRect().top
      - parseFloat(bs.paddingTop) - parseFloat(bs.borderTopWidth);
    add('no space stacks above a part shown alone', vis(parts[parts.length - 1]) && room < 4,
        Math.round(room) + 'px above part ' + parts.length + ' of ' + parts.length);
    const starts = parts.filter(p => (p.getAttribute('data-pk-group') || '').trim());
    if (starts.length) {
      const labs = [...d.querySelectorAll('.pk-panel .pk-glabel')];
      const lists = [...d.querySelectorAll('.pk-panel ol.pk-l1[aria-labelledby]')];
      const named = lists.every(o => { const l = d.getElementById(o.getAttribute('aria-labelledby')); return l && labs.includes(l) && o.previousElementSibling === l; });
      const nums = links.map(a => (a.querySelector('.pk-pn') || {}).textContent || '');
      const run = nums.every((n, i) => n === '' || n === String(i + 1)) || nums.some(n => !/^\d+$/.test(n));
      add('part groups are labelled in the panel', labs.length === starts.length && lists.length === starts.length && named
          && labs.map(l => l.textContent).join('|') === starts.map(p => p.getAttribute('data-pk-group').trim()).join('|') && run,
          labs.map(l => l.textContent).join(' · ') + '; numbers ' + nums.join(','));
    }
    links[1].click(); await wait(250);
    const nx = parts[1].querySelector('.pk-partnav .pk-next');
    if (nx) { nx.click(); await wait(250); add('next-part link moves on', vis(parts[2]) && !vis(parts[1])); }
    links[0].click(); await wait(250);
    const xl = [...parts[0].querySelectorAll(LINKS)].find(a => { const t = d.getElementById(hrefOf(a).slice(1)); return t && t.closest('.pk-part') && t.closest('.pk-part') !== parts[0]; });
    if (xl) { const t = d.getElementById(hrefOf(xl).slice(1)); xl.click(); await wait(400);
      add('link into another part lands', vis(t) && inView(t), hrefOf(xl)); }
    const all = d.querySelector('.pk-allbtn');
    if (all) { all.click(); await wait(250); add('all parts on one page', parts.every(vis));
      all.click(); await wait(250); add('back to one part', parts.filter(vis).length === 1); }
    // The part with the most sub-sections (outside its pictures) lists them.
    const subs = p => [...p.querySelectorAll('h3')].filter(h => !h.closest('figure, .pk-pane, .pane')).length;
    const most = parts.reduce((m, p, i) => subs(p) > subs(parts[m]) ? i : m, 0);
    if (subs(parts[most]) >= 2) { links[most].click(); await wait(300);
      const toc = d.querySelectorAll('.pk-panel .pk-l2 a');
      add('contents of the part listed', toc.length >= 2, toc.length + ' entries for part ' + (most + 1)); }
    links[0].click(); await wait(250);
  } else if (d.querySelector('.pk-panel')) {
    const links = [...d.querySelectorAll('.pk-panel .pk-a1')];
    add('panel lists the sections', links.length >= 2, links.length + ' sections');
    const k = Math.min(2, links.length - 1), t = d.getElementById(hrefOf(links[k]).slice(1));
    links[k].click(); await until(() => t && inView(t) && links[k].closest('li').classList.contains('pk-cur'));
    add('a section in the panel lands', t && inView(t) && links[k].closest('li').classList.contains('pk-cur'), hrefOf(links[k]));
    scrollTo(0, 0); await wait(200);
  }
  const panel = d.querySelector('.pk-panel');
  if (panel) {
    const q = panel.querySelector('input[type=search]');
    const para = [...d.querySelectorAll('p')].find(p => !p.closest('.pk-panel, header, footer, figure') && /[a-z]{7,}/.test(p.textContent));
    const word = para ? para.textContent.match(/[a-z]{7,}/)[0] : 'the';
    q.value = word; q.dispatchEvent(new Event('input', {bubbles: true})); await wait(400);
    const hits = panel.querySelectorAll('.pk-rlist a');
    add('search finds the words', hits.length > 0, hits.length + ' results for "' + word + '"');
    if (hits.length) { hits[0].click(); await wait(500); const id = hrefOf(hits[0]).slice(1), t = d.getElementById(id);
      add('a search result lands', t && vis(t) && inView(t), id); }
    q.value = ''; q.dispatchEvent(new Event('input', {bubbles: true})); await wait(200);
    const fb = panel.querySelector('.pk-foldall');
    if (fb) { const ds = [...d.querySelectorAll('details')].filter(x => !x.closest('.pk-panel'));
      fb.click(); await wait(150); const allOpen = ds.every(x => x.open), l1 = fb.textContent;
      fb.click(); await wait(150); const allShut = ds.every(x => !x.open), l2 = fb.textContent;
      add('one control expands and collapses all', allOpen && allShut && l1 !== l2, l1.trim() + ' / ' + l2.trim()); }
    const sb = panel.querySelector('.pk-slimbtn');
    if (sb && vis(sb)) { const w0 = panel.getBoundingClientRect().width;
      sb.click(); await until(() => panel.getBoundingClientRect().width < 70 && parseFloat(getComputedStyle(d.body).paddingLeft) < 70);
      const w1 = panel.getBoundingClientRect().width, pad = parseFloat(getComputedStyle(d.body).paddingLeft);
      const ctl = [...panel.querySelectorAll('.pk-slimbar button')].filter(vis).length;
      panel.querySelector('.pk-slimopen').click(); await until(() => Math.abs(panel.getBoundingClientRect().width - w0) < 1);
      const w2 = panel.getBoundingClientRect().width;
      add('panel folds to a narrow bar and back', w1 < 70 && pad < 70 && ctl >= 3 && Math.abs(w2 - w0) < 1,
          Math.round(w0) + ' -> ' + Math.round(w1) + ' -> ' + Math.round(w2) + 'px, ' + ctl + ' controls on the bar'); }
    scrollTo(0, 0); await wait(150);
  }
  const btns = [...d.querySelectorAll('.pk-morebtn')].filter(vis);
  if (btns.length) {
    add('long tables collapsed', true, d.querySelectorAll('table.pk-collapsed').length + ' collapsed');
    const b = btns[0], t = d.getElementById(b.getAttribute('aria-controls').split(' ')[0]).closest('table');
    const hidden0 = [...t.tBodies[0].rows].filter(r => !vis(r)).length;
    t.scrollIntoView({block: 'start', behavior: 'instant'}); scrollBy(0, 40); await wait(250);
    b.click(); await wait(250);
    const hidden1 = [...t.tBodies[0].rows].filter(r => !vis(r)).length;
    add('show-all opens the table', hidden0 > 0 && hidden1 === 0, hidden0 + ' hidden, then ' + hidden1);
    t.querySelector('tbody').rows[Math.floor(t.tBodies[0].rows.length / 2)].scrollIntoView({block: 'center', behavior: 'instant'});
    await wait(300);
    const fl = [...d.querySelectorAll('.pk-float')].filter(f => f.style.display === 'block');
    let aligned = false;
    if (fl.length) { const c = fl[0].querySelector('th'), o = t.tHead.querySelector('th');
      aligned = Math.abs(c.getBoundingClientRect().left - o.getBoundingClientRect().left) < 2; }
    add('headings stay in view', fl.length === 1 && aligned, fl.length + ' pinned, aligned ' + aligned);
    b.click(); await wait(200);
  }
  // A table in a closed section pins no heading. Both engines keep a box for
  // what a closed section holds, laid out over whatever follows the section,
  // so the page is stepped until that box crosses the top of the screen. Room
  // is made below the page first: a section near the end of the page could
  // not otherwise be scrolled that far, and the check would prove nothing.
  const headOf = x => x.tHead.textContent.replace(/\s+/g, ' ').trim();
  const hid = [...d.querySelectorAll('table')].find(x => x.tHead && x.tHead.rows.length && shut(x)
    && !x.closest('.pk-part[hidden], .pk-float, .pk-panel, figure, [data-pk="off"]') && x.getClientRects().length
    && x.getBoundingClientRect().height > 3 * x.tHead.getBoundingClientRect().height);  // tall enough to pin at all
  if (hid) {
    const h = headOf(hid), hh = hid.tHead.getBoundingClientRect().height, pad = d.body.style.paddingBottom;
    d.body.style.paddingBottom = 2 * innerHeight + 'px';
    let crossed = false, pinned = 0;
    for (let k = 0; k < 40 && !pinned; k++) {
      const r = hid.getBoundingClientRect(), y = Math.max(r.height - 2 * hh, 4) * k / 40 + 2;
      scrollBy({top: r.top + y, behavior: 'instant'}); await wait(40); await new Promise(f => requestAnimationFrame(() => requestAnimationFrame(f)));
      const r2 = hid.getBoundingClientRect(); if (r2.top < hh && r2.bottom > 2 * hh) crossed = true;  // at the top, under any bar fixed there
      pinned = [...d.querySelectorAll('.pk-float')].filter(f => f.style.display === 'block' && headOf(f.querySelector('table')) === h).length;
    }
    add('a table in a closed section pins no heading', crossed && !pinned, (pinned ? 'its heading pinned' : 'nothing pinned')
        + '; its hidden box ' + (crossed ? 'crossed' : 'never crossed') + ' the top of the screen');
    d.body.style.paddingBottom = pad; scrollTo(0, 0); await wait(150);
  }
  const deep = [...d.querySelectorAll(LINKS)].find(a => { const t = d.getElementById(hrefOf(a).slice(1)); return t && t.closest('tr.pk-more'); });
  if (deep) { const t = d.getElementById(hrefOf(deep).slice(1));
    const p = deep.closest('.pk-part'); if (p) { const l = [...d.querySelectorAll('.pk-panel .pk-a1')].find(a => hrefOf(a) === '#' + p.id); l && l.click(); await wait(250); }
    deep.click(); await wait(400); add('link into a hidden row lands', vis(t) && inView(t), hrefOf(deep)); }
  const away = a => !(a.getAttribute('href') || a.getAttribute('data-pk-href') || '').startsWith('#');
  const allRefs = [...d.querySelectorAll('a.pk-ref[data-pk-ref]')].filter(a => !a.closest('.pk-part[hidden], tr.pk-more'));
  const pick = allRefs.find(a => vis(a) && away(a)) || allRefs.find(away) || allRefs.find(vis);
  if (pick) { let p = pick.closest('details:not([open])'); while (p) { p.open = true; p = p.parentElement.closest('details:not([open])'); } await wait(100); }
  const refs = pick && vis(pick) ? [pick] : [];
  if (refs.length) {
    const r = refs[0];
    // A scroll hides an open card, so the page settles before the pointer arrives.
    r.scrollIntoView({block: 'center', behavior: 'instant'}); await wait(400);
    r.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
    await until(() => { const t = d.querySelector('.pk-tip'); return t && getComputedStyle(t).display !== 'none'; });
    const key = r.dataset.pkRef.replace(/^term:/, '');
    const tip = d.querySelector('.pk-tip'), shown = tip && getComputedStyle(tip).display !== 'none' && tip.textContent.includes(key);
    r.dispatchEvent(new MouseEvent('mouseout', {bubbles: true}));
    add('an identifier shows its card on hover', shown, r.dataset.pkRef);
    if (!(r.getAttribute('href') || r.getAttribute('data-pk-href') || '').startsWith('#')) {
      r.click(); await until(() => d.documentElement.classList.contains('pk-paneopen'));
      const pane = d.querySelector('.pk-pane'), open = d.documentElement.classList.contains('pk-paneopen') && pane && pane.textContent.includes(key);
      d.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true})); await wait(300);
      add('a click opens its full entry in the pane, Escape closes it', open && !d.documentElement.classList.contains('pk-paneopen'), r.dataset.pkRef);
    }
    scrollTo(0, 0); await wait(100);
  }
  const tb = [...d.querySelectorAll('[data-pk-theme]')].find(b => b.closest('.pk-panel')) || d.querySelector('[data-pk-theme]');
  if (tb) { const was = d.documentElement.getAttribute('data-theme'); tb.click(); await wait(100);
    const now = d.documentElement.getAttribute('data-theme');
    add('theme switch', was !== now && getComputedStyle(d.body).backgroundColor !== '', was + ' -> ' + now); tb.click(); }
  const fold = d.querySelector('details.pk-fold:not([open])');
  if (fold) { fold.querySelector('summary').click(); await wait(100); add('fold opens', fold.open); fold.open = false; }
  return out;
}
"""

# What each optional feature leaves on a page when it acts, read once every
# fold is open and every part shown. An identifier's card has no mark of its
# own once its title has moved, so a page whose identifiers carry no title is
# taken to use the cards when it holds their data.
FOOTPRINT = r"""async () => {
  const d = document, wait = ms => new Promise(r => setTimeout(r, ms));
  d.querySelectorAll('details').forEach(x => { x.open = true; });
  const all = d.querySelector('.pk-allbtn');
  if (all && !d.documentElement.classList.contains('pk-all')) all.click();
  await wait(500);
  const has = s => !!d.querySelector(s);
  const marks = {'tabs': '.pk-tablist', 'level-filter': '.pk-levelbar', 'long-tables': '.pk-morebar', 'pinned-headings': '.pk-float',
    'charts': '.pk-mo', 'copy-out': '.pk-copybtn', 'copy-blocks': '.pk-blockcopy', 'section-links': '.pk-linkbtn',
    'cards': 'a.pk-ref[data-pk-title]', 'map': '.pk-map-on', 'estate-map': '.pk-em-on, .pk-es-on', 'filter-table': '.pk-ft-bar',
    'flow-diagram': '.pk-fl-panel'};
  const acted = Object.keys(marks).filter(k => has(marks[k]));
  if (!acted.includes('cards') && has('#pk-refdata') && has('a.pk-ref[data-pk-ref]') && !has('a.pk-ref[title]'))
    acted.push('cards');
  // Styles alone, so they act where a fill has the edge they give it.
  if ([...d.querySelectorAll('.pk-ch-fill')].some(x => getComputedStyle(x).outlineStyle === 'solid')) acted.push('count-charts');
  if ([...d.querySelectorAll('.pk-bx-box')].some(x => getComputedStyle(x).stroke !== 'none')) acted.push('box-picture');
  return {kit: d.documentElement.getAttribute('data-pk-kit'), acted};
}"""


def feature_checks(browser, html: str, errors: list) -> list:
    """The page as built, beside the same page with every feature put back."""
    carried = pagekit.features_carried(html)
    if carried is None:
        return []
    seen = {}
    for name, doc in (("built", html), ("whole", pagekit._fit(html, pagekit.FEATURES))):
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        pg = ctx.new_page()
        pg.on("pageerror", lambda e, n=name: errors.append(f"({n}) {e}"))
        pg.set_content(doc)
        pg.wait_for_timeout(500)
        seen[name] = pg.evaluate(FOOTPRINT)
        ctx.close()
    uses = [f for f in pagekit.FEATURES if f in seen["whole"]["acted"]]
    left_out = [f for f in uses if f not in carried]
    built = [f for f in pagekit.FEATURES if f in seen["built"]["acted"]]
    return [
        ["the page carries every feature it uses", not left_out,
         ("left out: " + ", ".join(left_out) + "; " if left_out else "") + "uses " + (", ".join(uses) or "none")
         + "; carries " + (", ".join(carried) or "none")],
        ["the page's own kit says what it carries", (seen["built"]["kit"] or "").split() == carried,
         seen["built"]["kit"] or ""],
        ["each feature carried acts as it does with the whole kit", built == [f for f in uses if f in carried],
         "acted: " + (", ".join(built) or "none")],
    ]


# A page's own rules for its drawings, the plain form and a stronger one, each
# with the widest reach a rule of that weight can have, and a figure of two
# drawings (each gets its own button, inside the figure) for them to style.
DRAWING_RULES = {
    "a plain rule": "figure svg, body svg { display: inline-block; width: 100%; height: auto; min-width: 700px; margin: 30px; }",
    "a stronger rule": "figure .drawing svg, body:not(.other) svg { display: inline-block; width: 100%; height: auto; min-width: 700px;"
                       " min-height: 300px; max-width: 900px; max-height: 800px; margin: 30px; }",
}
DRAWING_FIGURE = ('<figure id="probe-own"><div class="drawing">' + '<div><svg viewBox="0 0 800 300"><rect width="800" height="300"/></svg></div>' * 2
                  + "</div></figure><h2>Probe</h2><pre>a line to copy</pre>")
KIT_DRAWINGS = r"""async () => {
  const d = document, wait = ms => new Promise(r => setTimeout(r, ms)), t0 = Date.now();
  while (d.querySelector('.pk-estate.pk-em-wait') && Date.now() - t0 < 8000) await wait(60);
  // A flow drawn on the map, so that its lines are there to read.
  const s = d.querySelector('.pk-estate.pk-em-on [data-em="flow"]'), o = s && [...s.options].find(x => x.value);
  if (o) { s.value = o.value; s.dispatchEvent(new Event('change', {bubbles: true})); }
  await wait(500);
  const own = d.querySelector('#probe-own svg').getBoundingClientRect();
  return {own: own.width, kit: [...d.querySelectorAll('.pk-copybtn svg, .pk-blockcopy svg, .pk-linkbtn svg, .pk-estate svg')].map(s => {
    const r = s.getBoundingClientRect(), p = s.parentElement, q = p.getBoundingClientRect();
    return {who: (p.getAttribute('class') || p.tagName).split(' ')[0] + '/' + (s.getAttribute('class') || '').replace(/^pk-svg ?/, ''),
      w: Math.round(r.width * 10) / 10, h: Math.round(r.height * 10) / 10, dx: Math.round(r.left - q.left), dy: Math.round(r.top - q.top),
      fits: p.tagName !== 'BUTTON' || (r.left >= q.left && r.right <= q.right && r.top >= q.top && r.bottom <= q.bottom)}; })};
}"""


def drawing_rule_checks(browser, html: str, errors: list) -> list:
    """The kit's icons and lines, with and without a page's rules for its own drawings."""
    doc = re.sub(r"<body[^>]*>", lambda m: m.group(0) + DRAWING_FIGURE, pagekit._fit(html, pagekit.FEATURES), count=1)
    seen = {}
    for name, rule in (("none", ""), *DRAWING_RULES.items()):
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        pg = ctx.new_page()
        pg.on("pageerror", lambda e, n=name: errors.append(f"({n}) {e}"))
        pg.set_content(doc.replace("</head>", f"<style>{rule}</style></head>", 1))
        seen[name] = pg.evaluate(KIT_DRAWINGS)
        ctx.close()
    plain, out = seen.pop("none"), []
    for name, got in seen.items():
        same = len(plain["kit"]) == len(got["kit"])
        bad = [f"{a['who']} {a['w']}x{a['h']} became {got['kit'][i]['w']}x{got['kit'][i]['h']}"
               for i, a in enumerate(plain["kit"]) if same and (a != got["kit"][i] or not a["fits"])]
        kinds = sorted({a["who"] for a in plain["kit"] if a["w"]})
        out.append([f"{name} for a page's drawings leaves the kit's own icons and lines as they were",
                    bool(kinds) and got["own"] >= 700 and same and not bad,
                    f"{len(bad)} of {len(plain['kit'])} changed" + (": " + "; ".join(dict.fromkeys(bad)) if bad else "")[:400]
                    + f"; the page's own drawing {got['own']:.0f} wide; read {', '.join(kinds)}"])
    return out


PRINT_CHECK = r"""() => [...document.querySelectorAll('.pk-part, .pk-tab')].map(p => p.getBoundingClientRect().height > 0)
  .concat([...document.querySelectorAll('tr.pk-more')].slice(0, 50).map(r => r.getClientRects().length > 0))
  .concat([...document.querySelectorAll('.pk-mo .pk-bar, .pk-mo .pk-tbar, .pk-mo .cbarfill')].slice(0, 50)
    .map(b => getComputedStyle(b).transform === 'none'))"""


# Copying out needs a real click (a browser only lets a page copy in answer to
# one), so these checks drive the mouse from here rather than from the page.
# A listener records what each copy put on the clipboard.
COPY_PICK = r"""async (kind) => {
  if (!window.__pkcopy) { window.__pkcopy = [];
    addEventListener('copy', e => window.__pkcopy.push({html: e.clipboardData.getData('text/html'), text: e.clipboardData.getData('text/plain')})); }
  const d = document, shut = el => !!el.closest('details:not([open]), .pk-part[hidden]');
  d.querySelectorAll('[data-probe]').forEach(x => x.removeAttribute('data-probe'));
  // What a button copies is the nearest earlier sibling the kit marked: a
  // "Show all rows" bar can come between them when a closed section opens.
  const boxOf = x => { let e = x.previousElementSibling; while (e && !e.hasAttribute('data-pk-copy-done')) e = e.previousElementSibling; return e; };
  const all = [...d.querySelectorAll('.pk-copybtn')].filter(x => x.getAttribute('aria-label').includes(kind) && !x.closest('.pk-part[hidden]'));
  let b = all.find(x => boxOf(x) && boxOf(x).getBoundingClientRect().height > 0 && !shut(x));
  // Only in closed sections: open the first one's, as a reader would.
  if (!b && all.length) { b = all[0]; let p = b.closest('details:not([open])'); while (p) { p.open = true; p = p.parentElement.closest('details:not([open])'); } }
  if (!b || !(boxOf(b).getBoundingClientRect().height > 0)) return null;
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(r, 150)))); // let an opened section settle
  const box = boxOf(b), hidden = getComputedStyle(b).opacity === '0';
  box.scrollIntoView({block: 'center', behavior: 'instant'});
  box.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
  // Then the button itself to the middle of the screen. Centring a table
  // taller than the screen leaves its top, and so its button, above the fold,
  // where the click would scroll it in only as far as the top edge, under a
  // pinned heading. Where it lands must not depend on where a step before
  // this one left the page.
  b.scrollIntoView({block: 'center', behavior: 'instant'});
  await new Promise(r => requestAnimationFrame(() => setTimeout(r, 60)));
  box.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
  b.setAttribute('data-probe', '1');
  const t = box.matches('table') ? box : box.querySelector('table');
  return {hidden, rows: t ? t.rows.length : 0, n: window.__pkcopy.length};
}"""
COPY_LAST = "() => (window.__pkcopy || []).slice(-1)[0] || null"
COPY_LISTEN = r"""() => { if (!window.__pkcopy) { window.__pkcopy = [];
  addEventListener('copy', e => window.__pkcopy.push({html: e.clipboardData.getData('text/html'), text: e.clipboardData.getData('text/plain')})); } }"""
COPY_PANE = r"""async () => { const t0 = Date.now(); let im, toast;
  while (Date.now() - t0 < 6000) { im = document.querySelector('.pk-paneopen .pk-pane img.pk-copyimg');
    toast = [...document.querySelectorAll('.pk-toast.pk-on')].find(t => /Picture/.test(t.textContent));
    if ((im && im.naturalWidth > 0) || toast) break; await new Promise(r => setTimeout(r, 80)); }
  return {pane: !!(im && im.naturalWidth > 0), w: im ? im.naturalWidth : 0, toast: toast ? toast.textContent : ''}; }"""


def copy_checks(pg, frame, mode: str) -> list:
    out: list = []
    locked = mode != "direct"

    def menu(kind: str):
        got = frame.evaluate(COPY_PICK, kind)
        if got:
            frame.locator('[data-probe="1"]').click()
            frame.locator(".pk-copymenu").wait_for(timeout=3000)
        return got

    def item(name: str):
        return frame.locator(".pk-copymenu .pk-copyitem", has_text=name)

    # An earlier check can leave the mouse over a table (a term clicked in one of
    # its cells), and a table under the mouse rightly shows its button; so the
    # mouse leaves the page's content, and the button its fade, before the
    # check reads whether the button waits to be pointed at.
    pg.mouse.move(2, 2)
    pg.wait_for_timeout(500)
    t = menu("table")
    if t:
        # The pointer moves from a diagram to the table: only the table's shows.
        on = frame.evaluate(r"""() => { const d = document, seen = e => e.getBoundingClientRect().height > 0;
          const boxes = [...d.querySelectorAll('[data-pk-copy-done]')].filter(seen);
          const fig = boxes.find(b => !b.matches('table, .tablewrap, div') || b.matches('svg, figure'));
          const tab = d.querySelector('[data-probe="1"]');
          let e = tab.previousElementSibling; while (e && !e.hasAttribute('data-pk-copy-done')) e = e.previousElementSibling;
          if (fig) fig.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
          e.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
          return [d.querySelectorAll('.pk-copybtn.pk-on').length, !!fig]; }""")
        out.append(["one copy button shows at a time", on[0] == 1, f"{on[0]} showing (after a diagram: {on[1]})"])
        item("Copy table").click()
        pg.wait_for_timeout(200)
        c = frame.evaluate(COPY_LAST)
        lines = len(c["text"].rstrip("\n").split("\n")) if c else 0
        out.append(["a table copies as a table and as cells", c and "<table" in c["html"] and "\t" in c["text"]
                    and lines == t["rows"] and t["hidden"], f"{lines} of {t['rows']} rows; button hidden until pointed at: {t['hidden']}"])
    g = menu("diagram")
    if g:
        names = frame.locator(".pk-copymenu .pk-copyitem b").all_inner_texts()
        saves = [n for n in names if n.startswith("Save")]
        out.append(["save offered only where the page may save", bool(saves) != locked, ", ".join(names)])
        item("Copy as SVG").click()
        pg.wait_for_timeout(200)
        c = frame.evaluate(COPY_LAST)
        out.append(["a diagram copies as SVG with its styles", c and c["text"].startswith("<svg") and "xmlns" in c["text"]
                    and "fill:" in c["text"], f"{len(c['text']) if c else 0} characters"])
        menu("diagram")
        frame.locator(".pk-copymenu .pk-copyitem").first.click()
        r = frame.evaluate(COPY_PANE)
        ok = r["pane"] if locked else (r["pane"] or "Picture copied" in r["toast"])
        out.append(["a diagram copies as a picture, or opens one to copy", ok,
                    f"picture {r['w']}px wide in the pane" if r["pane"] else r["toast"] or "nothing happened"])
        pg.keyboard.press("Escape")
        if not locked:
            menu("diagram")
            with pg.expect_download(timeout=8000) as dl:
                item("Save as PNG").click()
            name = dl.value.suggested_filename
            out.append(["a diagram saves as a PNG file", name.endswith(".png"), name])
            pg.keyboard.press("Escape")
    return out


# A block's labelled copy button (code or message). The block may sit in a part
# not on screen: an in-page link to it, followed by the kit as a reader's would
# be, shows that part first. The button must be visible before the pointer is
# anywhere near it.
BLOCK_PICK = r"""async (kind) => { const d = document;
  if (!window.__pkcopy) { window.__pkcopy = [];
    addEventListener('copy', e => window.__pkcopy.push({html: e.clipboardData.getData('text/html'), text: e.clipboardData.getData('text/plain')})); }
  d.querySelectorAll('[data-probe]').forEach(x => x.removeAttribute('data-probe'));
  const want = kind === 'code' ? 'pre' : '.pk-message';
  const wrap = [...d.querySelectorAll('.pk-blockwrap')].find(w => w.querySelector(':scope > ' + want));
  if (!wrap) return null;
  if (wrap.closest('.pk-part[hidden]')) {
    wrap.id = wrap.id || 'pk-probe-block';
    const a = d.createElement('a'); a.setAttribute('data-pk-href', '#' + wrap.id); d.body.appendChild(a); a.click(); a.remove();
    const t0 = Date.now(); while (Date.now() - t0 < 2500 && wrap.closest('.pk-part[hidden]')) await new Promise(r => setTimeout(r, 60));
  }
  wrap.scrollIntoView({block: 'center', behavior: 'instant'});
  await new Promise(r => setTimeout(r, 200));
  const b = wrap.querySelector('.pk-blockcopy'), block = wrap.querySelector(':scope > ' + want), cs = getComputedStyle(b);
  const shown = b.getBoundingClientRect().height > 0 && cs.opacity === '1' && cs.visibility === 'visible';
  const text = kind === 'code' ? block.textContent.replace(/\n$/, '') : (block.innerText || '').replace(/\n{3,}/g, '\n\n').trim();
  b.setAttribute('data-probe', '1');
  return {shown, label: b.textContent.trim(), text, n: window.__pkcopy.length}; }"""


# A long table's filter and sort, driven by real typing and real clicks.
TOOLS_PICK = r"""async () => { const d = document;
  d.querySelectorAll('[data-probe]').forEach(x => x.removeAttribute('data-probe'));
  const tools = [...d.querySelectorAll('.pk-tabletools')].find(x => !x.closest('.pk-part[hidden], details:not([open])'));
  if (!tools) return null;
  let t = tools.nextElementSibling; t = t.matches('table') ? t : t.querySelector('table');
  tools.scrollIntoView({block: 'start', behavior: 'instant'});
  await new Promise(r => setTimeout(r, 150));
  tools.querySelector('.pk-filter').setAttribute('data-probe', 'filter');
  const rows = [...t.tBodies[0].rows], heads = [...t.tHead.rows[0].cells];
  // A column whose every cell is a number, and a word from a row deep in the table.
  const num = heads.findIndex((h, i) => h.querySelector('.pk-sortbtn') && rows.every(r => /^[-+]?[\d,]*\.?\d+%?$/.test(r.cells[i].textContent.trim())));
  // A word that some rows hold and some do not, so the filter has work to show.
  const plain = s => s.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase();
  const texts = rows.map(r => plain([...r.cells].map(c => c.textContent).join(' ')));
  let word = '';
  for (const r of rows.slice(Math.min(rows.length - 1, 30)).concat(rows)) {
    for (const w of [...r.cells].map(c => c.textContent).join(' ').split(/[\s,;:()]+/)) {
      if (w.length < 3) continue;
      const n = texts.filter(x => x.includes(plain(w))).length;
      if (n > 0 && n < rows.length) { word = w; break; }
    }
    if (word) break;
  }
  if (!word) return null;
  tools.setAttribute('data-probe', 'tools');
  if (num >= 0) heads[num].querySelector('.pk-sortbtn').setAttribute('data-probe', 'sort');
  t.setAttribute('data-probe', 'table');
  return {num, word, total: rows.length}; }"""
TOOLS_STATE = r"""(q) => { const t = document.querySelector('table[data-probe="table"]'), seen = r => r.getClientRects().length > 0;
  const plain = s => s.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const rows = [...t.tBodies[0].rows], shown = rows.filter(seen), text = r => plain([...r.cells].map(c => c.textContent).join(' '));
  return {shown: shown.length, all: rows.length, matching: rows.filter(r => !q || text(r).includes(plain(q))).length,
    allMatch: shown.every(r => !q || text(r).includes(plain(q))),
    count: (document.querySelector('[data-probe="tools"] .pk-filtercount') || {}).textContent || ''}; }"""
TOOLS_ORDER = r"""(col) => { const t = document.querySelector('table[data-probe="table"]');
  const v = [...t.tBodies[0].rows].map(r => parseFloat(r.cells[col].textContent.replace(/[,%\s]/g, '')));
  const th = t.tHead.rows[0].cells[col];
  return {v, sort: th.getAttribute('aria-sort'), first: t.tBodies[0].rows[0].id || t.tBodies[0].rows[0].textContent.slice(0, 20)}; }"""


def tools_checks(pg, frame, mode: str) -> list:
    out: list = []
    got = frame.evaluate(TOOLS_PICK)
    if not got:
        return out
    first0 = frame.evaluate(TOOLS_ORDER, max(got["num"], 0))["first"]
    before = frame.evaluate(TOOLS_STATE, "")["shown"]
    f = frame.locator('[data-probe="filter"]')
    f.click()
    f.press_sequentially(got["word"], delay=30)
    pg.wait_for_timeout(500)
    s = frame.evaluate(TOOLS_STATE, got["word"])
    out.append(["a long table's filter shows only and all matching rows",
                s["allMatch"] and s["shown"] == s["matching"] and 0 < s["shown"] < s["all"] and f"{s['shown']} of" in s["count"].replace(",", ""),
                f"{got['word']!r}: {s['shown']} shown, {s['matching']} match, of {s['all']}; says {s['count'].strip()!r}"])
    f.fill("")
    f.press("Backspace")
    pg.wait_for_timeout(500)
    s = frame.evaluate(TOOLS_STATE, "")
    out.append(["clearing the filter puts the table back as it was", s["shown"] == before and not s["count"].strip().endswith("match"),
                f"{s['shown']} of {s['all']} rows shown, {before} before filtering"])
    if got["num"] >= 0:
        b = frame.locator('[data-probe="sort"]')
        b.click()
        pg.wait_for_timeout(250)
        up = frame.evaluate(TOOLS_ORDER, got["num"])
        b.click()
        pg.wait_for_timeout(250)
        down = frame.evaluate(TOOLS_ORDER, got["num"])
        b.click()
        pg.wait_for_timeout(250)
        back = frame.evaluate(TOOLS_ORDER, got["num"])
        ok = (up["v"] == sorted(up["v"]) and up["sort"] == "ascending" and down["v"] == sorted(down["v"], reverse=True)
              and down["sort"] == "descending" and back["sort"] == "none" and back["first"] == first0)
        out.append(["a heading sorts up, down, then back to the table's order", ok,
                    f"{up['sort']}, {down['sort']}, {back['sort']}; first row back to {back['first']!r}"])
    return out


# A citation of a listed source: its card on hover names the source and when it
# was read; a click lands on the source's row.
SOURCE_PICK = r"""async () => { const d = document;
  d.querySelectorAll('[data-probe]').forEach(x => x.removeAttribute('data-probe'));
  const hrefOf = a => a.getAttribute('data-pk-href') || a.getAttribute('href') || '';
  const cite = [...d.querySelectorAll('a.pk-ref[data-pk-ref]:not(.pk-term)')].find(a => {
    const t = hrefOf(a).startsWith('#') && d.getElementById(hrefOf(a).slice(1));
    return t && t.closest('[data-pk-ref="off"]') && !a.closest('[data-pk-ref="off"]'); });
  if (!cite) return null;
  if (cite.closest('.pk-part[hidden]')) {
    cite.id = cite.id || 'pk-probe-cite';
    const a = d.createElement('a'); a.setAttribute('data-pk-href', '#' + cite.id); d.body.appendChild(a); a.click(); a.remove();
    const t0 = Date.now(); while (Date.now() - t0 < 2500 && cite.closest('.pk-part[hidden]')) await new Promise(r => setTimeout(r, 60));
  }
  let f = cite.closest('details:not([open])'); while (f) { f.open = true; f = f.parentElement.closest('details:not([open])'); }
  cite.scrollIntoView({block: 'center', behavior: 'instant'});
  await new Promise(r => setTimeout(r, 400));
  const row = d.getElementById(hrefOf(cite).slice(1));
  cite.setAttribute('data-probe', 'cite');
  return {id: cite.dataset.pkRef, target: row.id, cells: [...row.cells].map(c => c.textContent.trim())}; }"""
SOURCE_TIP = r"""() => { const t = document.querySelector('.pk-tip');
  return t && getComputedStyle(t).display !== 'none' ? t.textContent : ''; }"""
SOURCE_LANDED = r"""(id) => { const r = document.getElementById(id); if (!r) return false;
  const b = r.getBoundingClientRect(); return b.height > 0 && b.top >= 0 && b.bottom <= innerHeight; }"""


def source_checks(pg, frame, mode: str) -> list:
    out: list = []
    got = frame.evaluate(SOURCE_PICK)
    if not got:
        return out
    c = frame.locator('[data-probe="cite"]')
    c.hover()
    pg.wait_for_timeout(600)
    tip = frame.evaluate(SOURCE_TIP)
    title, when = got["cells"][1], got["cells"][-1]
    out.append(["a cited source shows its card on hover", got["id"] in tip and title in tip and when in tip,
                f"{got['id']}: card {'names it and when it was read' if title in tip and when in tip else repr(tip[:80])}"])
    pg.mouse.move(2, 2)
    pg.wait_for_timeout(200)
    c.click()
    pg.wait_for_timeout(700)
    landed = frame.evaluate(SOURCE_LANDED, got["target"])
    out.append(["a click on a citation lands on its source", landed, got["target"]])
    return out


def block_checks(pg, frame, mode: str) -> list:
    out: list = []
    for kind, label in (("code", "Copy code"), ("message", "Copy message")):
        got = frame.evaluate(BLOCK_PICK, kind)
        if not got:
            continue
        frame.locator('[data-probe="1"]').click()
        pg.wait_for_timeout(250)
        c = frame.evaluate(COPY_LAST)
        after = frame.locator('[data-probe="1"]').inner_text()
        fresh = bool(c) and frame.evaluate("() => (window.__pkcopy || []).length") > got["n"]
        same = fresh and c["text"].strip() == got["text"].strip() and (kind == "code" or "<p>" in c["html"])
        out.append([f"a {kind} block's labelled button copies it", got["shown"] and got["label"] == label and same
                    and after.strip() == "Copied",
                    f"shown without pointing: {got['shown']}; label {got['label']!r}; "
                    f"copied {len(c['text']) if fresh else 0} of {len(got['text'])} characters; then {after.strip()!r}"])
    return out


LINK_PICK = r"""() => { const d = document, shut = el => !!el.closest('details:not([open]), .pk-part[hidden]');
  d.querySelectorAll('[data-probe]').forEach(x => x.removeAttribute('data-probe'));
  const b = [...d.querySelectorAll('.pk-linkbtn')].find(x => !shut(x) && x.getBoundingClientRect().height > 0);
  if (!b) return null;
  b.parentElement.scrollIntoView({block: 'center', behavior: 'instant'});
  b.setAttribute('data-probe', '1');
  return b.parentElement.id; }"""
# A section in a closed fold, reached by a link arriving from outside.
LINK_ARRIVE = r"""async () => { const d = document;
  const t = [...d.querySelectorAll('summary[id], details:not([open]) :is(h2, h3, h4)[id]')]
    .find(x => x.closest('details:not([open])') && !x.closest('.pk-part[hidden], .pk-panel') && x.querySelector(':scope > .pk-linkbtn'));
  if (!t) return null;
  // An instant scroll: a smooth one still gliding would fight the link's own.
  scrollTo({top: 0, behavior: 'instant'}); await new Promise(r => setTimeout(r, 100)); location.hash = '#' + t.id;
  // A closed fold's title is on screen before the link is acted on, so wait
  // for the fold to open as well, not for the title to be visible.
  const open = () => t.tagName === 'SUMMARY' ? t.parentElement.open : !t.closest('details:not([open])');
  const t0 = Date.now(), seen = () => { const r = t.getBoundingClientRect(); return r.height > 0 && r.top >= 0 && r.top < innerHeight; };
  while (Date.now() - t0 < 2500 && !(open() && seen())) await new Promise(r => setTimeout(r, 60));
  await new Promise(r => setTimeout(r, 400));  // and let the scroll finish
  return [t.id, seen(), open()]; }"""


def link_checks(pg, frame, mode: str) -> list:
    out: list = []
    ident = frame.evaluate(LINK_PICK)
    if ident:
        frame.evaluate(COPY_LISTEN)
        frame.locator('[data-probe="1"]').click()
        pg.wait_for_timeout(200)
        c = frame.evaluate(COPY_LAST)
        text = c["text"] if c else ""
        ok = text == "#" + ident if mode != "direct" else (text.endswith("#" + ident) and "<a href" in c["html"])
        out.append(["a heading's icon copies a link to it", ok, text[-70:] or "nothing copied"])
        pg.mouse.move(2, 2)  # off the page's content, so no copy button stays shown
        pg.wait_for_timeout(400)
    # Setting the tag on a page loaded from a blob: address makes Chromium try
    # to load it afresh, which no viewer does (SharePoint hands the tag over
    # with the page), so arrival is checked where a tag is a plain jump.
    a = frame.evaluate(LINK_ARRIVE) if mode in ("direct", "srcdoc") else None
    if a:
        out.append(["a link into a closed section opens it and lands", a[1] and a[2], "#" + a[0]])
    return out


# Tabs within a section: the first group, brought on screen (its part shown
# first), then driven by real clicks and keys from Python.
TAB_PICK = r"""async () => { const d = document, wait = ms => new Promise(r => setTimeout(r, ms));
  const g = [...d.querySelectorAll('.pk-tabs')].find(x => x.querySelector(':scope > .pk-tablist'));
  if (!g) return null;
  const part = g.closest('.pk-part');
  if (part && part.hidden) { const a = [...d.querySelectorAll('.pk-panel .pk-a1')].find(l => (l.getAttribute('href') || l.getAttribute('data-pk-href')) === '#' + part.id); if (a) { a.click(); await wait(300); } }
  d.querySelectorAll('[data-probe-tab]').forEach(x => x.removeAttribute('data-probe-tab'));
  [...g.querySelectorAll('[role=tab]')].forEach((b, i) => b.setAttribute('data-probe-tab', i));
  g.scrollIntoView({block: 'start', behavior: 'instant'}); await wait(150);
  return true; }"""
TAB_STATE = r"""() => { const d = document, g = d.querySelector('[data-probe-tab]').closest('.pk-tabs');
  const panes = [...g.children].filter(c => c.classList.contains('pk-tab'));
  const tabs = [...g.querySelectorAll('[role=tab]')];
  const shown = panes.map(p => !p.hidden && p.getBoundingClientRect().height > 0);
  const head = panes[0].querySelector('.pk-tabhead');
  return {shown, selected: tabs.map(t => t.getAttribute('aria-selected') === 'true'),
          focus: tabs.indexOf(d.activeElement), n: panes.length,
          head: head ? head.getBoundingClientRect().height <= 1 : null}; }"""
# A link on screen whose target sits in a pane not shown; clicked, then landed.
TAB_LINK = r"""() => { const d = document, hrefOf = a => a.getAttribute('href') || a.getAttribute('data-pk-href') || '';
  d.querySelectorAll('[data-probe-link]').forEach(x => x.removeAttribute('data-probe-link'));
  const a = [...d.querySelectorAll('a[href^="#"], a[data-pk-href]')].find(a => {
    const t = d.getElementById(hrefOf(a).slice(1)), p = t && t.closest('.pk-tab');
    return p && p.hidden && a.getBoundingClientRect().height > 0 && !a.closest('.pk-panel, .pk-part[hidden], .pk-tab[hidden]'); });
  if (!a) return null;
  a.scrollIntoView({block: 'center', behavior: 'instant'});
  a.setAttribute('data-probe-link', '1');
  return hrefOf(a).slice(1); }"""
TAB_LANDED = r"""async (id) => { const t = document.getElementById(id), p = t.closest('.pk-tab'), t0 = Date.now();
  const ok = () => !p.hidden && p.getBoundingClientRect().height > 0 && (r => r.bottom > 0 && r.top < innerHeight)(p.getBoundingClientRect());
  while (Date.now() - t0 < 2500 && !ok()) await new Promise(r => setTimeout(r, 60));
  const b = document.getElementById(p.getAttribute('aria-labelledby'));
  return ok() && b.getAttribute('aria-selected') === 'true'; }"""
# The panel's search, for words only a pane not shown holds.
TAB_SEARCH = r"""async () => { const d = document, wait = ms => new Promise(r => setTimeout(r, ms));
  const q = d.querySelector('.pk-panel input[type=search]');
  const p = [...d.querySelectorAll('.pk-tabbed > .pk-tab')].find(x => x.hidden && !x.closest('.pk-part[hidden]'));
  if (!q || !p) return null;
  const para = [...p.querySelectorAll('p, li')].find(x => /[a-z]{6,}/i.test(x.textContent));
  if (!para) return null;
  const word = para.textContent.match(/[a-z]{6,}/i)[0];
  q.value = word; q.dispatchEvent(new Event('input', {bubbles: true})); await wait(400);
  const hit = [...d.querySelectorAll('.pk-panel .pk-rlist a')].find(a => {
    const t = d.getElementById((a.getAttribute('href') || '').slice(1)); return t && p.contains(t); });
  if (hit) { hit.click(); await wait(500); }
  const ok = !!hit && !p.hidden && p.getBoundingClientRect().height > 0;
  q.value = ''; q.dispatchEvent(new Event('input', {bubbles: true})); await wait(150);
  return [word, ok]; }"""


def tab_checks(pg, frame, mode: str) -> list:
    out: list = []
    if not frame.evaluate(TAB_PICK):
        return out
    s = frame.evaluate(TAB_STATE)
    out.append(["tabs show one pane at a time", s["shown"] == [i == 0 for i in range(s["n"])] and s["selected"][0]
                and s["head"] is not False, f"{sum(s['shown'])} of {s['n']} panes shown"])
    frame.locator('[data-probe-tab="1"]').click()
    pg.wait_for_timeout(200)
    s = frame.evaluate(TAB_STATE)
    out.append(["a tab shows its pane", s["shown"][1] and sum(s["shown"]) == 1 and s["selected"][1],
                f"shown {s['shown']}"])
    pg.keyboard.press("ArrowRight")
    pg.wait_for_timeout(200)
    s = frame.evaluate(TAB_STATE)
    nxt = 2 % s["n"]
    right = s["shown"][nxt] and sum(s["shown"]) == 1 and s["focus"] == nxt
    pg.keyboard.press("Home")
    pg.wait_for_timeout(200)
    s = frame.evaluate(TAB_STATE)
    out.append(["arrow keys and Home move between tabs", right and s["shown"][0] and s["focus"] == 0,
                f"right to tab {nxt + 1}: {right}; Home to tab 1: {s['shown'][0] and s['focus'] == 0}"])
    ident = frame.evaluate(TAB_LINK)
    if ident:
        frame.locator('[data-probe-link="1"]').click()
        out.append(["a link into a pane not shown opens its tab and lands", frame.evaluate(TAB_LANDED, ident),
                    "#" + ident])
    found = frame.evaluate(TAB_SEARCH)
    if found:
        out.append(["search reaches a pane not shown and opens it", found[1], repr(found[0])])
    return out


# A map: each place's detail stays out of the way until the reader points at
# its dot, selects it or follows a link to it; it sits inside the figure, and
# on paper and on a phone every detail shows as a list.
MAP_PICK = r"""async () => { const d = document, wait = ms => new Promise(r => setTimeout(r, ms));
  const f = d.querySelector('figure.pk-map-on');
  if (!f) return null;
  const part = f.closest('.pk-part');
  if (part && part.hidden) { const a = [...d.querySelectorAll('.pk-panel .pk-a1')].find(l => (l.getAttribute('href') || l.getAttribute('data-pk-href')) === '#' + part.id); if (a) { a.click(); await wait(300); } }
  d.querySelectorAll('[data-probe-place]').forEach(x => x.removeAttribute('data-probe-place'));
  [...f.querySelectorAll('.pk-map-pt[data-pk-place]')].forEach((b, i) => b.setAttribute('data-probe-place', i));
  f.scrollIntoView({block: 'center', behavior: 'instant'}); await wait(150);
  return f.querySelectorAll('.pk-map-list > li').length; }"""
MAP_STATE = r"""() => { const f = document.querySelector('figure.pk-map-on'), r = f.getBoundingClientRect();
  const lis = [...f.querySelectorAll('.pk-map-list > li')];
  const shown = lis.map(li => li.getBoundingClientRect().height > 0);
  const inside = lis.filter((li, i) => shown[i]).every(li => { const b = li.getBoundingClientRect();
    return b.left >= r.left - 1 && b.right <= r.right + 1 && b.top >= r.top - 1; });
  const pts = [...f.querySelectorAll('.pk-map-pt[data-pk-place]')].map(p => p.getAttribute('aria-expanded'));
  return {shown, inside, pts}; }"""
MAP_LINK = r"""async () => { const d = document, wait = ms => new Promise(r => setTimeout(r, ms));
  const f = d.querySelector('figure.pk-map-on'), li = f && [...f.querySelectorAll('.pk-map-list > li')].pop();
  if (!li) return null;
  // A link the page held from the start: inside a viewer's frame the kit has
  // turned every in-page link into data-pk-href, so this one is made the same way.
  const a = d.createElement('a'), tamed = !!d.querySelector('a[data-pk-href]:not(.pk-panel a)');
  if (tamed) { a.setAttribute('data-pk-href', '#' + li.id); a.setAttribute('role', 'link'); } else a.href = '#' + li.id;
  a.textContent = 'to the detail'; d.querySelector('main, body').appendChild(a);
  a.click(); await wait(500); a.remove();
  const ok = li.getBoundingClientRect().height > 0;
  d.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true})); await wait(100);
  return [li.id, ok]; }"""


def map_checks(pg, frame, mode: str) -> list:
    out: list = []
    n = frame.evaluate(MAP_PICK)
    if not n:
        return out
    s = frame.evaluate(MAP_STATE)
    if (pg.viewport_size or {}).get("width", 1440) <= 640:
        out.append(["on a phone every place's detail shows as a list", all(s["shown"]), f"{sum(s['shown'])} of {n} shown"])
        return out
    out.append(["a map shows no detail until asked", not any(s["shown"]), f"{sum(s['shown'])} of {n} shown"])
    frame.locator('[data-probe-place="0"] .pk-map-dot').hover()
    pg.wait_for_timeout(200)
    s = frame.evaluate(MAP_STATE)
    out.append(["pointing at a dot shows its detail, inside the figure", s["shown"][0] and sum(s["shown"]) == 1 and s["inside"],
                f"shown {s['shown']}, inside {s['inside']}"])
    frame.locator('[data-probe-place="1"] .pk-map-dot').click()
    pg.mouse.move(2, 2)
    pg.wait_for_timeout(200)
    s = frame.evaluate(MAP_STATE)
    held = s["shown"][1] and sum(s["shown"]) == 1 and s["pts"][1] == "true" and s["inside"]
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(150)
    s = frame.evaluate(MAP_STATE)
    out.append(["selecting a dot keeps its detail open; Escape closes it", held and not any(s["shown"]),
                f"held {held}, after Escape {sum(s['shown'])} shown"])
    frame.locator('[data-probe-place="0"]').focus()
    pg.keyboard.press("Enter")
    pg.wait_for_timeout(150)
    s = frame.evaluate(MAP_STATE)
    keyed = s["shown"][0] and s["pts"][0] == "true"
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(150)
    out.append(["a dot opens from the keyboard", keyed, f"shown {s['shown']}"])
    found = frame.evaluate(MAP_LINK)
    if found:
        out.append(["a link to a place's detail opens it", found[1], "#" + found[0]])
    if mode == "direct":
        pg.emulate_media(media="print")
        s = frame.evaluate(MAP_STATE)
        pg.emulate_media(media="screen")
        out.append(["on paper every place's detail prints", all(s["shown"]), f"{sum(s['shown'])} of {n}"])
    return out


# An estate map's model travels gzipped and in base64 (pagekit.estatemap), as
# the page's script reads it; the checks open it the same way.
MODEL = r"""const pkModel = async s => { const b = atob(s.textContent.replace(/\s+/g, ''));
  const u = Uint8Array.from(b, c => c.charCodeAt(0));
  return JSON.parse(await new Response(new Blob([u]).stream().pipeThrough(new DecompressionStream('gzip'))).text()); };"""
# The estate figures have opened their models (or failed to): until then the
# lists stand in for the diagram.
# A flow's steps as the model gives them: an open step's inside steps follow it,
# the first of them from the step before; the next step comes from the open
# one's box; a step passed through in no known order joins nothing.
STEPS = r"""const pkSteps = (fl, open) => { const out = []; let prev = null, count = 0;
    fl.hops.forEach((hop, i) => { if (!hop.loose) count++;
      const num = hop.loose ? '–' : String(count), s = { hop, num, key: String(i + 1), prev: hop.loose ? null : prev, sort: [i, 1, 0] }; out.push(s);
      if (open === i) { let from = s.prev; hop.sub.forEach((x, j) => { from = { hop: x, num: num + '.' + (j + 1), key: s.key + '.' + (j + 1), prev: from, inner: true, sort: [i, 0, j] }; out.push(from); }); }
      if (!hop.loose) prev = s; });
    return out; };
  // The least contrast of an element's words with what is behind them, opacity included.
  const pkContrast = e => { const nums = c => (c.match(/[\d.]+/g) || []).map(Number), lin = v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
    const lum = c => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]); let bg = null, faded = 1;
    for (let x = e; x; x = x.parentElement) { const cs = getComputedStyle(x); faded *= +cs.opacity; const b = nums(cs.backgroundColor); if (!bg && b.length >= 3 && (b.length < 4 || b[3] === 1)) bg = b; }
    bg = bg || [255, 255, 255]; const ink = nums(getComputedStyle(e).color).slice(0, 3).map((v, k) => v * faded + bg[k] * (1 - faded)), [a, b] = [lum(ink), lum(bg)].sort((x, y) => y - x);
    return (a + 0.05) / (b + 0.05); };
  // What is said of what is sent to a step: the model's words, that it has none, or nothing where the path starts.
  const pkSent = (s, T) => !s.prev && !s.hop.loose ? '' : s.hop.data ? T.sent + ': ' + s.hop.data : T.sentUnknown;
  // What an evidence meter says when pointed at: the strength, the first source cited that has it (none, where none has), and whose the sources are when not the box's own.
  const pkDay = (s, T) => { const [y, m, dd] = String(s).split('-'); return [dd && +dd, m && T.months.split(' ')[+m - 1], y].filter(Boolean).join(' '); };
  const pkHint = (ids, ev, lent, M) => { const T = M.text, p = (ids || []).map(id => M.provenance[id]).find(said => said && (said.ev || 'unknown') === ev);
    return [T.evidence[ev], p && p.when && pkDay(p.when, T), p && p.title, lent].filter(Boolean).join(' · '); };
  // What it opens, against the sources cited: each listed, and with its own strength where the heading does not say it.
  const pkCited = (f, ids, ev, M, lent) => { const pop = f.querySelector('.pk-em-pop:not([hidden])'), T = M.text, lv = { unknown: 0, inferred: 1, records: 2, measured: 3 }; if (!pop) return 'not shown';
    const low = x => String(x || '').toLowerCase(), want = (ids || []).map(id => M.provenance[id]).filter(Boolean), got = [...pop.querySelectorAll('.pk-em-ps')].slice(0, want.length);
    if (low(pop.querySelector('.pk-em-poph').textContent) !== low(T.evidence[ev])) return 'headed ' + pop.querySelector('.pk-em-poph').textContent;
    const whose = low((pop.querySelector('.pk-em-lent') || {}).textContent); if (whose !== (lent ? low(lent) + ':' : '')) return 'says "' + whose + '" of whose sources they are';
    const wrong = want.filter((p, i) => { const e = got[i], k = e && e.querySelector('.pk-em-kind'), own = p.ev || 'unknown', told = want.length > 1 || own !== ev;
      return !e || !e.querySelector('b').textContent.includes(p.title) || !!k !== told || (told && (low(k.textContent) !== low(T.evidence[own]) || !k.querySelector('.pk-em-l' + lv[own]) || !(k.getBoundingClientRect().height > 0))); });
    return wrong.length ? wrong.map(p => p.title + ' not as ' + (p.ev || 'unknown')).join('; ') : ''; };
  const pkHeads = (p, fl, none) => !!p.getAttribute('marker-end') === (!none && fl.direction !== 'unknown') && !!p.getAttribute('marker-start') === (!none && fl.direction === 'both');
  // What the model lists and the drawing cannot hold: each named, in a fold a reader can see and open.
  const pkUndrawn = (f, M, seen) => { const box = f.querySelector('.pk-em-ctl .pk-em-undrawn'), want = M.skipped || []; if (!want.length) return [!box, 'none'];
    if (!box || !seen(box.querySelector('summary'))) return [false, 'not shown'];
    box.open = true; const items = [...box.querySelectorAll('li')], ok = items.length === want.length && want.every((g, i) => seen(items[i]) && [g.label, g.from.name, g.to.name].every(w => items[i].textContent.includes(w)));
    const said = box.querySelector('summary').textContent; box.open = false; return [ok && said.includes(String(want.length)), said]; };"""
ESTATE_READY = """() => ![...document.querySelectorAll('figure.pk-estate')].some(f => f.classList.contains('pk-em-wait'))"""

# An estate map: the diagram replaces the lists, and every control does what it
# says. Each step reads the page's own model, so any estate map can be probed.
ESTATE = r"""async () => { const d = document, wait = ms => new Promise(r => setTimeout(r, ms)), out = []; @MODEL@
  const add = (n, ok, det) => out.push([n, !!ok, det || '']);
  const f = d.querySelector('figure.pk-estate:not(.pk-em-seqfig)');
  if (!f) return null;
  const part = f.closest('.pk-part');
  if (part && part.hidden) { const a = [...d.querySelectorAll('.pk-panel .pk-a1')].find(l => (l.getAttribute('href') || l.getAttribute('data-pk-href')) === '#' + part.id); if (a) { a.click(); await wait(300); } }
  const M = await pkModel(f.querySelector('script.pk-em-data'));
  const app = f.querySelector('.pk-em-app'), list = f.querySelector('.pk-em-list');
  const seen = e => !!e && e.getClientRects().length > 0 && e.getBoundingClientRect().height > 0;
  if (innerWidth <= 640) { add('on a phone the estate map shows as lists', seen(list) && !seen(app)); return out; }
  add('the estate map replaces its lists with the diagram', f.classList.contains('pk-em-on') && seen(app) && !seen(list));
  const asof = f.querySelectorAll('.pk-em-asof');
  add('an as-of line shows only when the model has one', M.asof ? [...asof].some(seen) : asof.length === 0, M.asof ? 'model has one' : 'model has none');
  if (f.classList.contains('pk-em-filled')) { const r = f.getBoundingClientRect();
    add('a page of one estate map gives it the window', r.left <= 0.5 && Math.abs(r.width - innerWidth) <= 1 && r.height >= innerHeight - 60, Math.round(r.width) + ' x ' + Math.round(r.height)); }
  const grid = f.querySelector('.pk-em-grid'), em = k => f.querySelector('[data-em="' + k + '"]');
  const fs = getComputedStyle(f), px = k => parseFloat(fs.getPropertyValue(k)), colMin = px('--em-col-min');
  const nodes = []; (function walk(ns) { ns.forEach(n => { nodes.push(n); walk(n.children || []); }); })(M.places || []);
  const byId = Object.fromEntries(nodes.map(n => [n.id, n]));
  const nameOf = id => { const n = byId[id] || {}, env = (M.envs || []).find(x => n.kind === 'env' && x.id === n.env) || {}; return n.label || env.label || n.env || id; };
  const live0 = ({ in: states }) => !states || states.includes(M.states[0].id);
  const go = async id => { const b = d.createElement('button'); b.setAttribute('data-go', id); b.hidden = true;
    f.querySelector('.pk-em-ctl').appendChild(b); b.click(); b.remove(); await wait(250); };
  { const cards = [...grid.querySelectorAll('.pk-em-place')].filter(seen), main = f.querySelector('.pk-em-main');
    const share = (main.clientWidth - px('--em-lab-w')) / Math.max(1, cards.length);
    const wide = cards.filter(c => { const zones = ((byId[c.getAttribute('data-id')] || {}).zones || []).length;
      return c.getBoundingClientRect().width > Math.max(colMin, share) + 8 * Math.max(0, zones - 1) + 2; });
    add('a folded column takes its share of the window or its folded width, never its longest line', cards.length && !wide.length,
        cards.length + ' columns, widest ' + Math.round(Math.max(...cards.map(c => c.getBoundingClientRect().width))) + 'px; folded width ' + colMin + 'px'
        + (wide.length ? '; too wide: ' + wide.map(c => c.getAttribute('data-id')).join(', ') : '')); }
  const shorts = (M.places || []).filter(pl => typeof pl.short === 'string' && grid.querySelector('.pk-em-place[data-id="' + pl.id + '"]'));
  if (shorts.length) { const off = shorts.filter(pl => { const s = grid.querySelector('.pk-em-place[data-id="' + pl.id + '"] > .pk-em-ph2 .pk-em-s');
      return pl.short ? !s || s.textContent !== pl.short : !!s; });
    add("a place's card shows its short form, or no line when that is empty", !off.length, shorts.length + ' with a short form' + (off.length ? '; wrong: ' + off.map(pl => pl.id).join(', ') : '')); }
  em('openall').click(); await wait(200);
  const rows = [...grid.querySelectorAll('.pk-em-rowlab')], folded = grid.querySelectorAll('.pk-em-cell.pk-em-folded, .pk-em-env.pk-em-folded');
  add('every layer opens', rows.length && rows.every(r => r.getAttribute('aria-expanded') === 'true') && folded.length === 0, rows.length + ' rows; ' + folded.length + ' still folded');
  const byRow = {};
  for (const e of grid.children) { const r = e.style.gridRow; if (!r || !seen(e)) continue;
    (byRow[r] = byRow[r] || { lab: [], rest: [] })[e.style.gridColumn === '1' ? 'lab' : 'rest'].push(e.getBoundingClientRect()); }
  const bare = Object.keys(byRow).filter(r => { const o = byRow[r]; if (!o.rest.length) return false;
    const top = Math.min(...o.rest.map(x => x.top)), bot = Math.max(...o.rest.map(x => x.bottom));
    return !o.lab.some(x => x.top <= top + 1 && x.bottom >= bot - 1); });
  const loose = [...grid.children].filter(e => e.style.gridColumn === '1' && getComputedStyle(e).position !== 'sticky');
  add('the label column covers every row in full, so boxes scrolled sideways pass under it', !bare.length && !loose.length,
      Object.keys(byRow).length + ' rows' + (bare.length ? '; uncovered rows ' + bare.join(', ') : '') + (loose.length ? '; ' + loose.length + ' not sticky' : ''));
  const bands = (M.places || []).filter(pl => pl.band === 'top' && live0(pl));
  if (bands.length) { const cells = [...grid.querySelectorAll('.pk-em-band')].filter(seen), lab = px('--em-lab-w');
    const tops = [...grid.querySelectorAll('.pk-em-cell')].filter(seen).map(c => c.getBoundingClientRect().top);
    const across = cells.every(c => c.getBoundingClientRect().width >= grid.getBoundingClientRect().width - lab - 60);
    const first = cells.length && cells[0].getBoundingClientRect().top <= Math.min(...tops) + 1;
    const card = bands.some(pl => grid.querySelector('.pk-em-place[data-id="' + pl.id + '"]'));
    add('a place drawn as a band runs across the top of the grid, not as a column', cells.length && across && first && !card,
        cells.length + ' band rows' + (across ? ', full width' : ', not full width') + (first ? ', on top' : ', not on top') + (card ? ', but also a column' : '')); }
  const chevs = [...f.querySelectorAll('.pk-em-chev')].filter(seen).map(c => parseFloat(getComputedStyle(c).fontSize));
  add('the fold marks are large enough to read', chevs.length && chevs.every(z => z >= 18 && z <= 20), chevs.length + ' marks, ' + Math.min(...chevs) + '-' + Math.max(...chevs) + 'px');
  const rl = rows[0]; rl.click(); await wait(150);
  const r0 = grid.querySelector('[data-row="' + rl.getAttribute('data-row') + '"]');
  add('a layer folds from its row label', r0.getAttribute('aria-expanded') === 'false' && grid.querySelectorAll('.pk-em-cell.pk-em-folded').length > 0, r0.getAttribute('data-row'));
  r0.click(); await wait(150);
  // What is drawn against the model, both ways, at every point in time: the
  // columns, each cell's boxes, the boxes inside each box opened, the change marks.
  const tick = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const lives = (n, st) => !n.in || n.in.includes(st), esc = id => CSS.escape(id);
  const parentOf = {}; nodes.forEach(n => (n.children || []).forEach(k => { parentOf[k.id] = n; }));
  const at = async st => { f.querySelector('[data-em-state="' + esc(st) + '"]').click(); await tick(); };
  const setMode = async v => { if (em('mode')) { em('mode').value = v; em('mode').dispatchEvent(new Event('change', {bubbles: true})); await tick(); } };
  const firstMode = em('mode') ? em('mode').value : '';
  await setMode('');
  let states = 0, columns = 0, marked = 0, boxesRead = 0, opened = 0, leftShut = 0;
  const colBad = [], boxBad = [], markBad = [], same = (a, b) => a.length === b.length && [...a].sort().join('|') === [...b].sort().join('|');
  for (const [si, s] of M.states.entries()) {
    await at(s.id); em('openall').click(); await tick();
    const was = si ? M.states[si - 1].id : null, then = (M.states[si + 1] || {}).id;
    const shown = n => lives(n, s.id) || (was !== null && lives(n, was));
    const holds = n => (n.children || []).some(k => k.kind === 'layer' || k.kind === 'env' ? holds(k) : shown(k));
    for (let k = 0; k < 60; k++) { const shut = grid.querySelector('.pk-em-node > .pk-em-nh > .pk-em-tog[aria-expanded="false"]:not([disabled]), .pk-em-place > .pk-em-ph2 > .pk-em-tog[aria-expanded="false"]');
      if (!shut) break; shut.click(); opened++; }
    await tick();
    leftShut += grid.querySelectorAll('.pk-em-node > .pk-em-nh > .pk-em-tog[aria-expanded="false"]:not([disabled]), .pk-em-place > .pk-em-ph2 > .pk-em-tog[aria-expanded="false"]').length;
    const on = f.querySelector('[data-em-state="' + esc(s.id) + '"]').getAttribute('aria-pressed') === 'true';
    if (on && f.querySelector('[data-em="statebox"]').textContent.includes(s.label || s.short)) states++;
    const there = (M.places || []).filter(pl => shown(pl) && (pl.children || []).some(k => k.kind === 'layer' && holds(k)));
    const want = there.filter(pl => pl.band !== 'top').map(pl => pl.id), got = [...grid.querySelectorAll('.pk-em-place')].map(e => e.getAttribute('data-id'));
    if (same(want, got)) columns++; else colBad.push(s.id + ': ' + want.filter(x => !got.includes(x)).concat(got.filter(x => !want.includes(x))).join(', '));
    const ids = (root, inside) => [...root.querySelectorAll('.pk-em-node')].filter(e => inside(e)).map(e => e.getAttribute('data-id'));
    const check = (what, kids, have) => { boxesRead += have.length; const w = kids.filter(shown).map(k => k.id); if (!same(w, have)) boxBad.push(s.id + ', ' + what + ': ' + have.length + ' drawn of ' + w.length); };
    const cells = n => { const cell = grid.querySelector('[data-cell="' + esc(n.id) + '"]'), own = (n.children || []).flatMap(k => k.kind === 'env' ? k.children || [] : k.kind === 'layer' ? [] : [k]);
      if (!cell) { if (own.some(shown)) boxBad.push(s.id + ', ' + n.id + ': no cell'); }
      else check(n.id, own, ids(cell, e => e.closest('[data-cell]') === cell && !e.parentElement.closest('.pk-em-node')));
      (n.children || []).filter(k => k.kind === 'layer').forEach(cells); };
    there.forEach(pl => (pl.children || []).filter(k => k.kind === 'layer' && (pl.band !== 'top' || holds(k))).forEach(cells));
    grid.querySelectorAll('.pk-em-node, .pk-em-place').forEach(e => { const n = byId[e.getAttribute('data-id')]; if (!n) return;
      const inner = e.querySelector(':scope > .pk-em-kids');
      if (inner) check(n.id, (n.children || []).filter(k => n.kind !== 'place' || k.ground), ids(inner, x => x.parentElement === inner));
      const now = lives(n, s.id), tags = [];
      if (!now) tags.push('gone');
      if (now && was !== null && !lives(n, was)) tags.push('new');
      if (now && (n.chg || {})[s.id]) tags.push('chg');
      if (now && then && !lives(n, then)) tags.push('go');
      const have = ['new', 'chg', 'go', 'gone'].filter(k => e.querySelector(':scope > * > .pk-em-txt > * > .pk-em-t-' + k));
      marked += tags.length;
      if (!same(tags, have)) markBad.push(s.id + ', ' + n.id + ': ' + (have.join('+') || 'none') + ', not ' + (tags.join('+') || 'none')); });
  }
  add('each point in time is chosen and named', states === M.states.length, states + ' of ' + M.states.length);
  add('at each point in time the columns are the places with something in them', columns === M.states.length, colBad.join('; ') || columns + ' points in time');
  add('each cell, and each box opened here (up to 60 at each point in time), draws every box the model has there, and no other', boxesRead > 0 && !boxBad.length, boxBad.slice(0, 5).join('; ') || boxesRead + ' boxes, ' + opened + ' opened, ' + leftShut + ' left shut and not read');
  add('each box is marked new, changed, leaving or gone as the model says', !markBad.length, markBad.slice(0, 5).join('; ') || marked + ' marks');
  { const split = [], lines = e => { const r = d.createRange(); r.selectNodeContents(e); return new Set([...r.getClientRects()].map(b => Math.round(b.top))).size; }; let counts = 0;
    for (const s of M.states) { await at(s.id);
      for (const how of ['foldall', 'openall']) { em(how).click(); await tick();
        for (const e of [...grid.querySelectorAll('.pk-em-n, .pk-em-cnt, .pk-em-tag')].filter(e => seen(e) && /^\S+$/.test(e.textContent))) { counts += 1;
          if (lines(e) > 1) split.push(s.id + ' ' + how + ': ' + e.textContent + ' in ' + e.parentElement.textContent.trim().slice(0, 40)); } } }
    await at(M.states[0].id); add('a count or a tag is never broken over two lines, however narrow its column', !split.length, split.slice(0, 4).join('; ') || counts + ' read'); }
  em('foldall').click(); await setMode(firstMode); em('openall').click(); await tick();
  if (M.states.length > 1) {
    const s0 = M.states[0].id, s1 = M.states[1].id;
    const holds = (n, st) => (n.children || []).some(k => k.kind === 'layer' || k.kind === 'env' ? holds(k, st) : lives(k, st));
    const filled = (pl, st) => lives(pl, st) && (pl.children || []).some(k => k.kind === 'layer' && holds(k, st));
    const late = (M.places || []).filter(pl => !filled(pl, s0) && filled(pl, s1));
    if (late.length) {
      const drawn = async st => { f.querySelector('[data-em-state="' + st + '"]').click(); await wait(150);
        return [...grid.querySelectorAll('.pk-em-place')].map(e => e.getAttribute('data-id')); };
      const first = await drawn(s0), second = await drawn(s1);
      const ok = second.length > first.length && late.every(pl => !first.includes(pl.id) && second.includes(pl.id));
      add('a place with nothing shown takes no column until a point in time shows something in it', ok,
          first.length + ' columns, then ' + second.length + '; late: ' + late.map(pl => pl.id).join(', '));
    }
  }
  f.querySelector('[data-em-state="' + M.states[0].id + '"]').click(); await wait(150);
  const fsel = em('flow');
  const level = { unknown: 0, inferred: 1, records: 2, measured: 3 }, origin = () => grid.getBoundingClientRect();
  const spotOf = id => { for (let n = byId[id]; n; n = parentOf[n.id]) { const fold = grid.querySelector('[data-fold="' + esc(n.id) + '"]');
      const card = grid.querySelector('[data-id="' + esc(n.id) + '"]'), e = fold || (card && (card.querySelector(':scope > .pk-em-nh') || card));
      if (seen(e)) return { id: n.id, e }; } return null; };
  const near = (x, y, e, slack) => { const r = e.getBoundingClientRect(), o = origin(); return x >= r.left - o.left - slack && x <= r.right - o.left + slack && y >= r.top - o.top - slack && y <= r.bottom - o.top + slack; };
  const wireEv = list => Object.keys(level).find(k => level[k] === Math.min(...list.map(fl => level[fl.ev] || 0)));   // a shared line is no surer than its least sure member
  const pickFlow = async id => { fsel.value = id; fsel.dispatchEvent(new Event('change', {bubbles: true})); await tick(); };
  const flows = M.flows || [], seqAt = f.getAttribute('data-em-seq');
  let lineCount = 0, dimmed = 0;
  const lineBad = [], dotBad = [], stepBad = [], linkBad = [], dimBad = [], hintBad = [];
  // Each flow where it starts, and again at a point in time at which a step between two others is not there.
  const holed = fl => { const s = M.states.find(x => lives(fl, x.id) && fl.hops.some((h, i) => i && i < fl.hops.length - 1 && !h.loose && !lives(byId[h.node], x.id))); return s ? [s.id] : []; };
  const firstAt = fl => fl.in && fl.in.length ? fl.in[0] : M.states[0].id; let gaps = 0;
  for (const [fl, st, again] of flows.flatMap(fl => [...new Set([firstAt(fl), ...holed(fl)])].map((s, i) => [fl, s, i]))) {
    await at(st); await pickFlow(fl.id);
    const steps = pkSteps(fl), away = s => !lives(byId[s.hop.node], st); steps.forEach(s => { s.spot = away(s) ? null : spotOf(s.hop.node); });
    const spots = steps.filter(s => s.spot).map(s => ({ ...s.spot, ...s }));
    const want = spots.map(s => { let a = s.prev, gap = false; while (a && !a.spot) { gap = gap || away(a); a = a.prev; } return [a && { ...a.spot }, s, gap]; }).filter(([a, b]) => a && a.id !== b.id);
    gaps += want.filter(w => w[2]).length;
    const lines = [...grid.querySelectorAll('.pk-em-flowlayer:not(.pk-em-integlayer) path.pk-em-fl:not(.pk-em-halo)')];
    lineCount += lines.length;
    if (lines.length !== want.length || !lines.every((p, i) => { const q = p.getAttribute('d').match(/-?[\d.]+/g).map(Number);
        return p.classList.contains(want[i][2] ? 'pk-em-gap' : want[i][1].hop.ev) && pkHeads(p, fl, want[i][2]) && near(q[0], q[1], want[i][0].e, 6) && near(q[q.length - 2], q[q.length - 1], want[i][1].e, 6); }))
      lineBad.push(fl.id + ': ' + lines.map(p => p.getAttribute('class').replace('pk-em-fl ', '')).join(' ') + ', not ' + want.map(w => w[2] ? 'gap' : w[1].hop.ev).join(' '));
    const nums = {}; spots.forEach(s => { (nums[s.id] = nums[s.id] || { e: s.e, n: [] }).n.push(s.num); });
    const dots = [...grid.querySelectorAll('.pk-em-stepdot')], wantDots = Object.values(nums);
    if (dots.length !== wantDots.length || !dots.every((x, i) => x.textContent === wantDots[i].n.join(', ') && near(parseFloat(x.style.left) + 12, parseFloat(x.style.top) + 9, wantDots[i].e, 3)))
      dotBad.push(fl.id + ': ' + dots.map(x => x.textContent).join(' '));
    const items = [...f.querySelectorAll('.pk-em-pbd > ol.pk-em-path > li')];
    if (items.length !== fl.hops.length || !items.every((li, i) => { const h = fl.hops[i], m = li.querySelector(':scope > .pk-em-conf');
        const said = (li.querySelector(':scope > .pk-em-say') || {}).textContent || '', T = M.text;
        const inner = (h.sub || []).length, drill = li.querySelector('[data-drill]');
        if (inner && (!drill || drill.textContent !== (inner === 1 ? T.openHopOne : T.openHop.replace('{n}', inner)))) return false;
        if (said.includes(T.notNow) !== away(steps[i]) || said.toLowerCase().includes(T.noOrder) !== !!h.loose) return false;
        return li.querySelector('.pk-em-num').textContent === steps[i].num && li.querySelector('[data-step]').textContent === (h.label || nameOf(h.node))
          && m.classList.contains('pk-em-l' + (level[h.ev] || 0)) && ((li.querySelector(':scope > .pk-em-d > .pk-em-sent') || {}).textContent || '') === pkSent(steps[i], T)
          && (!h.detail || [...li.querySelectorAll(':scope > .pk-em-d:not(.pk-em-say)')].some(x => x.textContent === h.detail)); })) stepBad.push(fl.id);
    items.forEach((li, i) => { const h = fl.hops[i] || {}, m = li.querySelector(':scope > .pk-em-conf'), want = pkHint(h.prov, h.ev, '', M); if (m && m.title !== want) hintBad.push(fl.id + ' step ' + (i + 1) + ': "' + m.title + '", not "' + want + '"'); });
    const toSeq = f.querySelector('.pk-em-ctl .pk-em-seqlink');
    if (seqAt && !(toSeq && seen(toSeq) && toSeq.getAttribute('href') === seqAt + '#s=' + encodeURIComponent(st) + '&f=' + encodeURIComponent(fl.id) && f.querySelector('.pk-em-pbd a.pk-em-seqlink')))
      linkBad.push(fl.id + ': ' + (toSeq ? toSeq.getAttribute('href') : 'no link'));
    const places = [...grid.querySelectorAll('.pk-em-place')].map(p => [p, ...p.querySelectorAll(':scope > .pk-em-ph2')]).flat();
    const back = [...grid.querySelectorAll('.pk-em-node:not(.pk-em-path) > .pk-em-nh')], path = grid.querySelector('.pk-em-path > .pk-em-nh .pk-em-t');
    const worst = fl.integ ? 5 : Math.min(...back.flatMap(e => [...e.querySelectorAll('.pk-em-t, .pk-em-s')]).map(pkContrast)), colour = e => getComputedStyle(e).color;
    dimmed += back.length;
    if (!places.every(e => getComputedStyle(e).opacity === '1') || worst < 4.5 || (path && back.some(e => colour(e.querySelector('.pk-em-t')) === colour(path)))) dimBad.push(fl.id + ': ' + worst.toFixed(2) + ':1');
    if (fl.integ || again) continue;
    const seenAt = fl.hops.findIndex(h => h.seen);
    if (seenAt >= 0) { const meter = f.querySelector('.pk-em-pbd > ol.pk-em-path > li:nth-child(' + (seenAt + 1) + ') > .pk-em-conf');
      if (meter) { meter.click(); await wait(150); }
      const said = f.querySelector('.pk-em-pop:not([hidden]) .pk-em-seen');
      add('how a step of "' + fl.label + '" was seen shows where it comes from', !!said && said.textContent === fl.hops[seenAt].seen, said ? said.textContent : 'not shown');
      const kept = (fl.hops[seenAt].prov || []).map(id => (M.provenance || {})[id]).filter(pv => pv && !pv.link && (pv.where || (pv.history || []).length));
      if (kept.length) { const pop = f.querySelector('.pk-em-pop:not([hidden])'), txt = pop ? pop.textContent : '';
        const lost = kept.filter(pv => (pv.where && !txt.includes(pv.where)) || (pv.history || []).some(c => !txt.includes(c.what)));
        add('a source with no link says where it is kept, and its history', !lost.length, kept.length + ' sources' + (lost.length ? '; missing: ' + lost.map(pv => pv.title).join(', ') : '')); }
      if (meter) { meter.click(); await wait(120); } }
    const drill = f.querySelector('.pk-em-pbd [data-drill]');
    if (drill) { drill.click(); await wait(250);
      const nums = [...grid.querySelectorAll('.pk-em-stepdot')].map(e => e.textContent).join(' ');
      add('a step with steps inside opens into them', /\d\.1/.test(nums) && f.querySelectorAll('.pk-em-pbd ol.pk-em-path ol.pk-em-path li').length > 0, nums);
      const shut = f.querySelector('.pk-em-pbd [data-drill]'); shut.focus(); shut.click(); await wait(150);
      add('and the control that opens them keeps the keyboard focus', d.activeElement && d.activeElement.hasAttribute('data-drill') && d.activeElement.getAttribute('aria-expanded') === 'false'); }
  }
  if (flows.length) {
    const n = flows.length + ' flows and integrations';
    add('each flow draws a line from box to box along its path, each styled by how we know its step, with a head for each way it goes', lineCount > 0 && !lineBad.length,
        lineBad.slice(0, 4).join('; ') || n + ', ' + lineCount + ' lines, ' + gaps + ' across a step that is not there');
    add('each step is numbered on its box', !dotBad.length, dotBad.slice(0, 4).join('; ') || n);
    add("each flow's panel lists its steps in order, with their words, what is sent, detail and evidence", !stepBad.length, stepBad.slice(0, 4).join('; ') || n);
    add("a step's meter, pointed at, names a source of the strength it shows, or none", !hintBad.length, hintBad.slice(0, 3).join('; ') || n);
    if (seqAt) add('the map links each flow to its sequence', !linkBad.length, linkBad.slice(0, 4).join('; ') || n);
    add('while a flow is drawn the places keep full strength, and other boxes stand back and stay readable', dimmed > 0 && !dimBad.length, dimBad.slice(0, 4).join('; ') || dimmed + ' boxes stood back');
  }
  if (fsel) { fsel.value = ''; fsel.dispatchEvent(new Event('change', {bubbles: true})); await wait(150); }
  f.querySelector('[data-em-state="' + M.states[0].id + '"]').click(); await wait(120);
  em('openall').click(); await wait(120);
  em('who').click(); await wait(150);
  { const T = M.text, up = {}, bad = [], shown = {}; let read = 0; nodes.forEach(n => (n.children || []).forEach(c => { up[c.id] = n; }));
    for (let k = 0; k < 60; k++) { const shut = grid.querySelector('.pk-em-node > .pk-em-nh > .pk-em-tog[aria-expanded="false"]:not([disabled])'); if (!shut) break; shut.click(); }
    await tick();
    const one = s => (s.tier ? s.tier + ': ' : '') + s.name, answers = M.support_answers || {};
    const known = k => ['us', 'supplier', 'shared', 'maker', 'unknown', 'none'].includes(k) ? k : '';   // the words a box has a look for
    const told = n => { const by = answers[n.sup];
      if (n.sup) return { kind: known(by ? by[0].kind : n.sup), words: by ? one(by[0]) + (by.length > 1 ? ' +' + (by.length - 1) : '') : T.supportFirst[n.sup] };
      let c = n; while (c && !(c.run && (c === n || !c.run.only))) c = up[c.id];
      return { kind: known(c ? c.run.by : ''), words: n.run ? n.run.who || T.runBy[n.run.by] : '' }; };
    for (const e of [...grid.querySelectorAll('.pk-em-node, .pk-em-place, .pk-em-cell')].filter(seen)) { const n = byId[e.getAttribute('data-id') || e.getAttribute('data-cell')];
      if (!n || n.kind === 'env') continue;
      const want = told(n), line = [...e.querySelectorAll('.pk-em-runby')].find(x => x.parentElement.closest('.pk-em-node, .pk-em-place, .pk-em-cell') === e);
      const kind = [...e.classList].filter(c => c.startsWith('pk-em-run-')).map(c => c.slice(10)).join(), words = line && seen(line) ? line.textContent : '';
      if (kind !== (want.kind || '') || words !== want.words) bad.push(n.id + ': ' + kind + ' "' + words + '", not ' + want.kind + ' "' + want.words + '"');
      if (words && pkContrast(line) < 4.5) bad.push(n.id + ': "' + words + '" cannot be read');
      if (words) { read += 1; const cs = getComputedStyle(e); if (!n.off && !n.planned) shown[kind] = kind === 'none' ? 'no line' : cs.borderTopStyle + ' ' + cs.borderTopColor; } }
    add('who supports or runs it shows on the boxes as the model says, and passes down only where it should', grid.classList.contains('pk-em-who') && !bad.length
      && read > 0 === nodes.some(n => n.run || n.sup), bad.slice(0, 4).join('; ') || read + ' named');
    const looks = Object.entries(shown); add('each kind of supporter has a look of its own', new Set(looks.map(x => x[1])).size === looks.length, looks.map(x => x.join(' ')).join('; '));
    const here = nodes.filter(n => lives(n, M.states[0].id) && n.kind !== 'env' && n.kind !== 'layer'), not = [], tried = [];
    const pick = { tiers: n => (answers[n.sup] || []).length > 1, unknown: n => n.sup === 'unknown', none: n => n.sup === 'none', 'the same thing elsewhere': n => n.sup && n.alt && (byId[n.alt] || {}).sup,
      'inside one that has an answer': n => !n.sup && (up[n.id] || {}).sup };
    for (const [what, ok] of Object.entries(pick)) { const n = here.find(ok); if (!n) continue;
      await go(n.id); tried.push(what + ' ' + n.id); const by = answers[(n.alt && what.startsWith('the same') ? byId[n.alt] : n).sup], pane = f.querySelector('.pk-em-pbd');
      const list = [...pane.querySelectorAll('.pk-em-tiers li')].map(li => li.textContent.trim()).join(' | '), head = (pane.querySelector('.pk-em-supby') || {}).textContent || '';
      const want = (by || []).map(s => [s.tier, s.name, s.kind && '(' + T.supportKind[s.kind] + ')'].filter(Boolean).join(' ')).join(' | ');
      if (list !== want || head !== (by ? T.supportedBy + ':' : n.sup ? T.supportFirst[n.sup] : '')) not.push(n.id + ': "' + head + '" ' + list + ', not ' + want); }
    if (Object.keys(answers).length) add("a box's detail lists who supports it, in tier order, or says it is not known", tried.length > 0 && !not.length, not.join('; ') || tried.join(', ')); }
  em('who').click(); await wait(120);
  { const [ok, said] = pkUndrawn(f, M, seen); add('an integration with no box at an end is listed beside the flows', ok, said); }
  if (em('integ')) { const lost = []; let total = 0;
    for (const s of M.states) { await at(s.id); em('openall').click(); await tick();
      em('integ').click(); await tick();
      const pairs = {}; flows.filter(fl => fl.integ && lives(fl, s.id)).forEach(fl => { const ends = [fl.from, fl.to].map(id => byId[id]);
        if (!ends.every(n => n && lives(n, s.id))) return;
        const [a, b] = ends.map(n => spotOf(n.id)); if (!a || !b || a.id === b.id) return;
        const k = [a.id, b.id].sort().join('|'); (pairs[k] = pairs[k] || []).push(fl); });
      const want = Object.values(pairs), drawn = [...grid.querySelectorAll('.pk-em-integlayer path.pk-em-integ')];
      const counts = [...grid.querySelectorAll('.pk-em-integlayer .pk-em-integn')].map(e => e.textContent).sort();
      total += drawn.length;
      const told = (em('integsay').textContent.match(/\d+/g) || []).slice(0, 2).join(' of '), on = flows.filter(fl => fl.integ && lives(fl, s.id)).length;
      if (told !== want.reduce((k, p) => k + p.length, 0) + ' of ' + on) lost.push(s.id + ': says ' + told + ' of ' + on);
      if (drawn.length !== want.length || !same(counts, want.filter(p => p.length > 1).map(p => '×' + p.length)) || !drawn.every((p, i) => p.classList.contains(wireEv(want[i])))) lost.push(s.id + ': ' + drawn.length + ' lines, not ' + want.length);
      em('integ').click(); await tick(); }
    add('at each point in time a line joins every pair of boxes an integration joins, as the least sure of them, and says how many are drawn', total > 0 && !lost.length, lost.join('; ') || total + ' lines');
    await at(M.states[0].id); }
  em('foldall').click(); await wait(150);
  { // every box and place that holds the words is drawn and marked, wherever it sits, and the count says so
    const isBox = n => n && n.kind !== 'layer' && n.kind !== 'env';
    const hay = n => [n.label, n.sub, n.role, n.kindLabel, ...(n.sw || []).map(i => M.software[i] ? M.software[i].name + ' ' + (M.software[i].version || '') : i), ...(n.facts || []).flat()].filter(Boolean).join(' ').toLowerCase();
    const s0 = M.states[0].id, up = n => { const l = []; for (let p = parentOf[n.id]; p; p = parentOf[p.id]) l.push(p); return l; };
    const filled = n => (n.children || []).some(k => k.kind === 'layer' || k.kind === 'env' ? filled(k) : lives(k, s0));
    const drawnAt0 = n => lives(n, s0) && filled({ children: [n, ...up(n)].pop().children.filter(k => k.kind === 'layer') });
    const wordsOf = n => String(n.label).toLowerCase().match(/[a-z]{4,}/g) || [], boxes = nodes.filter(isBox), here = boxes.filter(drawnAt0);
    const first = (list, ok) => { for (const n of list) { const w = wordsOf(n).find(x => ok(n, x)); if (w) return w; } return ''; };
    const tries = [['inside a box', first(here, (n, w) => isBox(parentOf[n.id]) && parentOf[n.id].kind !== 'place' && !up(n).some(p => isBox(p) && hay(p).includes(w)))],
      ['in a box and in one inside it', first(here, (n, w) => up(n).some(p => isBox(p) && p.kind !== 'place' && hay(p).includes(w)))],
      ['on the ground', first(here.filter(n => n.ground), () => true)], ['a place', first(here.filter(n => n.kind === 'place'), () => true)],
      ['at another point in time only', first(boxes.filter(n => !lives(n, s0)), (n, w) => !here.some(x => hay(x).includes(w)))], ['nowhere', 'zqxjvk']].filter(t => t[1]);
    const q = em('q'), wrong = [], read = [];
    for (const [where, word] of tries) { em('foldall').click(); q.value = word; q.dispatchEvent(new Event('input', {bubbles: true})); await wait(350); await tick();
      const want = here.filter(n => hay(n).includes(word)).map(n => n.id), hits = [...grid.querySelectorAll('.pk-em-match')], got = hits.map(e => e.getAttribute('data-id')).filter(id => byId[id]);
      const rest = [...grid.querySelectorAll('.pk-em-nomatch > .pk-em-nh')].flatMap(e => [...e.querySelectorAll('.pk-em-t, .pk-em-s')]), say = em('found').textContent;
      const later = M.states.filter(s => s.id !== s0 && boxes.some(n => lives(n, s.id) && hay(n).includes(word))).map(s => s.short || s.label || s.id);
      const right = want.length ? (say.match(/\d+/) || [])[0] === String(want.length) : say.startsWith(M.text.foundNone) && later.every(l => say.includes(l));
      read.push(where + ', ' + word + ': ' + got.length);
      if (!same(got, want) || !hits.every(seen)) wrong.push(where + ', ' + word + ': ' + got.length + ' marked of ' + want.length);
      if (!right) wrong.push(where + ', ' + word + ': says "' + say + '"');
      if (rest.some(e => pkContrast(e) < 4.5)) wrong.push(where + ': what does not match cannot be read'); }
    add('finding opens what holds each match, marks every match, and says how many or where else', tries.length > 1 && !wrong.length, wrong.slice(0, 4).join('; ') || read.join('; '));
    q.value = ''; q.dispatchEvent(new Event('input', {bubbles: true})); await wait(350); }
  if (em('mode')) { const sel = em('mode'), opts = [...sel.options].map(o => o.value).filter(Boolean);
    const want = opts[opts.length - 1]; em('openall').click(); await wait(100);
    sel.value = want; sel.dispatchEvent(new Event('change', {bubbles: true})); await wait(200);
    const groups = grid.querySelectorAll('.pk-em-node[data-id*="/' + want + '/"]').length;
    add('a layer regroups', groups > 0, want + ': ' + groups + ' groups');
    const wrong = [], mixed = new Set(); let read = 0;
    for (const mode of opts) { sel.value = mode; sel.dispatchEvent(new Event('change', {bubbles: true})); await wait(120);
      for (const st of M.states) { f.querySelector('[data-em-state="' + st.id + '"]').click(); await wait(120);
        em('openall').click(); await wait(120);
        nodes.filter(n => n.groupings && n.groupings[mode]).forEach(n => { const spec = n.groupings[mode], kids = new Set((n.children || []).map(k => k.id));
          (spec.groups || []).forEach(g => { const members = (g.members || []).filter(x => kids.has(x)).map(x => byId[x]);
            if (spec.minorLast && members.some((x, i) => x.minor && members.slice(i + 1).some(y => !y.minor))) mixed.add(mode + '/' + g.id);
            const want = members.filter(x => !x.in || x.in.includes(st.id)).map(x => x.label).join(', ');
            if (!want) return;
            const el = grid.querySelector('.pk-em-node[data-id="' + CSS.escape(n.id + '/' + mode + '/' + g.id) + '"] > .pk-em-nh .pk-em-s');
            read += 1;
            if (!el || el.textContent !== want) wrong.push(mode + '/' + g.id + ' at ' + st.id + ': "' + (el ? el.textContent : 'not drawn') + '", not "' + want + '"'); }); }); } }
    add('a group names only its members there at the point in time shown, in its order', read > 0 && !wrong.length, wrong.join('; ') || read + ' summaries read');
    add('a grouping that puts minor members last lists them last', !mixed.size, [...mixed].join(', ') || 'none out of order');
    f.querySelector('[data-em-state="' + M.states[0].id + '"]').click(); await wait(120);
    sel.value = opts[0]; sel.dispatchEvent(new Event('change', {bubbles: true})); await wait(150); }
  em('openall').click(); await wait(150);
  { // the i is the box's own software, the arrow on it what is inside: each read from the model apart
    const TH = M.thresholds || {}, day = s => Date.parse(s + 'T00:00:00Z');
    if (/^\d{4}-\d\d-\d\d$/.test(TH.red || '') && TH.amber) {
      const sev = ['none', 'ok', 'unknown', 'amber', 'ext', 'red'], alert = ['red', 'ext', 'amber'], worst = l => l.reduce((a, b) => sev.indexOf(b) > sev.indexOf(a) ? b : a, 'none');
      const band = id => { const s = M.software[id] || {}, end = day(s.eol || s.eos);   // the end of ordinary support, whatever else is held or offered
        return isNaN(end) ? 'unknown' : end <= day(TH.red) ? (s.ext && day(s.ext) > day(TH.red) ? 'ext' : 'red') : end < day(TH.amber) ? 'amber' : 'ok'; };
      const own = n => worst((n.sw || []).map(band)), within = n => worst((n.children || []).filter(k => !k.in || k.in.includes(M.states[0].id)).map(k => worst([own(k), within(k)])));
      for (let k = 0; k < 60; k++) { const shut = grid.querySelector('.pk-em-node > .pk-em-nh > .pk-em-tog[aria-expanded="false"]:not([disabled])'); if (!shut) break; shut.click(); }
      const has = (e, list) => list.find(b => e && e.classList.contains('pk-em-' + b)) || 'none', wrong = [], kinds = new Set(); let read = 0;
      grid.querySelectorAll('.pk-em-node').forEach(b => { const n = byId[b.getAttribute('data-id')]; if (!n) return;
        const i = b.querySelector(':scope > .pk-em-nh > .pk-em-info'), arrow = i.querySelector('.pk-em-in'), w = within(n);
        const want = own(n) + '/' + (alert.includes(w) ? w : 'none'), got = has(i, sev.slice(1)) + '/' + has(arrow, alert);
        read += 1; kinds.add(want); if (got !== want || (arrow && !seen(arrow))) wrong.push(n.id + ': ' + got + ', not ' + want); });
      add("a box's i is its own software's colour and the arrow on it that of what is inside", read > 0 && !wrong.length,
          wrong.slice(0, 5).join('; ') || read + ' read: ' + [...kinds].sort().join(', '));
      // With the colour taken away: the marks in the key differ in shape, edge or fill.
      const solid = c => !/^rgba\(.*, 0\)$|^transparent$/.test(c), look = e => { const c = getComputedStyle(e), own = c.backgroundColor === c.borderTopColor;
        return [c.borderTopLeftRadius === '50%' ? 'round' : 'square', c.borderTopStyle, Math.round(parseFloat(c.borderTopWidth) * 2) / 2, own && solid(c.backgroundColor) ? 'filled' : 'open'].join(' '); };
      const key = [...f.querySelectorAll('.pk-em-ctl .pk-em-legend .pk-em-info')].filter(e => sev.some(b => e.classList.contains('pk-em-' + b))).map(look);
      add('each support mark can be told from the others without its colour', key.length === 5 && new Set(key).size === 5, key.join('; ')); } }
  const info = [...grid.querySelectorAll('.pk-em-node > .pk-em-nh > .pk-em-info')].find(b => {
    const id = b.closest('[data-id]').getAttribute('data-id'); const walk = ns => ns.some(x => (x.id === id && (x.prov || []).length) || walk(x.children || [])); return walk(M.places); });
  if (info) { const id = info.closest('[data-id]').getAttribute('data-id'); info.click(); await wait(250);
    const panel = f.querySelector('.pk-em-panel'), title = f.querySelector('.pk-em-ph').textContent;
    add('a box opens its detail', seen(panel) && title.length > 0 && f.querySelector('.pk-em-statesrow'), id + ': ' + title);
    const conf = panel.querySelector('.pk-em-conf[data-pop]');
    if (conf) { conf.click(); await wait(200);
      const pop = f.querySelector('.pk-em-pop');
      add('how we know opens where it comes from', seen(pop) && pop.querySelectorAll('.pk-em-ps').length > 0 && conf.getAttribute('aria-expanded') === 'true',
          [...pop.querySelectorAll('.pk-em-ps b')].map(b => b.textContent).join('; '));
      pop.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true})); await wait(120);
      add('Escape closes it', !seen(pop)); }
    panel.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true})); await wait(120);
    const on = d.activeElement, back = on && on.closest('[data-id]');
    add('closing the detail puts the focus back on the box', !seen(panel) && !!back && back.getAttribute('data-id') === id && on.classList.contains('pk-em-info'), back ? back.getAttribute('data-id') : 'lost');
    if (back) { on.click(); await wait(200); }
    if (location.protocol === 'file:') add('the view is kept in the address', /(^|&)n=/.test(location.hash.slice(1)) && /(^|&)s=/.test(location.hash.slice(1)), location.hash); }
  { // a detail's evidence is the box's own, or the best of the sources it cites, which are its own or those of the nearest thing around it that has any
    const told = {}, wrong = [], T = M.text || {}, envName = id => ((M.envs || []).find(x => x.id === id) || {}).label;
    nodes.forEach(n => { if (n.kind === 'layer' || n.kind === 'env' || !live0(n)) return;
      let from = n; while (from && !(from.prov || []).length) from = parentOf[from.id];
      let top = n; while (parentOf[top.id]) top = parentOf[top.id];
      const ids = from ? from.prov : [], lent = from && from !== n ? T.borrowed.replace('{name}', () => from.label || envName(from.env) || from.id) : '';
      const ev = n.ev || ids.map(id => (M.provenance[id] || {}).ev || 'unknown').sort((a, b) => (level[b] || 0) - (level[a] || 0))[0] || 'nothing', kind = ev + (lent ? ', from around it' : '');
      // First those where taking the place's, and not the nearest, would show.
      const tells = lent && from !== top && (top.prov || []).length; (told[kind] = told[kind] || [])[tells ? 'unshift' : 'push']({ n, ev, ids, lent }); });
    const read = Object.entries(told).flatMap(([kind, list]) => list.slice(0, 3).map(x => [kind, x]));
    for (const [, { n, ev, ids, lent }] of read) { await go(n.id); const m = f.querySelector('.pk-em-pbd .pk-em-howknow .pk-em-conf'), say = x => wrong.push(n.id + ': ' + x);
      if (ev === 'nothing') { if (m) say(m.parentElement.textContent + ', not nothing'); continue; }
      if (!m || !m.classList.contains('pk-em-l' + level[ev]) || !m.parentElement.textContent.includes(T.evidence[ev])) { say((m ? m.parentElement.textContent : 'nothing') + ', not ' + ev); continue; }
      if (m.title !== pkHint(ids, ev, lent, M)) say('its hint is "' + m.title + '", not "' + pkHint(ids, ev, lent, M) + '"');
      m.click(); await wait(120); const no = pkCited(f, ids, ev, M, lent); if (no) say('opens ' + no); m.click(); await wait(60); }
    const many = nodes.filter(n => live0(n) && n.kind !== 'layer' && n.kind !== 'env' && new Set((n.prov || []).map(id => (M.provenance[id] || {}).ev)).size > 1).slice(0, 3), lost = [];
    for (const n of many) { await go(n.id); const m = f.querySelector('.pk-em-pbd .pk-em-howknow .pk-em-conf'); m.click(); await wait(120);
      const ev = n.ev || Object.keys(level).sort((a, b) => level[b] - level[a]).find(x => n.prov.some(id => (M.provenance[id] || {}).ev === x)), no = pkCited(f, n.prov, ev, M); if (no) lost.push(n.id + ': ' + no); m.click(); await wait(80); }
    if (many.length) add('a box with sources of different strengths lists each with its own', !lost.length, lost.join('; ') || many.map(n => n.id).join(', '));
    add("up to three boxes of each strength, and three more that take it from what is around them, say in their detail how we know, from what source, and whose it is", !wrong.length,
      wrong.slice(0, 4).join('; ') || Object.keys(told).map(k => k + ': ' + read.filter(x => x[0] === k).map(x => x[1].n.id).join(', ')).join('; ')); }
  const unnamed = nodes.find(n => n.kind === 'env' && !n.label && live0(n) && (n.children || []).some(live0));
  if (unnamed) { const kid = unnamed.children.find(live0), env = (M.envs || []).find(x => x.id === unnamed.env) || {}; await go(kid.id);
    const crumb = f.querySelector('.pk-em-crumbs [data-go="' + esc(unnamed.id) + '"]'); add('a section with no label of its own is named by its environment', !!crumb && crumb.textContent === env.label, crumb ? crumb.textContent : 'no crumb'); }
  const linked = nodes.find(n => live0(n) && (n.sw || []).some(i => (M.software[i] || {}).url));
  if (linked) { await go(linked.id); const a = f.querySelector('.pk-em-risk a[target="_blank"]'), framed = window.self !== window.top, addr = f.querySelector('.pk-em-risk .pk-em-addr');
    add('a link out says its address where a viewer may not open it', !!a && a.rel.includes('noreferrer') && (framed ? seen(addr) && addr.textContent === a.getAttribute('href') : !addr), framed ? 'framed' : 'not framed'); }
  const asker = nodes.find(n => (n.open_q || []).length && live0(n));
  if (asker) { await go(asker.id);
    const asks = [...f.querySelectorAll('.pk-em-pbd .pk-em-asks li')].map(e => e.textContent);
    add("a box's open questions show in its detail", asks.length === asker.open_q.length && asks.every((q, i) => q === asker.open_q[i]), asker.id + ': ' + asks.length + ' shown'); }
  const twin = nodes.find(n => n.view && n.alt && byId[n.alt] && live0(n));
  if (twin) { await go(twin.id);
    const want = (M.text || {})[twin.view === 'physical' ? 'toLogical' : 'toPhysical'], link = f.querySelector('.pk-em-pbd [data-go="' + twin.alt + '"]');
    let back = null;
    if (link) { await go(twin.alt); const l2 = f.querySelector('.pk-em-pbd [data-go="' + twin.id + '"]'); back = l2 && l2.textContent; }
    const other = (M.text || {})[twin.view === 'physical' ? 'toPhysical' : 'toLogical'];
    add('a box drawn twice links to its other drawing in words for that direction', !!link && link.textContent === want && back === other,
        twin.id + ': "' + (link ? link.textContent : 'no link') + '", back "' + back + '"'); }
  { const pics = {}, none = new Set(), kinds = {};
    for (const n of nodes) if (n.icon && live0(n) && !kinds[n.icon] && !(M.places || []).includes(n)) kinds[n.icon] = n.id;
    for (const id of Object.values(kinds)) { await go(id); const n = byId[id],
        svg = grid.querySelector('.pk-em-node[data-id="' + id + '"] > .pk-em-nh .pk-em-ico svg');
      if (!svg || svg.getAttribute('data-icon') !== n.icon) none.add(n.icon);
      else (pics[svg.innerHTML] = pics[svg.innerHTML] || new Set()).add(n.icon); }
    const clash = Object.values(pics).filter(set => set.size > 1).map(set => [...set].join('='));
    add('each kind of box the model names draws its own icon', !clash.length && !none.size, Object.keys(pics).length + ' drawings'
        + (clash.length ? '; shared: ' + clash.join(', ') : '') + (none.size ? '; not drawn: ' + [...none].join(', ') : '')); }
  em('about').click(); await wait(150);
  { const want = [M.about, ...(M.sources || []), ...(M.limits || [])].filter(Boolean), said = f.querySelector('.pk-em-pbd').textContent;
    add('the sources and limits open', f.querySelector('.pk-em-ph').textContent.length > 0 && want.every(w => said.includes(w)), want.length + ' in the model'); }
  f.querySelector('.pk-em-panel .pk-em-x').click(); await wait(120);
  const geo = grid.querySelector('[data-geo]');
  if (geo) { geo.click(); await wait(120); const g2 = grid.querySelector('[data-geo="' + geo.getAttribute('data-geo') + '"]');
    add('a geography folds its places and hosting', g2.getAttribute('aria-expanded') === 'false'); g2.click(); await wait(100);
    grid.querySelector('[data-geoall]').click(); await wait(120);
    const inGeo = new Set((M.geos || []).flatMap(g => g.places || []));
    add('Hosting folds every geography at once', [...grid.querySelectorAll('[data-geo]')].every(b => b.getAttribute('aria-expanded') === 'false')
        && ![...grid.querySelectorAll('.pk-em-place')].some(e => inGeo.has(e.getAttribute('data-id'))));
    grid.querySelector('[data-geoall]').click(); await wait(120); }
  return out; }"""
# Whether a drawn line is painted over the words it crosses: up to 20 flows,
# then every integration, each as the drawing opens for it. A line takes no
# pointer, so for the look it is given one, and what is uppermost at a point
# it shares with a word says which of the two is over the other. A count on a
# line is no line, and is not looked at, nor are the labels down the side,
# which stay put over the lines as the drawing scrolls.
ESTATE_LINES = r"""async () => { const f = document.querySelector('figure.pk-estate:not(.pk-em-seqfig)'), grid = f && f.querySelector('.pk-em-grid'), wait = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const flow = f && f.querySelector('[data-em="flow"]'), wires = f && f.querySelector('[data-em="integ"]'), tally = { lines: 0, words: 0 }, over = []; if (!flow) return null;
  const look = async () => { await wait(); const drawn = [...grid.querySelectorAll('.pk-em-flowlayer path.pk-em-fl')], lines = drawn.filter(line => !line.classList.contains('pk-em-halo')), words = [];
    drawn.forEach(line => { line.style.pointerEvents = 'stroke'; }); tally.lines += lines.length;
    const texts = document.createTreeWalker(grid, NodeFilter.SHOW_TEXT);
    while (texts.nextNode()) { const word = texts.currentNode, holder = word.parentElement; if (!word.data.trim() || holder.closest('svg, .pk-em-stepdot, .pk-em-rowlab, .pk-em-glab') || !holder.getClientRects().length) continue;
      const range = document.createRange(); range.selectNodeContents(word); words.push([holder, range]); }
    const met = new Set(); for (const line of lines) { const points = []; for (let along = 4; along < line.getTotalLength() - 4; along += 4) points.push(line.getPointAtLength(along));
      for (const [holder, range] of words) { if (met.has(range)) continue; const shift = line.ownerSVGElement.getBoundingClientRect(), boxes = [...range.getClientRects()];
        const spot = points.find(at => boxes.some(box => at.x + shift.left > box.left && at.x + shift.left < box.right && at.y + shift.top > box.top && at.y + shift.top < box.bottom)); if (!spot) continue;
        met.add(range); tally.words++; holder.scrollIntoView({ block: 'center', inline: 'center' }); const now = line.ownerSVGElement.getBoundingClientRect(), top = document.elementFromPoint(spot.x + now.left, spot.y + now.top);
        if (top && top.closest('.pk-em-flowlayer')) over.push(range.toString().slice(0, 30)); } } };
  const pick = async value => { flow.value = value; flow.dispatchEvent(new Event('change', { bubbles: true })); await wait(); };
  for (const value of [...flow.options].map(option => option.value).filter(Boolean).slice(0, 20)) { await pick(value); await look(); } await pick('');
  if (wires) { f.querySelector('[data-em="openall"]').click(); await wait(); wires.click(); await look(); wires.click(); f.querySelector('[data-em="foldall"]').click(); await wait(); }
  return tally.lines ? [!over.length, over.length ? over.length + ' of ' + tally.words + ' words: ' + over.slice(0, 4).join('; ') : tally.words + ' words crossed by ' + tally.lines + ' lines'] : null; }"""
ESTATE_PRINT = r"""() => { const f = document.querySelector('figure.pk-estate:not(.pk-em-seqfig)'); if (!f) return null;
  const seen = e => !!e && e.getClientRects().length > 0 && e.getBoundingClientRect().height > 0;
  return [seen(f.querySelector('.pk-em-list')), !seen(f.querySelector('.pk-em-app'))]; }"""


# What a long map prints, against what its drawing has open. At the last point
# in time, up to eight layers with a box that opens are opened, and the box in
# every other one, so that layers and boxes, open and shut, are all read where
# the map has them. The drawing's controls say what is open, and the model what
# is inside.
ESTATE_DEPTH_SET = r"""async () => { const f = document.querySelector('figure.pk-estate:not(.pk-em-seqfig)'), wait = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  if (!f || !f.hasAttribute('data-em-long')) return false;
  [...f.querySelectorAll('[data-em-state]')].pop().click(); f.querySelector('[data-em="foldall"]').click(); await wait(); let layers = 0;
  for (const s of [...f.querySelectorAll('.pk-em-cell > .pk-em-sh')].map(x => x.getAttribute('data-fold'))) { const at = '[data-fold="' + CSS.escape(s) + '"]';
    f.querySelector(at).click(); await wait(); const t = f.querySelector(at).closest('.pk-em-cell').querySelector('.pk-em-node > .pk-em-nh > .pk-em-tog[aria-expanded="false"]:not([disabled])');
    if (t) { if (layers % 2 === 0) t.click(); await wait(); if (++layers > 7) break; } else { f.querySelector(at).click(); await wait(); } }
  return true; }"""
ESTATE_DEPTH = r"""async () => { const f = document.querySelector('figure.pk-estate:not(.pk-em-seqfig)'); @MODEL@
  const M = await pkModel(f.querySelector('script.pk-em-data')), bad = [], n = { layers: [0, 0], boxes: [0, 0], unread: 0 }, seen = e => e.getClientRects().length > 0;
  const many = k => (k.children || []).reduce((c, x) => c + many(x), k.kind === 'layer' || k.kind === 'env' ? 0 : 1), num = e => e ? +(e.textContent.match(/\d+/) || [0])[0] : 0;
  const control = id => { const c = CSS.escape(id); return f.querySelector('[data-fold="' + c + '"]') || f.querySelector('[data-id="' + c + '"] > * > .pk-em-tog'); };
  const read = (holder, li) => { const ul = li.querySelector(':scope > ul, :scope > details > ul'), kids = holder.children || []; if (!kids.length) return;
    if (!ul || ul.children.length !== kids.length) { bad.push(holder.id + ': not the model\'s boxes'); return; }
    const c = control(holder.id), place = holder.kind === 'place', open = place || (c && c.getAttribute('aria-expanded') === 'true'); if (!c && !place) { n.unread++; return; }
    const told = x => !!x && x.getAttribute('aria-expanded') === 'true', mode = (f.querySelector('[data-em="mode"]') || {}).value, sets = ((holder.groupings || {})[mode] || {}).groups || [];
    const grouped = k => { const g = sets.find(x => x.members.includes(k.id)); return !g || told(control(holder.id + '/' + mode + '/' + g.id)); };
    const want = kids.map(k => place ? !k.ground || told(c) : open && grouped(k)), got = [...ul.children].map(seen);
    if (want.join() !== got.join()) bad.push(holder.id + ': ' + got.filter(Boolean).length + ' of ' + got.length + ' printed, not ' + want.filter(Boolean).length);
    const left = kids.reduce((s, k, i) => s + (want[i] ? 0 : many(k)), 0), said = ul.parentNode.querySelector(':scope > .pk-em-lpaper');
    if (num(said) !== left || (said && !seen(said))) bad.push(holder.id + ': says ' + num(said) + ' left out, not ' + left);
    if (!place) n[holder.kind === 'layer' || holder.kind === 'env' ? 'layers' : 'boxes'][open ? 0 : 1]++; kids.forEach((k, i) => { if (want[i]) read(k, ul.children[i]); }); };
  const by = Object.fromEntries([...f.querySelectorAll('.pk-em-lplaces > li')].map(li => [li.getAttribute('data-em-place'), li]));
  M.places.forEach(p => by[p.id] ? read(p, by[p.id]) : bad.push(p.id + ': not listed'));
  const note = f.querySelector('.pk-em-list > .pk-em-lpaper'); if (!note || !seen(note) || note.textContent !== M.text.paperDepth) bad.push('does not say it is not the whole');
  const heads = [...f.querySelectorAll('.pk-em-list > .pk-em-lhead:not(.pk-em-lpaper)')], whole = heads.filter(h => h.textContent === M.text.listHint);
  if (whole.length !== 1 || whole.some(seen) || !heads.filter(h => !whole.includes(h)).every(seen)) bad.push('its heading still says every box is there, or another one is gone');
  return [!bad.length && n.layers[0] + n.layers[1] > 0, bad.slice(0, 4).join('; ') || ['layers', 'boxes'].map(k => k + ': ' + n[k][0] + ' open, ' + n[k][1] + ' shut').join('; ') + '; ' + n.unread + ' not in the drawing now']; }"""
ESTATE_DEPTH = ESTATE_DEPTH.replace("@MODEL@", MODEL)
ESTATE = ESTATE.replace("@MODEL@", MODEL + "\n  " + STEPS)


# A figure that opens filling the window covers the page beneath it. The
# checks of that page need it out of the way, as a reader would put it: by its
# own control, which puts it back for the checks of the figure itself.
FILL_STATE = r"""() => { const f = document.querySelector('figure.pk-estate[data-pk-fill="on"]'); if (!f || innerWidth <= 640) return null;
  const r = f.getBoundingClientRect(), b = f.querySelector('[data-em="fill"]');
  const over = document.elementFromPoint(innerWidth / 2, innerHeight / 2);
  return {filled: f.classList.contains('pk-em-filled'), pressed: !!b && b.getAttribute('aria-pressed') === 'true',
          covers: r.left <= 0.5 && Math.abs(r.width - innerWidth) <= 1 && r.height >= innerHeight - 60 && f.contains(over),
          held: getComputedStyle(document.documentElement).overflowY === 'hidden'}; }"""
FILL_SET = r"""async (on) => { const b = document.querySelector('figure.pk-estate[data-pk-fill="on"] [data-em="fill"]');
  if (b && (b.getAttribute('aria-pressed') === 'true') !== on) b.click();
  scrollTo({top: 0, behavior: 'instant'}); await new Promise(r => setTimeout(r, 200)); }"""


def fill_checks(pg, frame) -> list:
    """Whether a figure that opens filling the window does, and gives the page back; leaves it given back."""
    frame.wait_for_function(ESTATE_READY, timeout=5000)
    was = frame.evaluate(FILL_STATE)
    if not was:
        return []
    frame.evaluate(FILL_SET, False)
    now = frame.evaluate(FILL_STATE)
    return [["a figure that opens filling the window covers it, and its control gives the page back",
             was["filled"] and was["pressed"] and was["covers"] and was["held"]
             and not (now["filled"] or now["pressed"] or now["held"]), f"{was} then {now}"]]


def estate_checks(pg, frame, mode: str) -> list:
    frame.wait_for_function(ESTATE_READY, timeout=5000)
    out = frame.evaluate(ESTATE)
    if not out:
        return []
    if mode == "direct" and (pg.viewport_size or {}).get("width", 1440) > 640:
        lines = frame.evaluate(ESTATE_LINES)
        if lines:
            out.append(["no line of a flow or an integration is painted over a word it crosses", *lines])
        pg.emulate_media(media="print")
        s = frame.evaluate(ESTATE_PRINT)
        pg.emulate_media(media="screen")
        out.append(["on paper the estate map prints as its lists", all(s), str(s)])
        if frame.evaluate(ESTATE_DEPTH_SET):
            frame.evaluate("() => { dispatchEvent(new Event('beforeprint')); }")
            pg.emulate_media(media="print")
            ok, said = frame.evaluate(ESTATE_DEPTH)
            pg.emulate_media(media="screen")
            frame.evaluate("() => { dispatchEvent(new Event('afterprint')); }")
            left = frame.evaluate("() => document.querySelectorAll('.pk-em-lcut, .pk-em-lpaper').length")
            out.append(["a long map prints to the depth the diagram has open, says how many boxes each shut one holds, and is whole again after",
                        ok and not left, said + (f"; {left} marks left after" if left else "")])
    return out


# A page of an estate map's flows drawn as sequences: the drawing replaces the
# lists, each flow draws a column per box on its path and an arrow per step,
# the drawing reads the point in time, and every column and step links to its
# box on the map. Each step reads the page's own model.
SEQUENCE = r"""async () => { const d = document, wait = ms => new Promise(r => setTimeout(r, ms)), out = []; @MODEL@
  const add = (n, ok, det) => out.push([n, !!ok, det || '']);
  const f = d.querySelector('figure.pk-em-seqfig');
  if (!f) return null;
  const M = await pkModel(f.querySelector('script.pk-es-data')), T = M.text || {};
  const app = f.querySelector('.pk-em-app'), list = f.querySelector('.pk-em-list'), canvas = f.querySelector('.pk-es-canvas');
  const seen = e => !!e && e.getClientRects().length > 0 && e.getBoundingClientRect().height > 0;
  const sel = f.querySelector('[data-em="flow"]'), base = f.getAttribute('data-em-map');
  const lives = (n, st) => !n || !n['in'] || n['in'].includes(st);
  const tick = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const pickState = async st => { f.querySelector('[data-em-state="' + CSS.escape(st) + '"]').click(); await tick(); };
  const pick = async id => { sel.value = id; sel.dispatchEvent(new Event('change', {bubbles: true})); await tick(); };
  const level = { unknown: 0, inferred: 1, records: 2, measured: 3 }, order = M.states.map(s => s.id), boxOf = id => M.boxes[id] || { label: id };
  // The point in time a link opens the map at: this one if the flow and the box are both there, else the first at which they are, else the flow's first.
  const opensAt = (fl, st, node) => [st, ...order].find(x => lives(fl, x) && lives(M.boxes[node], x)) || order.find(x => lives(fl, x)) || st;
  if (innerWidth <= 640) {
    const items = f.querySelectorAll('.pk-es-steps ol.pk-em-path > li').length, fl = M.flows.find(x => x.id === sel.value);
    add('on a phone the chosen flow shows as a list of its steps', seen(app) && !seen(canvas) && !seen(list) && fl && items === fl.hops.length,
        items + ' steps listed' + (seen(canvas) ? '; the drawing shows' : ''));
    const wide = []; for (const x of M.flows) { await pickState((x.in || [order[0]])[0]); await pick(x.id); const li = [...f.querySelectorAll('.pk-es-steps ol.pk-em-path > li')];
      if (d.documentElement.scrollWidth > innerWidth + 1 || li.some(e => e.scrollWidth > e.clientWidth + 1)) wide.push(x.id + ' runs off the side');
      pkSteps(x).forEach((s, i) => { const e = li[i] && li[i].querySelector(':scope > .pk-em-d > .pk-em-sent'); if ((e ? e.textContent : '') !== pkSent(s, T) || (e && !seen(e))) wide.push(x.id + ' step ' + s.num); }); }
    add('and each step says what is sent, with nothing wider than the phone', !wide.length, wide.slice(0, 4).join('; ') || M.flows.length + ' flows and integrations');
    add('and no control offers to fill the window, which a phone never does', !seen(f.querySelector('[data-em="fill"]')));
    return out; }
  add('the page of sequences replaces its lists with the drawing', f.classList.contains('pk-es-on') && seen(app) && seen(canvas) && !seen(list));
  if (f.hasAttribute('data-pk-fill')) { const r = f.getBoundingClientRect();
    add('a page of sequences gives them the window', r.left <= 0.5 && Math.abs(r.width - innerWidth) <= 1 && r.height >= innerHeight - 60, Math.round(r.width) + ' x ' + Math.round(r.height)); }
  const recorded = { yes: 0, no: 0 }, opened = M.flows, bad = {}, said = (k, what) => (bad[k] = bad[k] || []).push(what);
  // Everything drawn for the flow now chosen, at the point in time now chosen, against the model.
  const readFlow = (fl, st, steps) => { const who = fl.id + ' at ' + st;
    const cols = [...f.querySelectorAll('.pk-es-col')], ids = cols.map(c => c.getAttribute('data-node')), want = [...new Set(steps.slice().sort((a, b) => a.sort[0] - b.sort[0] || a.sort[1] - b.sort[1] || a.sort[2] - b.sort[2]).map(s => s.hop.node))];
    const gone = !lives(fl, st), off = s => gone || !lives(M.boxes[s.hop.node], st) || !!(s.prev && !lives(M.boxes[s.prev.hop.node], st)), joins = steps.filter(s => s.prev);
    const way = fl.direction === 'both' ? ' ↔ ' : fl.direction === 'unknown' ? ' — ' : ' → ';
    const xs = [...f.querySelectorAll('.pk-es-body > svg line.pk-es-life')].map(l => +l.getAttribute('x1'));
    const paths = [...f.querySelectorAll('.pk-es-body > svg path.pk-em-fl:not(.pk-em-halo)')], msgs = [...f.querySelectorAll('.pk-es-msg')];
    const items = [...f.querySelectorAll('.pk-es-steps ol.pk-em-path > li')], rings = f.querySelectorAll('.pk-es-body > svg .pk-es-pass').length;
    if (cols.length !== want.length || msgs.length !== steps.length || paths.length !== joins.length || rings !== steps.filter(s => s.hop.loose).length) { said('drawn', who); return; }
    if (ids.join('|') !== want.join('|')) said('order', who);
    if (!cols.every((c, i) => Math.abs(parseFloat(c.style.left) + parseFloat(c.style.width) / 2 - xs[i]) <= 1 && c.querySelector('b').textContent === boxOf(ids[i]).label
        && c.classList.contains('pk-es-off') === (gone || !lives(M.boxes[ids[i]], st)) && !!c.querySelector('.pk-em-t-gone') === !lives(M.boxes[ids[i]], st))) said('order', who + ': a column is not over its line, or misnamed');
    paths.forEach((p, i) => { const s = joins[i], q = p.getAttribute('d').match(/-?[\d.]+/g).map(Number);
      const from = xs[ids.indexOf(s.prev.hop.node)], to = xs[ids.indexOf(s.hop.node)], end = q[q.length - 2];
      if (Math.abs(q[0] - from) > (fl.direction === 'both' ? 6 : 1) || Math.abs(end - to) > 6 || !pkHeads(p, fl)) said('joined', who + ' step ' + s.num);
      if (p.classList.contains('pk-es-offline') !== off(s) || (!off(s) && !p.classList.contains(s.hop.ev))) said('styled', who + ' step ' + s.num); });
    // Each step: its number, words and evidence, its detail under its own words and above the next step's.
    const dets = [...f.querySelectorAll('.pk-es-det')];
    steps.forEach((s, i) => { const h = s.hop, words = h.label || boxOf(h.node).label, sent = pkSent(s, T), told = sent + (h.detail || '') + (h.seen ? T.seen + ': ' + h.seen : ''), loose = h.loose ? T.noOrder : '';
      const row = msgs[i].getBoundingClientRect(), next = msgs[i + 1] ? msgs[i + 1].getBoundingClientRect().top : Infinity;
      const under = dets.filter(e => { const t = e.getBoundingClientRect().top; return t >= row.bottom - 1 && t < next; });
      [msgs[i], items[i]].forEach(e => { if (!e) return; const m = e.querySelector('.pk-em-conf');
        if (e.querySelector('.pk-es-n').textContent !== s.num || e.querySelector('.pk-es-ml').textContent !== words) said('words', who + ' step ' + s.num);
        if (e.classList.contains('pk-es-off') !== off(s)) said('styled', who + ' step ' + s.num + (e === items[i] ? ' in the list' : ''));
        if (gone && [e.querySelector('.pk-es-n'), e.querySelector('.pk-es-ml')].some(x => pkContrast(x) < 4.5)) said('styled', who + ' step ' + s.num + ' cannot be read');
        if (m.title !== pkHint(h.prov, h.ev, '', M)) said('meter', who + ' step ' + s.num + ' hints "' + m.title + '"');
        if (!m.classList.contains('pk-em-l' + (level[h.ev] || 0))) said('meter', who + ' step ' + s.num); });
      if (sent) { recorded[h.data ? 'yes' : 'no']++; if (!under.some(e => seen(e.querySelector('.pk-em-sent')) && pkContrast(e.querySelector('.pk-em-sent')) >= 4.5 && e.querySelector('.pk-em-sent').textContent === sent)
          || (items[i] && (items[i].querySelector(':scope > .pk-em-d > .pk-em-sent') || {}).textContent !== sent)) said('sent', who + ' step ' + s.num); }
      else if (under.concat(items[i] ? [...items[i].querySelectorAll(':scope > .pk-em-d')] : []).some(e => e.querySelector('.pk-em-sent'))) said('sent', who + ' step ' + s.num + ', where nothing is');
      if (under.map(e => e.textContent).join('').toLowerCase() !== (loose + told).toLowerCase()) said('detail', who + ' step ' + s.num);
      const prev = s.prev ? s.prev.hop.node : null, here = boxOf(h.node).label, route = prev && prev !== h.node ? boxOf(prev).label + way + here : here;
      if (items[i] && (!items[i].querySelector('.pk-es-route').textContent.startsWith([route, loose].filter(Boolean).join(' · ')) || (told && !items[i].textContent.includes(told)))) said('listed', who + ' step ' + s.num); });
    if (items.length !== steps.length) said('listed', who + ': ' + items.length + ' steps');
    // Every label and detail sits below the one before it: nothing overlaps.
    const rects = [...f.querySelectorAll('.pk-es-msg, .pk-es-det')].map(e => e.getBoundingClientRect());
    if (!rects.every((r, i) => !i || r.top >= rects[i - 1].bottom - 1)) said('clear', who);
    if (![...f.querySelectorAll('.pk-es-msg, .pk-es-det')].every(e => e.scrollWidth <= e.clientWidth + 1)) said('clear', who + ': words run past their step');
    if (base) { const links = [...cols.map((a, i) => [a, ids[i]]), ...msgs.concat(items).map((e, i) => [e.querySelector('a.pk-es-ml'), steps[i % steps.length].hop.node])];
      links.forEach(([a, node]) => { const href = a && a.getAttribute('href');
        if (href !== base + '#s=' + encodeURIComponent(opensAt(fl, st, node)) + '&f=' + encodeURIComponent(fl.id) + '&n=' + encodeURIComponent(node)) said('linked', who + ': ' + href); }); } };
  let drawings = 0;
  for (const fl of opened) {
    // Where it all exists, then at each point in time at which a box on its path does not.
    const whole = order.find(s => lives(fl, s) && fl.hops.every(h => lives(M.boxes[h.node], s))) || (fl.in || [order[0]])[0];
    for (const st of [whole, ...order.filter(s => s !== whole && (!lives(fl, s) || fl.hops.some(h => !lives(M.boxes[h.node], s))))]) {
      await pickState(whole); await pick(fl.id); if (st !== whole) await pickState(st);
      readFlow(fl, st, pkSteps(fl)); drawings++; } }
  const n = opened.length + ' flows and integrations, ' + drawings + ' drawings', tell = (what, k) => add(what, !bad[k], bad[k] ? bad[k].slice(0, 4).join('; ') : n);
  tell('each flow draws a column per box on its path and an arrow per step, or a ring for one in no known order', 'drawn');
  tell('the columns are in the order the path first reaches each box, each named, and marked when not there', 'order');
  tell('each arrow runs from the column of the step before to its own, with a head for each way it goes', 'joined');
  tell('each arrow is drawn by how we know its step, or as not there, and so is its step in the list', 'styled');
  tell("each step has its own number and words", 'words');
  tell("each step's meter shows how we know it, and pointed at names a source of that strength, or none", 'meter');
  add('each arrow says what is sent, or that it is not recorded, in the drawing and in the list', !bad.sent && recorded.yes + recorded.no > 0, bad.sent ? bad.sent.slice(0, 4).join('; ') : recorded.yes + ' say it, ' + recorded.no + ' not recorded');
  tell("each step's detail sits under its own words", 'detail');
  tell('no step\'s words lie over another\'s', 'clear');
  tell("each flow's steps are listed below the drawing, with where each comes from and goes to", 'listed');
  if (base) tell('every column and step links to its box on the map, at a point in time when the flow and the box are there', 'linked');
  { const [ok, told] = pkUndrawn(f, M, seen); add('an integration with no box at an end is listed beside the flows', ok, told); }
  { const wrong = []; for (const s of order) { await pickState(s); await pick((M.flows.find(fl => lives(fl, s)) || M.flows[0]).id);
      const want = M.flows.filter(fl => lives(fl, s) || fl.id === sel.value).map(fl => fl.id).sort().join('|'), got = [...sel.options].map(o => o.value).sort().join('|');
      if (want !== got) wrong.push(s); }
    add('the chooser lists the flows there at the point in time chosen, and no other', !wrong.length, wrong.join(', ') || order.length + ' points in time'); }
  const longest = opened.slice().sort((a, b) => b.hops.length - a.hops.length)[0];
  if (longest) { await pickState((longest.in || [M.states[0].id])[0]); await pick(longest.id);
    // A short window, so even a short flow has steps to scroll past; scroll
    // to the drawing's last step, not past it to the list below.
    const main = f.querySelector('.pk-es-main'), heads = f.querySelector('.pk-es-heads'), was = app.style.height;
    const cv = f.querySelector('.pk-es-canvas');
    app.style.height = '320px'; await wait(150);
    main.scrollTop = cv.offsetTop + cv.offsetHeight - main.clientHeight; await wait(150);
    const top = heads.getBoundingClientRect().top, mt = main.getBoundingClientRect().top, moved = main.scrollTop > 40;
    add('the column heads stay in view as the steps scroll', moved && Math.abs(top - mt) <= 2,
        (moved ? 'scrolled ' + main.scrollTop + 'px; ' : 'did not scroll; ') + Math.round(top - mt) + 'px from the top');
    main.scrollTop = 0; app.style.height = was; await wait(150); }
  const outOf = M.flows.find(fl => fl.in && M.states.some(s => !fl.in.includes(s.id)));
  if (outOf) { const st = M.states.find(s => !outOf.in.includes(s.id)).id;
    await pickState(outOf.in[0]); await pick(outOf.id); await pickState(st);
    const note = f.querySelector('.pk-es-note'), opt = [...sel.options].find(o => o.value === outOf.id);
    add('a flow that does not exist at the point in time chosen is shown as such', sel.value === outOf.id && note && seen(note)
        && f.querySelectorAll('.pk-es-col:not(.pk-es-off), .pk-es-msg:not(.pk-es-off)').length === 0 && opt && opt.textContent.includes(T.notNow), outOf.id + ' at ' + st); }
  const gap = (() => { for (const fl of M.flows) for (const s of M.states) if (lives(fl, s.id)) {
    const off = fl.hops.find(h => !lives(M.boxes[h.node], s.id)); if (off) return [fl, s.id, off.node]; } return null; })();
  if (gap) { await pickState(gap[1]); await pick(gap[0].id);
    const col = f.querySelector('.pk-es-col[data-node="' + CSS.escape(gap[2]) + '"]');
    add('a box on the path that does not exist then is drawn as such', col && col.classList.contains('pk-es-off') && col.textContent.includes(T.notNow), gap[0].id + ' at ' + gap[1] + ': ' + gap[2]); }
  const deep = M.flows.find(fl => fl.hops.some(h => h.sub));
  if (deep) { await pickState((deep.in || [order[0]])[0]); await pick(deep.id);
    const at = deep.hops.findIndex(h => h.sub), drill = f.querySelector('.pk-es-msg [data-drill]');
    drill.focus(); drill.click(); await wait(200);
    const held = d.activeElement; add('the control that opens the steps inside a step keeps the keyboard focus', !!held && held.hasAttribute('data-drill') && held.getAttribute('aria-expanded') === 'true' && !!held.closest('.pk-es-msg'));
    const nums = [...f.querySelectorAll('.pk-es-msg .pk-es-n')].map(e => e.textContent);
    const want = deep.hops.length + deep.hops[at].sub.length;
    add('a step with steps inside keeps its own row and opens to show them', nums.includes(String(at + 1)) && nums.includes((at + 1) + '.1') && nums.length === want, nums.join(' '));
    Object.keys(bad).forEach(k => { delete bad[k]; });
    readFlow(deep, (deep.in || [order[0]])[0], pkSteps(deep, at));
    add('and each step inside is drawn, joined, worded and listed like any other', !Object.keys(bad).length, Object.entries(bad).map(([k, v]) => k + ' ' + v[0]).join('; ') || deep.id);
    const shut = f.querySelector('.pk-es-msg [data-drill][aria-expanded="true"]'); if (shut) { shut.click(); await wait(150); }
    add('and closes again', f.querySelectorAll('.pk-es-msg').length === deep.hops.length); }
  const told = M.flows.find(fl => fl.hops.some(h => h.seen));
  if (told) { await pickState((told.in || [M.states[0].id])[0]); await pick(told.id);
    const i = told.hops.findIndex(h => h.seen), meter = f.querySelectorAll('.pk-es-msg')[i].querySelector('.pk-em-conf');
    meter.click(); await wait(150);
    const said = f.querySelector('.pk-em-pop:not([hidden]) .pk-em-seen');
    add('how a step was seen opens from its evidence meter', said && said.textContent === told.hops[i].seen, said ? said.textContent : 'not shown');
    meter.click(); await wait(100); }
  { const all = M.flows.flatMap(fl => fl.hops.map((h, i) => [fl, h, i])).filter(([, h]) => h.prov && h.prov.length), odd = h => new Set([h.ev, ...h.prov.map(id => (M.provenance[id] || {}).ev)]).size > 1;
    const read = [...all.filter(([, h]) => odd(h)).slice(0, 4), ...all.filter(([, h]) => !odd(h)).slice(0, 1)], lost = [];
    for (const [fl, h, i] of read) { await pickState((fl.in || [order[0]])[0]); await pick(fl.id); const m = f.querySelectorAll('.pk-es-msg')[i].querySelector('.pk-em-conf'); m.click(); await wait(100);
      const no = pkCited(f, h.prov, h.ev, M); if (no) lost.push(fl.id + ' step ' + (i + 1) + ': ' + no); m.click(); await wait(60); }
    if (read.length) add("a step's evidence meter lists each source with its own strength where they differ", !lost.length, lost.join('; ') || read.map(([fl, , i]) => fl.id + ' step ' + (i + 1)).join(', ')); }
  if (location.protocol === 'file:') add('the point in time and flow are kept in the address', /(^|&)f=/.test(location.hash.slice(1)) && /(^|&)s=/.test(location.hash.slice(1)), location.hash);
  return out; }"""
SEQUENCE_PRINT = r"""() => { const f = document.querySelector('figure.pk-em-seqfig'); if (!f) return null;
  const seen = e => !!e && e.getClientRects().length > 0 && e.getBoundingClientRect().height > 0;
  const when = (f.querySelector('.pk-em-step[aria-pressed="true"]') || {}).title || '', said = f.querySelector('.pk-es-when'), rows = [...f.querySelectorAll('.pk-es-steps li')];
  const gone = at => [...f.querySelectorAll(at)].map(e => [e.textContent, seen(e)]), same = (a, b) => a.map(x => x[0]).join('|') === b.map(x => x[0]).join('|');
  return [seen(f.querySelector('.pk-es-steps ol.pk-em-path')), seen(f.querySelector('.pk-es-title')),
          !seen(f.querySelector('.pk-es-canvas')), !seen(f.querySelector('.pk-em-ctl')), seen(said) && said.textContent.includes(when),
          rows.length > 0 && rows.every(li => { const e = li.querySelector(':scope > .pk-es-ev'); return seen(e) && e.textContent === li.querySelector(':scope > .pk-em-conf').getAttribute('aria-label'); }),
          rows.slice(1).every(li => seen(li.querySelector(':scope > .pk-em-d > .pk-em-sent')) && li.scrollWidth <= li.clientWidth + 1),
          same(gone('.pk-em-ctl .pk-em-undrawn li'), gone('.pk-es-undrawn li').filter(x => x[1])) && gone('.pk-es-undrawn li').every(x => x[1])]; }"""
SEQUENCE_OPEN = r"""async () => { const f = document.querySelector('figure.pk-em-seqfig'); if (!f) return null; @MODEL@
  const M = await pkModel(f.querySelector('script.pk-es-data'));
  const fl = M.flows.filter(x => x.in && x.in.length && x.in[0] !== M.states[0].id)[0] || M.flows[0];
  const st = (fl.in || M.states.map(s => s.id)).slice(-1)[0];
  const node = fl.hops[fl.hops.length - 1].node;
  return {flow: fl.id, state: st, node: node, label: (M.boxes[node] || {}).label || '', map: f.getAttribute('data-em-map')}; }"""
SEQUENCE_READ = r"""() => { const f = document.querySelector('figure.pk-em-seqfig');
  return {flow: f.querySelector('[data-em="flow"]').value, state: (f.querySelector('[data-em-state][aria-pressed="true"]') || {}).getAttribute('data-em-state'),
          title: f.querySelector('.pk-es-title').textContent}; }"""
MAP_READ = r"""() => { const f = document.querySelector('figure.pk-estate:not(.pk-em-seqfig)'); if (!f) return null;
  const sel = f.querySelector('[data-em="flow"]'), link = f.querySelector('.pk-em-ctl .pk-em-seqlink');
  return {flow: sel && sel.value, pane: (f.querySelector('.pk-em-panel:not([hidden]) .pk-em-ph') || {}).textContent || '',
          hops: f.querySelectorAll('.pk-em-hop').length, link: link && !link.hidden ? link.getAttribute('href') : null}; }"""


SEQUENCE = SEQUENCE.replace("@MODEL@", MODEL + "\n  " + STEPS)
SEQUENCE_OPEN = SEQUENCE_OPEN.replace("@MODEL@", MODEL)


def sequence_checks(pg, frame, mode: str) -> list:
    frame.wait_for_function(ESTATE_READY, timeout=5000)
    out = frame.evaluate(SEQUENCE)
    if not out:
        return []
    if mode != "direct" or (pg.viewport_size or {}).get("width", 1440) <= 640:
        return out
    pg.emulate_media(media="print")
    s = frame.evaluate(SEQUENCE_PRINT)
    pg.emulate_media(media="screen")
    out.append(["on paper the chosen flow prints as its title, the point in time, and its steps with what is sent and how we know each, then what is not drawn", all(s), str(s)])
    # The address opens at what it names; a step's link opens the map there.
    want = frame.evaluate(SEQUENCE_OPEN)
    here = pg.url.split("#")[0]
    pg.goto(f"{here}#s={want['state']}&f={want['flow']}")
    pg.reload()
    pg.wait_for_timeout(600)
    pg.wait_for_function(ESTATE_READY, timeout=5000)
    got = frame.evaluate(SEQUENCE_READ)
    out.append(["the page opens at the point in time and flow its address names",
                got["flow"] == want["flow"] and got["state"] == want["state"], f"{got['flow']} at {got['state']}"])
    if want["map"] and Path(unquote(urlparse(here).path)).with_name(want["map"]).exists():
        col = f".pk-es-col[data-node=\"{want['node']}\"]"
        try:
            pg.click(col, timeout=5000)
        except Exception as e:
            out.append(["a column opens the map at its box, with the flow drawn and its path marked", False,
                        f"no column for {want['node']} to select: {str(e).splitlines()[0]}"])
            return out
        pg.wait_for_load_state()
        pg.wait_for_timeout(1500)
        pg.wait_for_function(ESTATE_READY, timeout=5000)
        m = pg.evaluate(MAP_READ) or {}
        label = m.get("pane", "")
        out.append(["a column opens the map at its box, with the flow drawn and its path marked",
                    m.get("flow") == want["flow"] and label == want["label"] and m.get("hops", 0) > 0,
                    f"{m.get('flow')}; box {label!r}; {m.get('hops')} boxes marked"])
        kept = pg.evaluate("location.hash")
        out.append(["and the map's own address keeps the box, so a reload or a shared address opens it",
                    "n=" + quote(want["node"], safe="") in kept and "f=" in kept, kept])
        out.append(["and the map links that flow back to its sequence",
                    bool(m.get("link")) and f"f={want['flow']}".replace(":", "%3A") in m["link"], str(m.get("link"))])
        pg.go_back()
        pg.wait_for_timeout(400)
    return out


# An address can name anything. One that names what every script object has
# (constructor, __proto__) must open the figure as if it named nothing.
ESTATE_PLAIN = r"""() => { const f = document.querySelector('figure.pk-estate'); if (!f || innerWidth <= 640) return null;
  const panel = f.querySelector('.pk-em-panel'), title = f.querySelector('.pk-es-title');
  return f.classList.contains('pk-em-seqfig') ? !!title && title.textContent.length > 0
    : !!f.querySelector('.pk-em-place, .pk-em-cell') && panel.hidden && !f.querySelector('.pk-em-flowing'); }"""


def estate_address_checks(browser, page_path: Path, width: int, height: int) -> list:
    bad, read = [], 0
    for view in ("n=constructor", "n=__proto__", "f=constructor", "f=__proto__", "s=toString&f=toString&n=toString"):
        ctx = browser.new_context(viewport={"width": width, "height": height})
        pg = ctx.new_page()
        errors: list[str] = []
        pg.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
        try:
            pg.goto(f"{page_path.resolve().as_uri()}#{view}")
            pg.wait_for_function(ESTATE_READY, timeout=5000)
            pg.wait_for_timeout(120)
            got = pg.evaluate(ESTATE_PLAIN)
        finally:
            ctx.close()
        if got is None:
            return []
        read += 1
        if errors or not got:
            bad.append(f"{view}: {errors[0][:80] if errors else 'something opened'}")
    return [["an address naming what is not in the model opens the figure as it is", not bad, "; ".join(bad) or f"{read} addresses"],
            *estate_go_checks(browser, page_path)]


# Following a link to a box shows its name, even when the box is wider or
# taller than the room left for the map: read in a small window, on the boxes
# that take most room, through the same links a detail panel holds.
ESTATE_GO = r"""async () => { const f = document.querySelector('figure.pk-estate.pk-em-on:not(.pk-em-seqfig)'); if (!f) return null;
  const wait = ms => new Promise(r => setTimeout(r, ms)), app = f.querySelector('.pk-em-app'), main = f.querySelector('.pk-em-main');
  f.querySelector('[data-em="openall"]').click(); await wait(200);
  const all = [...main.querySelectorAll('.pk-em-node[data-id]')].map(e => ({id: e.dataset.id, r: e.getBoundingClientRect()}));
  const top = k => all.slice().sort((a, b) => b.r[k] - a.r[k]).slice(0, 5).map(x => x.id), out = {read: 0, big: 0, bad: []};
  const go = document.createElement('button'); app.appendChild(go);
  for (const id of new Set(top('width').concat(top('height')))) {
    main.scrollTo(0, 0); go.setAttribute('data-go', id); go.click(); await wait(120);
    const box = [...main.querySelectorAll('[data-id]')].find(e => e.dataset.id === id), name = box.querySelector('.pk-em-t');
    const n = name.getBoundingClientRect(), m = main.getBoundingClientRect(), b = box.getBoundingClientRect();
    const left = main.querySelector('.pk-em-rowlab').getBoundingClientRect().right, over = main.querySelector('.pk-em-state').getBoundingClientRect().bottom;
    out.read++; if (b.width > m.right - left || b.height > m.bottom - over) out.big++;
    if (n.left < left || n.top < over || n.left + 20 > m.right || n.top + 10 > m.bottom) out.bad.push(id);
  }
  go.remove(); return out; }"""


def estate_go_checks(browser, page_path: Path) -> list:
    ctx = browser.new_context(viewport={"width": 1100, "height": 560})
    pg = ctx.new_page()
    try:
        pg.goto(page_path.resolve().as_uri())
        pg.wait_for_function(ESTATE_READY, timeout=5000)
        got = pg.evaluate(ESTATE_GO)
    finally:
        ctx.close()
    if not got or not got["read"]:
        return []
    return [["a link to a box shows its name, however large the box", not got["bad"],
             f"{got['read']} boxes, {got['big']} larger than the room; name out of sight: {', '.join(got['bad']) or 'none'}"]]


# A browser that cannot open the model (no DecompressionStream) keeps every
# estate figure's lists, which hold every box and flow, and says why above them.
ESTATE_FALLBACK = r"""() => { const figs = [...document.querySelectorAll('figure.pk-estate')]; if (!figs.length) return null;
  const seen = e => !!e && e.getClientRects().length > 0 && e.getBoundingClientRect().height > 0;
  return figs.map(f => { const note = f.querySelector(':scope > .pk-em-fail');
    return {failed: f.classList.contains('pk-em-failed'), busy: f.hasAttribute('aria-busy'), app: !!f.querySelector('.pk-em-app'),
            lists: seen(f.querySelector(':scope > .pk-em-list')), note: !!note && seen(note) && note.textContent === f.getAttribute('data-em-fail')}; }); }"""


def estate_fallback_checks(browser, page_path: Path, width: int, height: int) -> list:
    ctx = browser.new_context(viewport={"width": width, "height": height})
    ctx.add_init_script("delete window.DecompressionStream;")
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(page_path.resolve().as_uri())
    try:
        pg.wait_for_function(ESTATE_READY, timeout=5000)
        figs = pg.evaluate(ESTATE_FALLBACK)
    finally:
        ctx.close()
    if not figs:
        return []
    ok = all(f["failed"] and not f["busy"] and not f["app"] and f["lists"] and f["note"] for f in figs)
    return [["without DecompressionStream every estate figure keeps its lists and says why", ok and not errors,
             (errors[0][:120] if errors else "") or str(figs)[:160]]]


# The title block, one part at a time: whole with the first part, the title
# alone past it, whole again with every part shown and on paper; its words
# are still found, and finding them shows the first part.
HERO_STATE = r"""async (k) => { const d = document, wait = ms => new Promise(r => setTimeout(r, ms));
  const hero = d.querySelector('.pk-hero'), parts = [...d.querySelectorAll('.pk-part')];
  if (!hero || parts.length < 2 || hero.closest('.pk-part')) return null;
  const links = [...d.querySelectorAll('.pk-panel .pk-a1')];
  if (k === 'all') { const b = d.querySelector('.pk-allbtn'); if (!d.documentElement.classList.contains('pk-all')) b.click(); }
  else if (k !== null) links[k].click();
  await wait(300);
  const away = [...hero.querySelectorAll('.pk-heroaway')].concat(hero.classList.contains('pk-heroaway') ? [hero] : []);
  const seen = e => e.getClientRects().length > 0 && e.getBoundingClientRect().height > 0;
  const h1 = hero.querySelector('h1');
  return {away: away.length, shown: away.filter(seen).length, h1: !!h1 && seen(h1), h1s: d.querySelectorAll('h1').length,
          height: Math.round(hero.getBoundingClientRect().height)}; }"""
HERO_SEARCH = r"""async () => { const d = document, wait = ms => new Promise(r => setTimeout(r, ms));
  const q = d.querySelector('.pk-panel input[type=search]'), away = d.querySelector('.pk-hero .pk-heroaway');
  const parts = [...d.querySelectorAll('.pk-part')];
  const para = away && [...away.querySelectorAll('*')].concat([away]).find(x => /[a-z]{6,}/i.test(x.textContent));
  if (!q || !para) return null;
  const word = para.textContent.match(/[a-z]{6,}/i)[0];
  q.value = word; q.dispatchEvent(new Event('input', {bubbles: true})); await wait(400);
  const hit = [...d.querySelectorAll('.pk-panel .pk-rlist a')].find(a => {
    const t = d.getElementById((a.getAttribute('href') || a.getAttribute('data-pk-href') || '').slice(1)); return t && t.closest('.pk-hero'); });
  if (hit) { hit.click(); await wait(500); }
  const ok = !!hit && !parts[0].hidden && away.getBoundingClientRect().height > 0;
  q.value = ''; q.dispatchEvent(new Event('input', {bubbles: true})); await wait(150);
  return [word, ok]; }"""


def hero_checks(pg, frame, mode: str) -> list:
    out: list = []
    first = frame.evaluate(HERO_STATE, 0)
    if not first or not first["away"]:
        return out
    later = frame.evaluate(HERO_STATE, 1)
    out.append(["the title block shows whole with the first part only",
                first["shown"] == first["away"] and later["shown"] == 0 and later["h1"] and later["h1s"] == 1
                and later["height"] < first["height"],
                f"{first['height']}px with part 1, {later['height']}px with part 2; "
                f"{later['shown']} of {later['away']} other pieces shown there"])
    found = frame.evaluate(HERO_SEARCH)
    if found:
        out.append(["search reaches the title block from a later part and shows the first part", found[1], repr(found[0])])
    frame.evaluate(HERO_STATE, 1)
    pg.emulate_media(media="print")
    printed = frame.evaluate(HERO_STATE, None)
    pg.emulate_media(media="screen")
    every = frame.evaluate(HERO_STATE, "all")
    frame.evaluate("() => { const b = document.querySelector('.pk-allbtn'); if (document.documentElement.classList.contains('pk-all')) b.click(); }")
    frame.evaluate(HERO_STATE, 0)
    out.append(["the title block shows whole with every part, and on paper",
                every["shown"] == every["away"] and printed["shown"] == printed["away"],
                f"every part: {every['shown']} of {every['away']}; paper: {printed['shown']} of {printed['away']}"])
    return out


# Showing items by level: a container's buttons show the items carrying a
# level, say so, and a search, link or the find shortcut reaching an item not
# shown, or paper, shows them all again.
LEVEL_PICK = r"""async () => { const d = document, wait = ms => new Promise(r => setTimeout(r, ms));
  const bar = [...d.querySelectorAll('.pk-levelbar')].find(b => !b.closest('details:not([open])'));
  if (!bar) return null;
  const part = bar.closest('.pk-part');
  if (part && part.hidden) { const a = [...d.querySelectorAll('.pk-panel .pk-a1')].find(l => (l.getAttribute('href') || l.getAttribute('data-pk-href')) === '#' + part.id); if (a) { a.click(); await wait(300); } }
  d.querySelectorAll('[data-probe-level]').forEach(x => x.removeAttribute('data-probe-level'));
  [...bar.querySelectorAll('button')].forEach((b, i) => b.setAttribute('data-probe-level', i));
  bar.scrollIntoView({block: 'start', behavior: 'instant'}); await wait(150);
  return bar.querySelectorAll('button').length; }"""
LEVEL_STATE = r"""() => { const d = document, bar = d.querySelector('[data-probe-level]').closest('.pk-levelbar');
  const btns = [...bar.querySelectorAll('button')], key = (btns.find(b => b.getAttribute('aria-pressed') === 'true') || {}).dataset;
  const box = d.getElementById(btns[0].getAttribute('aria-controls'));
  const items = [...box.querySelectorAll('[data-pk-levels]')].filter(n => n.parentElement.closest('[data-pk-filter]') === box);
  // A row a long table holds back behind its first rows counts as shown: the level did not hide it.
  const seen = e => (e.getClientRects().length > 0 && e.getBoundingClientRect().height > 0)
    || (!e.classList.contains('pk-lvl-out') && e.matches('table.pk-collapsed tr.pk-more'));
  const k = key ? key.pkLevel : null;
  const want = items.filter(n => !k || n.dataset.pkLevels.toLowerCase().split(/[\s,]+/).includes(k));
  return {key: k, pressed: btns.filter(b => b.getAttribute('aria-pressed') === 'true').length,
          shown: items.filter(seen).length, want: want.length, right: items.every(n => seen(n) === want.includes(n)),
          total: items.length, count: bar.querySelector('.pk-levelcount').textContent,
          live: bar.querySelector('.pk-levelcount').getAttribute('aria-live'), focus: btns.indexOf(d.activeElement)}; }"""
LEVEL_HIDDEN = r"""() => { const d = document, bar = d.querySelector('[data-probe-level]').closest('.pk-levelbar');
  const box = d.getElementById(bar.querySelector('button').getAttribute('aria-controls'));
  // Words from one element with no children, so two elements' words never run together.
  const leaf = n => [n, ...n.querySelectorAll('*')].filter(x => !x.children.length && /[a-z]{6,}/i.test(x.textContent));
  const out = [...box.querySelectorAll('.pk-lvl-out')].find(n => leaf(n).length);
  if (!out) return null;
  const words = leaf(out).flatMap(x => x.textContent.match(/[a-z]{6,}/gi)), all = d.body.textContent;
  // a word the hidden item holds that is rare on the page, so the search lands on it
  const word = words.sort((a, b) => all.split(a).length - all.split(b).length)[0];
  out.setAttribute('data-probe-out', '1');
  return word; }"""
LEVEL_SEARCH = r"""async (word) => { const d = document, wait = ms => new Promise(r => setTimeout(r, ms));
  const q = d.querySelector('.pk-panel input[type=search]'), out = d.querySelector('[data-probe-out]');
  if (!q) return null;
  q.value = word; q.dispatchEvent(new Event('input', {bubbles: true})); await wait(400);
  const hit = [...d.querySelectorAll('.pk-panel .pk-rlist a')].find(a => {
    const t = d.getElementById((a.getAttribute('href') || a.getAttribute('data-pk-href') || '').slice(1)); return t && out.contains(t); });
  if (hit) { hit.click(); await wait(500); }
  const ok = !!hit && out.getBoundingClientRect().height > 0;
  q.value = ''; q.dispatchEvent(new Event('input', {bubbles: true})); await wait(150);
  out.removeAttribute('data-probe-out');
  return ok; }"""


def level_checks(pg, frame, mode: str) -> list:
    out: list = []
    n = frame.evaluate(LEVEL_PICK)
    if not n or n < 2:
        return out
    s0 = frame.evaluate(LEVEL_STATE)
    frame.locator('[data-probe-level="1"]').click()
    pg.wait_for_timeout(250)
    s1 = frame.evaluate(LEVEL_STATE)
    out.append(["a level shows only its items and says how many",
                s0["key"] == "" and s0["shown"] == s0["total"] and s0["right"] and s1["key"] and s1["pressed"] == 1 and s1["right"]
                and s1["shown"] == s1["want"] < s1["total"] and s1["count"] == f"{s1['shown']} of {s1['total']} shown"
                and s1["live"] == "polite",
                f"{s1['key']}: {s1['shown']} of {s1['total']} shown; count says {s1['count']!r}"])
    # WebKit neither focuses a button on a click nor tabs to one by default
    # (Safari's own setting), so the focus is put on the next button directly.
    frame.locator('[data-probe-level="2"]').focus()
    pg.keyboard.press("Space")
    pg.wait_for_timeout(250)
    s2 = frame.evaluate(LEVEL_STATE)
    out.append(["a level is picked from the keyboard",
                s2["focus"] == 2 and s2["key"] and s2["key"] != s1["key"] and s2["right"] and s2["pressed"] == 1,
                f"focus on button {s2['focus'] + 1}, showing {s2['key']}"])
    word = frame.evaluate(LEVEL_HIDDEN)
    if word:
        ok = frame.evaluate(LEVEL_SEARCH, word)
        if ok is not None:
            s3 = frame.evaluate(LEVEL_STATE)
            out.append(["search reaches an item not shown and shows every level", ok and s3["key"] == "" and s3["right"],
                        repr(word)])
    frame.evaluate(LEVEL_PICK)
    frame.locator('[data-probe-level="1"]').click()
    pg.wait_for_timeout(200)
    pg.keyboard.press("Control+f")
    pg.wait_for_timeout(250)
    s4 = frame.evaluate(LEVEL_STATE)
    out.append(["the find shortcut shows every level", s4["key"] == "" and s4["shown"] == s4["total"],
                f"{s4['shown']} of {s4['total']} shown"])
    frame.locator('[data-probe-level="1"]').click()
    pg.wait_for_timeout(200)
    pg.emulate_media(media="print")
    s5 = frame.evaluate(LEVEL_STATE)
    pg.emulate_media(media="screen")
    frame.locator('[data-probe-level="0"]').click()
    out.append(["paper shows every item whatever level is picked", s5["key"] and s5["shown"] == s5["total"],
                f"{s5['shown']} of {s5['total']} printed with {s5['key']} picked"])
    return out


# Charts of counts: what is drawn can be seen, in proportion and in light and
# dark; and a table to filter shows the rows that hold what was chosen, read here
# from its words and not from what the script reads.
COUNT_FILLS = r"""async () => { const d = document, wait = ms => new Promise(r => setTimeout(r, ms));
  const shut = e => e.closest('details:not([open]), .pk-part[hidden], .pk-tab[hidden]'), was = d.documentElement.getAttribute('data-theme'), out = [];
  const fills = [...d.querySelectorAll('.pk-ch-fill')].filter(e => !shut(e));
  if (!fills.length) return null;
  for (const theme of ['light', 'dark']) {
    d.documentElement.setAttribute('data-theme', theme); await wait(60);
    for (const f of fills) { const r = f.getBoundingClientRect(), s = getComputedStyle(f);
      if (r.width < 3.9 || r.height < 3.9 || s.backgroundColor === 'rgba(0, 0, 0, 0)' || s.outlineStyle !== 'solid')
        out.push(theme + ': ' + f.className + ' ' + r.width.toFixed(1) + ' by ' + r.height.toFixed(1) + ' ' + s.backgroundColor); } }
  if (was) d.documentElement.setAttribute('data-theme', was); else d.documentElement.removeAttribute('data-theme');
  for (const bar of [...d.querySelectorAll('.pk-ch-bar')].filter(b => !shut(b))) {
    // The room left by the gaps and by the parts held at their least width, shared in proportion, to the pixel.
    const segs = [...bar.children].map(s => ({s, n: parseFloat(s.style.flexGrow), w: s.getBoundingClientRect().width, least: false}));
    const wide = bar.getBoundingClientRect().width - parseFloat(getComputedStyle(bar).columnGap) * (segs.length - 1);
    let each = 0, more = true;
    while (more) { const free = segs.filter(x => !x.least); more = false;
      each = (wide - 4 * (segs.length - free.length)) / free.reduce((n, x) => n + x.n, 0);
      free.forEach(x => { if (x.n * each < 4) x.least = more = true; }); }
    segs.forEach(x => { const want = x.least ? 4 : x.n * each, b = x.s.querySelector('b');
      if (Math.abs(x.w - want) > 1) out.push('a part ' + x.w.toFixed(1) + ' wide where its count makes it ' + want.toFixed(1));
      if (b && b.getBoundingClientRect().width > x.w) out.push('the number ' + b.textContent + ' is wider than its part');
      if (b && !b.getClientRects().length && x.w > 60) out.push('no number on a part ' + x.w.toFixed(0) + ' wide'); }); }
  for (const len of [...d.querySelectorAll('.pk-ch-len')].filter(e => !shut(e))) {
    const w = len.getBoundingClientRect().width, want = Math.max(4, len.parentElement.getBoundingClientRect().width * parseFloat(len.style.width) / 100);
    if (Math.abs(w - want) > 1) out.push('a bar ' + w.toFixed(1) + ' long where its count makes it ' + want.toFixed(1)); }
  // Only a table's own box may scroll sideways, never the page under it.
  for (const f of [...d.querySelectorAll('.pk-ch, .pk-ft')].filter(f => !shut(f)))
    if (f.scrollWidth > f.clientWidth + 1) out.push('a figure ' + f.scrollWidth + ' wide in a space of ' + f.clientWidth);
  for (const p of [...d.querySelectorAll('.pk-ch-pair')].filter(p => !shut(p)))
    if (p.scrollWidth > p.clientWidth + 1) out.push('the count ' + p.textContent + ' runs out of its column');
  return {n: fills.length, out}; }"""
FT_PICK = r"""async () => { const d = document, box = [...d.querySelectorAll('.pk-ft')].find(b => b.querySelector('.pk-ft-bar') && !b.closest('details:not([open])'));
  d.querySelectorAll('[data-probe-ft]').forEach(x => x.removeAttribute('data-probe-ft'));
  if (!box) return null;
  const go = [...d.querySelectorAll('.pk-ch-pick')].find(a => (a.getAttribute('href') || a.getAttribute('data-pk-href')) === '#' + box.id && a.closest('td'));
  if (box.closest('.pk-part[hidden]')) { const a = [...d.querySelectorAll('.pk-panel .pk-a1')].find(l => (l.getAttribute('href') || l.getAttribute('data-pk-href')) === '#' + box.closest('.pk-part').id); if (a) a.click(); }
  await new Promise(r => setTimeout(r, 300));
  box.setAttribute('data-probe-ft', 'box'); if (go) go.setAttribute('data-probe-ft', 'go');
  const heads = [...box.querySelectorAll('thead th')], num = heads.findIndex(h => h.classList.contains('num'));
  if (num >= 0) heads[num].querySelector('button').setAttribute('data-probe-ft', 'sort');
  const sel = box.querySelector('select'), name = sel && sel.closest('label').querySelector('span').textContent;
  const col = heads.findIndex(h => h.querySelector('.pk-sortbtn').firstChild.textContent === name);
  return {rows: box.querySelectorAll('tbody tr').length, col, num, go: go ? Number(go.textContent.replace(/,/g, '')) : -1,
          value: sel ? sel.options[1].textContent.replace(/ \([\d,]+\)$/, '') : '', word: box.querySelector('tbody tr:last-child td').textContent}; }"""
FT_STATE = r"""(want) => { const box = document.querySelector('[data-probe-ft="box"]'), rows = [...box.querySelectorAll('tbody tr')];
  const on = r => r.getClientRects().length > 0, shown = rows.filter(on), text = (r, i) => { const c = r.cells[i]; return c ? c.textContent.trim() : ''; };
  const has = r => want.col < 0 ? true : text(r, want.col).split('; ').includes(want.value);
  return {shown: shown.length, all: rows.length, right: rows.every(r => on(r) === has(r)), count: box.querySelector('.pk-ft-count').textContent,
          bar: box.querySelector('.pk-ft-bar').getClientRects().length > 0, first: rows.map(r => text(r, 0)).join('|'),
          nums: want.num < 0 ? [] : rows.map(r => { const c = r.cells[want.num]; return c.querySelector('.pk-ft-unk, .pk-ft-blank') ? null : Number(c.textContent.replace(/,/g, '')); }),
          sort: want.num < 0 ? '' : box.querySelectorAll('thead th')[want.num].getAttribute('aria-sort'),
          top: box.getBoundingClientRect().top}; }"""
FT_SEARCH = r"""async () => { const d = document, wait = ms => new Promise(r => setTimeout(r, ms)), q = d.querySelector('.pk-panel input[type=search]');
  const row = d.querySelector('[data-probe-ft="box"] tbody tr.pk-filtered');
  if (!q || !row) return null;
  q.value = row.cells[0].textContent; q.dispatchEvent(new Event('input', {bubbles: true})); await wait(400);
  const hit = [...d.querySelectorAll('.pk-panel .pk-rlist a')].find(a => { const t = d.getElementById((a.getAttribute('href') || a.getAttribute('data-pk-href') || '').slice(1)); return t && row.contains(t); });
  if (hit) { hit.click(); await wait(500); }
  const ok = !!hit && row.getBoundingClientRect().height > 0;
  q.value = ''; q.dispatchEvent(new Event('input', {bubbles: true})); await wait(150);
  return ok; }"""


def count_checks(pg, frame, mode: str) -> list:
    out: list = []
    drawn = frame.evaluate(COUNT_FILLS)
    if drawn:
        out.append(["every part drawn can be seen, in proportion and inside the page, light and dark", not drawn["out"], "; ".join(drawn["out"][:3]) or f"{drawn['n']} drawn"])
    got = frame.evaluate(FT_PICK)
    if not got:
        return out
    anyone = {"col": -1, "value": "", "num": got["num"]}

    def state(want: dict = anyone) -> dict:
        pg.wait_for_timeout(250)
        return frame.evaluate(FT_STATE, want)

    box = frame.locator('[data-probe-ft="box"]')
    clear = box.locator(".pk-ft-bar button")
    s = state()
    out.append(["a table to filter opens with every row", s["shown"] == s["all"] == got["rows"] and s["bar"] and str(s["all"]) in s["count"], s["count"]])
    if got["col"] >= 0:
        box.locator("select").first.select_option(index=1)
        s = state({**anyone, "col": got["col"], "value": got["value"]})
        out.append(["choosing a value shows exactly the rows that hold it", s["right"] and 0 < s["shown"] < s["all"] and f"{s['shown']} of {s['all']}" in s["count"],
                    f"{got['value']!r}: {s['shown']} of {s['all']}; says {s['count']!r}"])
        found = frame.evaluate(FT_SEARCH)
        if found is not None:
            s = state()
            out.append(["search reaches a row not shown and clears the filters", found and s["shown"] == s["all"], f"{s['shown']} of {s['all']} shown"])
        box.locator("select").first.select_option(index=1)
        pg.emulate_media(media="print")
        s = state()
        pg.emulate_media(media="screen")
        out.append(["paper shows every row whatever is chosen, and no controls", s["shown"] == s["all"] and not s["bar"], f"{s['shown']} of {s['all']} printed"])
        pg.keyboard.press("Control+f")
        s = state()
        out.append(["the find shortcut clears the filters", s["shown"] == s["all"], f"{s['shown']} of {s['all']} shown"])
    field = box.locator(".pk-ft-bar input")
    field.fill(got["word"].upper())
    s = state()
    out.append(["words narrow the table whatever their capitals", 0 < s["shown"] < s["all"], f"{got['word']!r}: {s['shown']} of {s['all']}"])
    clear.click()
    s = state()
    out.append(["one button clears the filters", s["shown"] == s["all"] and field.input_value() == "", s["count"]])
    if got["num"] >= 0:
        before = s["first"]
        seen = []
        for _ in range(3):
            # In the table: a heading pinned to the top of the screen is a copy, marks and all.
            frame.locator('[data-probe-ft="box"] [data-probe-ft="sort"]').click()
            seen.append(state())
        up, down, back = seen
        known = [n for n in up["nums"] if n is not None]
        ok = (up["nums"] == sorted(known) + [None] * (len(up["nums"]) - len(known)) and up["sort"] == "ascending"
              and down["nums"] == sorted(known, reverse=True) + [None] * (len(up["nums"]) - len(known)) and down["sort"] == "descending"
              and back["first"] == before and back["sort"] == "none")
        out.append(["numbers sort up, down and back, and unknown stays last", ok, f"{up['nums']}, {down['nums']}"[:160]])
    if got["go"] >= 0:
        go = frame.locator('[data-probe-ft="go"]')
        go.click()
        s = state()
        pg.wait_for_timeout(400)
        s = state()
        tall = pg.viewport_size["height"]
        out.append(["a count in a crosstab shows that many rows and lands on them", s["shown"] == got["go"] and -5 <= s["top"] < tall,
                    f"{got['go']} said, {s['shown']} shown, table at {s['top']:.0f} of {tall}"])
        clear.click()
        go.focus()
        pg.keyboard.press("Enter")
        s = state()
        out.append(["a count is followed from the keyboard", s["shown"] == got["go"], f"{s['shown']} shown"])
        clear.click()
    return out


# Flow diagrams and boxes in bands: every word inside the drawing and clear of its
# neighbours, at its full size, in light and dark; and a selection that lists the
# flows the drawing itself has, by real clicks and keys.
DIAGRAMS = r"""async () => { const d = document, out = [], was = d.documentElement.getAttribute('data-theme'), wait = ms => new Promise(r => setTimeout(r, ms));
  const figs = [...d.querySelectorAll('.pk-ch-flow, .pk-ch-boxes')].filter(f => !f.closest('details:not([open]), .pk-part[hidden], .pk-tab[hidden]'));
  if (!figs.length) return null;
  const over = (a, b, by) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > by && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > by;
  for (const f of figs) { const svg = f.querySelector('svg'), all = svg.getBoundingClientRect(), box = svg.viewBox.baseVal;
    if (f.scrollWidth > f.clientWidth + 1) out.push('the page would scroll sideways: ' + f.scrollWidth + ' in ' + f.clientWidth);
    if (all.width / box.width < .999) out.push('drawn at ' + (all.width / box.width).toFixed(2) + ' of its size');
    const wide = svg.parentNode.scrollWidth > svg.parentNode.clientWidth + 1, told = f.querySelector('.pk-dg-wide').getClientRects().length > 0;
    if (wide && !told) out.push('nothing says the drawing is wider than the screen');
    const words = [...svg.querySelectorAll('text')].map(t => ({t, r: t.getBoundingClientRect()}));
    words.forEach(w => { if (w.r.left < all.left - .5 || w.r.right > all.right + .5 || w.r.top < all.top - .5 || w.r.bottom > all.bottom + .5) out.push('outside the drawing: ' + w.t.textContent); });
    words.forEach((a, i) => words.slice(i + 1).forEach(b => { if (over(a.r, b.r, 3)) out.push('"' + a.t.textContent + '" lies over "' + b.t.textContent + '"'); }));
    for (const b of svg.querySelectorAll('.pk-bx-box')) { const r = b.getBoundingClientRect();
      words.forEach(w => { if (over(w.r, r, 1) && (w.r.left < r.left || w.r.right > r.right || w.r.top < r.top || w.r.bottom > r.bottom)) out.push('runs out of its box: ' + w.t.textContent); }); } }
  const lum = c => { const v = c.match(/[\d.]+/g).slice(0, 3).map(Number).map(x => (x /= 255) <= .04045 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4)); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
  for (const theme of ['light', 'dark']) { d.documentElement.setAttribute('data-theme', theme); await wait(60);
    const page = getComputedStyle(d.body).backgroundColor;
    for (const f of figs) for (const e of f.querySelectorAll('.pk-fl-r, .pk-bx-box')) { const c = getComputedStyle(e).stroke;
      if (!/^rgb/.test(c) || ratio(c, page) < 2.99) { out.push(theme + ': an edge of ' + c + ' on ' + page); break; } } }
  if (was) d.documentElement.setAttribute('data-theme', was); else d.documentElement.removeAttribute('data-theme');
  return {n: figs.length, out}; }"""
FLOW_PICK = r"""() => { const d = document, f = [...d.querySelectorAll('.pk-ch-flow')].find(f => f.querySelector('.pk-fl-panel') && !f.closest('details:not([open]), .pk-part[hidden], .pk-tab[hidden]'));
  d.querySelectorAll('[data-probe-fl]').forEach(x => x.removeAttribute('data-probe-fl'));
  if (!f) return null;
  const mark = (e, as) => { if (e) e.setAttribute('data-probe-fl', as); return !!e; }, most = (a, b) => b.getAttribute('data-pk-f').length - a.getAttribute('data-pk-f').length;
  mark(f, 'fig');
  const ribbon = [...f.querySelectorAll('.pk-fl-r')].sort(most)[0], box = f.querySelector('.pk-fl-n'), r = ribbon.getBBox();
  ribbon.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'});
  mark(ribbon, 'ribbon'); mark(box, 'box');
  return {state: mark(f.querySelector('.pk-fl-state:not(:disabled)'), 'state'), ribbon: ribbon.getAttribute('data-pk-f').split(' ').length, box: box.getAttribute('data-pk-f').split(' ').length,
          all: new Set([...f.querySelectorAll('.pk-fl-b')].map(b => b.getAttribute('data-pk-f'))).size, items: f.querySelectorAll('.pk-fl-n, .pk-fl-r').length}; }"""
FLOW_STATE = r"""() => { const f = document.querySelector('[data-probe-fl="fig"]'), on = [...f.querySelectorAll('.pk-fl-b')].filter(b => b.getClientRects().length && getComputedStyle(b).display !== 'none');
  const ids = new Set(on.map(b => b.getAttribute('data-pk-f'))), whole = [...f.querySelectorAll('.pk-fl-b')].filter(b => ids.has(b.getAttribute('data-pk-f'))).length;
  const tip = f.querySelector('.pk-fl-tip'), panel = f.querySelector('.pk-fl-panel');
  return {rows: f.querySelectorAll('.pk-fl-panel tbody tr').length, lit: ids.size, whole: whole === on.length, says: panel.querySelector('[role=status]').textContent,
          tip: tip.getClientRects().length ? tip.textContent : '', panel: panel.getClientRects().length > 0, focus: (document.activeElement.getAttribute && document.activeElement.getAttribute('data-pk-name')) || '',
          pressed: f.querySelectorAll('[aria-pressed="true"]').length, stops: f.querySelectorAll('svg [tabindex="0"]').length,
          named: [...f.querySelectorAll('svg [role=button]')].every(e => (e.getAttribute('aria-label') || '').length > 3), width: Math.max(f.scrollWidth, f.querySelector('svg').getBoundingClientRect().width), room: f.clientWidth,
          note: f.querySelector('.pk-dg-wide').getClientRects().length > 0}; }"""


def diagram_checks(pg, frame, mode: str) -> list:
    out: list = []
    drawn = frame.evaluate(DIAGRAMS)
    if drawn:
        out.append(["every word of a diagram is inside it, whole and clear of the others, its edges seen in light and dark", not drawn["out"],
                    "; ".join(drawn["out"][:3]) or f"{drawn['n']} drawn"])
    got = frame.evaluate(FLOW_PICK)
    if not got:
        return out

    def state() -> dict:
        pg.wait_for_timeout(120)
        return frame.evaluate(FLOW_STATE)

    def shows(s: dict, n: int) -> bool:
        return s["rows"] == s["lit"] == n and s["whole"] and s["pressed"] == 1 and f"{n:,}" in s["says"]
    s = state()
    out.append(["a flow diagram opens with nothing selected, one tab stop and a name for each box and ribbon",
                s["rows"] == s["lit"] == s["pressed"] == 0 and s["stops"] == 1 and s["named"], s["says"]])
    ribbon, box = frame.locator('[data-probe-fl="ribbon"]'), frame.locator('[data-probe-fl="box"]')
    # A curve's middle may be off it, so point just inside the ribbon's own left end.
    at = ribbon.evaluate("e => { const n = e.getAttribute('d').match(/[\\d.]+/g).map(Number), m = e.getScreenCTM(), r = e.getBoundingClientRect();"
                         " return {x: (n[0] + 3) * m.a + m.e - r.left, y: (n[1] + (n[8] - n[7]) / 2) * m.d + m.f - r.top}; }")
    ribbon.hover(position=at)
    s = state()
    out.append(["pointing at a ribbon says what it is", f"{got['ribbon']:,}" in s["tip"] and s["rows"] == 0, s["tip"][:90]])
    ribbon.click(position=at)
    s = state()
    out.append(["selecting a ribbon picks its flows out from end to end and lists them", shows(s, got["ribbon"]), f"{got['ribbon']} in it: {s['lit']} lit, {s['rows']} listed"])
    frame.locator('[data-probe-fl="fig"] .pk-fl-phead button').click()
    s = state()
    out.append(["one button clears the selection", s["rows"] == s["lit"] == s["pressed"] == 0, s["says"]])
    if got["state"]:
        frame.locator('[data-probe-fl="state"]').click()
        s = state()
        n = int(frame.locator('[data-probe-fl="state"] b').inner_text().replace(",", ""))
        out.append(["a state in the key lists the flows it counts", shows(s, n), f"{n} counted: {s['lit']} lit, {s['rows']} listed"])
        frame.locator('[data-probe-fl="state"]').click()
    box.evaluate("e => e.focus()")
    pg.keyboard.press("Enter")
    s = state()
    first = s["focus"]
    ok = shows(s, got["box"])
    pg.keyboard.press("ArrowRight")
    moved = state()
    pg.keyboard.press("End")
    pg.keyboard.press("ArrowDown")
    round_ = state()
    pg.keyboard.press("Escape")
    s = state()
    out.append(["a flow diagram is worked from the keyboard", ok and moved["focus"] not in ("", first) and moved["stops"] == 1 and round_["focus"] == first
                and s["rows"] == s["lit"] == 0, f"{first!r}, then {moved['focus']!r}, round to {round_['focus']!r}"])
    box.click()
    pg.emulate_media(media="print")
    s = state()
    pg.emulate_media(media="screen")
    out.append(["paper has the whole drawing with nothing picked out, and no controls", not s["panel"] and not s["note"] and s["lit"] == 0 and s["width"] <= s["room"] + 1,
                f"{s['width']:.0f} wide in {s['room']}"])
    frame.locator('[data-probe-fl="fig"] .pk-fl-phead button').click()
    pg.mouse.move(0, 0)
    return out


# A defined term: its card names it and gives its meaning; a click on one
# defined on this page lands on the definition, on one defined elsewhere opens
# the pane with the meaning.
TERM_PICK = r"""async (kind) => { const d = document;
  d.querySelectorAll('[data-probe-term]').forEach(x => x.removeAttribute('data-probe-term'));
  const data = JSON.parse((d.getElementById('pk-refdata') || {}).textContent || '{}');
  const hrefOf = a => a.getAttribute('href') || a.getAttribute('data-pk-href') || '';
  const shut = a => !!a.closest('.pk-tab[hidden], tr.pk-more, details:not([open])');
  // A term in a part not shown: show that part first, as a reader would. Then
  // only one that can be seen will do: an estate figure's lists, say, hold
  // terms too, and are hidden while its diagram shows.
  let a = null;
  for (const t of d.querySelectorAll('a.pk-term[data-pk-ref]')) {
    if (shut(t) || hrefOf(t).startsWith('#') !== (kind === 'here')) continue;
    const part = t.closest('.pk-part[hidden]');
    if (part) { const l = [...d.querySelectorAll('.pk-panel .pk-a1')].find(x => hrefOf(x) === '#' + part.id); if (l) { l.click(); await new Promise(r => setTimeout(r, 300)); } }
    if (t.getClientRects().length && getComputedStyle(t).visibility === 'visible') { a = t; break; }
  }
  if (!a) return null;
  a.setAttribute('data-probe-term', kind);
  const e = data[a.dataset.pkRef] || {};
  return {key: e.k || '', text: e.t || '', target: hrefOf(a).slice(1)}; }"""
TERM_TIP = r"""() => { const t = document.querySelector('.pk-tip'); return t && getComputedStyle(t).display !== 'none' ? t.textContent : ''; }"""
TERM_LANDED = r"""async (id) => { const t = document.getElementById(id), t0 = Date.now();
  const ok = () => t && t.getBoundingClientRect().height > 0 && (r => r.top >= 0 && r.top < innerHeight)(t.getBoundingClientRect());
  while (Date.now() - t0 < 2500 && !ok()) await new Promise(r => setTimeout(r, 60));
  return ok(); }"""
TERM_PANE = r"""async () => { const t0 = Date.now(); let p;
  while (Date.now() - t0 < 2500) { p = document.querySelector('.pk-paneopen .pk-pane'); if (p) break; await new Promise(r => setTimeout(r, 60)); }
  const text = p ? p.textContent : ''; document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
  return text; }"""


def term_checks(pg, frame, mode: str) -> list:
    out: list = []
    for kind in ("here", "away"):
        t = frame.evaluate(TERM_PICK, kind)
        if not t:
            continue
        loc = frame.locator(f'[data-probe-term="{kind}"]')
        loc.scroll_into_view_if_needed()
        # Two terms can sit at the same screen point once each is scrolled into
        # view; a hover that does not move the mouse fires no hover event.
        pg.mouse.move(2, 2)
        pg.wait_for_timeout(300)
        loc.hover()
        pg.wait_for_timeout(600)
        tip = frame.evaluate(TERM_TIP)
        out.append([f"a defined term shows its meaning on hover ({kind})", t["key"] in tip and t["text"][:30] in tip,
                    f"{t['key']}: {'named with its meaning' if t['key'] in tip and t['text'][:30] in tip else repr(tip[:80])}"])
        pg.mouse.move(2, 2)
        pg.wait_for_timeout(200)
        loc.click()
        if kind == "here":
            out.append(["a click on a term defined on this page lands on its definition",
                        frame.evaluate(TERM_LANDED, t["target"]), "#" + t["target"]])
        else:
            text = frame.evaluate(TERM_PANE)
            out.append(["a click on a term defined elsewhere opens its meaning in the pane",
                        t["key"] in text and t["text"][:30] in text, t["key"]])
        pg.wait_for_timeout(300)
    return out


#: The answer of a check that found nothing to look at: neither a pass nor a
#: failure, and said once for each page.
NOT_CHECKED = "not checked"

# An identifier in a drawing's label, and a link the page marked whose words are
# not its identifier: what a reader sees on pointing at one, on reaching it by
# keyboard and on clicking it.
REF_PICK = r"""async (kind) => { const d = document;
  d.querySelectorAll('[data-probe-ref]').forEach(x => x.removeAttribute('data-probe-ref'));
  const data = JSON.parse((d.getElementById('pk-refdata') || {}).textContent || '{}');
  const hrefOf = a => a.getAttribute('data-pk-href') || a.getAttribute('href') || '';
  const drawn = a => !!a.closest('svg');
  const all = [...d.querySelectorAll('a.pk-ref[data-pk-ref]')].filter(x => { const id = x.getAttribute('data-pk-ref'), e = data[id];
    return e && !e.k && (kind === 'marked' ? !drawn(x) && !x.textContent.includes(id)
      : drawn(x) && hrefOf(x).startsWith('#') === (kind === 'drawn here')); });
  const a = all.find(x => x.getClientRects().length);
  if (!a) return {none: all.length};
  a.setAttribute('data-probe-ref', 'on');
  a.scrollIntoView({block: 'center', behavior: 'instant'});
  await new Promise(r => setTimeout(r, 400));
  const id = a.getAttribute('data-pk-ref');
  return {id, title: data[id].t || '', target: hrefOf(a), underlined: getComputedStyle(a).textDecorationLine.includes('underline'),
    shown: !a.closest('[role="img"], [aria-hidden="true"]')}; }"""


# A box to type in just ahead of the link, or of the drawing that holds it: a
# click puts the keyboard there in every engine, and Tab goes on to the link.
REF_BEFORE = r"""(on) => { const d = document, old = d.querySelector('[data-probe-before]');
  if (old) old.remove();
  if (!on) return;
  let a = d.querySelector('[data-probe-ref="on"]');
  while (a.closest('svg')) a = a.closest('svg').parentElement.closest('svg') || a.closest('svg').parentElement;
  const box = d.createElement('input'); box.setAttribute('data-probe-before', ''); box.style.cssText = 'position:fixed;top:40%;left:40%;z-index:99';
  a.parentElement.insertBefore(box, a); }"""
# The middle of the link. The mouse is sent there directly: Playwright's own
# hover takes a link inside a drawing's text to be somewhere else in Chromium.
# The page's frame fills the window, so a place in one is the same in the other.
REF_AT = r"""() => { const r = document.querySelector('[data-probe-ref="on"]').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }"""
REF_REACHED = r"""() => { const a = document.activeElement; return !!a && a.getAttribute('data-probe-ref') === 'on'; }"""


def ref_checks(pg, frame, mode: str) -> list:
    out: list = []
    # Safari's engine leaves links out of Tab's order unless Option is held.
    tab = "Alt+Tab" if pg.context.browser.browser_type.name == "webkit" else "Tab"
    for kind in ("drawn away", "drawn here", "marked"):
        t = frame.evaluate(REF_PICK, kind)
        if "none" in t:
            why = f"{t['none']} on the page, none in view" if t["none"] else "none on the page"
            out.append([f"identifiers {kind}", NOT_CHECKED, why])
            continue
        what = "a link the page marked" if kind == "marked" else f"an identifier in a drawing ({kind.split()[1]})"

        def says(text: str, t: dict = t) -> bool:
            return t["id"] in text and t["title"][:30] in text
        pg.mouse.move(2, 2)
        pg.wait_for_timeout(200)
        pg.mouse.move(*frame.evaluate(REF_AT))
        pg.wait_for_timeout(600)
        tip = frame.evaluate(TERM_TIP)
        out.append([f"{what} shows its card on hover", says(tip), f"{t['id']}: {tip[:80]!r}"])
        out.append([f"{what} looks like a link and is there for a screen reader", t["underlined"] and t["shown"],
                    f"underlined: {t['underlined']}; not inside a picture's one label: {t['shown']}"])
        frame.evaluate(REF_BEFORE, True)
        frame.locator("[data-probe-before]").click()
        pg.mouse.move(2, 2)
        pg.wait_for_timeout(300)
        gone, tabs = frame.evaluate(TERM_TIP) == "", 0
        while tabs < 12 and not frame.evaluate(REF_REACHED):
            pg.keyboard.press(tab)
            tabs += 1
        reached = frame.evaluate(REF_REACHED)
        pg.wait_for_timeout(300)
        out.append([f"{what} is reached with {tab} and shows its card", gone and reached and says(frame.evaluate(TERM_TIP)),
                    f"{t['id']}: the hover card had gone: {gone}; reached: {reached}, after {tabs}"])
        frame.evaluate(REF_BEFORE, False)
        pg.mouse.click(*frame.evaluate(REF_AT))
        if t["target"].startswith("#"):
            out.append([f"a click on {what} lands on its entry", frame.evaluate(TERM_LANDED, t["target"][1:]), t["target"]])
        else:
            text = frame.evaluate(TERM_PANE)
            out.append([f"a click on {what} opens its entry in the pane", says(text), t["id"]])
        pg.wait_for_timeout(300)
    return out


def engines(p, chromium: str | None, webkit: str | None):
    c = chromium or next(iter(glob.glob(str(CACHE / "chromium_headless_shell-*/*/chrome-headless-shell"))), None)
    w = webkit or next(iter(sorted(glob.glob(str(CACHE / "webkit-*/pw_run.sh")))[::-1]), None)
    yield "chromium", p.chromium.launch(executable_path=c) if c else p.chromium.launch()
    yield "webkit", p.webkit.launch(executable_path=w) if w else p.webkit.launch()


# ── the page of a report view ──
# What the page says of itself, against the view it carries.
REPORT_STATE = r"""() => { const d = document, P = JSON.parse(d.getElementById('report-data').textContent);
  const seen = e => !!e && e.getClientRects().length > 0 && e.getBoundingClientRect().height > 0;
  const boxes = [...d.querySelectorAll('.pic .box')].map(b => { const r = b.getBoundingClientRect(), words = []; let n = b.nextElementSibling;
    while (n && n.tagName === 'text' && !n.classList.contains('bandlab')) { words.push(n); n = n.nextElementSibling; }
    return !r.height || words.every(w => { const t = w.getBoundingClientRect(); return t.top >= r.top - 1 && t.bottom <= r.bottom + 1 && t.right <= r.right + 1; }); });
  const text = d.body.innerText;
  return {assets: P.rows.length, rows: d.querySelectorAll('#invtable tr.child').length, evidence: d.querySelectorAll('#invtable tr.evirow').length,
    shown: ['executive', 'architect', 'engineer'].filter(k => seen(d.getElementById('stage-' + k))),
    on: [...d.querySelectorAll('#stagenav [aria-selected="true"]')].map(b => b.id.replace('stagebtn-', '')),
    panels: ['inventory', 'work', 'gaps'].filter(k => seen(d.getElementById('panel-' + k))), boxes: boxes.length, spilt: boxes.filter(x => !x).length,
    holes: (text.match(/undefined|NaN|\[object|\{\w+\}|&(?:amp|lt|#x27);/g) || []).length,
    open: [...d.querySelectorAll('#invtable tr.child')].filter(seen).length, filter: d.getElementById('q').value}; }"""


def report_checks(pg, frame, mode: str) -> list:
    out = []
    pg.set_default_timeout(4000)

    def add(name: str, ok, detail: object = "") -> None:
        out.append([name, bool(ok), str(detail)[:160]])

    def state() -> dict:
        return frame.evaluate(REPORT_STATE)

    s = state()
    add("the report opens at its first part", s["shown"] == ["executive"] == s["on"], s["shown"])
    add("every asset has a row and the evidence under it", s["rows"] == s["evidence"] == s["assets"] > 0, f"{s['rows']} rows, {s['evidence']} panels, {s['assets']} assets")
    for part in ("architect", "engineer", "executive"):
        frame.click(f"#stagebtn-{part}")
        s = state()
        add(f"a click shows the {part} part alone", s["shown"] == [part] == s["on"], s["shown"])
        add(f"the {part} part has no hole in its words", not s["holes"], f"{s['holes']} found")
        if part == "architect":
            add("the words of the estate picture stay in their boxes", not s["spilt"], f"{s['spilt']} of {s['boxes']} boxes spilt")
    frame.focus("#stagebtn-executive")
    pg.keyboard.press("ArrowLeft")
    add("an arrow key goes round to the last part", state()["shown"] == ["engineer"], state()["shown"])

    tabs = frame.query_selector_all("#tabs button")
    for tab in tabs:
        tab.click()
        want = tab.get_attribute("id").replace("tab-", "")
        add(f"the {want} tab shows its panel alone", state()["panels"] == [want], state()["panels"])
    if tabs:
        tabs[0].click()
    head = frame.query_selector("#invtable .grp .disc")
    head.click()
    s = state()
    n = int(re.search(r"\((\d+) asset", head.inner_text())[1])
    add("opening a group shows its assets", s["open"] == n and head.get_attribute("aria-expanded") == "true", f"{s['open']} of {n}")
    more = frame.query_selector("#invtable tbody.open .evibtn")
    panel = frame.query_selector("#" + more.get_attribute("aria-controls"))
    more.click()
    add("a row opens to its evidence", panel.is_visible() and panel.query_selector("h4") and len(panel.text_content()) > 40, panel.text_content()[:80])
    head.click()
    shut = state()["open"] == 0
    head.click()
    add("closing the group closes what was open in it", shut and state()["open"] == n and not panel.is_visible())

    name = frame.evaluate("JSON.parse(document.getElementById('report-data').textContent).rows[0].name")
    frame.fill("#q", name)
    want = frame.evaluate("""q => JSON.parse(document.getElementById('report-data').textContent).rows
      .filter(d => JSON.stringify(d).toLowerCase().includes(q.toLowerCase())).length""", name)
    s = state()
    add("the filter leaves only what matches", s["rows"] == want > 0, f"{s['rows']} of {want} for {name}")
    frame.fill("#q", "")

    frame.click("#stagebtn-architect")
    for button in frame.query_selector_all("#stage-architect .disc"):
        row = frame.query_selector("#" + button.get_attribute("aria-controls"))
        if not row.query_selector(".drill"):
            continue
        button.click()
        row.query_selector(".drill").click()
        s = state()
        add("a requirement leads to its own records", s["shown"] == ["engineer"] and s["filter"], s["filter"])
        break
    frame.fill("#q", "")
    if mode == "direct":
        frame.click("#stagebtn-executive")
        pg.emulate_media(media="print")
        s = state()
        add("print shows every part and every asset", len(s["shown"]) == 3 and s["open"] == s["assets"], f"{s['shown']}, {s['open']} of {s['assets']}")
        pg.emulate_media(media="screen")
    return out


def run(page_path: Path, shots: Path | None, chromium: str | None, webkit: str | None) -> list[dict]:
    html = page_path.read_text(encoding="utf-8")
    results = []
    with sync_playwright() as p:
        for name, browser in engines(p, chromium, webkit):
            ferrs: list[str] = []
            is_report = 'id="report-data"' in html
            fc = [] if is_report else feature_checks(browser, html, ferrs)
            if fc:
                fc += drawing_rule_checks(browser, html, ferrs)
                results.append({"engine": name, "version": browser.version, "width": 1440,
                                "mode": "features", "errors": ferrs, "checks": fc})
            for width, height in ((1440, 900), (390, 844)):
                for mode in ("direct", "sandboxed", "viewer", "srcdoc"):
                    ctx = browser.new_context(viewport={"width": width, "height": height})
                    pg = ctx.new_page()
                    errors: list[str] = []
                    pg.on("pageerror", lambda e, errs=errors: errs.append(str(e)))
                    pg.on("console", lambda m, errs=errors: errs.append(m.text) if m.type == "error" else None)
                    if mode == "direct":
                        pg.goto(page_path.resolve().as_uri())
                        frame = pg.main_frame
                    else:
                        doc = html.replace("<head>", "<head>" + HIJACK, 1) if mode == "viewer" else html
                        pg.set_content(HOST.replace("@SANDBOX@", SANDBOX)
                                       .replace("@SRCDOC@", "true" if mode == "srcdoc" else "false")
                                       .replace("@PAGE@", json.dumps(doc).replace("</", "<\\/")))
                        pg.wait_for_timeout(800)
                        frame = pg.frames[1]
                    frame.wait_for_load_state()
                    pg.wait_for_timeout(500)
                    if shots:
                        pg.screenshot(path=str(shots / f"{page_path.stem}-{name}-{width}-{mode}.png"))
                    if is_report:
                        try:
                            checks = report_checks(pg, frame, mode)
                        except Exception as e:
                            checks = [["the page of a report view", False, str(e).splitlines()[0][:160]]]
                        results.append({"engine": name, "version": browser.version, "width": width,
                                        "mode": mode, "errors": errors, "checks": checks})
                        ctx.close()
                        continue
                    try:
                        checks = fill_checks(pg, frame)
                    except Exception as e:
                        checks = [["a figure that fills the window", False, str(e).splitlines()[0][:160]]]
                    try:
                        checks += frame.evaluate(CHECKS)
                    except Exception as e:  # the page navigated away or broke mid-check
                        checks.append(["the page's checks ran to the end", False, str(e).splitlines()[0][:160]])
                    try:
                        checks += link_checks(pg, frame, mode)
                    except Exception as e:
                        checks.append(["section links", False, str(e).splitlines()[0][:160]])
                    try:
                        checks += source_checks(pg, frame, mode)
                    except Exception as e:
                        checks.append(["citing a source", False, str(e).splitlines()[0][:160]])
                    try:
                        checks += tools_checks(pg, frame, mode)
                    except Exception as e:
                        checks.append(["filtering and sorting a table", False, str(e).splitlines()[0][:160]])
                    try:
                        checks += term_checks(pg, frame, mode)
                    except Exception as e:
                        checks.append(["defined terms", False, str(e).splitlines()[0][:160]])
                    try:
                        checks += ref_checks(pg, frame, mode)
                    except Exception as e:
                        checks.append(["identifiers in a drawing and marked links", False, str(e).splitlines()[0][:160]])
                    try:
                        checks += tab_checks(pg, frame, mode)
                    except Exception as e:
                        checks.append(["tabs within a section", False, str(e).splitlines()[0][:160]])
                    try:
                        checks += map_checks(pg, frame, mode)
                    except Exception as e:
                        checks.append(["a map of places", False, str(e).splitlines()[0][:160]])
                    try:
                        frame.evaluate(FILL_SET, True)
                        checks += estate_checks(pg, frame, mode)
                    except Exception as e:
                        checks.append(["an estate map", False, str(e).splitlines()[0][:160]])
                    try:
                        checks += sequence_checks(pg, frame, mode)
                    except Exception as e:
                        checks.append(["a page of sequences", False, str(e).splitlines()[0][:160]])
                    try:
                        frame.wait_for_function(ESTATE_READY, timeout=5000)
                        frame.evaluate(FILL_SET, False)
                    except Exception as e:
                        checks.append(["leaving the filled view", False, str(e).splitlines()[0][:160]])
                    try:
                        checks += hero_checks(pg, frame, mode)
                    except Exception as e:
                        checks.append(["the title block", False, str(e).splitlines()[0][:160]])
                    try:
                        checks += level_checks(pg, frame, mode)
                    except Exception as e:
                        checks.append(["showing items by level", False, str(e).splitlines()[0][:160]])
                    try:
                        checks += count_checks(pg, frame, mode)
                    except Exception as e:
                        checks.append(["charts of counts and a table to filter", False, str(e).splitlines()[0][:160]])
                    try:
                        checks += diagram_checks(pg, frame, mode)
                    except Exception as e:
                        checks.append(["flow diagrams and boxes in bands", False, str(e).splitlines()[0][:160]])
                    try:
                        checks += block_checks(pg, frame, mode)
                    except Exception as e:
                        checks.append(["copying a block", False, str(e).splitlines()[0][:160]])
                    try:
                        checks += copy_checks(pg, frame, mode)
                    except Exception as e:  # a missing control or a refused download is a failure, not a crash
                        checks.append(["copying out", False, str(e).splitlines()[0][:160]])
                    if mode == "direct" and width == 1440:
                        pg.emulate_media(media="print")
                        pr = frame.evaluate(PRINT_CHECK)
                        checks.append(["print shows every part, pane, row and chart in full", all(pr), f"{sum(pr)} of {len(pr)}"])
                        pg.emulate_media(media="screen")
                        still = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce")
                        sp = still.new_page()
                        sp.goto(page_path.resolve().as_uri())
                        n = sp.evaluate("document.querySelectorAll('.pk-mo').length")
                        checks.append(["no motion when the reader asks for less", n == 0, f"{n} moving"])
                        still.close()
                        try:
                            checks += estate_fallback_checks(browser, page_path, width, height)
                        except Exception as e:
                            checks.append(["an estate map without DecompressionStream", False, str(e).splitlines()[0][:160]])
                        try:
                            checks += estate_address_checks(browser, page_path, width, height)
                        except Exception as e:
                            checks.append(["an estate figure opened at an odd address", False, str(e).splitlines()[0][:160]])
                    if shots and width == 1440 and mode == "direct":
                        pg.evaluate("window.scrollTo(0,0)")
                        frame.evaluate("document.documentElement.setAttribute('data-theme','dark')")
                        pg.screenshot(path=str(shots / f"{page_path.stem}-{name}-{width}-dark.png"))
                    results.append({"engine": name, "version": browser.version, "width": width,
                                    "mode": mode, "errors": errors, "checks": checks})
                    ctx.close()
            browser.close()
    return results


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pages", type=Path, nargs="+")
    ap.add_argument("--shots", type=Path)
    ap.add_argument("--chromium")
    ap.add_argument("--webkit")
    ap.add_argument("--json", type=Path, help="write the full results here")
    a = ap.parse_args()
    if a.shots:
        a.shots.mkdir(parents=True, exist_ok=True)
    bad = 0
    every = {}
    for pth in a.pages:
        res = run(pth, a.shots, a.chromium, a.webkit)
        every[str(pth)] = res
        skipped = {(c[0], c[2]) for r in res for c in r["checks"] if c[1] == NOT_CHECKED}
        for r in res:
            r["checks"] = [c for c in r["checks"] if c[1] != NOT_CHECKED]
        for name, why in sorted(skipped):
            print(f"not checked on {pth.name}: {name} ({why})")
        for r in res:
            fails = [c for c in r["checks"] if not c[1]]
            bad += len(fails) + len(r["errors"])
            mark = "PASS" if not fails and not r["errors"] else "FAIL"
            print(f"{mark} {pth.name} · {r['engine']} {r['version']} · {r['width']}px · {r['mode']}"
                  f" · {len(r['checks']) - len(fails)}/{len(r['checks'])} checks")
            for c in fails:
                print(f"     ✗ {c[0]}: {c[2]}")
            for e in r["errors"][:5]:
                print(f"     ! script error: {e[:200]}")
    if a.json:
        a.json.write_text(json.dumps(every, indent=1))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
