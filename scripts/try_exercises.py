"""Try the notebook's "Your turn" exercises, to check that they still work.

You do NOT need to run this for the workshop. It is a check for the
presenter, and it runs automatically on GitHub (.github/workflows/ci.yml).

    pixi run exercises              # every run below
    pixi run exercises sarehole     # only the runs whose name contains this word

The notebook invites people to edit some lines and run them again. This
script runs the whole notebook several times, each time making a few of
those edits first, and reports any run that stops with an error. Each run
takes about a minute. workshop.ipynb itself is not changed.

`pixi run run-all` runs the notebook as it is written; this covers the rest.
"""

from __future__ import annotations

import copy
import sys
import time
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbclient.exceptions import CellExecutionError

ROOT = Path(__file__).resolve().parent.parent
NOTEBOOK = ROOT / "workshop.ipynb"

# One entry per run: a name, and the edits to make before running.
# Each edit is (text to find in a code cell, what to type in its place).
RUNS = {
    "catch-up file, the other projection, a survey of Moria with nothing filtered out": [
        # Part 1 checkpoint: load the saved places instead of your own OCR results
        ("# places = ocr.load_reference_places()", "places = ocr.load_reference_places()"),
        # 2.6: a projection in which level lines on the map are lines of latitude
        ("AzimuthalEquidistantConversion", "EquidistantCylindricalConversion"),
        ("latitude_natural_origin=BAG_END[1]", "latitude_natural_origin=BAG_END[1], latitude_first_parallel=BAG_END[1]"),
        # 3.6: survey somewhere else, keep the noise, and colour by class
        ('lidar.survey(OUTPUT / "middle-earth-dem.tif", OUTPUT / "mount-doom.laz")',
         'lidar.survey(OUTPUT / "middle-earth-dem.tif", OUTPUT / "mount-doom.laz", centre=places.geometry["Moria"])'),
        ("    | pdal.Filter.expression(", "    # | pdal.Filter.expression("),
        ('color_by="height"', 'color_by="class"'),
    ],
    "Bag End in Sarehole, another Middle-earth lit from the south-east": [
        # 1.4: ask the gazetteer for somewhere that is not in Middle-earth
        ('"eEdoras"', '"Seattle"'),
        # 2.6: move Bag End, and leave a layer off the globe
        ("BAG_END = georef.OXFORD", "BAG_END = (-1.8558, 52.4346)"),
        ("*globe.utm_zones(),", "# *globe.utm_zones(),"),
        # 3.3: a different seed, and the sun in the south-east
        ("terrain.build_dem(inks, metres_per_pixel)", "terrain.build_dem(inks, metres_per_pixel, seed=1)"),
        ("azdeg=315", "azdeg=135"),
    ],
}


def edited(notebook, edits):
    """A copy of the notebook with each edit made, the way an attendee would type it."""
    notebook = copy.deepcopy(notebook)
    for find, replacement in edits:
        cells = [cell for cell in notebook.cells if cell.cell_type == "code" and find in cell.source]
        if len(cells) != 1:
            raise SystemExit(
                f"Expected {find!r} in exactly one code cell of {NOTEBOOK.name}, "
                f"but it is in {len(cells)}.\n"
                f"The notebook has changed, so RUNS in scripts/{Path(__file__).name} needs the same change."
            )
        cells[0].source = cells[0].source.replace(find, replacement)
    return notebook


def run(notebook) -> str | None:
    """Run every cell, from the repository folder as Jupyter would.

    Returns None if all went well, or a description of the first error.
    """
    client = NotebookClient(notebook, timeout=None, resources={"metadata": {"path": str(ROOT)}})
    try:
        client.execute()
    except CellExecutionError as error:
        return str(error)
    return None


def main(words: list[str]) -> int:
    # Notebook cells contain accents and symbols that some Windows terminals cannot print.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    names = [name for name in RUNS if not words or any(word.lower() in name.lower() for word in words)]
    if not names:
        raise SystemExit(f"No run has a name containing {' or '.join(words)}. The runs are: {'; '.join(RUNS)}")

    original = nbformat.read(NOTEBOOK, as_version=4)
    notebooks = {name: edited(original, RUNS[name]) for name in names}  # check every edit before the first run

    failed = []
    for number, name in enumerate(names, start=1):
        print(f"\n[{number}/{len(names)}] {name}")
        for find, replacement in RUNS[name]:
            print(f"      {find}   ->   {replacement}")
        started = time.time()
        problem = run(notebooks[name])
        seconds = time.time() - started
        if problem:
            failed.append(name)
            print(f"      FAILED after {seconds:.0f} seconds\n\n{problem}")
        else:
            print(f"      ok ({seconds:.0f} seconds)")

    print()
    if failed:
        print(f"{len(failed)} of {len(names)} runs failed: {'; '.join(failed)}")
        return 1
    print("The run finished without an error." if len(names) == 1 else f"All {len(names)} runs finished without an error.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
