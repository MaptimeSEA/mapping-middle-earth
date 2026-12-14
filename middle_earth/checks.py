"""Is everything installed? And who do we have to thank for it?

    python -m middle_earth      (or: pixi run check)
"""

from __future__ import annotations

import importlib
import importlib.metadata
import shutil
import subprocess
import sys

from .paths import DATA

# The open source projects this workshop stands on.
# (name, how we find its version, what it does for us, licence, home page)
PROJECTS = [
    ("OCRmyPDF", "ocrmypdf", "Adds a searchable text layer to scanned pages", "MPL-2.0", "https://ocrmypdf.readthedocs.io"),
    ("Tesseract", "tesseract", "The OCR engine that does the reading", "Apache-2.0", "https://github.com/tesseract-ocr/tesseract"),
    ("pdfminer.six", "pdfminer", "Reads text and its position back out of a PDF", "MIT", "https://pdfminersix.readthedocs.io"),
    ("RapidFuzz", "rapidfuzz", "Fuzzy text matching, to forgive OCR typos", "MIT", "https://rapidfuzz.github.io/RapidFuzz"),
    ("Pillow", "PIL", "Opens and edits images", "MIT-CMU", "https://python-pillow.github.io"),
    ("NumPy", "numpy", "Fast arrays of numbers (pixels, points)", "BSD-3-Clause", "https://numpy.org"),
    ("SciPy", "scipy", "Distances, flood fills and smooth enlarging, for the DEM", "BSD-3-Clause", "https://scipy.org"),
    ("pandas", "pandas", "Tables", "BSD-3-Clause", "https://pandas.pydata.org"),
    ("PROJ", "proj", "Coordinate systems and map projections", "MIT", "https://proj.org"),
    ("pyproj", "pyproj", "PROJ, from Python", "MIT", "https://pyproj4.github.io/pyproj"),
    ("GDAL", "gdal", "Reads, writes and warps geospatial rasters", "MIT", "https://gdal.org"),
    ("Rasterio", "rasterio", "GDAL rasters, from Python", "BSD-3-Clause", "https://rasterio.readthedocs.io"),
    ("GeoPandas", "geopandas", "Tables that know about geometry", "BSD-3-Clause", "https://geopandas.org"),
    ("Shapely", "shapely", "Geometry: points, boxes, intersections", "BSD-3-Clause", "https://shapely.readthedocs.io"),
    ("PDAL", "pdal-library", "Reads and processes lidar point clouds", "BSD-3-Clause", "https://pdal.io"),
    ("PDAL Python", "pdal", "PDAL pipelines, from Python", "BSD-3-Clause", "https://github.com/PDAL/python"),
    ("deck.gl", "deck.gl", "Draws the globe and the 3D point cloud in the browser", "MIT", "https://deck.gl"),
    ("pydeck", "pydeck", "deck.gl, from Python", "Apache-2.0", "https://deckgl.readthedocs.io"),
    ("Matplotlib", "matplotlib", "Plots, and the shaded relief", "PSF-style", "https://matplotlib.org"),
    ("JupyterLab", "jupyterlab", "This notebook", "BSD-3-Clause", "https://jupyter.org"),
    ("Python", "python", "The language holding it all together", "PSF-2.0", "https://python.org"),
]

DATA_FILES = ["middle-earth.png", "gazetteer.csv", "answer-key.csv", "countries.geojson", "cities.csv"]


def _version(key: str) -> str | None:
    """Installed version of one project, or None if it is missing."""
    if key == "deck.gl":
        # deck.gl is JavaScript. The copy we use is a file inside the pydeck package.
        from .globe import deckgl_file, deckgl_version

        if not deckgl_file().exists():
            return None
        return f"{deckgl_version() or 'installed'} (inside pydeck)"
    if key == "python":
        return sys.version.split()[0]
    if key == "tesseract":
        program = shutil.which("tesseract")
        if not program:
            return None
        banner = subprocess.run([program, "--version"], capture_output=True, text=True)
        return (banner.stdout or banner.stderr).split()[1]
    if key == "proj":
        import pyproj

        return pyproj.proj_version_str
    if key == "gdal":
        import rasterio

        return rasterio.__gdal_version__
    if key == "pdfminer":
        # conda-forge installs pdfminer.six under two names, and one of them
        # says it is version 0.0.0. Which of the two Python reads first differs
        # from one computer to the next, so read both and ignore the placeholder.
        importlib.import_module(key)  # an error here means it is missing
        versions = {found.version for found in importlib.metadata.distributions(name="pdfminer.six")}
        return max(versions - {"0.0.0"}, default="installed")
    if key == "pdal-library":
        import pdal

        return str(pdal.info.version)
    module = importlib.import_module(key)
    return str(getattr(module, "__version__", "installed"))


def check() -> bool:
    """Print a checklist of everything the workshop needs. True if all is well."""
    problems = []
    print("Checking your setup for Mapping Middle-earth\n")
    for name, key, _, _, _ in PROJECTS:
        try:
            version = _version(key)
        except Exception as error:  # a missing or broken install
            version, detail = None, f"{type(error).__name__}: {error}"
        else:
            detail = "not found"
        if version:
            print(f"  ok      {name:<13} {version}")
        else:
            print(f"  MISSING {name:<13} {detail}")
            problems.append(name)

    # Tesseract needs its English language file to read English place names.
    program = shutil.which("tesseract")
    if program:
        listing = subprocess.run([program, "--list-langs"], capture_output=True, text=True)
        if "eng" not in (listing.stdout + listing.stderr).split():
            print("  MISSING Tesseract English language data ('eng')")
            problems.append("Tesseract English data")

    for filename in DATA_FILES:
        if not (DATA / filename).exists():
            print(f"  MISSING data/{filename}")
            problems.append(f"data/{filename}")

    if problems:
        print(f"\n{len(problems)} problem(s): {', '.join(problems)}")
        print("Run the setup script again (./setup.sh or setup.bat), then restart the notebook kernel.")
        print("Still stuck? Open the repository in GitHub Codespaces instead: see README.md.")
        return False
    print("\nAll set. Welcome to Middle-earth.")
    return True


def credits():
    """A table of every open source project used, with its version and licence."""
    import pandas as pd

    rows = []
    for name, key, role, licence, url in PROJECTS:
        try:
            version = _version(key)
        except Exception:
            version = None
        rows.append({"project": name, "version": version or "missing", "what it does here": role,
                     "licence": licence, "home": url})
    return pd.DataFrame(rows).set_index("project")

