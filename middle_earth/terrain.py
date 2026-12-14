"""Part 3 helpers: a height map (DEM) for Middle-earth, read from the map's colours.

The map shows *where* the mountains, rivers and sea are, but not how high
anything is. These helpers invent heights that agree with the map:

* ``read_inks``   sort the map's pixels into sea, mountains, rivers, lakes, forest  (NumPy, SciPy)
* ``show_inks``   a picture of what was read                                    (Matplotlib)
* ``build_dem``   heights in metres, one for every pixel of the map              (NumPy, SciPy)
* ``COLOURS``     a Matplotlib colour scale for drawing heights, sea to snow

The rules ``build_dem`` follows are listed in its docstring. Every distance
in them is in kilometres, turned into pixels with the scale from Part 2.

The ink colours, like those in ``ocr.isolate_ink``, are tuned to the
workshop map. A different map will probably need different ones.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from matplotlib.colors import LinearSegmentedColormap

# Where Mount Doom is drawn on the workshop map, as (column, row) of the
# middle of its little pink shape. (Its label, which OCR finds, sits beside it.)
MOUNT_DOOM = (2869, 1810)

# Tolkien gives Mount Doom's shape in words: a huge base rising about 3,000 feet
# above the plain, a central cone half as high again on top of that, and a
# jagged crater. The widths are ours; the map draws it as a blob.
FOOT = 0.3048
DOOM_BASE_HEIGHT = 3000 * FOOT          # 914 m
DOOM_CONE_HEIGHT = 1500 * FOOT          # 457 m
DOOM_BASE_RADIUS = 6000                 # metres: where the base meets the plain
DOOM_SHOULDER_RADIUS = 1800             # the top of the base, around the foot of the cone
DOOM_CONE_RADIUS = 1300                 # the foot of the cone
DOOM_CRATER_RADIUS = 350                # the rim of the crater
DOOM_CRATER_DEPTH = 150

SEED = 3019  # the year of the Third Age in which the Ring went into the fire

_SHRINK = 2  # build_dem works on a grid this many times coarser, then enlarges the result


@dataclass
class Inks:
    """What ``read_inks`` found: one True/False grid per kind of thing, the size of the map."""

    sea: np.ndarray
    mountains: np.ndarray
    rivers: np.ndarray
    lakes: np.ndarray
    forest: np.ndarray

    @property
    def land(self) -> np.ndarray:
        return ~self.sea

    @property
    def shape(self) -> tuple[int, int]:
        return self.sea.shape


def _disk(radius: int) -> np.ndarray:
    y, x = np.ogrid[-radius:radius + 1, -radius:radius + 1]
    return x * x + y * y <= radius * radius


def _drop_small(mask: np.ndarray, min_pixels: int) -> np.ndarray:
    """Remove the connected patches of ``mask`` smaller than ``min_pixels``."""
    from scipy import ndimage

    labels, count = ndimage.label(mask)
    if count == 0:
        return mask
    sizes = np.bincount(labels.ravel(), minlength=count + 1)
    keep = sizes >= min_pixels
    keep[0] = False
    return keep[labels]


def read_inks(map_image) -> Inks:
    """Sort the map's pixels by what they show, using their colour.

    * **Coastline**: the thick dark blue line. Rivers are the thin blue lines,
      and any thick blue line that runs inland, away from the sea.
    * **Sea**: the coastline is only a line, so which side is sea? Pour paint
      in at the left edge of the map, which is ocean, and let it spread until
      it meets the coastline, like a paint program's bucket fill. Everything
      the paint reaches is sea.
    * **Mountains**: the pink fills, with their red outlines and the red names
      written inside them.
    * **Lakes**: the lavender fills. **Forest**: the green fills.
    """
    from PIL import Image
    from scipy import ndimage

    r, g, b = np.moveaxis(np.asarray(Image.open(map_image).convert("RGB")).astype(np.int16), -1, 0)
    blue_line = (b > 140) & (b - r > 60) & (r < 110) & (g < 110)
    lavender = (b > 210) & (r > 120) & (g > 120) & (b - r > 50)
    pink = (abs(r - 239) < 18) & (abs(g - 205) < 18) & (abs(b - 186) < 18)
    red = (r > 120) & (g < 80) & (b < 80)
    green = (g - r > 50) & (g - b > 50)
    del r, g, b

    # The coastline is the only blue line thick enough to survive being thinned
    # by four pixels on every side.
    coast = _drop_small(ndimage.binary_opening(blue_line, _disk(4)), 5000)
    # It runs off the top and bottom of the map but stops a few pixels short of
    # the edge. Carry each end out to the edge, or the paint would leak round it.
    for edge in (coast, coast[::-1], coast.T, coast.T[::-1]):     # views: top, bottom, left, right
        strip = edge[:40]
        for col in np.flatnonzero(strip.any(axis=0)):
            edge[:strip[:, col].argmax(), col] = True

    # Bucket fill from the left edge.
    regions, _ = ndimage.label(~coast)
    sea = np.isin(regions, np.setdiff1d(regions[:, 0], [0]))
    # The coastline itself is several kilometres wide: give each half to its own side.
    land_only = ~sea & ~coast
    to_sea = ndimage.distance_transform_cdt(~sea, metric="chessboard")
    sea |= coast & (to_sea < ndimage.distance_transform_cdt(~land_only, metric="chessboard"))
    # Some rivers are drawn as thick as the coast (the Lune, the lower Anduin).
    # Thick blue lines far from the sea are those: broad rivers, not coastline.
    broad_rivers = coast & ~sea & (to_sea > 30)
    del to_sea, land_only, regions
    land = ~sea

    lakes = ndimage.binary_fill_holes(ndimage.binary_closing(lavender, _disk(3)))
    lakes = _drop_small(lakes & land, 300)

    # Rivers: the other blue lines. Letters (R.Lune ...) are blue too, but short.
    rivers = _drop_small(blue_line & ~ndimage.binary_dilation(coast, _disk(2)), 600)
    # A broad river carries on as a thin one somewhere. Scraps of thick line that
    # touch no thin river are just places where the coastline doubles back.
    pieces, _ = ndimage.label(broad_rivers)
    joined = np.unique(pieces[ndimage.binary_dilation(rivers, iterations=4) & broad_rivers])
    broad_rivers = np.isin(pieces, joined[joined > 0])
    rivers = (rivers | broad_rivers) & land & ~lakes

    near_pink = ndimage.binary_dilation(pink, iterations=6)
    mountains = ndimage.binary_closing(pink | (red & near_pink), _disk(3))
    # Names written across a range, in any colour, leave gaps. Anything that is
    # mostly surrounded by mountain is mountain.
    mountains |= ndimage.uniform_filter(mountains.astype(np.float32), size=31) > 0.6
    mountains = _drop_small(ndimage.binary_fill_holes(mountains) & land, 200)
    forest = ndimage.binary_fill_holes(green) & land
    return Inks(sea=sea, mountains=mountains, rivers=rivers, lakes=lakes, forest=forest)


# Colours for a height map, from the deep sea (-4,000 m) to snowy peaks
# (4,000 m), with sea level exactly halfway. Use with vmin=-4000, vmax=4000.
COLOURS = LinearSegmentedColormap.from_list("middle-earth-relief", [
    (0.0, "#16406b"), (0.31, "#3f78ad"), (0.475, "#8fbde0"), (0.4999, "#b7d7ee"),        # sea
    (0.5, "#5e8f52"), (0.525, "#86ad63"), (0.5625, "#b9c98a"), (0.625, "#ddd3a0"),      # lowlands
    (0.75, "#b88a5a"), (0.875, "#8f6d58"), (0.95, "#c9c2bb"), (1.0, "#ffffff"),         # mountains
], N=2048)

INK_COLOURS = {
    "land": "#f3efe2",
    "sea": "#a9cbe6",
    "forest": "#86b56f",
    "mountains": "#c49a72",
    "lakes": "#5f93d3",
    "rivers": "#2a5caa",
}


def show_inks(inks: Inks, title: str = "What the computer read from the map's colours"):
    """Draw the result of ``read_inks``, one colour per kind of thing."""
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    from scipy import ndimage

    picture = np.zeros(inks.shape, dtype=np.uint8)                    # 0 = land
    picture[inks.sea] = 1
    picture[inks.forest] = 2
    picture[inks.mountains] = 3
    picture[inks.lakes] = 4
    picture[ndimage.binary_dilation(inks.rivers, _disk(2))] = 5       # thicker, so they show when shrunk

    fig, ax = plt.subplots(figsize=(11, 8.7))
    ax.imshow(picture, cmap=ListedColormap(list(INK_COLOURS.values())), vmin=0, vmax=5, interpolation="antialiased")
    ax.legend(handles=[Patch(color=colour, label=name) for name, colour in INK_COLOURS.items()],
              loc="lower left", frameon=True)
    ax.set_title(title)
    ax.set_axis_off()
    plt.show()


def _shrink(mask: np.ndarray, how: str) -> np.ndarray:
    """Make a True/False grid ``_SHRINK`` times smaller.

    ``how="any"`` keeps thin lines (rivers); ``how="most"`` follows the majority.
    """
    k = _SHRINK
    rows, cols = mask.shape
    padded = np.pad(mask, ((0, -rows % k), (0, -cols % k)), mode="edge")
    blocks = padded.reshape(padded.shape[0] // k, k, padded.shape[1] // k, k)
    return blocks.any(axis=(1, 3)) if how == "any" else blocks.mean(axis=(1, 3)) >= 0.5


def fractal_noise(shape, beta: float, rng, longest: float | None = None) -> np.ndarray:
    """Random bumps at every size at once, like real terrain.

    White noise is made "rougher" or "smoother" in the frequency domain (NumPy's
    FFT): big bumps are kept strong and small ones weak. ``beta`` sets how fast
    the small ones fade: about 2 is rugged, 3 is rolling. Bumps wider than
    ``longest`` pixels are left out. Mean 0, spread 1.
    """
    fy = np.fft.fftfreq(shape[0])[:, None]
    fx = np.fft.rfftfreq(shape[1])[None, :]
    frequency = np.hypot(fx, fy)
    frequency[0, 0] = 1
    spectrum = (rng.standard_normal(frequency.shape) + 1j * rng.standard_normal(frequency.shape))
    spectrum /= frequency ** (beta / 2)
    spectrum[0, 0] = 0
    if longest:
        spectrum[frequency < 1 / longest] = 0
    noise = np.fft.irfft2(spectrum, s=shape)
    return (noise - noise.mean()) / noise.std()


def doom_height(distance) -> np.ndarray:
    """Height of Mount Doom above the plain, in metres, at a distance (metres) from its middle."""
    r = np.asarray(distance, dtype=float)
    base = DOOM_BASE_HEIGHT * np.clip((DOOM_BASE_RADIUS - r) / (DOOM_BASE_RADIUS - DOOM_SHOULDER_RADIUS), 0, 1) ** 1.6
    cone = DOOM_CONE_HEIGHT * np.clip((DOOM_CONE_RADIUS - r) / (DOOM_CONE_RADIUS - DOOM_CRATER_RADIUS), 0, 1) ** 1.2
    crater = DOOM_CRATER_DEPTH * np.clip(1 - (r / DOOM_CRATER_RADIUS) ** 2, 0, 1)
    return base + cone - crater


def build_dem(inks: Inks, metres_per_pixel: float, seed: int = SEED) -> np.ndarray:
    """Invent a height, in metres above sea level, for every pixel of the map.

    The rules, each taken from something the map shows:

    1. **Land rises inland.** Just above sea level at the coast, climbing
       gently to about 400 m over the first hundred or so kilometres.
    2. **Rivers run in valleys.** Land near a river is lower, and the river
       cuts a channel of its own.
    3. **Mountain ranges have a spine.** Inside each pink shape, height climbs
       from the edge to a crest down the middle. Wide ranges stand taller
       (up to about 4,000 m) than small hills, and foothills spill out around them.
    4. **The sea gets deeper** away from the shore, down to about 3,000 m.
    5. **Lakes are flat**, at the level of their lowest shore.
    6. **Nothing is smooth.** Fractal noise, bumps of every size at once, gives
       the land its roughness and the peaks their crags.
    7. **Mount Doom** is built from Tolkien's description of it.

    The noise is random, but it starts from a fixed ``seed``, so everyone gets
    the same Middle-earth. Change the seed for a different one.
    """
    from scipy import ndimage

    km = 1000 / (metres_per_pixel * _SHRINK)          # kilometres -> pixels of the coarse grid
    sea = _shrink(inks.sea, "most")
    land = ~sea
    mountains = _shrink(inks.mountains & ~_near_mount_doom(inks.mountains), "most")
    rivers = _shrink(inks.rivers, "any") & land
    lakes = _shrink(inks.lakes, "most") & land

    rng = np.random.default_rng(seed)
    rolling = fractal_noise(sea.shape, 3.0, rng)
    rough = fractal_noise(sea.shape, 2.7, rng)
    crags = (1 - np.clip(abs(fractal_noise(sea.shape, 2.6, rng)) / 2.5, 0, 1)) ** 2

    # How far is every pixel from things? (SciPy's distance transform, in coarse pixels.)
    from_sea = ndimage.distance_transform_edt(land) / km               # km inland
    from_land = ndimage.distance_transform_edt(sea) / km               # km out to sea
    from_river = ndimage.distance_transform_edt(~rivers) / km
    from_range = ndimage.distance_transform_edt(~mountains) / km       # km outside the nearest range
    into_range = ndimage.distance_transform_edt(mountains) / km        # km inside it

    # 1, 2: lowlands
    height = 15 + 380 * (1 - np.exp(-from_sea / 110))
    height += 110 * rolling * (1 - np.exp(-from_sea / 20))
    height *= 0.5 + 0.5 * (1 - np.exp(-from_river / 24))
    height += 500 * np.exp(-from_range / 11) * (0.7 + 0.3 * rough)
    height -= 45 * np.exp(-(from_river / 2) ** 2)

    # 3: mountains. "The middle" is judged within 32 km, so a range keeps its spine where it narrows.
    half_width = ndimage.maximum_filter(into_range, size=int(65 * km) | 1)
    spine = np.where(mountains, into_range / np.maximum(half_width, 1e-6), 0)
    tallness = 1 - np.exp(-half_width / 17.6)
    height += np.where(mountains, (350 + 3300 * tallness) * spine ** 0.8 * (0.55 + 0.45 * crags)
                       + 180 * rough * spine, 0)
    height = np.maximum(height, 2.0)

    # 4: the sea floor
    height = np.where(land, height, -(25 + 3200 * (1 - np.exp(-from_land / 128)) + 60 * rough))

    # 5: lakes
    lake_labels, _ = ndimage.label(lakes)
    for number, box in enumerate(ndimage.find_objects(lake_labels), start=1):
        box = tuple(slice(max(s.start - 4, 0), s.stop + 4) for s in box)
        lake = lake_labels[box] == number
        shore = ndimage.binary_dilation(lake, _disk(2)) & ~lake & land[box]
        if shore.any():
            height[box][lake] = np.percentile(height[box][shore], 5)

    # Back to the size of the map, smoothly (cubic spline), and soften the pixel steps.
    rows, cols = inks.shape
    height = ndimage.zoom(height.astype("float32"), _SHRINK, order=3)[:rows, :cols]
    height = ndimage.gaussian_filter(height, 1.0)

    # 5 again: smoothing ripples the lakes a little, so flatten them once more.
    lake_labels, _ = ndimage.label(inks.lakes)
    for number, box in enumerate(ndimage.find_objects(lake_labels), start=1):
        lake = lake_labels[box] == number
        height[box][lake] = np.median(height[box][lake])

    # 7: Mount Doom, on top of the plain of Gorgoroth.
    window, cone = _doom_window(inks.shape, metres_per_pixel)
    height[window] += cone
    return height


def _near_mount_doom(mountains: np.ndarray, radius: int = 220) -> np.ndarray:
    """The small pink shape (and red label) that stands for Mount Doom, so it can be replaced."""
    from scipy import ndimage

    labels, count = ndimage.label(mountains)
    near = np.zeros(count + 1, dtype=bool)
    col, row = MOUNT_DOOM
    for number, box in enumerate(ndimage.find_objects(labels), start=1):
        rows = np.arange(box[0].start, box[0].stop)
        cols = np.arange(box[1].start, box[1].stop)
        small = (box[0].stop - box[0].start) * (box[1].stop - box[1].start) < 20_000
        middle = math.hypot(cols.mean() - col, rows.mean() - row)
        near[number] = small and middle < radius
    return near[labels]


def _doom_window(shape, metres_per_pixel: float):
    """The part of the map Mount Doom stands on, and its height above the plain there.

    Returns a pair of slices (rows, columns) and an array of heights to add.
    Pixel (column, row) covers the square from (column, row) to (column + 1,
    row + 1), so its middle is half a pixel in.
    """
    col, row = MOUNT_DOOM
    reach = math.ceil(DOOM_BASE_RADIUS / metres_per_pixel) + 2
    window = (slice(max(row - reach, 0), min(row + reach + 1, shape[0])),
              slice(max(col - reach, 0), min(col + reach + 1, shape[1])))
    rows, cols = np.ogrid[window[0], window[1]]
    distance = np.hypot(cols + 0.5 - (col + 0.5), rows + 0.5 - (row + 0.5)) * metres_per_pixel
    return window, doom_height(distance).astype("float32")


def doom_centre(transform) -> tuple[float, float]:
    """Mount Doom's middle in the map's coordinates, given the map's affine transform."""
    col, row = MOUNT_DOOM
    return transform @ (col + 0.5, row + 0.5)
