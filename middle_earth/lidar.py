"""Part 3 helpers: asking for a small box of lidar and looking at it in 3D.

The notebook writes the PDAL pipeline itself. These helpers cover:

* ``box``      a PDAL "bounds" string for a square around a point  (pyproj)
* ``view_3d``  an interactive 3D point cloud                       (pydeck / deck.gl)
"""

from __future__ import annotations

import math

from .georef import utm_zone
from .globe import inline, show
from .paths import DATA

# USGS 3D Elevation Program lidar for King County, Washington (flown 2021),
# stored as an Entwine Point Tile index on the AWS Open Data registry.
# Public domain. 31 billion points, and we will download a few hundred thousand.
USGS_KING_COUNTY = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/WA_KingCo_1_2021/ept.json"

SPACE_NEEDLE = (-122.3493, 47.6205)  # (longitude, latitude)

# The same box of points, saved in the repository in case the wifi is down.
SAMPLE = DATA / "seattle-center.laz"

# The standard lidar point classes (ASPRS), with colours for drawing them.
CLASSES = {
    1: ("unclassified", (150, 150, 150)),
    2: ("ground", (166, 124, 82)),
    3: ("low vegetation", (144, 200, 100)),
    4: ("medium vegetation", (80, 170, 80)),
    5: ("high vegetation", (30, 120, 50)),
    6: ("building", (220, 80, 60)),
    7: ("noise", (255, 0, 255)),
    9: ("water", (70, 130, 220)),
    17: ("bridge deck", (240, 200, 60)),
}


def box(lon: float, lat: float, size: float = 400) -> str:
    """A square ``size`` metres wide centred on a point, written the way PDAL wants.

    The square is measured in the point's own UTM zone, so ``size`` really
    is metres wherever in the world you ask. The result looks like
    ``([xmin, xmax], [ymin, ymax]) / EPSG:32610``.
    """
    import pyproj

    zone = utm_zone(lon, lat)
    easting, northing = pyproj.Transformer.from_crs("EPSG:4326", zone.epsg, always_xy=True).transform(lon, lat)
    half = size / 2
    return (
        f"([{easting - half:.1f}, {easting + half:.1f}], "
        f"[{northing - half:.1f}, {northing + half:.1f}]) / EPSG:{zone.epsg}"
    )


def view_3d(points, color_by: str = "height", max_points: int = 120_000, point_size: float = 2.0):
    """An interactive 3D view of a lidar point cloud. Drag to orbit, scroll to zoom.

    ``points`` is the array PDAL returns (``pipeline.arrays[0]``), with X and
    Y in metres. ``color_by`` is ``"height"`` or ``"class"`` (ground,
    vegetation, building ...). Large clouds are thinned to ``max_points`` so
    the browser stays quick. Drawn with pydeck's PointCloudLayer, and put on
    the screen by ``globe.show``, so it needs no internet.
    """
    import numpy as np
    import pandas as pd
    import pydeck as pdk
    from matplotlib import colormaps

    if len(points) > max_points:
        keep = np.random.default_rng(0).choice(len(points), max_points, replace=False)
        points = points[np.sort(keep)]

    x, y, z = points["X"], points["Y"], points["Z"]
    low, high = np.percentile(z, [0.5, 99.9])
    if color_by == "class":
        rgb = np.array([CLASSES.get(int(c), CLASSES[1])[1] for c in points["Classification"]])
    elif color_by == "height":
        # Stretch the colours over the bulk of the points, so one tall tower
        # does not leave everything else the same shade.
        top = np.percentile(z, 98)
        shade = np.clip((z - low) / max(top - low, 1e-6), 0, 1)
        rgb = (colormaps["turbo"](shade)[:, :3] * 255).astype(int)
    else:
        raise ValueError("color_by must be 'height' or 'class'")

    # Positions relative to the middle of the scene keep the numbers small,
    # and a packed CSV keeps the notebook output small.
    cloud = pd.DataFrame(
        {
            "x": np.round(x - x.mean(), 1),
            "y": np.round(y - y.mean(), 1),
            "z": np.round(z - low, 1),
            "r": rgb[:, 0], "g": rgb[:, 1], "b": rgb[:, 2],
        }
    )
    extent = float(max(np.ptp(x), np.ptp(y), 1.0))
    layer = pdk.Layer(
        "PointCloudLayer",
        data=inline(cloud.to_csv(index=False).encode(), "text/csv"),
        get_position=["x", "y", "z"],
        get_color=["r", "g", "b"],
        point_size=point_size,
    )
    deck = pdk.Deck(
        layers=[layer],
        views=[pdk.View(type="OrbitView", controller=True)],
        initial_view_state=pdk.ViewState(
            target=[0, 0, float(high - low) / 3],
            rotation_x=28, rotation_orbit=-35,
            zoom=math.log2(650 / extent),
        ),
        map_provider=None,
        height=560,
    )
    show(deck)
