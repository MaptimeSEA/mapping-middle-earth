"""Where things live in this repository."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"        # small files shipped with the workshop
OUTPUT = ROOT / "output"    # everything the notebook creates (safe to delete)

OUTPUT.mkdir(exist_ok=True)

MAP_IMAGE = DATA / "middle-earth.png"
