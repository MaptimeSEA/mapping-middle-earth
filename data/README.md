# Data in this folder

Small files that ship with the workshop so that it runs without hunting for downloads.
`scripts/build_data.py` rebuilds the downloaded ones (the map, the countries and the cities) from their original sources.

| File | What it is | Source | Licence |
|---|---|---|---|
| `middle-earth.png` | Sketch map of Middle-earth at the end of the Third Age | [Ian Alexander, Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Sketch_Map_of_Middle-earth.svg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| `countries.geojson` | Country outlines for the globe (1:50m) | [Natural Earth](https://www.naturalearthdata.com) | Public domain |
| `cities.csv` | 1,252 world cities: the 1:50m populated places, plus Oxford, which that list leaves out and which the workshop pins Hobbiton to | [Natural Earth](https://www.naturalearthdata.com) | Public domain |
| `gazetteer.csv` | Middle-earth place names used to tidy up OCR results | Written for this workshop | [BSD-3-Clause](../LICENSE), same as the repository |
| `reference-places.csv` | Catch-up file: the places OCR found on the author's laptop | Made by running the notebook | [BSD-3-Clause](../LICENSE), same as the repository |
| `answer-key.csv` | The answer key for section 1.6: a box, in pixels, around each of the 70 labels on `middle-earth.png` whose name is in the gazetteer | Drawn for this workshop by checking the map by eye | [BSD-3-Clause](../LICENSE), same as the repository |

## The answer key

`answer-key.csv` has one row per label: the gazetteer `name`, the `label` as the map prints it
(`R.Lune`, `Mt. Doom`, the spaced-out `R h u n`), and the label's box: `left`, `top`, `right`
and `bottom`, in pixels from the top-left corner of `middle-earth.png`. A name printed twice
(*Ithilien*, *Misty Mountains*) has two rows. A match counts as right when it falls inside a box
of its own name, give or take 20 pixels.

It only fits this map. Change the map and the boxes need drawing again, by hand. The
quickest way is to draw them over the map with `ocr.show(MAP_IMAGE, answer_key=ocr.load_answer_key())`
and adjust the numbers until each box sits on its label.

## Changes made to the map

`middle-earth.png` is a modified copy of Ian Alexander's SVG. It was rendered to a
3840 pixel wide PNG by Wikimedia's servers and its transparent background was
filled with white, because OCR tools cannot read images with transparency.
Because the original is CC BY-SA, this modified copy is shared under the same licence.

The notebook also makes a height map (DEM) and a pretend lidar survey from the map, in
`output/`. They are adaptations of the map too, so the same licence applies if you share them.

The place names are from the works of J.R.R. Tolkien.
