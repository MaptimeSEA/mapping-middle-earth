"""Rebuild the small data files in data/ from their original open sources.

You do NOT need to run this for the workshop: the results are already in
data/. It is here so anyone can see exactly where each file came from.

    pixi run python scripts/build_data.py            # everything
    pixi run python scripts/build_data.py map land   # just some parts

Sources and licences are listed in data/README.md.
"""

from __future__ import annotations

import io
import json
import sys
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
USER_AGENT = "mapping-middle-earth-workshop/1.0 (educational; data build script)"

MAP_URL = (
    "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b7/"
    "Sketch_Map_of_Middle-earth.svg/3840px-Sketch_Map_of_Middle-earth.svg.png"
)
NATURAL_EARTH = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/"
USGS_KING_COUNTY = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/WA_KingCo_1_2021/ept.json"


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def build_map():
    """Sketch map of Middle-earth by Ian Alexander (CC BY-SA 4.0, Wikimedia Commons).

    Changes made: rendered from SVG to PNG by Wikimedia, then flattened from a
    transparent background onto white (OCR tools cannot read transparent images).
    """
    from PIL import Image

    image = Image.open(io.BytesIO(fetch(MAP_URL))).convert("RGBA")
    white = Image.new("RGBA", image.size, (255, 255, 255, 255))
    white.alpha_composite(image)
    out = DATA / "middle-earth.png"
    white.convert("RGB").save(out, optimize=True)
    print(f"wrote {out.name}: {image.size[0]} x {image.size[1]} px")


def build_land():
    """Country outlines for the globe (Natural Earth 1:50m, public domain)."""
    countries = json.loads(fetch(NATURAL_EARTH + "ne_50m_admin_0_countries.geojson"))

    def rounded(coords):
        if isinstance(coords[0], (int, float)):
            return [round(coords[0], 2), round(coords[1], 2)]
        return [rounded(c) for c in coords]

    features = [
        {
            "type": "Feature",
            "properties": {"name": f["properties"]["NAME"]},
            "geometry": {"type": f["geometry"]["type"], "coordinates": rounded(f["geometry"]["coordinates"])},
        }
        for f in countries["features"]
    ]
    out = DATA / "countries.geojson"
    out.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")))
    print(f"wrote {out.name}: {len(features)} countries, {out.stat().st_size / 1e6:.1f} MB")


def build_cities():
    """Cities for 'what real place is this near?' (Natural Earth 1:50m, public domain)."""
    import csv

    sys.path.insert(0, str(DATA.parent))
    from middle_earth import georef

    places = json.loads(fetch(NATURAL_EARTH + "ne_50m_populated_places_simple.geojson"))
    rows = [
        (p["properties"]["name"], p["properties"]["adm0name"],
         round(p["geometry"]["coordinates"][0], 4), round(p["geometry"]["coordinates"][1], 4))
        for p in places["features"]
    ]
    # Natural Earth's 1:50m list has no Oxford. The workshop pins Hobbiton to
    # Oxford, so without it the notebook reports that Hobbiton's nearest city
    # is London, 52 miles away. This is the one row not from Natural Earth.
    if not any(row[:2] == ("Oxford", "United Kingdom") for row in rows):
        rows.append(("Oxford", "United Kingdom", *georef.OXFORD))
    rows.sort(key=lambda r: (r[1], r[0]))
    out = DATA / "cities.csv"
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["city", "country", "lon", "lat"])
        writer.writerows(rows)
    print(f"wrote {out.name}: {len(rows)} cities")


def build_lidar():
    """A small lidar sample around the Space Needle (USGS 3DEP, public domain).

    Offline fallback for Part 3, in case the venue wifi gives out.
    """
    import pdal

    sys.path.insert(0, str(DATA.parent))
    from middle_earth import lidar

    out = DATA / "seattle-center.laz"
    # Kept in the survey's own coordinates (web mercator), exactly as the live
    # service returns it, so the notebook's pipeline works on either source.
    pipeline = (
        pdal.Reader.ept(USGS_KING_COUNTY, bounds=lidar.box(*lidar.SPACE_NEEDLE, size=400), resolution=2.0)
        | pdal.Writer.las(str(out), compression="laszip", forward="header", a_srs="EPSG:3857",
                          scale_x=0.01, scale_y=0.01, scale_z=0.01,
                          offset_x="auto", offset_y="auto", offset_z="auto")
    )
    count = pipeline.execute()
    print(f"wrote {out.name}: {count:,} points, {out.stat().st_size / 1e6:.1f} MB")


PARTS = {"map": build_map, "land": build_land, "cities": build_cities, "lidar": build_lidar}

if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    for part in sys.argv[1:] or PARTS:
        PARTS[part]()
