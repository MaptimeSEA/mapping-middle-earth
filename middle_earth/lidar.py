"""Part 3 helpers: a pretend lidar survey over Middle-earth, and a 3D view of it.

The notebook writes the PDAL pipeline itself. These helpers cover:

* ``survey``            fly a pretend survey over a DEM and save it as a LAZ file  (NumPy, SciPy, PDAL)
* ``view_3d``           an interactive 3D point cloud                            (pydeck / deck.gl)
* ``compare_surfaces``  surface models side by side, on one colour scale         (rasterio, Matplotlib)
"""

from __future__ import annotations

import math

import numpy as np

from . import terrain
from .globe import inline, show

# The standard lidar point classes (ASPRS), with colours for drawing them.
# Classes 64 to 255 are left for anyone to define. We use 64 for lava.
CLASSES = {
    1: ("unclassified", (150, 150, 150)),
    2: ("ground", (166, 124, 82)),
    3: ("low vegetation", (144, 200, 100)),
    4: ("medium vegetation", (80, 170, 80)),
    5: ("high vegetation", (30, 120, 50)),
    6: ("building", (220, 80, 60)),
    7: ("low noise", (255, 0, 255)),
    9: ("water", (70, 130, 220)),
    17: ("bridge deck", (240, 200, 60)),
    18: ("high noise", (255, 0, 255)),
    64: ("lava", (255, 90, 0)),
}

GROUND, LOW_NOISE, WATER, HIGH_NOISE, LAVA = 2, 7, 9, 18, 64


def survey(dem_path, laz_path, centre=None, size: float = 14_000, spacing: float = 22.0,
           seed: int = terrain.SEED) -> tuple[float, float]:
    """Fly a pretend lidar survey over a DEM, and save what it "measured" as a LAZ file.

    A real survey aircraft fires laser pulses at the ground and records where
    each one bounced back. This does the same sum without the aircraft: it
    picks spots about ``spacing`` metres apart over a square ``size`` metres
    wide, and reads the height of the DEM at each one (SciPy interpolates
    between its pixels). Then it adds what a real survey would see and a DEM
    800 m to the pixel cannot show:

    * small bumps and gullies, to go with the big ones the DEM already has;
    * at Mount Doom, the mountain at full detail: crater, lava and all;
    * water, flat, wherever the DEM is below sea level;
    * junk: smoke, things flying past and the odd bad reading below the
      ground, labelled as noise just as surveyors would label birds.

    ``centre`` is (east, north) in the DEM's coordinate system, or a point
    from a GeoDataFrame in that system, such as ``places.geometry["Moria"]``.
    Mount Doom unless you say otherwise. The survey is in the DEM's
    coordinate system too. Returns the centre. PDAL writes the file.
    """
    import pdal
    import rasterio
    from rasterio.windows import Window
    from scipy import ndimage

    rng = np.random.default_rng(seed)
    with rasterio.open(dem_path) as dem:
        doom = terrain.doom_centre(dem.transform)
        if centre is None:
            centre = doom
        elif hasattr(centre, "x"):                                      # a Shapely point
            centre = (centre.x, centre.y)
        east, north = float(centre[0]), float(centre[1])
        pixel = abs(dem.transform.a)
        # Read the DEM in and around the square: the corner pixels, then four more on every side.
        left, top = ~dem.transform @ (east - size / 2, north + size / 2)
        right, bottom = ~dem.transform @ (east + size / 2, north - size / 2)
        window = Window(math.floor(left) - 4, math.floor(top) - 4,
                        math.ceil(right) - math.floor(left) + 8, math.ceil(bottom) - math.floor(top) + 8)
        heights = dem.read(1, window=window, boundless=True, fill_value=0).astype(float)
        to_pixel = ~dem.window_transform(window)
        crs = dem.crs.to_wkt()

    # Where the pulses land: one in every spacing x spacing square, somewhere inside it.
    across = int(size // spacing)
    grid_x, grid_y = np.meshgrid(np.arange(across), np.arange(across))
    x = (east - size / 2 + (grid_x + rng.random(grid_x.shape)) * spacing).ravel()
    y = (north - size / 2 + (grid_y + rng.random(grid_y.shape)) * spacing).ravel()

    # Mount Doom is in the DEM as a cone 800 m to the pixel. Take that out
    # before reading heights between the pixels, and put the full-detail
    # mountain back afterwards.
    cols, rows = np.meshgrid(np.arange(heights.shape[1]) + 0.5, np.arange(heights.shape[0]) + 0.5)
    pixel_x, pixel_y = ~to_pixel @ (cols, rows)
    heights -= terrain.doom_height(np.hypot(pixel_x - doom[0], pixel_y - doom[1]))

    col, row = to_pixel @ (x, y)
    z = ndimage.map_coordinates(heights, [row - 0.5, col - 0.5], order=3, mode="nearest")
    plain = z.copy()
    from_doom = np.hypot(x - doom[0], y - doom[1])
    angle = np.arctan2(y - doom[1], x - doom[0])
    z += _mount_doom(from_doom, angle, rng)

    # Bumps smaller than the DEM's pixels: noise on a 20 m grid, read at every spot.
    cell = 20.0
    cells = int((size + 2 * cell) // cell) + 2
    bumps = terrain.fractal_noise((cells, cells), 2.4, rng, longest=2 * pixel / cell)
    bumps = ndimage.map_coordinates(
        bumps, [(y - (north - size / 2 - cell)) / cell, (x - (east - size / 2 - cell)) / cell], order=1, mode="nearest")
    z += bumps * (6 + 0.012 * (z - plain))

    classification = np.full(z.size, GROUND, dtype=np.uint8)
    intensity = rng.normal(45, 8, z.size)                             # dark rock and ash
    water = plain < 0
    z[water] = 0.0
    classification[water] = WATER
    intensity[water] = rng.normal(8, 2, water.sum())
    crater, flows = _lava(from_doom, angle)
    if crater.any():
        z[crater] = np.percentile(z[crater], 20)                         # a lake of lava is flat
    z[flows] += 4                                                       # flows lie on top of the slope
    lava = crater | flows
    classification[lava] = LAVA
    intensity[lava] = rng.normal(240, 15, lava.sum())

    # The junk. Smoke rises from the crater and drifts west; a few winged shapes
    # wheel overhead; and a handful of readings go wrong and land underground.
    summit = terrain.DOOM_BASE_HEIGHT + terrain.DOOM_CONE_HEIGHT + plain[from_doom.argmin()]
    junk = []
    if from_doom.min() < size:
        rise = rng.uniform(80, 2600, z.size // 60)
        spread = 60 + 0.35 * rise
        junk.append((doom[0] - 0.9 * rise + rng.normal(0, spread), doom[1] - 0.2 * rise + rng.normal(0, spread),
                     summit + rise, rng.normal(10, 3, rise.size)))
    for _ in range(5):
        cx, cy = rng.uniform(-0.4, 0.4, 2) * size + (east, north)
        cz = z.max() + rng.uniform(300, 1200)
        junk.append((cx + rng.normal(0, 8, 40), cy + rng.normal(0, 8, 40), cz + rng.normal(0, 3, 40),
                     rng.normal(30, 5, 40)))
    wrong = rng.choice(z.size, z.size // 2000, replace=False)
    junk_x, junk_y, junk_z, junk_intensity = (np.concatenate(parts) for parts in zip(*junk))
    classification[wrong] = LOW_NOISE
    z[wrong] -= rng.uniform(20, 300, wrong.size)

    points = np.zeros(z.size + junk_z.size, dtype=[
        ("X", "f8"), ("Y", "f8"), ("Z", "f8"), ("Intensity", "u2"),
        ("ReturnNumber", "u1"), ("NumberOfReturns", "u1"), ("Classification", "u1"), ("Synthetic", "u1"),
    ])
    points["X"] = np.concatenate([x, junk_x])
    points["Y"] = np.concatenate([y, junk_y])
    points["Z"] = np.concatenate([z, junk_z])
    points["Intensity"] = np.clip(np.concatenate([intensity, junk_intensity]), 0, 255).round()
    points["ReturnNumber"] = points["NumberOfReturns"] = 1
    points["Classification"] = np.concatenate([classification, np.full(junk_z.size, HIGH_NOISE, np.uint8)])
    # The LAS format has a flag for points that no laser measured. Every one of ours is.
    points["Synthetic"] = 1

    # LAS 1.4, point format 6: the version and layout the USGS uses for its own surveys.
    writer = pdal.Writer.las(
        filename=str(laz_path), a_srs=crs, compression="true", minor_version=4, dataformat_id=6,
        scale_x=0.01, scale_y=0.01, scale_z=0.01, offset_x="auto", offset_y="auto", offset_z="auto",
    )
    writer.pipeline(points).execute()
    return east, north


def _mount_doom(distance, angle, rng):
    """Mount Doom's height above the plain, with a jagged rim and gullies down its sides."""
    height = terrain.doom_height(distance)
    rim = terrain.DOOM_CRATER_RADIUS
    phases = rng.uniform(0, 2 * np.pi, 3)
    jags = sum(np.sin(k * angle + p) / k for k, p in zip((3, 7, 13), phases))
    height += 45 * jags * np.exp(-((distance - rim) / 110) ** 2)
    flank = np.clip((distance - rim) / (terrain.DOOM_BASE_RADIUS - rim), 0, 1)
    wander = 0.5 * np.sin(distance / 700)
    gullies = np.maximum(np.cos(23 * angle + wander), 0) ** 8
    return height - 45 * np.sin(np.pi * flank) * gullies


def _lava(distance, angle):
    """Where the lava is: a lake in the crater, and three flows down the mountain's sides.

    Returns two True/False arrays: (in the crater, in a flow).
    """
    in_crater = distance < 0.75 * terrain.DOOM_CRATER_RADIUS
    flows = np.zeros(distance.shape, dtype=bool)
    for heading in (-2.2, -0.4, 2.6):                                  # which way each flow runs, in radians
        course = heading + 0.25 * np.sin(distance / 900)
        off = np.abs(np.angle(np.exp(1j * (angle - course)))) * distance
        reach = (distance > terrain.DOOM_CRATER_RADIUS) & (distance < 5200)
        flows |= reach & (off < 35 + 0.012 * distance)
    return in_crater, flows


def view_3d(points, color_by: str = "height", max_points: int = 120_000, point_size: float = 2.0,
            exaggerate: float = 1.0):
    """An interactive 3D view of a lidar point cloud. Drag to orbit, scroll to zoom.

    ``points`` is the array PDAL returns (``pipeline.arrays[0]``), with X and
    Y in metres. ``color_by`` is ``"height"`` or ``"class"`` (ground,
    water, noise ...). Large clouds are thinned to ``max_points`` so the
    browser stays quick. ``exaggerate`` stretches heights, which helps a big
    gentle landscape show its shape. Drawn with pydeck's PointCloudLayer, and
    put on the screen by ``globe.show``, so it needs no internet.
    """
    import pandas as pd
    import pydeck as pdk
    from matplotlib import colormaps

    if len(points) > max_points:
        keep = np.random.default_rng(0).choice(len(points), max_points, replace=False)
        points = points[np.sort(keep)]

    x, y, z = points["X"], points["Y"], points["Z"]
    low, high = np.percentile(z, [0.5, 99.9])
    # Stretch the colours over the bulk of the points, so a few very high
    # ones (smoke, say) do not leave everything else the same shade.
    top = np.percentile(z, 99.5)
    shade = np.clip((z - low) / max(top - low, 1e-6), 0, 1)
    if color_by == "class":
        rgb = np.array([CLASSES.get(int(c), CLASSES[1])[1] for c in points["Classification"]])
        rgb = (rgb * (0.55 + 0.45 * shade[:, None])).astype(int)    # darker low down, so the shape shows
    elif color_by == "height":
        rgb = (colormaps["turbo"](shade)[:, :3] * 255).astype(int)
    else:
        raise ValueError("color_by must be 'height' or 'class'")

    # Positions relative to the middle of the scene keep the numbers small,
    # and a packed CSV keeps the notebook output small.
    cloud = pd.DataFrame(
        {
            "x": np.round(x - x.mean(), 1),
            "y": np.round(y - y.mean(), 1),
            "z": np.round((z - low) * exaggerate, 1),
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
            target=[0, 0, float(high - low) * exaggerate / 3],
            rotation_x=28, rotation_orbit=-35,
            zoom=math.log2(650 / extent),
        ),
        map_provider=None,
        height=560,
    )
    show(deck)


def compare_surfaces(*paths, titles=None, same_scale: bool = True, figsize=(14, 6.5)):
    """Draw surface models (GeoTIFFs of heights) side by side, to compare them.

    With ``same_scale`` (the default) every panel uses the colour scale of
    the *first* surface, so one colour means one height in every panel, and
    any height outside the first surface's range is drawn magenta, the colour
    of noise in ``view_3d``. Without it, each panel stretches its colours over
    its own heights, which is how most viewers show a single file.
    Squares that no point reached are left white. Uses rasterio and Matplotlib.
    """
    import matplotlib.pyplot as plt
    import rasterio
    from matplotlib import colormaps

    surfaces = []
    for path in paths:
        with rasterio.open(path) as surface:
            surfaces.append(surface.read(1, masked=True))
    titles = titles or [str(getattr(path, "name", path)) for path in paths]
    colours = colormaps["terrain"].with_extremes(over="magenta", under="magenta", bad="white")
    low, high = float(surfaces[0].min()), float(surfaces[0].max())

    fig, axes = plt.subplots(1, len(surfaces), figsize=figsize, squeeze=False)
    for ax, heights, title in zip(axes[0], surfaces, titles):
        vmin, vmax = (low, high) if same_scale else (float(heights.min()), float(heights.max()))
        image = ax.imshow(heights, cmap=colours, vmin=vmin, vmax=vmax)
        ax.set_title(f"{title}\nhighest {heights.max():,.0f} m, lowest {heights.min():,.0f} m, "
                     f"{heights.mask.mean():.0%} of squares empty", fontsize=10)
        ax.axis("off")
        fig.colorbar(image, ax=ax, shrink=0.75, extend="both" if same_scale else "neither", label="metres")
    fig.tight_layout()
    plt.show()
