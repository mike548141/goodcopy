"""Ask an installed browser how it reads a page, for the drawing tests.

Pages are handed to the browser from a script in one page of its own and the
answers read back as text, so one start of the browser serves every case.
"""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
NAMES = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable")

#: For each page: whether the paragraph after the figure is outside every
#: drawing, a child of the body, and the count of elements inside the drawing.
_READ = """
document.getElementById("read").textContent = JSON.stringify(pages.map(text => {
  const page = new DOMParser().parseFromString(text, "text/html");
  const after = page.getElementById("after");
  return [!!after && !after.closest("svg") && after.parentNode === page.body,
          page.querySelectorAll("svg *").length];
}));
"""

#: For each page, drawn in a frame, and for each of its sections, shown alone as
#: one part of a page is: whether the middle of the drawing's box shows the box,
#: whether the middle of the heading shows the heading, and whether the
#: section's id leads to the section.
_LOOK = """
const frames = pages.map(text => {
  const frame = document.createElement("iframe");
  frame.width = 800; frame.height = 600; frame.srcdoc = text;
  document.body.append(frame);
  return frame;
});
addEventListener("load", () => {
  document.getElementById("read").textContent = JSON.stringify(frames.map(frame => {
    const page = frame.contentDocument, sections = [...page.querySelectorAll("section")];
    const shows = el => {
      const r = el.getBoundingClientRect();
      const hit = page.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      return !!hit && el.contains(hit);
    };
    return sections.map(section => {
      sections.forEach(other => other.hidden = other !== section);
      return [shows(section.querySelector(".box")), shows(section.querySelector("h2")),
              page.getElementById(section.id) === section];
    });
  }));
});
"""


def pagekit_file(name: str) -> str:
    """A file of PageKit's, from the folder beside this package's, or ``""``."""
    path = Path(__file__).resolve().parents[2] / "pagekit" / "src" / "pagekit" / name
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def installed() -> str:
    """The browser to use, or ``""``."""
    found = next((p for name in NAMES if (p := shutil.which(name))), "")
    return found or (MAC_CHROME if Path(MAC_CHROME).exists() else "")


def _ask(pages: list[str], script: str) -> Any:
    """What the script says of the pages, or words saying why it said nothing."""
    data = json.dumps(pages).replace("<", "\\u003c")
    asking = (f'<!DOCTYPE html><meta charset="utf-8"><body><pre id="read"></pre>'
              f'<script type="application/json" id="pages">{data}</script><script>'
              f'const pages = JSON.parse(document.getElementById("pages").textContent);{script}</script>')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        page = Path(folder) / "ask.html"
        page.write_text(asking, encoding="utf-8")
        try:
            done = subprocess.run(
                [installed(), "--headless", "--disable-gpu", f"--user-data-dir={folder}/profile",
                 "--dump-dom", page.as_uri()], capture_output=True, text=True, timeout=90)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return f"{type(exc).__name__}"
    m = re.search(r'<pre id="read">(\[.*?\])</pre>', done.stdout)
    return json.loads(html.unescape(m.group(1))) if m else f"exit {done.returncode} and no answer"


def after_each(drawings: list[str]) -> list[list] | str:
    """How each drawing reads inside a page, or why the browser did not say."""
    return _ask([f'<!DOCTYPE html><body><figure class="drawing">{d}</figure><p id="after">After.</p></body>'
                 for d in drawings], _READ)


def look(pages: list[str]) -> list[list[list[bool]]] | str:
    """What a reader sees of each page's sections, or why the browser did not say."""
    return _ask(pages, _LOOK)
