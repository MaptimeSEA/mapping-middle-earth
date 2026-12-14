"""Part 1 helpers: turn OCR output into named places with pixel positions.

The notebook calls OCRmyPDF itself. These helpers do the plumbing around it:

* ``read_words``   reads the text layer back out of the PDF  (pdfminer.six)
* ``match_places`` cleans up OCR typos against a list of names (RapidFuzz)
* ``grade``        marks each match right or wrong, against labels checked by eye
* ``try_scores``   compares several ``min_score`` settings, using ``grade``
* ``checkpoint``   checks that the places the next part needs were found
* ``show``         draws what was found on top of the map      (Matplotlib)
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

import pandas as pd

from .paths import DATA

POINTS_PER_INCH = 72  # PDF coordinates are in points: 1/72 of an inch


# --------------------------------------------------------------------------
# Cleaning the image before OCR
# --------------------------------------------------------------------------
def isolate_ink(image_path, out_path, ink: str = "black", darker_than: int = 110):
    """Save a copy of the map that keeps only one colour of ink, as black on white.

    Maps are busy: coastlines, rivers and colour fills all confuse OCR.
    Cartographers print different kinds of feature in different inks, so
    picking one ink at a time gives Tesseract a clean page of lettering.

    ``ink`` is ``"black"`` (towns and regions on the workshop map),
    ``"red"`` (mountains) or ``"blue"`` (water). Uses Pillow and NumPy.

    For black ink, a pixel is kept when even its brightest colour channel
    (red, green or blue, each 0 to 255) is below ``darker_than``.
    """
    import numpy as np
    from PIL import Image

    pixels = np.asarray(Image.open(image_path).convert("RGB")).astype(int)
    red, green, blue = pixels[..., 0], pixels[..., 1], pixels[..., 2]
    if ink == "black":
        keep = pixels.max(axis=2) < darker_than     # the line that picks out black ink
    elif ink == "red":
        keep = (red > green + 40) & (red > blue + 40) & (red < 215) & (green < 120)
    elif ink == "blue":
        keep = (blue > red + 40) & (blue > green + 40) & (red < 120)
    else:
        raise ValueError(f"ink must be 'black', 'red' or 'blue', not {ink!r}")

    page = np.where(keep, 0, 255).astype("uint8")
    Image.fromarray(page).convert("RGB").save(out_path)
    return Path(out_path)


# --------------------------------------------------------------------------
# Reading the OCR text layer
# --------------------------------------------------------------------------
def read_words(pdf_path, dpi: int = 300) -> pd.DataFrame:
    """Read every word OCRmyPDF found, with its position in image pixels.

    OCRmyPDF stores its results as an invisible text layer in the PDF.
    pdfminer.six reads that layer back, giving each word a bounding box in
    PDF points measured from the *bottom-left* corner of the page. Images
    count pixels from the *top-left*, so the boxes are scaled by
    ``dpi / 72`` and flipped vertically.

    ``dpi`` must be the same ``image_dpi`` that was passed to ``ocrmypdf.ocr``.

    Returns one row per word: ``text``, ``col``/``row`` (the centre of the
    word, in pixels), ``width``/``height`` (pixels) and ``line`` (words that
    Tesseract read as one line share a number).
    """
    from pdfminer.high_level import extract_pages
    from pdfminer.layout import LAParams, LTAnno, LTChar, LTTextLine

    scale = dpi / POINTS_PER_INCH
    rows = []
    line_number = 0

    def visit(element, page_height):
        nonlocal line_number
        if isinstance(element, LTTextLine):
            line_number += 1
            letters = []

            def flush():
                if letters:
                    x0 = min(c.x0 for c in letters)
                    x1 = max(c.x1 for c in letters)
                    y0 = min(c.y0 for c in letters)
                    y1 = max(c.y1 for c in letters)
                    rows.append(
                        {
                            "text": "".join(c.get_text() for c in letters),
                            "col": (x0 + x1) / 2 * scale,
                            "row": (page_height - (y0 + y1) / 2) * scale,
                            "width": (x1 - x0) * scale,
                            "height": (y1 - y0) * scale,
                            "line": line_number,
                        }
                    )
                    letters.clear()

            for item in element:
                if isinstance(item, LTChar) and item.get_text().strip():
                    letters.append(item)
                elif isinstance(item, (LTAnno, LTChar)):  # a space ends the word
                    flush()
            flush()
        elif hasattr(element, "__iter__") and not isinstance(element, (LTChar, LTAnno)):
            for child in element:
                visit(child, page_height)

    # all_texts=True: OCRmyPDF puts its text layer inside a PDF "form", which
    # pdfminer skips unless asked to look there.
    for page in extract_pages(str(pdf_path), laparams=LAParams(all_texts=True)):
        visit(page, page.height)
        break  # a map is a single page

    words = pd.DataFrame(rows, columns=["text", "col", "row", "width", "height", "line"])
    return words.round({"col": 1, "row": 1, "width": 1, "height": 1})


# --------------------------------------------------------------------------
# Matching noisy OCR text to known place names
# --------------------------------------------------------------------------
def load_gazetteer(path=None) -> pd.DataFrame:
    """The list of Middle-earth place names we expect to see on a map.

    A gazetteer is a dictionary of place names. Ours has three columns:
    ``name``, ``kind`` (settlement, region, forest, mountains, water,
    landmark) and ``aliases`` (other spellings, separated by ``;``).
    """
    table = pd.read_csv(path or DATA / "gazetteer.csv", keep_default_na=False)
    return table


def simplify(text: str) -> str:
    """Lower-case, strip accents and punctuation: 'Barad-dûr' -> 'baraddur'."""
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return "".join(ch for ch in text.lower() if ch.isalnum() or ch == " ").strip()


def _phrases(words: pd.DataFrame) -> list[dict]:
    """Every single word, plus neighbouring words joined into two-word phrases.

    Map labels are often split: 'Minas' sits above 'Tirith', 'Mt.' sits left
    of 'Doom'. Two words are neighbours when they are side by side on one
    line, or stacked with the lower one starting under the upper one.
    """
    items = words.to_dict("records")
    phrases = [
        {"text": w["text"], "col": w["col"], "row": w["row"], "members": (i,)}
        for i, w in enumerate(items)
    ]
    for i, a in enumerate(items):
        for j, b in enumerate(items):
            if i == j:
                continue
            size = max(a["height"], b["height"])
            if size > 2.5 * min(a["height"], b["height"]):
                continue  # very different text sizes: not the same label
            dx = b["col"] - a["col"]
            dy = b["row"] - a["row"]
            gap = dx - (a["width"] + b["width"]) / 2  # white space between them
            side_by_side = abs(dy) < 0.6 * size and -0.5 * size < gap < 2.0 * size
            stacked = (
                0.5 * size < dy < 2.2 * size
                and abs(dx) < 0.75 * max(a["width"], b["width"])
            )
            if side_by_side or stacked:
                phrases.append(
                    {
                        "text": f'{a["text"]} {b["text"]}',
                        "col": (a["col"] + b["col"]) / 2,
                        "row": (a["row"] + b["row"]) / 2,
                        "members": (i, j),
                    }
                )
    return phrases


def match_places(
    words: pd.DataFrame,
    gazetteer: pd.DataFrame | None = None,
    min_score: float = 78,
) -> pd.DataFrame:
    """Match OCR words to gazetteer names, forgiving OCR typos.

    Uses RapidFuzz to score how similar each OCR phrase is to each known name
    (0 = nothing in common, 100 = identical) and keeps the best match for
    every name scoring at least ``min_score``.

    Returns a table indexed by place name with ``kind``, ``col``, ``row``
    (pixel position of the label), ``ocr_text`` (what Tesseract actually
    read) and ``score``.
    """
    from rapidfuzz import fuzz

    if gazetteer is None:
        gazetteer = load_gazetteer()

    # every spelling we accept for each name
    spellings = []
    for entry in gazetteer.itertuples():
        for spelling in [entry.name, *filter(None, str(entry.aliases).split(";"))]:
            spellings.append((simplify(spelling), entry.name, entry.kind))

    candidates = []
    for phrase in _phrases(words):
        seen = simplify(phrase["text"])
        if len(seen.replace(" ", "")) < 3:
            continue  # 'ss', 'Ww' ... too short to mean anything
        for spelling, name, kind in spellings:
            score = fuzz.ratio(seen, spelling)
            if score >= min_score:
                candidates.append(
                    {
                        "name": name,
                        "kind": kind,
                        "col": phrase["col"],
                        "row": phrase["row"],
                        "ocr_text": phrase["text"],
                        "score": round(score, 1),
                        "members": phrase["members"],
                        "length": len(spelling),
                    }
                )

    # Best matches first; longer names win ties ('Minas Tirith' beats 'Minas').
    candidates.sort(key=lambda c: (c["score"], c["length"]), reverse=True)
    used_words: set[int] = set()
    chosen: dict[str, dict] = {}
    for candidate in candidates:
        if candidate["name"] in chosen or used_words & set(candidate["members"]):
            continue
        chosen[candidate["name"]] = candidate
        used_words.update(candidate["members"])

    places = pd.DataFrame(
        list(chosen.values()),
        columns=["name", "kind", "col", "row", "ocr_text", "score", "members", "length"],
    ).drop(columns=["members", "length"])
    return places.sort_values(["row", "col"]).set_index("name")


def load_reference_places() -> pd.DataFrame:
    """Catch-up file: the places found on the workshop map on the author's laptop.

    If your OCR run missed a place the next step needs, load these instead and
    carry on. OCR results can differ slightly between computers.
    """
    return pd.read_csv(DATA / "reference-places.csv", index_col="name")


def load_answer_key(path=None) -> pd.DataFrame:
    """Every label on the workshop map whose name is in the gazetteer, checked by eye.

    One row per label: the gazetteer ``name``, the ``label`` as printed
    (``R.Lune``, ``Mt. Doom``, the spaced-out ``R h u n``), and the box it
    fills on the map, in pixels: ``left``, ``top``, ``right``, ``bottom``.
    A name printed twice, such as *Ithilien*, has two rows.
    """
    return pd.read_csv(path or DATA / "answer-key.csv", keep_default_na=False)


def _on_its_label(place, name: str, answer_key: pd.DataFrame, margin: float) -> bool:
    boxes = answer_key[answer_key["name"] == name]
    return bool(
        ((boxes["left"] - margin <= place["col"]) & (place["col"] <= boxes["right"] + margin)
         & (boxes["top"] - margin <= place["row"]) & (place["row"] <= boxes["bottom"] + margin)).any()
    )


def grade(places: pd.DataFrame, answer_key: pd.DataFrame, margin: float = 20) -> pd.DataFrame:
    """Mark every match right or wrong, by checking it against the answer key.

    A match is ``right`` when its position falls on a label of that name
    (give or take ``margin`` pixels). Otherwise it is wrong in one of two
    ways: ``wrong place`` (the name is on the map, but somewhere else) or
    ``not on this map``. Returns ``places`` with a ``verdict`` column.
    """
    verdicts = []
    for name, place in places.iterrows():
        if name not in set(answer_key["name"]):
            verdicts.append("not on this map")
        elif _on_its_label(place, name, answer_key, margin):
            verdicts.append("right")
        else:
            verdicts.append("wrong place")
    return places.assign(verdict=verdicts)


def missed(places: pd.DataFrame, answer_key: pd.DataFrame) -> list[str]:
    """Names printed on the map that ``places`` does not have right."""
    right = set(grade(places, answer_key).query("verdict == 'right'").index)
    return [name for name in dict.fromkeys(answer_key["name"]) if name not in right]


def try_scores(words: pd.DataFrame, gazetteer: pd.DataFrame, answer_key: pd.DataFrame,
               scores=(65, 78, 95)) -> pd.DataFrame:
    """Run ``match_places`` once for each ``min_score``, and grade each result.

    One row per setting: how many places were ``found``, how many of those
    are ``right`` and ``wrong``, how many names on the map were ``missed``,
    and which matches were the wrong ones.
    """
    on_the_map = answer_key["name"].nunique()
    rows = []
    for score in scores:
        graded = grade(match_places(words, gazetteer, min_score=score), answer_key)
        wrong = graded[graded["verdict"] != "right"]
        right = len(graded) - len(wrong)
        rows.append(
            {
                "min_score": score,
                "found": len(graded),
                "right": right,
                "wrong": len(wrong),
                "missed": on_the_map - right,
                "the wrong ones": ", ".join(f"{name} ({text!r})" for name, text in wrong["ocr_text"].items()),
            }
        )
    return pd.DataFrame(rows).set_index("min_score")


class MissingPlaces(KeyError):
    """A place the next part needs is not in the table."""

    def __str__(self) -> str:
        return self.args[0]  # KeyError would put the message in quotation marks

    def _render_traceback_(self) -> list[str]:
        # Jupyter asks an error how to show itself. Show the message alone:
        # the usual page of traceback would bury the one line that helps.
        return [str(self)]


def checkpoint(places: pd.DataFrame, *needed: str) -> pd.DataFrame:
    """The rows for the ``needed`` places, or a plain message about what to do if one is missing.

    OCR results can differ slightly between computers. Part 2 cannot start
    without its two anchor places, so this stops the notebook here, where the
    fix is one line away, and not later with an error that explains nothing.
    """
    missing = [name for name in needed if name not in places.index]
    if missing:
        raise MissingPlaces(
            f"OCR did not find {' or '.join(missing)} on your computer. That happens, and it is easy to fix.\n"
            "Remove the # from the first line of this cell to load the saved copy, then run the cell again."
        )
    return places.loc[list(needed)]


# --------------------------------------------------------------------------
# Looking at the results
# --------------------------------------------------------------------------
KIND_COLOURS = {
    "settlement": "#d62728",
    "landmark": "#9467bd",
    "region": "#111111",
    "forest": "#2ca02c",
    "mountains": "#8c564b",
    "water": "#1f77b4",
}


def show(image_path, words: pd.DataFrame | None = None, places: pd.DataFrame | None = None,
         title: str | None = None, figsize=(13, 10), answer_key: pd.DataFrame | None = None):
    """Draw the map with OCR results on top.

    ``words`` are drawn as thin orange boxes (everything Tesseract read);
    ``places`` are drawn as labelled dots (what matched the gazetteer).
    With an ``answer_key``, every label on it is outlined in grey, and
    wrong matches are drawn as red crosses with a red name tag.
    """
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    from PIL import Image

    image = Image.open(Path(image_path))
    fig, ax = plt.subplots(figsize=figsize)
    ax.imshow(image)
    if words is not None:
        for w in words.itertuples():
            ax.add_patch(
                Rectangle(
                    (w.col - w.width / 2, w.row - w.height / 2), w.width, w.height,
                    fill=False, edgecolor="#ff7f0e", linewidth=1.0,
                )
            )
    if answer_key is not None:
        for label in answer_key.itertuples():
            ax.add_patch(
                Rectangle(
                    (label.left, label.top), label.right - label.left, label.bottom - label.top,
                    fill=False, edgecolor="#777777", linewidth=1.0, linestyle="--",
                )
            )
        places = grade(places, answer_key) if places is not None else None
    if places is not None:
        for name, p in places.iterrows():
            colour = KIND_COLOURS.get(p["kind"], "#d62728")
            if p.get("verdict", "right") != "right":
                colour = "#e00000"
                ax.plot(p["col"], p["row"], "X", color=colour, markersize=13,
                        markeredgecolor="white", markeredgewidth=1.2)
            else:
                ax.plot(p["col"], p["row"], "o", color=colour, markersize=7,
                        markeredgecolor="white", markeredgewidth=1.2)
            ax.annotate(
                name, (p["col"], p["row"]), xytext=(7, 7), textcoords="offset points",
                fontsize=9, color="white", weight="bold",
                bbox=dict(boxstyle="round,pad=0.25", facecolor=colour, edgecolor="none", alpha=0.9),
            )
    ax.set_xlabel("col (pixels from the left)")
    ax.set_ylabel("row (pixels from the top)")
    if title:
        ax.set_title(title)
    fig.tight_layout()
    plt.show()
