"""Helper library for the Maptime Seattle workshop "Mapping Middle-earth".

The notebook imports the open source libraries directly so you can see them
at work. This package only holds the plumbing that would otherwise clutter
the tutorial. Every helper says in its docstring which library it leans on.

    from middle_earth import ocr, georef, globe, terrain, lidar
"""

import os
import sys
from pathlib import Path


def _put_environment_on_path() -> None:
    """Make sure programs installed next to Python (such as Tesseract) can be found.

    OCRmyPDF runs the ``tesseract`` program, which lives in the same
    environment as Python. Editors such as VS Code can start a notebook
    without "activating" that environment, and then Tesseract is not found.
    Adding the environment's own folders to PATH fixes that, harmlessly.
    """
    prefix = Path(sys.prefix)
    folders = [prefix / "bin", prefix / "Library" / "bin", prefix / "Scripts", prefix]
    current = os.environ.get("PATH", "").split(os.pathsep)
    missing = [str(f) for f in folders if f.is_dir() and str(f) not in current]
    if missing:
        os.environ["PATH"] = os.pathsep.join(missing + current)


_put_environment_on_path()

# OCRmyPDF limits how many threads Tesseract may use. On some systems the
# threading library then prints a harmless but alarming "OMP: Warning #96".
# This switches that message off.
os.environ.setdefault("KMP_WARNINGS", "0")

from .checks import check, credits  # noqa: E402
from .paths import DATA, MAP_IMAGE, OUTPUT, ROOT  # noqa: E402

__all__ = ["DATA", "MAP_IMAGE", "OUTPUT", "ROOT", "check", "credits"]
