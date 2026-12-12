"""Run the setup checklist:  python -m middle_earth   (or: pixi run check)"""

import sys

from .checks import check

sys.exit(0 if check() else 1)
