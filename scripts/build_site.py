"""Turn the finished notebook into a web page that anyone can read.

You do NOT need to run this for the workshop. GitHub runs it after every
change (.github/workflows/ci.yml) and publishes the result at

    https://maptimeseattle.org/mapping-middle-earth/

To make the same page on your own computer:

    pixi run run-all     # runs the whole notebook, saves output/workshop-executed.ipynb
    pixi run site        # writes output/site/index.html

The page is the finished notebook, with every map and globe drawn, plus a
note at the top saying what it is and where to get the real thing.
"""

from __future__ import annotations

import datetime
import os
import sys
from pathlib import Path

import nbformat
from nbconvert import HTMLExporter

ROOT = Path(__file__).resolve().parent.parent
FINISHED = ROOT / "output" / "workshop-executed.ipynb"
PAGE = ROOT / "output" / "site" / "index.html"
REPOSITORY = "https://github.com/MaptimeSEA/mapping-middle-earth"


def note() -> str:
    """The note at the top of the page, written in Markdown like the rest of the notebook."""
    today = datetime.date.today()
    made = f"{today.day} {today:%B %Y}"
    commit = os.environ.get("GITHUB_SHA")  # set by GitHub when it runs this
    if commit:
        made += f" from [version {commit[:7]}]({REPOSITORY}/commit/{commit}) of the workshop"
    return (
        "> **This is a finished copy of the workshop notebook.** Every cell has already been run. "
        "You can read it, spin the globes and orbit the point cloud, "
        "but you cannot run or change the code on this page.\n"
        ">\n"
        f"> To do the workshop yourself, start at [{REPOSITORY.removeprefix('https://')}]({REPOSITORY}). "
        "Setup is one step.\n"
        ">\n"
        f"> *Made automatically on {made}.*"
    )


def main() -> int:
    if not FINISHED.exists():
        print(f"There is no {FINISHED.relative_to(ROOT)} yet. Run this first:   pixi run run-all")
        return 1

    notebook = nbformat.read(FINISHED, as_version=4)
    notebook.cells.insert(0, nbformat.v4.new_markdown_cell(note()))

    # nbconvert is the Jupyter tool that turns notebooks into other kinds of file.
    page, _ = HTMLExporter().from_notebook_node(notebook, resources={"metadata": {"name": "Mapping Middle-earth"}})

    PAGE.parent.mkdir(parents=True, exist_ok=True)
    PAGE.write_text(page, encoding="utf-8")
    print(f"Wrote {PAGE.relative_to(ROOT)}: {PAGE.stat().st_size / 1e6:.0f} MB. Open it in a browser to look.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
