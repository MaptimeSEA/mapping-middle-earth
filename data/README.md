# Data in this folder

Small files that ship with the workshop so that it runs without hunting for downloads.
`scripts/build_data.py` rebuilds all of them from the original sources.

| File | What it is | Source | Licence |
|---|---|---|---|
| `middle-earth.png` | Sketch map of Middle-earth at the end of the Third Age | [Ian Alexander, Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Sketch_Map_of_Middle-earth.svg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| `countries.geojson` | Country outlines for the globe (1:50m) | [Natural Earth](https://www.naturalearthdata.com) | Public domain |
| `cities.csv` | 1,252 world cities: the 1:50m populated places, plus Oxford, which that list leaves out and which the workshop pins Hobbiton to | [Natural Earth](https://www.naturalearthdata.com) | Public domain |
| `seattle-center.laz` | 390,900 lidar points around the Space Needle, from the 2021 King County survey | [USGS 3D Elevation Program](https://www.usgs.gov/3d-elevation-program), via the [AWS Open Data registry](https://registry.opendata.aws/usgs-lidar/) | Public domain |
| `gazetteer.csv` | Middle-earth place names used to tidy up OCR results | Written for this workshop | [BSD-3-Clause](../LICENSE), same as the repository |
| `reference-places.csv` | Catch-up file: the places OCR found on the author's laptop | Made by running the notebook | [BSD-3-Clause](../LICENSE), same as the repository |

## Changes made to the map

`middle-earth.png` is a modified copy of Ian Alexander's SVG. It was rendered to a
3840 pixel wide PNG by Wikimedia's servers and its transparent background was
filled with white, because OCR tools cannot read images with transparency.
Because the original is CC BY-SA, this modified copy is shared under the same licence.

The place names are from the works of J.R.R. Tolkien.
