"""Quick tests of the helper library.    pixi run test

They need no internet and finish in well under a minute. They do not run
OCR; `pixi run run-all` executes the whole notebook for that.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from middle_earth import DATA, MAP_IMAGE, georef, globe, lidar, ocr, terrain


def word(text, col, row, width=None, height=20, line=0):
    return {"text": text, "col": col, "row": row, "width": width or 12 * len(text), "height": height, "line": line}


class UtmZones(unittest.TestCase):
    def test_known_places(self):
        self.assertEqual(str(georef.utm_zone(*georef.OXFORD)), "30N")
        self.assertEqual(georef.utm_zone(*georef.OXFORD).epsg, 32630)
        self.assertEqual(georef.utm_zone(*georef.SPACE_NEEDLE).epsg, 32610)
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

    def test_grading_against_the_answer_key(self):
        key = pd.DataFrame([
            {"name": "Hobbiton", "label": "Hobbiton", "left": 450, "top": 290, "right": 550, "bottom": 310},
            {"name": "Ithilien", "label": "N. Ithilien", "left": 0, "top": 0, "right": 50, "bottom": 50},
            {"name": "Ithilien", "label": "S. Ithilien", "left": 0, "top": 900, "right": 50, "bottom": 950},
            {"name": "Bree", "label": "Bree", "left": 100, "top": 100, "right": 140, "bottom": 120},
        ])
        words = pd.DataFrame([word("Hobbiton", 500, 300), word("Ithilien", 25, 925),
                              word("Bree", 800, 800), word("Edoras", 600, 600)])
        graded = ocr.grade(ocr.match_places(words), key)
        self.assertEqual(graded.loc["Hobbiton", "verdict"], "right")
        self.assertEqual(graded.loc["Ithilien", "verdict"], "right")           # either of its labels will do
        self.assertEqual(graded.loc["Bree", "verdict"], "wrong place")
        self.assertEqual(graded.loc["Edoras", "verdict"], "not on this map")
        self.assertEqual(ocr.missed(ocr.match_places(words), key), ["Bree"])

        table = ocr.try_scores(words, ocr.load_gazetteer(), key, scores=[78, 101])
        self.assertEqual(table.loc[78, ["found", "right", "wrong", "missed"]].tolist(), [4, 2, 2, 1])
        self.assertEqual(table.loc[101, ["found", "right", "wrong", "missed"]].tolist(), [0, 0, 0, 3])
        self.assertIn("Bree", table.loc[78, "the wrong ones"])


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
        for filename in ("middle-earth.png", "countries.geojson", "cities.csv", "answer-key.csv"):
            self.assertTrue((DATA / filename).exists(), filename)

    def test_answer_key(self):
        """Section 1.6: a box around every label on the map whose name is in the gazetteer."""
        from PIL import Image

        key = ocr.load_answer_key()
        width, height = Image.open(MAP_IMAGE).size
        self.assertEqual(len(key), 70)                                      # "70 labels in all"
        self.assertTrue(set(key["name"]) <= set(ocr.load_gazetteer()["name"]))
        self.assertTrue(((key.left < key.right) & (key.top < key.bottom)).all())
        self.assertTrue(((key.left >= 0) & (key.right <= width) & (key.top >= 0) & (key.bottom <= height)).all())
        self.assertEqual(sorted(key.loc[key["name"].duplicated(keep=False), "name"].unique()),
                         ["Ithilien", "Misty Mountains"])

    def test_the_saved_places_against_the_answer_key(self):
        """The catch-up file is OCR output too. Section 1.6 says what is right and wrong in it."""
        places = ocr.load_reference_places().assign(ocr_text="", score=100.0)
        graded = ocr.grade(places, ocr.load_answer_key())
        # "Rhûn scores 100 ... But it read it off the lake label Sea of Rhun"
        self.assertEqual(graded.loc["Rhûn", "verdict"], "wrong place")
        self.assertEqual((graded["verdict"] == "right").sum(), len(graded) - 1)
        # "more than 30 of the names on the map are missed", and Gondor is one of them
        missed = ocr.missed(places, ocr.load_answer_key())
        self.assertGreater(len(missed), 30)
        self.assertIn("Gondor", missed)

    def test_darker_than(self):
        """Section 1.3: a higher darker_than lets more of the map through as "black"."""
        import tempfile

        import numpy as np
        from PIL import Image

        with tempfile.TemporaryDirectory() as folder:
            def black(threshold):
                path = ocr.isolate_ink(MAP_IMAGE, Path(folder) / f"{threshold}.png", darker_than=threshold)
                return (np.asarray(Image.open(path).convert("L")) < 128).mean()

            self.assertLess(black(60), black(110))
            self.assertGreater(black(200), 3 * black(110))                 # the coast and the rivers come back


def bag_end_at_oxford():
    """The notebook's own projection, from section 2.2."""
    from pyproj.crs.coordinate_operation import AzimuthalEquidistantConversion

    return AzimuthalEquidistantConversion(
        longitude_natural_origin=georef.OXFORD[0], latitude_natural_origin=georef.OXFORD[1])


def georeference(projection):
    """Repeat the notebook's sections 2.1 to 2.3 on the saved OCR results.

    ``projection`` is one of pyproj's conversion classes, as in section 2.2.
    Returns the places, metres per pixel, the coordinate system and the transform.
    """
    from pyproj.crs import ProjectedCRS
    from rasterio.transform import from_origin

    places = ocr.load_reference_places()
    hobbiton, minas_tirith = places.loc["Hobbiton"], places.loc["Minas Tirith"]
    metres_per_pixel = 600 * georef.MILE / (minas_tirith.row - hobbiton.row)
    crs = ProjectedCRS(name="Middle-earth (centred on Bag End)", conversion=projection)
    transform = from_origin(-hobbiton.col * metres_per_pixel, hobbiton.row * metres_per_pixel,
                            metres_per_pixel, metres_per_pixel)
    return places, metres_per_pixel, crs, transform


def land(projection):
    """Repeat the notebook's Part 2 on the saved OCR results, as far as section 2.4.

    Returns the places twice: in Middle-earth metres, and in longitude/latitude.
    """
    import geopandas as gpd

    places, _, crs, transform = georeference(projection)
    east, north = transform @ (places.col, places.row)
    located = gpd.GeoDataFrame(places, geometry=gpd.points_from_xy(east, north), crs=crs)
    return located, located.to_crs("EPSG:4326")


class Georeferencing(unittest.TestCase):
    def test_reference_places_land_where_the_notebook_says(self):
        located, lonlat = land(bag_end_at_oxford())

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


    def test_what_the_notebook_says_about_the_two_projections(self):
        """Section 2.8 compares our projection with an equidistant cylindrical one."""
        from pyproj.crs import ProjectedCRS
        from pyproj.crs.coordinate_operation import EquidistantCylindricalConversion

        lon, lat = georef.OXFORD
        located, _ = land(bag_end_at_oxford())
        level = ProjectedCRS(name="level", conversion=EquidistantCylindricalConversion(
            longitude_natural_origin=lon, latitude_natural_origin=lat, latitude_first_parallel=lat))
        table = georef.compare_projections(located, located.crs, level, far_away=georef.SPACE_NEEDLE)
        true, ours, theirs = (table.iloc[:, i] for i in range(3))
        rivendell, minas_tirith, miles, bearing = table.index
        # Ours gets the far-away place exactly right, and misses Rivendell by 30 miles
        self.assertEqual(ours[miles], true[miles])
        self.assertEqual(ours[bearing], true[bearing])
        self.assertEqual(ours[rivendell], -30)
        # "puts Rivendell back on Oxford's latitude (give or take a few miles)"
        self.assertLessEqual(abs(theirs[rivendell]), 5)
        # "brings Minas Tirith about 70 miles closer to Florence"
        self.assertAlmostEqual(abs(ours[minas_tirith]) - abs(theirs[minas_tirith]), 70, delta=5)
        # "for Seattle it is out by hundreds of miles, and it points you almost due west"
        self.assertGreater(theirs[miles] - true[miles], 200)
        self.assertAlmostEqual(theirs[bearing], 270, delta=10)
        # "The real shortest route to Seattle sets out north-west"
        self.assertTrue(300 < true[bearing] < 330)

    def test_city(self):
        self.assertEqual(georef.city("lisbon"), georef.city("Lisbon"))
        self.assertEqual(georef.utm_zone(*georef.city("Seattle")).number, 10)  # the quick check in 2.5
        with self.assertRaises(ValueError) as caught:
            georef.city("Minas Tirith")
        self.assertIn("Did you mean", str(caught.exception))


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

        deck = pdk.Deck([globe.route(georef.OXFORD, georef.SPACE_NEEDLE)], map_provider=None)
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


class Terrain(unittest.TestCase):
    """Part 3: the DEM made from the workshop map, the pretend survey, and what the notebook says about them.

    The DEM is built once, from the saved OCR results, as the notebook builds it.
    """

    @classmethod
    def setUpClass(cls):
        import tempfile

        import rasterio

        cls.places, cls.metres_per_pixel, cls.crs, cls.transform = georeference(bag_end_at_oxford())
        cls.inks = terrain.read_inks(MAP_IMAGE)
        cls.heights = terrain.build_dem(cls.inks, cls.metres_per_pixel)

        cls.folder = tempfile.TemporaryDirectory()
        cls.dem = Path(cls.folder.name) / "dem.tif"
        with rasterio.open(cls.dem, "w", driver="GTiff", count=1, height=cls.heights.shape[0],
                           width=cls.heights.shape[1], dtype=cls.heights.dtype,
                           crs=cls.crs, transform=cls.transform) as dem:
            dem.write(cls.heights, 1)
        cls.laz = Path(cls.folder.name) / "mount-doom.laz"
        cls.centre = lidar.survey(cls.dem, cls.laz)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def pixel(self, name):
        place = self.places.loc[name]
        return int(place.row), int(place.col)

    def read(self, *stages):
        import pdal

        pipeline = pdal.Reader.las(str(self.laz)).pipeline()
        for stage in stages:
            pipeline |= stage
        pipeline.execute()
        return pipeline.arrays[0], pipeline.metadata["metadata"]

    def test_the_inks(self):
        inks = self.inks
        self.assertAlmostEqual(inks.land.mean(), 0.72, delta=0.03)
        self.assertAlmostEqual(inks.mountains.mean(), 0.075, delta=0.015)
        self.assertGreater(inks.forest.mean(), 0.02)
        self.assertGreater(inks.lakes.mean(), 0.004)
        self.assertGreater(inks.rivers.sum(), 10_000)
        for name in ("Hobbiton", "Rivendell", "Minas Tirith", "Edoras"):
            self.assertTrue(inks.land[self.pixel(name)], name)
        self.assertTrue(inks.sea[1500, 50])                                # the ocean, far to the west
        self.assertTrue(inks.sea[2600, 1500])                              # the Bay of Belfalas
        self.assertTrue(inks.land[50, 3800])                               # the far north-east
        self.assertFalse((inks.rivers & inks.lakes).any())                 # "Sea of Rhun" is written in blue

    def test_the_rules_in_section_3_2(self):
        import numpy as np
        from scipy import ndimage

        heights, inks = self.heights, self.inks
        self.assertEqual(heights.shape, inks.shape)                        # one height per map pixel
        self.assertGreater((heights[inks.sea] < 0).mean(), 0.99)
        self.assertGreater((heights[inks.land] > 0).mean(), 0.99)
        # 1. "from just above sea level at the coast to about 400 m"
        km = self.metres_per_pixel / 1000
        from_sea = ndimage.distance_transform_edt(inks.land) * km
        far_from = (ndimage.distance_transform_edt(~inks.mountains) * km > 60) & \
                   (ndimage.distance_transform_edt(~inks.rivers) * km > 60)
        lowlands = inks.land & ~inks.mountains & ~inks.lakes
        self.assertLess(np.median(heights[lowlands & (from_sea < 5)]), 50)
        self.assertAlmostEqual(np.median(heights[lowlands & (from_sea > 300) & far_from]), 400, delta=50)
        # 3. mountains stand tall, up to about 4,000 m
        self.assertAlmostEqual(heights.max(), 4000, delta=600)
        self.assertGreater(np.median(heights[inks.mountains]), 3 * np.median(heights[lowlands]))
        # 4. "down to about 3,000 m"
        self.assertAlmostEqual(heights.min(), -3000, delta=600)

    def test_lakes_are_flat(self):
        import numpy as np
        from scipy import ndimage

        labels, count = ndimage.label(self.inks.lakes)
        for number in range(1, count + 1):
            self.assertEqual(np.ptp(self.heights[labels == number]), 0, f"lake {number}")

    def test_mount_doom_is_as_tolkien_describes(self):
        col, row = terrain.MOUNT_DOOM
        around = self.heights[row - 40:row + 41, col - 40:col + 41]
        plain = around[[0, 0, -1, -1], [0, -1, 0, -1]].mean()
        # "a huge base about 3,000 feet high, a central cone half as high again on top"
        self.assertAlmostEqual(around.max() - plain, 4500 * terrain.FOOT, delta=250)
        self.assertEqual(terrain.doom_height(0) + terrain.DOOM_CRATER_DEPTH, 4500 * terrain.FOOT)

    def test_same_seed_same_noise(self):
        import numpy as np

        first = terrain.fractal_noise((64, 64), 2.5, np.random.default_rng(1))
        again = terrain.fractal_noise((64, 64), 2.5, np.random.default_rng(1))
        other = terrain.fractal_noise((64, 64), 2.5, np.random.default_rng(2))
        self.assertTrue(np.array_equal(first, again))
        self.assertFalse(np.array_equal(first, other))

    def test_the_survey(self):
        import numpy as np

        points, metadata = self.read()
        # "spots about 22 m apart over a 14 km square", plus the junk
        self.assertAlmostEqual(np.sum(points["Classification"] != 18), (14_000 // 22) ** 2, delta=10)
        self.assertEqual(set(np.unique(points["Classification"])), {2, 7, 18, 64})
        self.assertTrue(points["Synthetic"].all())
        self.assertIn("Middle-earth", metadata["readers.las"]["srs"]["wkt"])
        self.assertEqual(metadata["readers.las"]["minor_version"], 4)
        # The crater is there, at full detail: the rim stands above the lava lake.
        ground = points[points["Classification"] != 18]
        from_doom = np.hypot(ground["X"] - self.centre[0], ground["Y"] - self.centre[1])
        lake = ground["Z"][from_doom < 150].max()
        rim = ground["Z"][np.abs(from_doom - terrain.DOOM_CRATER_RADIUS) < 40].mean()
        self.assertGreater(rim - lake, 60)
        plain = np.median(ground["Z"][from_doom > 6500])
        self.assertAlmostEqual(ground["Z"].max() - plain, 4500 * terrain.FOOT, delta=200)

    def test_the_pipeline_in_section_3_5(self):
        import numpy as np
        import pdal

        zone = georef.utm_zone(*self.lonlat())
        points, _ = self.read(pdal.Filter.expression(expression="Classification != 7 && Classification != 18"),
                              pdal.Filter.reprojection(out_srs=f"EPSG:{zone.epsg}"))
        self.assertEqual(set(np.unique(points["Classification"])), {2, 64})
        self.assertTrue((np.abs(points["X"] - 500_000) < 400_000).all())   # UTM eastings

    def lonlat(self):
        import pyproj

        return pyproj.Transformer.from_crs(self.crs, "EPSG:4326", always_xy=True).transform(*self.centre)

    def test_what_the_notebook_says_about_mount_doom(self):
        import geopandas as gpd
        import numpy as np
        import pyproj

        lon, lat = self.lonlat()
        zone = georef.utm_zone(lon, lat)
        self.assertEqual(str(zone), "33N")
        # "Mount Doom stands in the Adriatic Sea, about 80 miles off Bari"
        doom = gpd.GeoDataFrame({"kind": ["landmark"]}, index=["Mount Doom"],
                                geometry=gpd.points_from_xy([self.centre[0]], [self.centre[1]]), crs=self.crs)
        nearest = georef.nearest_cities(doom).loc["Mount Doom"]
        self.assertEqual(nearest["nearest city"], "Bari")
        self.assertAlmostEqual(nearest["miles away"], 80, delta=10)
        self.assertTrue(13.5 < lon < 19.5 and 40 < lat < 45.5)             # the Adriatic, roughly
        # "a thousand miles away, it is about 12 degrees off"
        self.assertAlmostEqual(np.hypot(*self.centre) / georef.MILE, 1000, delta=100)
        to_utm = pyproj.Transformer.from_crs(self.crs, f"EPSG:{zone.epsg}", always_xy=True)
        x0, y0 = to_utm.transform(*self.centre)
        x1, y1 = to_utm.transform(self.centre[0], self.centre[1] + 1000)
        self.assertAlmostEqual(np.degrees(np.arctan2(x1 - x0, y1 - y0)), 12, delta=1)
        # "Up in Middle-earth coordinates ... is about 13 degrees off" true north,
        # "Up in UTM is grid north ... 1.6 degrees east of zone 33's central meridian, it is about 1 degree off, the same way."
        middle_earth_off = pyproj.Proj(self.crs).get_factors(lon, lat).meridian_convergence
        utm_off = pyproj.Proj(zone.crs).get_factors(lon, lat).meridian_convergence
        self.assertAlmostEqual(middle_earth_off, 13, delta=0.5)
        self.assertAlmostEqual(utm_off, 1, delta=0.3)
        self.assertAlmostEqual(lon - zone.central_meridian, 1.6, delta=0.1)
        self.assertAlmostEqual(middle_earth_off - utm_off, 12, delta=0.5)

    def surface(self, name, filtered=True, **options):
        import pdal
        import rasterio

        zone = georef.utm_zone(*self.lonlat())
        path = Path(self.folder.name) / f"{name}.tif"
        pipeline = pdal.Reader.las(str(self.laz)).pipeline()
        if filtered:
            pipeline |= pdal.Filter.expression(expression="Classification != 7 && Classification != 18")
        pipeline |= pdal.Filter.reprojection(out_srs=f"EPSG:{zone.epsg}")
        pipeline |= pdal.Writer.gdal(str(path), resolution=30.0, **options)
        pipeline.execute()
        with rasterio.open(path) as surface:
            return path, surface.read(1, masked=True)

    def test_what_the_notebook_says_about_the_filter(self):
        """Section 3.7: surfaces with and without the noise filter, and what radius and output_type do."""
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        filtered_path, filtered = self.surface("filtered", output_type="max")
        unfiltered_path, unfiltered = self.surface("unfiltered", filtered=False, output_type="max")
        _, tight = self.surface("tight", filtered=False, output_type="max", radius=15)
        _, lowest = self.surface("lowest", filtered=False, output_type="min")
        # "Smoke and wings stand up as magenta towers, more than 2,000 m above the summit"
        self.assertGreater(unfiltered.max() - filtered.max(), 2000)
        # "the bad readings below the ground do not show at all" with max ...
        self.assertGreaterEqual(unfiltered.min(), filtered.min() - 150)
        # "... With output_type="min" ... the smoke vanishes and the underground readings appear."
        self.assertLess(lowest.max(), filtered.max())
        self.assertLess(lowest.min(), filtered.min() - 100)
        # "With radius=15 ... the surface fills with holes."
        self.assertGreater(tight.mask.mean(), unfiltered.mask.mean() + 0.05)

        shown = []
        original, plt.show = plt.show, lambda: shown.append(plt.gcf())
        try:
            lidar.compare_surfaces(filtered_path, unfiltered_path, titles=["a", "b"])
            lidar.compare_surfaces(filtered_path, unfiltered_path, same_scale=False)
        finally:
            plt.show = original
            plt.close("all")
        self.assertEqual(len(shown), 2)

    def test_a_survey_somewhere_else(self):
        import numpy as np
        import pdal

        laz = Path(self.folder.name) / "moria.laz"
        centre = lidar.survey(self.dem, laz, centre=self.places_located().geometry["Moria"])
        pipeline = pdal.Reader.las(str(laz)).pipeline()
        pipeline.execute()
        points = pipeline.arrays[0]
        self.assertNotIn(64, points["Classification"])                     # no lava under the Misty Mountains
        self.assertGreater(np.ptp(points["Z"][points["Classification"] == 2]), 500)
        self.assertGreater(np.hypot(centre[0] - self.centre[0], centre[1] - self.centre[1]), 500_000)

    def places_located(self):
        import geopandas as gpd

        east, north = self.transform @ (self.places.col, self.places.row)
        return gpd.GeoDataFrame(self.places, geometry=gpd.points_from_xy(east, north), crs=self.crs)


class Lidar(unittest.TestCase):
    def test_view_3d_draws_both_ways(self):
        import numpy as np

        points = np.zeros(500, dtype=[("X", "f8"), ("Y", "f8"), ("Z", "f8"), ("Classification", "u1")])
        points["X"], points["Y"] = np.random.default_rng(0).random((2, 500)) * 100
        points["Z"] = points["X"] / 10
        points["Classification"] = 2
        drawn = []
        original, lidar.show = lidar.show, drawn.append
        try:
            lidar.view_3d(points, color_by="height", exaggerate=2)
            lidar.view_3d(points, color_by="class")
        finally:
            lidar.show = original
        self.assertEqual(len(drawn), 2)
        with self.assertRaises(ValueError):
            lidar.view_3d(points, color_by="smell")


if __name__ == "__main__":
    unittest.main()
