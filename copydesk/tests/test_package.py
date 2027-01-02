"""What the package needs, and that its README's example works as printed."""

from __future__ import annotations

import ast
import re
import sys
import tomllib
from pathlib import Path

import copydesk

ROOT = Path(__file__).resolve().parents[1]


def test_nothing_is_imported_but_the_standard_library_and_yaml():
    wanted = set()
    for path in sorted((ROOT / "src" / "copydesk").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                wanted |= {n.name.split(".")[0] for n in node.names}
            elif isinstance(node, ast.ImportFrom):
                assert node.level or node.module
                wanted.add("copydesk" if node.level else str(node.module).split(".")[0])
    assert wanted - set(sys.stdlib_module_names) <= {"yaml", "copydesk"}
    assert "yaml" in wanted


def test_the_version_is_the_packages():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert copydesk.__version__ == project["version"]


def test_the_readmes_example_runs_and_prints_what_it_says(tmp_path, monkeypatch, capsys):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    files = re.findall(r"^`(\w+\.(?:md|yaml|py))`:\n\n(`{3,})\w*\n(.*?)\n\2$", readme, re.DOTALL | re.MULTILINE)
    assert [name for name, _, _ in files] == ["report.md", "words.yaml", "build.py"]
    for name, _, text in files:
        (tmp_path / name).write_text(text + "\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    names: dict = {}
    exec(compile(files[2][2], "build.py", "exec"), names)
    printed = re.search(r"It prints:\n\n```text\n(.*?)\n```", readme, re.DOTALL)
    assert printed and capsys.readouterr().out.strip() == printed.group(1)
    assert "parts=page.parts, body=page.body," in readme, "a document with one part has its words in `body`"
    # The directive of the reader's own, further down, runs after it.
    own = re.search(r"```python\n(def read_chart.*?)\n```", readme, re.DOTALL)
    assert own
    exec(compile(own.group(1), "chart", "exec"), names)
    chart = names["authored"].parse_authored_doc("# T\n\n```chart\nPicked\n1\n2\n```\n", names["FENCES"])
    assert chart[1] == ("chart", 0, {"title": "Picked", "rows": ["1", "2"]})
    assert names["pagebuild"].build(chart, names["hooks"]).body.endswith("<figure>1</figure>")
