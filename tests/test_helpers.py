"""Quick tests of the helper library.    pixi run test

They need no internet and finish in a few seconds. They do not run OCR;
`pixi run run-all` executes the whole notebook for that.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from middle_earth import DATA, georef, globe, lidar, ocr


def word(text, col, row, width=None, height=20, line=0):
    return {"text": text, "col": col, "row": row, "width": width or 12 * len(text), "height": height, "line": line}


class UtmZones(unittest.TestCase):
    def test_known_places(self):
        self.assertEqual(str(georef.utm_zone(*georef.OXFORD)), "30N")
        self.assertEqual(georef.utm_zone(*georef.OXFORD).epsg, 32630)
        self.assertEqual(georef.utm_zone(*lidar.SPACE_NEEDLE).epsg, 32610)
        self.assertEqual(georef.utm_zone(151.21, -33.87).epsg, 32756)  # Sydney: southern hemisphere

    def test_whole_world(self):
        self.assertEqual(georef.utm_zone(-180, 0).number, 1)
        self.assertEqual(georef.utm_zone(179.9, 0).number, 60)
        self.assertEqual(georef.utm_zone(180, 0).number, 1)  # wraps around
        for lon in range(-180, 180):
            zone = georef.utm_zone(lon + 0.5, 10)
            self.assertTrue(zone.west <= lon + 0.5 < zone.east)

    def test_zone_names_match_pyproj(self):
        self.assertEqual(georef.utm_zone(*georef.OXFORD).crs.name, "WGS 84 / UTM zone 30N")


class Matching(unittest.TestCase):
    def test_simplify(self):
        self.assertEqual(ocr.simplify("Barad-dûr"), "baraddur")
        self.assertEqual(ocr.simplify("Helm's Deep"), "helms deep")

    def test_typos_are_forgiven(self):
        words = pd.DataFrame([word("Hgbbiton", 500, 300), word("eEdoras", 900, 700)])
        places = ocr.match_places(words)
        self.assertIn("Hobbiton", places.index)
        self.assertIn("Edoras", places.index)

    def test_labels_split_over_two_lines(self):
        words = pd.DataFrame([word("Minas", 1000, 500), word("Tirith", 1004, 528), word("Bree", 200, 100)])
        places = ocr.match_places(words)
        self.assertIn("Minas Tirith", places.index)
        self.assertAlmostEqual(places.loc["Minas Tirith", "row"], 514)

    def test_labels_side_by_side(self):
        words = pd.DataFrame([word("Mt.", 1000, 500), word("Doom", 1055, 500)])
        self.assertIn("Mount Doom", ocr.match_places(words).index)

    def test_rubbish_is_ignored(self):
        words = pd.DataFrame([word("ss", 10, 10), word("Ww-", 50, 50), word("xqzvkj", 90, 90)])
        self.assertEqual(len(ocr.match_places(words)), 0)


class Data(unittest.TestCase):
    def test_gazetteer(self):
        gazetteer = ocr.load_gazetteer()
        self.assertFalse(gazetteer.name.duplicated().any())
        self.assertIn("Hobbiton", set(gazetteer.name))

    def test_reference_places_cover_the_anchor_points(self):
        places = ocr.load_reference_places()
        for name in ("Hobbiton", "Minas Tirith"):
            self.assertIn(name, places.index)
        self.assertGreater(places.loc["Minas Tirith", "row"], places.loc["Hobbiton", "row"])  # further south

    def test_checkpoint_passes_when_the_places_are_there(self):
        places = ocr.load_reference_places()
        rows = ocr.checkpoint(places, "Hobbiton", "Minas Tirith")
        self.assertEqual(list(rows.index), ["Hobbiton", "Minas Tirith"])

    def test_checkpoint_says_what_to_do_when_a_place_is_missing(self):
        places = ocr.load_reference_places().drop(index="Minas Tirith")
        with self.assertRaises(ocr.MissingPlaces) as caught:
            ocr.checkpoint(places, "Hobbiton", "Minas Tirith")
        message = str(caught.exception)
        self.assertIn("Minas Tirith", message)
        self.assertNotIn("Hobbiton", message)       # only the missing place is named
        self.assertIn("Remove the #", message)      # ... along with the fix
        # Jupyter shows what this returns in place of a traceback: the message and nothing else
        self.assertEqual(caught.exception._render_traceback_(), [message])

    def test_shipped_files_exist(self):
        for filename in ("middle-earth.png", "countries.geojson", "cities.csv", "seattle-center.laz"):
            self.assertTrue((DATA / filename).exists(), filename)


def land(projection):
    """Repeat the notebook's Part 2 on the saved OCR results, with a projection centred on Oxford.

    ``projection`` is one of pyproj's conversion classes, as in section 2.2.
    Returns the places twice: in Middle-earth metres, and in longitude/latitude.
    """
    import geopandas as gpd
    from pyproj.crs import ProjectedCRS
    from rasterio.transform import from_origin

    places = ocr.load_reference_places()
    hobbiton, minas_tirith = places.loc["Hobbiton"], places.loc["Minas Tirith"]
    metres_per_pixel = 600 * georef.MILE / (minas_tirith.row - hobbiton.row)
    crs = ProjectedCRS(name="Middle-earth", conversion=projection)
    transform = from_origin(-hobbiton.col * metres_per_pixel, hobbiton.row * metres_per_pixel,
                            metres_per_pixel, metres_per_pixel)
    east, north = transform @ (places.col, places.row)
    located = gpd.GeoDataFrame(places, geometry=gpd.points_from_xy(east, north), crs=crs)
    return located, located.to_crs("EPSG:4326")


class Georeferencing(unittest.TestCase):
    def test_reference_places_land_where_the_notebook_says(self):
        from pyproj.crs.coordinate_operation import AzimuthalEquidistantConversion

        located, lonlat = land(AzimuthalEquidistantConversion(
            longitude_natural_origin=georef.OXFORD[0], latitude_natural_origin=georef.OXFORD[1]))

        # Hobbiton is pinned to Oxford
        self.assertAlmostEqual(lonlat.geometry["Hobbiton"].x, georef.OXFORD[0], places=4)
        self.assertAlmostEqual(lonlat.geometry["Hobbiton"].y, georef.OXFORD[1], places=4)
        # Minas Tirith is 600 miles south in the map's own coordinates
        self.assertAlmostEqual(located.geometry["Minas Tirith"].y, -600 * georef.MILE, delta=1)
        # ... and within a few degrees of the latitude Tolkien gave
        check = georef.tolkien_check(lonlat)
        self.assertTrue((check["miles_off"].abs() < 250).all())
        # every place gets a UTM zone, and the Shire is in England's
        utm = georef.utm_coordinates(lonlat)
        self.assertEqual(utm.loc["Hobbiton", "utm_zone"], "30N")
        cities = georef.nearest_cities(located)
        self.assertEqual(cities.loc["The Shire", "country"], "United Kingdom")
        # Hobbiton is at Oxford, so the table should say so, and not name a city 50 miles off
        self.assertEqual(cities.loc["Hobbiton", "nearest city"], "Oxford")
        self.assertEqual(cities.loc["Hobbiton", "miles away"], 0)

    def test_what_the_notebook_says_about_the_projection(self):
        """Section 2.4 says how much of each miss in the Tolkien check the projection causes.

        Those figures are written out in the notebook's text, so check the sums behind them.
        """
        import pyproj
        from pyproj.crs.coordinate_operation import AzimuthalEquidistantConversion, EquidistantCylindricalConversion

        lon, lat = georef.OXFORD
        ours = georef.tolkien_check(land(AzimuthalEquidistantConversion(
            longitude_natural_origin=lon, latitude_natural_origin=lat))[1])
        # The exercise's projection: a level line on the map is a line of latitude.
        level = georef.tolkien_check(land(EquidistantCylindricalConversion(
            longitude_natural_origin=lon, latitude_natural_origin=lat, latitude_first_parallel=lat))[1])

        def miss(table, place, reference):
            row = table[(table.index == place) & (table["Tolkien says"] == f"latitude of {reference}")]
            return row["miles_off"].item()

        def sag(place, reference):
            return miss(ours, place, reference) - miss(level, place, reference)

        # "That sag is all of Rivendell's 30 miles ..."
        self.assertEqual(miss(ours, "Rivendell", "Oxford"), -30)
        self.assertAlmostEqual(sag("Rivendell", "Oxford"), -30, delta=5)
        # "... and about 70 of Minas Tirith's 120."
        self.assertEqual(miss(ours, "Minas Tirith", "Florence"), -120)
        self.assertAlmostEqual(sag("Minas Tirith", "Florence"), -70, delta=5)
        # "600 miles south of Oxford is in fact about 50 miles south of Florence."
        south = pyproj.Geod(ellps="WGS84").fwd(lon, lat, 180, 600 * georef.MILE)[1]
        self.assertAlmostEqual((43.769 - south) * 111_195 / georef.MILE, 50, delta=5)
        # "Umbar's -4 is luck: the sag there is about 35 miles, and the other errors happen to cancel it."
        self.assertEqual(miss(ours, "Umbar", "Cyprus"), -4)
        self.assertAlmostEqual(sag("Umbar", "Cyprus"), -35, delta=5)


class Checks(unittest.TestCase):
    def test_the_setup_check_passes_here(self):
        """The check that setup ends with, run on the environment these tests run in."""
        import contextlib
        import io

        from middle_earth import checks

        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            passed = checks.check()
        self.assertTrue(passed, printed.getvalue())
        self.assertNotIn("MISSING", printed.getvalue())
        self.assertIn("All set", printed.getvalue())

    def test_pdfminer_reports_its_real_version(self):
        """The environment holds two records of pdfminer.six, and one says 0.0.0.

        Which record Python reads first depends on the computer, so the
        checklist and the credits must not rely on the first one.
        """
        import importlib.metadata

        from middle_earth import checks

        recorded = {found.version for found in importlib.metadata.distributions(name="pdfminer.six")}
        self.assertTrue(recorded - {"0.0.0"}, recorded)          # there is a real version to find
        self.assertIn(checks._version("pdfminer"), recorded - {"0.0.0"})


class Globe(unittest.TestCase):
    """globe.show must be able to draw with no internet at all."""

    def test_deckgl_came_with_pydeck(self):
        self.assertTrue(globe.deckgl_file().exists())
        self.assertRegex(globe.deckgl_version() or "not found", r"^\d+\.\d+\.\d+$")

    def test_page_downloads_nothing(self):
        import pydeck as pdk

        deck = pdk.Deck([globe.route(georef.OXFORD, lidar.SPACE_NEEDLE)], map_provider=None)
        page = globe.page(deck)
        deckgl = globe.deckgl_file().read_text(encoding="utf-8")
        self.assertIn(deckgl, page)             # deck.gl is written into the page ...
        rest = page.replace(deckgl, "")
        self.assertIn("PathLayer", rest)        # ... and so is the drawing ...
        self.assertNotIn("http", rest)          # ... and nothing is fetched from anywhere else

    def test_data_cannot_end_the_page_early(self):
        import pydeck as pdk

        deck = pdk.Deck([pdk.Layer("TextLayer", data=[{"text": "</script>"}])], map_provider=None)
        self.assertEqual(globe.page(deck).count("</script>"), 2)    # only the page's own two


class Lidar(unittest.TestCase):
    def test_box_is_the_right_size_and_zone(self):
        bounds = lidar.box(*lidar.SPACE_NEEDLE, size=400)
        self.assertTrue(bounds.endswith("/ EPSG:32610"))
        numbers = [float(n) for n in bounds.split("/")[0].replace("(", "").replace(")", "")
                   .replace("[", "").replace("]", "").split(",")]
        self.assertAlmostEqual(numbers[1] - numbers[0], 400, places=1)
        self.assertAlmostEqual(numbers[3] - numbers[2], 400, places=1)

    def test_sample_file_reads(self):
        import pdal

        pipeline = pdal.Reader.las(str(lidar.SAMPLE)).pipeline()
        self.assertGreater(pipeline.execute(), 100_000)


if __name__ == "__main__":
    unittest.main()
