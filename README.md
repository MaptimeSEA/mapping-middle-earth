# Mapping Middle-earth

**OCR, georeferencing and lidar with open source Python.** A [Maptime Seattle](https://maptimeseattle.org) workshop.

We take a picture of a map of Middle-earth and turn it into real geographic data, using only free and open source software:

1. **OCR**: teach the computer to read the place names off the map.
2. **Georeferencing**: build a coordinate system for Middle-earth (with the Shire in England, as Tolkien intended), cut the map into UTM zones, wrap it around a globe, and work out where Seattle is in Middle-earth.
3. **Terrain and lidar**: give Middle-earth its mountains, with a height map made from the map's own colours, then fly a pretend lidar survey over Mount Doom.

Each part has a short **investigation**: you try a few settings, check the result against the evidence, choose one, and write down why. That is the part you take home.

Everything happens in one Jupyter notebook: [`workshop.ipynb`](workshop.ipynb).

**Want to see how it turns out?** Read the [finished notebook](https://maptimeseattle.org/mapping-middle-earth/), with every map and globe already drawn.

## Set up (please do this before the workshop)

Setup downloads about 500 MB (600 MB on Windows) and needs about 3 GB of free disk space, so do it at home rather than on the venue wifi. It takes one step and about five minutes.

**1. Get this folder.** Click the green **Code** button on GitHub and choose **Download ZIP**, then unzip it. (Or `git clone` it, if you use git.)

**2. Run the setup script.**

| Your computer | What to do |
|---|---|
| **Windows** | Double-click **`setup.bat`** |
| **macOS** | Open Terminal, type `cd ` (with a space), drag this folder onto the Terminal window, press Enter. Then run `./setup.sh` |
| **Linux** | In a terminal in this folder, run `./setup.sh` |

When you see **"Setup finished."** you are done.

**3. Open the workshop.** Double-click **`start.bat`** (Windows) or run **`./start.sh`** (macOS, Linux). The notebook opens in your browser.

### What does setup install?

Everything goes **inside this folder** and nowhere else. It does not change your system Python, your PATH or any settings, and it needs no administrator password. To uninstall, delete the folder.

The script downloads [pixi](https://pixi.sh), a small open source installer, and pixi then fetches Python and every library the workshop uses from [conda-forge](https://conda-forge.org), a community-run package repository.

### Other ways in

**Nothing to install: GitHub Codespaces.** If setup fails, or you are on a Chromebook, a tablet or a locked-down work laptop, run the workshop in your browser instead. On the GitHub page for this repository click **Code → Codespaces → Create codespace**. After a few minutes of automatic setup, open `workshop.ipynb` and, if asked to pick a kernel, choose the one in `.pixi/envs/default`. You need a free GitHub account.

**Already use conda or mamba?**

```
conda env create -f environment.yml
conda activate middle-earth
jupyter lab workshop.ipynb
```

### Troubleshooting

| Problem | Fix |
|---|---|
| macOS: `permission denied: ./setup.sh` | Run `bash setup.sh` instead |
| macOS: a warning that the script is from an unidentified developer | Run it from Terminal as described above, not by double-clicking |
| Windows: setup fails with an error about path length | Move the folder somewhere short, such as `C:\middle-earth`, and run `setup.bat` again |
| Windows: "Windows protected your PC" | Click **More info**, then **Run anyway** |
| Setup stops part-way (wifi dropped) | Run it again. It picks up where it left off |
| Setup stops with an error about disk space | It needs about 3 GB free. Make some room, then run it again |
| The first notebook cell lists something as `MISSING` | Run setup again, then restart the notebook (**Kernel → Restart Kernel**) |
| The globe or the 3D view is a blank box | Run the cell again. These views need no internet, but they do need your browser's 3D graphics (WebGL). If the box stays blank, open the notebook in a different browser |
| OCR found different places from the presenter | Normal. Un-comment `places = ocr.load_reference_places()` at the end of Part 1 |
| Nothing works and the workshop has started | Follow along in the [finished notebook](https://maptimeseattle.org/mapping-middle-earth/) while someone helps with your setup |

## What is in this folder

| | |
|---|---|
| `workshop.ipynb` | The workshop. Start here |
| `middle_earth/` | A small helper library that keeps the notebook short. `ocr.py`, `georef.py`, `globe.py`, `terrain.py` and `lidar.py` match the parts of the workshop |
| `data/` | The map, a list of place names, an answer key for the OCR investigation, country outlines and cities. Sources and licences are in [`data/README.md`](data/README.md) |
| `output/` | Everything the notebook creates. Safe to delete |
| `setup.sh`, `setup.bat`, `start.sh`, `start.bat` | Setup and launch scripts |
| `pixi.toml`, `environment.yml` | The list of software to install |
| `scripts/build_data.py` | How the files in `data/` were made |
| `scripts/try_exercises.py` | A check that the notebook's "Your turn" exercises still work |
| `scripts/build_site.py` | Turns the finished notebook into the web page linked above |
| `tests/` | Quick tests of the helper library |
| `LICENSE` | The BSD 3-Clause licence that covers the code and the notebook |

## Standing on the shoulders of open source

Every tool in this workshop is free and open source. The notebook introduces each one as it appears.

| Project | What it does here | Licence |
|---|---|---|
| [OCRmyPDF](https://ocrmypdf.readthedocs.io) | Adds a searchable text layer to the map | MPL-2.0 |
| [Tesseract](https://github.com/tesseract-ocr/tesseract) | The OCR engine that does the reading | Apache-2.0 |
| [pdfminer.six](https://pdfminersix.readthedocs.io) | Reads the words and their positions back out of the PDF | MIT |
| [RapidFuzz](https://rapidfuzz.github.io/RapidFuzz/) | Fuzzy matching, to forgive OCR typos | MIT |
| [Pillow](https://python-pillow.github.io) and [NumPy](https://numpy.org) | Image clean-up before OCR | MIT-CMU, BSD-3-Clause |
| [PROJ](https://proj.org) and [pyproj](https://pyproj4.github.io/pyproj/) | Coordinate systems, projections and distances | MIT |
| [GDAL](https://gdal.org) and [Rasterio](https://rasterio.readthedocs.io) | GeoTIFFs, and warping the map into UTM | MIT, BSD-3-Clause |
| [GeoPandas](https://geopandas.org), [Shapely](https://shapely.readthedocs.io) and [pandas](https://pandas.pydata.org) | Tables of places with geometry | BSD-3-Clause |
| [SciPy](https://scipy.org) | Distances, flood fills and smoothing, to build the height map | BSD-3-Clause |
| [PDAL](https://pdal.io) | Writes and processes the lidar point cloud | BSD-3-Clause |
| [deck.gl](https://deck.gl) and [pydeck](https://deckgl.readthedocs.io) | The globe and the 3D point cloud | MIT, Apache-2.0 |
| [Matplotlib](https://matplotlib.org) | Plots, the shaded relief and the hillshade | PSF-style |
| [JupyterLab](https://jupyter.org) | The notebook | BSD-3-Clause |
| [pixi](https://pixi.sh) and [conda-forge](https://conda-forge.org) | Install all of the above | BSD-3-Clause |

The data is open too: the map is by Ian Alexander (CC BY-SA 4.0, Wikimedia Commons), and country outlines and cities are from Natural Earth (public domain). The height map and the lidar are made from the map in the notebook, so they are CC BY-SA too. Details are in [`data/README.md`](data/README.md).

## The coordinate system, in brief

- **Anchor.** Tolkien wrote (Letter 294) that Hobbiton is meant to be at about the latitude of Oxford. Hobbiton is pinned to the centre of Oxford.
- **Scale.** The same letter says Minas Tirith is 600 miles south. That sets how many metres one pixel covers.
- **Projection.** Azimuthal equidistant, centred on Hobbiton. Distance and direction from Bag End are exact, and the projection covers the whole world, so every place on Earth has Middle-earth coordinates.
- **What that costs.** A level line on the map is not quite a line of latitude, so places far to the east of Hobbiton land a little south of where the map suggests: Rivendell by 30 miles. The notebook measures this against Tolkien's own notes, and one of the exercises makes the opposite trade.
- **UTM.** The georeferenced map is then cut along UTM zone boundaries and warped into each zone's standard coordinate system (`EPSG:32628` to `EPSG:32636`).

All of these are single lines in the notebook, and changing them is one of the exercises.

## Bringing your own map

The notebook works on any image of Middle-earth. Put your image in `data/`, point `MAP_IMAGE` at it in the first cell of Part 1, and add any place names it uses to `data/gazetteer.csv`. The ink colours in `ocr.isolate_ink` and `terrain.read_inks` are tuned to the workshop map, so a different map may need different thresholds, or may read well enough without that step. `terrain.read_inks` also expects the ocean along the map's left edge, and `terrain.MOUNT_DOOM` says where Mount Doom is drawn. The answer key for the investigation in section 1.6, `data/answer-key.csv`, only fits the workshop map: for your own map, draw its labels' boxes again (see [`data/README.md`](data/README.md)) or skip that section.

The well-known published maps of Middle-earth are under copyright. That is why this repository ships a freely licensed sketch map instead.

## About Maptime Seattle

[Maptime Seattle](https://maptimeseattle.org) is the Seattle branch of the international Maptime community. We learn and explore mapping technologies together, our meetings are free, and we try to assume no prior knowledge.

- **Code of conduct.** The Maptime Seattle [code of conduct](https://maptimeseattle.org/conduct/) applies to everyone who takes part in this workshop. Please read it before you come.
- **Events.** Dates, venues and sign-up for every meeting are on [Meetup](https://www.meetup.com/maptimesea/).
- **Questions.** Email `maptimesea@gmail.com`, or open an issue on this repository.
- **Instructor.** This workshop was written and is presented by [Lucas Bradley](https://github.com/solomonsealed).

## Licence

The code and the notebook are under the [BSD 3-Clause licence](LICENSE). The files in `data/` keep their own licences, listed in [`data/README.md`](data/README.md). In particular the map, `data/middle-earth.png`, is CC BY-SA 4.0.

## Notes for the presenter

### Running the session

The notebook is built so that people practise making and checking choices, not just running cells. It marks what matters most:

- **🔍 Investigations**, one per part (sections 1.6, 2.8 and 3.7): try several settings, check them against evidence, choose one and write down why. These are the core of the session, so protect their time.
- **🔮 Predict** and **✋ Quick check** prompts come about every 10 to 15 minutes. Give people a minute to answer their neighbour *before* anyone opens the **Answer**. That minute shows you who is lost while there is still time to help.
- **📝 Your notes** cells close each investigation. Asking two or three people to read theirs aloud is a quick way to see whether the idea landed.
- **⏩ Run and move on** marks detail that can wait until home: cutting every UTM strip (section 2.5), the seven terrain rules (3.2), and the first half of Part 3 on a short evening.
- **🧗 Challenges** keep people who finish early busy without holding the room.

A route for an evening with beginners. These times are estimates: replace them with what the pilot (below) shows.

| | About | Notes |
|---|---|---|
| Setup check and introduction | 10 min | |
| Part 1, OCR | 40 min | Ends with the 1.6 investigation |
| Part 2, georeferencing | 45 min | Skim the ⏩ part of 2.5; ends with the 2.8 investigation |
| Part 3, terrain and lidar | 25 min | The finale: run 3.1 to 3.3 briskly, spend the time on the 3.7 investigation |
| Credits | 5 min | Including the "measured, inferred or invented?" check |

With half a day, give Part 3 the same depth as the other two.

- **Pilot it first.** Before the real session, take two people who did not help build the workshop through the core route. Watch where they hesitate, and ask them to explain each choice they make in the investigations. Finish with something they have not seen, such as their own home town in section 2.7, and check that they can adapt the step and name one of its limits. Fix what they stumbled on.
- **The QGIS demo** after section 2.4 needs QGIS on the presenter's laptop only. Install it, and add a basemap (for example OpenStreetMap, under XYZ Tiles), before the session.
- **The answers** in the notebook (to the quick checks and investigations) quote the results on the computer the notebook was written on. OCR can differ a little between computers, so if yours differ, say so: that is a lesson too.

### Checks before you share it

- Run `./setup.sh` (or `setup.bat`) yourself before sharing the repository, on each kind of computer you can get hold of. See the note about `pixi.lock` below.
- `.pixi-home/bin/pixi run run-all` runs the whole notebook start to finish and saves the result as `output/workshop-executed.ipynb`. It takes about a minute and makes a good pre-flight check.
- `.pixi-home/bin/pixi run test` runs the helper library's tests.
- `.pixi-home/bin/pixi run exercises` runs the notebook two more times with the "Your turn" edits made, to check that the exercises still work. If you reword a code cell that an exercise edits, update the list at the top of `scripts/try_exercises.py` to match.
- GitHub does all of the above for you, from a clean machine, on Linux, macOS (Apple silicon and Intel) and Windows (Intel/AMD and ARM). It runs on every pull request, on every change to `main` and once a week: see the [Actions tab](https://github.com/MaptimeSEA/mapping-middle-earth/actions). Each run keeps the finished notebook from every machine as a web page, which you can download from the run's summary page. The recipe is `.github/workflows/ci.yml`.
- When a run on `main` passes on every machine, GitHub publishes the Linux copy of the finished notebook at <https://maptimeseattle.org/mapping-middle-earth/>. Every change to `main` and every weekly run refreshes it, and it always comes from a version that works everywhere. `.pixi-home/bin/pixi run site` makes the same page on your computer as `output/site/index.html`; run `run-all` first.
- The first time `setup.sh` runs it creates `pixi.lock`, which records the exact version of every package. Commit that file. Attendees then get precisely the versions you tested with.
- The notebook is saved without outputs on purpose. Run with outputs it grows to about 30 MB, mostly the two globes and the point cloud. If you run it and save, clear the outputs again before committing: `.pixi-home/bin/pixi run jupyter nbconvert --clear-output --inplace workshop.ipynb`
- Nothing in the notebook uses the internet, so the venue wifi cannot stop it. Part 3 makes its own height map and lidar from the map, in about ten seconds.
- That includes the globes and the 3D point cloud: `globe.show` draws them with the copy of deck.gl that is inside the pydeck package, so `pixi.lock` pins it like everything else. Plain pydeck would have each browser download deck.gl, and whatever version is newest that day, every time a globe is drawn.
