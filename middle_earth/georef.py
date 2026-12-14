"""Part 2 helpers: UTM zones, warping, and checking our work against Tolkien.

The notebook builds the coordinate system and the georeference itself with
pyproj and rasterio. These helpers cover the repetitive parts:

* ``utm_zone``         which of the 60 UTM zones a point falls in   (pyproj)
* ``warp_to_utm``      cut a map into one GeoTIFF per UTM zone      (rasterio / GDAL)
* ``utm_coordinates``  give every place its UTM zone and metres     (pyproj)
* ``tolkien_check``    compare with Tolkien's own latitude notes    (pandas)
* ``nearest_cities``   which real city is each place closest to?    (GeoPandas)
* ``compare_projections``  measure the same things in two projections (pyproj)
* ``city``             look up a real city's longitude and latitude (Natural Earth)
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .paths import DATA

MILE = 1609.344          # metres in a mile
LEAGUE = 3 * MILE        # Tolkien's league is three miles

# "Hobbiton and Rivendell are taken (as intended) to be at about the latitude
# of Oxford" -- Tolkien, Letter 294. We pin Hobbiton to the centre of Oxford.
OXFORD = (-1.2577, 51.7520)  # (longitude, latitude)

# Where Maptime Seattle is, more or less.
SPACE_NEEDLE = (-122.3493, 47.6205)  # (longitude, latitude)


# --------------------------------------------------------------------------
# UTM: sixty flat maps that cover the world
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class UTMZone:
    """One of the 60 Universal Transverse Mercator zones (in one hemisphere)."""

    number: int       # 1 to 60, counting east from the 180 degree meridian
    hemisphere: str   # "N" or "S"

    @property
    def epsg(self) -> int:
        """The EPSG code: 326xx in the north, 327xx in the south."""
        return (32600 if self.hemisphere == "N" else 32700) + self.number

    @property
    def west(self) -> float:
        """Longitude of the zone's western edge."""
        return -180.0 + 6 * (self.number - 1)

    @property
    def east(self) -> float:
        return self.west + 6

    @property
    def central_meridian(self) -> float:
        return self.west + 3

    @property
    def crs(self):
        """The zone as a pyproj coordinate reference system."""
        import pyproj

        return pyproj.CRS.from_epsg(self.epsg)

    def __str__(self) -> str:
        return f"{self.number}{self.hemisphere}"


def utm_zone(lon: float, lat: float) -> UTMZone:
    """The UTM zone containing a point, anywhere in the world.

    Zones are six degrees of longitude wide and numbered eastwards from the
    180 degree meridian, so the whole rule is one line of arithmetic.
    (The handful of irregular zones around Norway and Svalbard are ignored.)
    """
    number = int(math.floor((lon + 180) / 6)) % 60 + 1
    return UTMZone(number, "N" if lat >= 0 else "S")


def utm_coordinates(places_lonlat) -> pd.DataFrame:
    """Give every place its own UTM zone, easting and northing (metres).

    ``places_lonlat`` is a GeoDataFrame of points in longitude/latitude
    (EPSG:4326). Each place is converted with pyproj into the zone it
    actually sits in, so places far apart get different zones.
    """
    import pyproj

    rows = []
    for name, point in places_lonlat.geometry.items():
        zone = utm_zone(point.x, point.y)
        to_utm = pyproj.Transformer.from_crs("EPSG:4326", zone.epsg, always_xy=True)
        easting, northing = to_utm.transform(point.x, point.y)
        rows.append(
            {
                "name": name,
                "lat": round(point.y, 3),
                "lon": round(point.x, 3),
                "utm_zone": str(zone),
                "epsg": zone.epsg,
                "easting": round(easting),
                "northing": round(northing),
            }
        )
    return pd.DataFrame(rows).set_index("name")


def warp_to_utm(source_tif, out_dir) -> pd.DataFrame:
    """Cut a georeferenced map into one GeoTIFF per UTM zone it touches.

    Each output file is in the standard coordinate system of its zone
    (for example ``EPSG:32630`` for zone 30N) and only contains the
    six-degree strip that belongs to that zone. Uses rasterio, which hands
    the work to GDAL's warper.

    Returns a table with one row per file written.
    """
    import numpy as np
    import rasterio
    from rasterio.features import geometry_mask
    from rasterio.transform import from_origin
    from rasterio.warp import Resampling, reproject, transform_bounds, transform_geom
    from shapely import segmentize
    from shapely.geometry import box, shape

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []

    with rasterio.open(source_tif) as source:
        resolution = source.res[0]
        west, south, east, north = transform_bounds(source.crs, "EPSG:4326", *source.bounds, densify_pts=41)
        hemisphere_lat = (south + north) / 2
        # The map's rectangle, with extra points along its edges so that it
        # bends correctly when moved into another projection.
        footprint = segmentize(box(*source.bounds), resolution * 20)

        first, last = utm_zone(west, hemisphere_lat), utm_zone(east, hemisphere_lat)
        for number in range(first.number, last.number + 1):
            zone = UTMZone(number, first.hemisphere)
            strip = segmentize(box(zone.west, south, zone.east, north), 0.1)
            strip_utm = shape(transform_geom("EPSG:4326", zone.crs.to_wkt(), strip.__geo_interface__))
            footprint_utm = shape(transform_geom(source.crs, zone.crs.to_wkt(), footprint.__geo_interface__))
            piece = strip_utm.intersection(footprint_utm)
            if piece.is_empty:
                continue

            left, bottom, right, top = piece.bounds
            width = max(1, math.ceil((right - left) / resolution))
            height = max(1, math.ceil((top - bottom) / resolution))
            transform = from_origin(left, top, resolution, resolution)

            pixels = np.zeros((4, height, width), dtype="uint8")
            for band in (1, 2, 3):
                reproject(
                    source=rasterio.band(source, band),
                    destination=pixels[band - 1],
                    dst_transform=transform,
                    dst_crs=zone.crs,
                    resampling=Resampling.bilinear,
                )
            # 4th band: transparent outside this zone's strip
            inside = geometry_mask([piece], out_shape=(height, width), transform=transform, invert=True)
            pixels[3] = inside * 255

            path = out_dir / f"middle-earth-utm-{zone}.tif"
            with rasterio.open(
                path, "w", driver="GTiff", width=width, height=height, count=4, dtype="uint8",
                crs=zone.crs, transform=transform, compress="deflate", photometric="RGB", alpha="YES",
            ) as tile:
                tile.write(pixels)
            written.append(
                {
                    "zone": str(zone),
                    "epsg": zone.epsg,
                    "from_lon": zone.west,
                    "to_lon": zone.east,
                    "width_px": width,
                    "height_px": height,
                    "file": str(path.relative_to(path.parent.parent.parent)) if path.is_absolute() else str(path),
                    "path": path,
                }
            )
    return pd.DataFrame(written).set_index("zone")


def show_utm_tiles(tiles: pd.DataFrame, figsize=(14, 7.5)):
    """Draw the UTM strips side by side, lined up by northing (Matplotlib).

    Every strip is drawn at the same scale in its own zone's metres. Eastings
    start again in every zone, so the strips are simply set next to each other
    with a small gap, like the peel of an orange laid flat.
    """
    import matplotlib.pyplot as plt
    import rasterio

    fig, ax = plt.subplots(figsize=figsize)
    gap, cursor = 60.0, 0.0  # km
    for zone, tile in tiles.iterrows():
        with rasterio.open(tile["path"]) as src:
            rgba = src.read().transpose(1, 2, 0)
            width_km = (src.bounds.right - src.bounds.left) / 1000
            bottom, top = src.bounds.bottom / 1000, src.bounds.top / 1000
        ax.imshow(rgba, extent=(cursor, cursor + width_km, bottom, top))
        ax.text(cursor + width_km / 2, top + 40, f"{zone}\nEPSG:{tile['epsg']}",
                ha="center", va="bottom", fontsize=9)
        cursor += width_km + gap
    ax.set_xlim(-gap, cursor)
    ax.autoscale(axis="y")
    ax.margins(y=0.08)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_ylabel("northing: km from the equator")
    ax.set_title("Middle-earth, cut into UTM zones", pad=38)
    for side in ("top", "right", "bottom"):
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    plt.show()


# --------------------------------------------------------------------------
# Checking our work
# --------------------------------------------------------------------------
# What Tolkien himself said about where Middle-earth sits on the real globe.
TOLKIEN_NOTES = [
    # place,          real-world reference,  its latitude, where he said it
    ("Hobbiton",      "Oxford",              51.752, "Letter 294"),
    ("Rivendell",     "Oxford",              51.752, "Letter 294"),
    ("Minas Tirith",  "Florence",            43.769, "Letter 294"),
    ("Minas Tirith",  "Ravenna",             44.418, "notes for Pauline Baynes"),
    ("Pelargir",      "Troy",                39.957, "Letter 294"),
    ("Umbar",         "Cyprus",              35.0,   "notes for Pauline Baynes"),
]


def tolkien_check(places_lonlat) -> pd.DataFrame:
    """Compare where our places landed with Tolkien's own latitude notes.

    Tolkien tied a few places to real-world latitudes: in a 1967 letter
    (no. 294 in his published Letters) and in notes written on a map for the
    illustrator Pauline Baynes. Places missing from the map are skipped.
    """
    rows = []
    for place, reference, latitude, source in TOLKIEN_NOTES:
        if place not in places_lonlat.index:
            continue
        ours = places_lonlat.geometry[place].y
        rows.append(
            {
                "place": place,
                "Tolkien says": f"latitude of {reference}",
                "source": source,
                "expected_lat": latitude,
                "our_lat": round(ours, 2),
                "miles_off": round((ours - latitude) * 111_195 / MILE),
            }
        )
    return pd.DataFrame(rows).set_index("place")


def nearest_cities(places, max_places: int | None = None) -> pd.DataFrame:
    """For each Middle-earth place, the nearest real-world city.

    Uses a GeoPandas spatial join (``sjoin_nearest``) against Natural Earth's
    list of cities. Distances are measured in the Middle-earth coordinate
    system, in metres, then shown in miles.
    """
    import geopandas as gpd

    cities = pd.read_csv(DATA / "cities.csv")
    cities = gpd.GeoDataFrame(
        cities, geometry=gpd.points_from_xy(cities.lon, cities.lat), crs="EPSG:4326"
    ).to_crs(places.crs)
    joined = gpd.sjoin_nearest(places[["kind", "geometry"]], cities[["city", "country", "geometry"]],
                               distance_col="metres")
    joined = joined[~joined.index.duplicated()]
    table = pd.DataFrame(
        {
            "kind": joined["kind"],
            "nearest city": joined["city"],
            "country": joined["country"],
            "miles away": (joined["metres"] / MILE).round().astype(int),
        }
    )
    return table.head(max_places) if max_places else table


def city(name: str) -> tuple[float, float]:
    """The (longitude, latitude) of a city, from the Natural Earth list in ``data/cities.csv``.

    Works offline. The list has about 1,250 of the world's larger cities;
    ask for one it does not have and it suggests the closest names it knows.
    """
    from rapidfuzz import process

    cities = pd.read_csv(DATA / "cities.csv")
    found = cities[cities["city"].str.lower() == name.lower()]
    if found.empty:
        close = [match for match, _, _ in process.extract(name, cities["city"], limit=5)]
        raise ValueError(f"{name!r} is not in data/cities.csv. Did you mean one of these? {', '.join(close)}")
    row = found.iloc[0]
    return float(row["lon"]), float(row["lat"])


def compare_projections(places, *crss, far_away) -> pd.DataFrame:
    """Read the same map with different projections, and measure the same things in each.

    ``places`` is the GeoDataFrame from section 2.4: points in metres from
    Bag End. The map is the same in every case; only the rule that turns
    those metres into the real world changes. Each projection in ``crss``
    must be centred on Bag End, as ours are. ``far_away`` is a distant
    (longitude, latitude), such as ``SPACE_NEEDLE``.

    For each projection it measures where Rivendell and Minas Tirith land,
    compared with Tolkien's notes, and how far and in which direction the
    map puts ``far_away`` from Bag End. The first column is the true value.
    Uses pyproj.
    """
    import pyproj

    geod = pyproj.Geod(ellps="WGS84")
    bag_end = pyproj.Transformer.from_crs(crss[0], "EPSG:4326", always_xy=True).transform(0, 0)
    bearing, _, metres = geod.inv(*bag_end, *far_away)
    notes = {(place, reference): latitude for place, reference, latitude, _ in TOLKIEN_NOTES}
    rows = {
        "Rivendell: miles north (+) or south (-) of Oxford's latitude": (0, "Rivendell", "Oxford"),
        "Minas Tirith: miles north (+) or south (-) of Florence's latitude": (0, "Minas Tirith", "Florence"),
        "far_away: miles from Bag End": (round(metres / MILE), None, None),
        "far_away: compass bearing from Bag End, in degrees": (round(bearing % 360), None, None),
    }
    table = pd.DataFrame({"true value": {row: true for row, (true, _, _) in rows.items()}})
    for crs in crss:
        lonlat = places.set_crs(crs, allow_override=True).to_crs("EPSG:4326")
        east, north = pyproj.Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(*far_away)
        column = {}
        for row, (_, place, reference) in rows.items():
            if place is not None:
                lat = lonlat.geometry[place].y if place in lonlat.index else float("nan")
                column[row] = round((lat - notes[(place, reference)]) * 111_195 / MILE)
            elif "miles" in row:
                column[row] = round(math.hypot(east, north) / MILE)
            else:
                column[row] = round(math.degrees(math.atan2(east, north)) % 360)
        table[pyproj.CRS(crs).name] = pd.Series(column)
    return table
