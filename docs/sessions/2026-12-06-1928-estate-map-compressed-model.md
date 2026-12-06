# Estate maps: the model travels compressed

## What changed

- **The model an estate figure carries for its script is compressed.** An
  estate map and its page of sequences each embed their model in the page;
  on a large estate that model is most of the page's weight. It is now
  JSON, gzipped (no time in the header, so the same model gives the same
  bytes), then base64, in `<script type="application/gzip">` in place of
  `application/json`. The lists, which are what shows with scripting off,
  on paper and on a phone, are unchanged.
- **Base64 in lines of thirty characters.** One unbroken base64 run, or
  lines of the usual seventy-six, reads to a secret scanner as dozens of
  high-entropy keys and blocks a commit of the page; lines shorter than its
  thirty-two-character floor read clean. The cost is one newline in thirty.
- **The script opens it with the browser's own `DecompressionStream`**,
  which needs no origin, so the page works opened from a file and inside a
  sandboxed frame with a null origin, as a document viewer shows it.
  Building is now asynchronous: every figure starts opening at once and is
  built in page order as its model arrives, so the first on the page still
  keeps the address, and the address is read once the model has opened.
  While a figure opens it is marked `pk-em-wait` and `aria-busy`, and its
  lists stay hidden on a wide screen so they do not flash before the
  diagram.
- **A browser that cannot open the model** (no `DecompressionStream`, or
  damaged data) keeps the figure's lists and shows a note above them in the
  words the page wrote for it (`text.cannotOpen`, carried on the figure,
  since the model's own words are inside the data; empty for none). A fault
  while building is still thrown where the page's error reporting sees it.
- **Always on, not an option.** One way for the script to read the model,
  the gain largest where it matters, and nothing a reader loses: a browser
  older than the stream API gets every fact from the lists.
  `estate_data(html, kind)` reads the model back as the browser does, for
  tests and tools.
- **The probe** reads the model the same way, waits until no figure is
  opening before its estate and sequence checks, and gains one check: with
  `DecompressionStream` removed, every estate figure keeps its lists and
  shows the note.

## How it was checked

- The test module, ruff, mypy, the guard and `node --check`, clean. New
  tests: the model round-trips to the prepared model; two renders are
  byte-identical; no data line is longer than the scanner's floor; the
  note's words come from the model and can be changed or emptied; and the
  script's own decoder, run in node, gives back the model Python wrote, and
  refuses when `DecompressionStream` is removed.
- In headless Chrome, driven over its debugging protocol, on the example
  scaled up by two thousand machines and on its page of sequences: opened
  from a file and inside a sandboxed `srcdoc` frame (scripts only, null
  origin), each figure built and showed its diagram; the probe's estate
  checks (47 from a file, 46 in the frame) and sequence checks (15 and 14)
  all passed; with `DecompressionStream` removed, both pages kept their
  lists and showed the note, from a file and in the frame. The fallback
  check fails on a copy whose note was switched off.
- A link naming a point in time, a flow and a box opened the map there
  after the model was opened, with the box's detail shown and the flow's
  path marked, as the previous code did. Two maps on one page: only the
  first followed the address.
- The secret-scan reading was measured with atelier's `secretscan.py` on
  the scaled page's data block: one unbroken run and seventy-six-character
  lines were both blocked; thirty-character lines were clean.
- Size, on the example scaled up by two thousand machines in forty pools:
  the model came out 88 per cent smaller and the page 30 per cent smaller;
  the page of sequences came out 11 per cent smaller.

## Owed

- The probe under Playwright, in Chromium and WebKit, in its four ways, new
  fallback check included. WebKit was not run here.
