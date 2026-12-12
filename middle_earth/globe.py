"""Layers for looking at Middle-earth on a globe with pydeck (deck.gl).

The notebook builds the ``pydeck.Deck`` itself and picks which layers go on
it. Each function here returns ready-made layers:

* ``earth``      oceans and country outlines        (Natural Earth data)
* ``drape``      a georeferenced map laid on top     (rasterio / GDAL warp)
* ``utm_zones``  the 60 UTM zone boundaries
* ``places``     dots and names for a GeoDataFrame   (GeoPandas)
* ``route``      the shortest path between two points (pyproj geodesic)
"""

from __future__ import annotations

import base64
import io

from .georef import UTMZone
from .ocr import KIND_COLOURS
from .paths import DATA

# '#d62728' -> (214, 39, 40)
KIND_COLOURS_RGB = {
    kind: tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5)) for kind, colour in KIND_COLOURS.items()
}

GLOBE_VIEW = "_GlobeView"  # deck.gl still marks its globe "experimental", hence the underscore


def _text(value: str):
    """Mark a string as plain text. pydeck otherwise reads strings as column names."""
    import pydeck as pdk

    return pdk.types.String(value)


def inline(content: bytes, mime_type: str):
    """Pack a file's bytes into a ``data:`` URL that deck.gl can load directly.

    Handing pydeck a big Python list makes the notebook output several times
    larger than the data itself; a packed file stays compact.
    """
    return _text(f"data:{mime_type};base64," + base64.b64encode(content).decode())


# deck.gl draws the globe as flat facets, so two layers lying on the surface
# can poke through each other. Surface layers are therefore painted strictly
# in order ("always") and dropped when they face away from the viewer
# ("back"), which keeps the far side of the Earth from showing through.
_ON_SURFACE = {"depthCompare": "always", "cullMode": "back"}
# Text is the opposite: it must not be dropped, and floats just above the surface.
_TEXT = {"cullMode": "none"}
_TEXT_HEIGHT = 20_000  # metres
_FONT = "Helvetica, Arial, sans-serif"


def earth(ocean=(196, 222, 240), land=(244, 241, 232), borders=(150, 150, 140)):
    """Two layers: a blue ball for the ocean, and the world's countries on top.

    Country outlines come from Natural Earth (public domain).
    """
    import pydeck as pdk
    from PIL import Image

    # The ocean is a tiny one-colour picture stretched over the whole world.
    buffer = io.BytesIO()
    Image.new("RGB", (4, 2), tuple(ocean)).save(buffer, format="PNG")
    ocean_layer = pdk.Layer(
        "BitmapLayer", id="ocean", bounds=[-180, -90, 180, 90],
        image=inline(buffer.getvalue(), "image/png"),
        parameters={"cullMode": "back"},
    )
    countries = (DATA / "countries.geojson").read_bytes()
    land_layer = pdk.Layer(
        "GeoJsonLayer", data=inline(countries, "application/json"), id="countries",
        stroked=True, filled=True,
        get_fill_color=list(land), get_line_color=list(borders),
        line_width_min_pixels=0.6, parameters=_ON_SURFACE,
    )
    return [ocean_layer, land_layer]


def drape(tif_path, opacity: float = 0.82, max_width: int = 2400):
    """Lay a georeferenced raster on the globe.

    The globe wants plain longitude/latitude, so the map is warped once more
    (rasterio, EPSG:4326) and handed to deck.gl as a picture with corner
    coordinates. Areas outside the map are left transparent.
    """
    import numpy as np
    import pydeck as pdk
    import rasterio
    from PIL import Image
    from rasterio.vrt import WarpedVRT
    from rasterio.warp import Resampling

    with rasterio.open(tif_path) as source:
        with WarpedVRT(source, crs="EPSG:4326", resampling=Resampling.bilinear, add_alpha=source.count < 4) as warped:
            scale = min(1.0, max_width / warped.width)
            shape = (warped.count, max(1, round(warped.height * scale)), max(1, round(warped.width * scale)))
            pixels = warped.read(out_shape=shape, resampling=Resampling.bilinear)
            west, south, east, north = warped.bounds

    # A map has few colours, so a small palette keeps the picture (and the
    # notebook it is embedded in) light without visibly changing it.
    picture = Image.fromarray(np.moveaxis(pixels, 0, -1), "RGBA")
    picture = picture.quantize(colors=128, method=Image.Quantize.FASTOCTREE)
    buffer = io.BytesIO()
    picture.save(buffer, format="PNG", optimize=True)
    return pdk.Layer(
        "BitmapLayer", id=f"drape-{getattr(tif_path, 'name', tif_path)}",
        image=inline(buffer.getvalue(), "image/png"), bounds=[west, south, east, north], opacity=opacity,
        parameters=_ON_SURFACE,
    )


def utm_zones(color=(90, 90, 200), labels_at_lat: float = 62.0):
    """Two layers: the 60 UTM zone boundaries, and each zone's number."""
    import pydeck as pdk

    lines, labels = [], []
    for number in range(1, 61):
        zone = UTMZone(number, "N")
        lines.append({"path": [[zone.west, lat] for lat in range(-80, 85, 4)]})
        labels.append({"position": [zone.central_meridian, labels_at_lat, _TEXT_HEIGHT], "text": str(number)})
    line_layer = pdk.Layer(
        "PathLayer", data=lines, id="utm-lines", get_path="path",
        get_color=[*color, 150], width_min_pixels=1, get_width=1,
    )
    label_layer = pdk.Layer(
        "TextLayer", data=labels, id="utm-labels", get_position="position", get_text="text",
        get_size=13, get_color=[*color, 255], font_weight=_text("bold"), font_family=_text(_FONT),
        parameters=_TEXT,
    )
    return [line_layer, label_layer]


def places(places_lonlat, size: int = 13):
    """Two layers: a dot and a name for every place.

    ``places_lonlat`` is a GeoDataFrame of points in longitude/latitude
    (EPSG:4326), indexed by name, with a ``kind`` column for the colour.
    """
    import pydeck as pdk

    rows = [
        {
            "name": name,
            "position": [round(point.x, 4), round(point.y, 4), _TEXT_HEIGHT],
            "color": list(KIND_COLOURS_RGB.get(kind, (60, 60, 60))),
        }
        for name, point, kind in zip(places_lonlat.index, places_lonlat.geometry, places_lonlat["kind"])
    ]
    dots = pdk.Layer(
        "ScatterplotLayer", data=rows, id="place-dots", get_position="position",
        get_fill_color="color", get_line_color=[255, 255, 255], stroked=True,
        radius_min_pixels=4, radius_max_pixels=7, get_radius=12000, line_width_min_pixels=1.2,
        pickable=True,
    )
    names = pdk.Layer(
        "TextLayer", data=rows, id="place-names", get_position="position", get_text="name",
        get_size=size, get_color="color", get_text_anchor="'start'", get_alignment_baseline="'bottom'",
        get_pixel_offset=[6, -4], character_set=_text("auto"), font_weight=_text("bold"),
        outline_width=3, outline_color=[255, 255, 255, 230], font_settings={"sdf": True},
        font_family=_text(_FONT), parameters=_TEXT,
    )
    return [dots, names]


def route(start, end, color=(214, 39, 40), name: str = "route"):
    """One layer: the shortest path over the globe between two (lon, lat) points.

    The path is a geodesic worked out with ``pyproj.Geod`` on the WGS 84
    ellipsoid -- the curve a taut string would follow on a real globe.
    """
    import pydeck as pdk
    import pyproj

    geod = pyproj.Geod(ellps="WGS84")
    between = geod.npts(start[0], start[1], end[0], end[1], 120)
    path = [list(start), *[list(p) for p in between], list(end)]
    return pdk.Layer(
        "PathLayer", data=[{"path": path}], id=name, get_path="path",
        get_color=[*color, 230], width_min_pixels=3, get_width=3,
    )
