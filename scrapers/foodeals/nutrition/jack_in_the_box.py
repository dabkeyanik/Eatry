"""
Jack in the Box US published nutrition.

The most literal reading of "the chain publishes this" in the whole
project: Jack in the Box serves its nutrition table as a **PDF from its own
API**, titled "2026 NUTRITION FACTS".

    GET api.jackintheboxdigital.com/digital-account
        /menu-experience-api/v1/pdf/nutrition
    -> 880 KB, application/pdf, no credential

The one header it wants is `x-jitb-platform: web`, which is what the
website itself sends — a client label, not a key. Without it the API
answers 400 "Unacceptable platform specified".

## Why the PDF and not the menu API

The same service exposes `/v1/menu/{locationId}/categories`, which needs a
restaurant id, and the store locator that would supply one is not reachable
from the public site (`/locations` 404s, and probing ids found none). The
PDF needs nothing. It is also the better source on the merits: it is the
document the FDA rule is about, it covers the whole menu at once, and it
does not vary by store.

## Reading a table that has no rows

The page is one 1296x1728 sheet with two side-by-side column blocks, and
the column headers are rotated 90 degrees, so `extract_text()` returns
numbers with no idea which column they came from — and rows with a blank
cell silently shift every value after it left by one. Reading "the last
number" as protein puts a burger's sugars in the protein field.

So numbers are placed by **x position**, not by order. The column centres
are not hardcoded; they are learned from the rows that happen to be
complete (153 of them in the 2026 sheet), then every number in every row is
snapped to the nearest one. That way a layout change moves the centres
rather than corrupting the values.

## The check that makes it safe

Calories and the macros are separate columns of the same table, so they can
be reconciled against each other: 4 kcal per gram of protein and carb, 9
per gram of fat. If a column snap ever slips, the arithmetic stops working
— which makes this source self-checking in a way the others are not. It is
enforced in `fact_from_row`, not left to the caller.
"""

from __future__ import annotations

import collections
import io
import logging
import re
import statistics
from typing import Any, Iterator, Sequence

import requests

from .base import PER_SERVING, ChainNutritionSource, NutritionFact

log = logging.getLogger(__name__)

#: The site's menu page, whose embedded page data names the current
#: nutrition PDF as "nutritionUrl". The PDF lives on the site's CMS CDN under
#: a content hash that changes with every revision, so it is looked up each
#: run rather than hard-coded. Found 2026-12-20, when PDF_URL below began
#: returning 404.
MENU_PAGE_URL = "https://www.jackinthebox.com/menu"
_NUTRITION_URL_RE = re.compile(
    r'nutritionUrl\\?"\s*:\s*\\?"(https://cdn\.sanity\.io/[^"\\]+\.pdf)'
)

#: The old digital-API route, kept as a fallback if the menu page changes.
PDF_URL = (
    "https://api.jackintheboxdigital.com/digital-account"
    "/menu-experience-api/v1/pdf/nutrition"
)

#: The website's own client label. Not a credential; the API 400s without it.
PLATFORM_HEADER = {"x-jitb-platform": "web"}

#: Column order of the sheet, left to right. Index is the position a number
#: gets snapped to; only the named ones are read.
SERVING_G, CALORIES = 0, 1
TOTAL_FAT, CARBS, PROTEIN = 3, 9, 12
COLUMN_COUNT = 13

#: The two column blocks, as x ranges over the 1296pt page.
BLOCKS = ((0.0, 640.0), (640.0, 1296.0))

#: How far apart two words may sit vertically and still be one row. Lines
#: are ~11pt apart on this sheet, so this separates them while absorbing the
#: point or two a superscript or a smaller font shifts a word by.
ROW_TOLERANCE = 4.0

#: A name has to contain a letter. Stray fragments the sheet leaves behind
#: — "--", ".5", "2." — are footnote marks and split numbers, not items.
_HAS_LETTER_RE = re.compile(r"[A-Za-z]")

#: Trailing number fragments left on a name by a split value ("0.5" -> ".5").
#: Anchored to the end and required to follow a letter, so "(4 pc.)" and
#: "- 16 oz" survive.
_NAME_DEBRIS_RE = re.compile(r"(?<=[a-zA-Z\)®™])\s+[\d.]+\s*$")

_NUMBER_RE = re.compile(r"^[<]?(\d+(?:\.\d+)?)$")

# Allergen codes printed between the name and the numbers: S=soy, E=egg,
# M=milk, W=wheat, ss=sesame. They are a run of those letters and nothing
# else, which is what distinguishes them from a word in the item's name.
_ALLERGEN_RE = re.compile(r"^(?:[SEMWFPTC]+|ss|[SEMWFPTC]+ss)$")

# Footnote marks the menu sheet hangs off item names.
_FOOTNOTE_RE = re.compile(r"[\^*†‡]+")

# 4 kcal/g protein and carb, 9 kcal/g fat. Published tables round every
# field independently, so the reconstruction is never exact; this is wide
# enough for rounding and narrow enough to catch a column slipping by one.
ATWATER_TOLERANCE = 0.25
#: Below this the percentage is meaningless — a 5 kcal sauce cannot be
#: reconciled to anything.
ATWATER_MIN_CALORIES = 50.0


def _number(text: str) -> float | None:
    match = _NUMBER_RE.match(text.strip())
    return float(match.group(1)) if match else None


def _is_number(text: str) -> bool:
    return bool(_NUMBER_RE.match(text.strip()))


def energy_reconciles(
    calories: float | None, protein: float | None, carbs: float | None, fat: float | None
) -> bool:
    """Do the macros account for the calories?

    The check that catches a column snap landing one place out, because it
    reads two independent parts of the same row against each other.
    """
    if None in (calories, protein, carbs, fat):
        return True  # nothing to reconcile against
    if calories is None or calories < ATWATER_MIN_CALORIES:
        return True
    estimate = 4 * protein + 4 * carbs + 9 * fat
    return abs(estimate - calories) / calories <= ATWATER_TOLERANCE


class JackInTheBoxNutritionSource(ChainNutritionSource):
    chain_slug = "jack_in_the_box"
    chain_name = "Jack in the Box"

    def __init__(self, *, delay: float = 0.0, limit: int | None = None) -> None:
        self.delay = delay
        self.limit = limit
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": self.user_agent,
                "Accept-Language": "en-US,en;q=0.9",
                "Referer": "https://www.jackinthebox.com/",
                **PLATFORM_HEADER,
            }
        )

    # -- fetch ---------------------------------------------------------

    def pdf_url(self) -> str:
        """The current nutrition PDF, as the menu page names it."""
        try:
            response = self._session.get(MENU_PAGE_URL, timeout=60)
            response.raise_for_status()
            match = _NUTRITION_URL_RE.search(response.text)
            if match:
                return match.group(1)
            log.warning("Jack in the Box menu page names no nutritionUrl; trying %s", PDF_URL)
        except requests.RequestException as exc:
            log.warning("Jack in the Box menu page: %s; trying %s", exc, PDF_URL)
        return PDF_URL

    def pdf_bytes(self) -> bytes:
        self._pdf_url = self.pdf_url()
        response = self._session.get(self._pdf_url, timeout=120)
        response.raise_for_status()
        if not response.content.startswith(b"%PDF"):
            raise RuntimeError(
                "Jack in the Box nutrition endpoint did not return a PDF"
            )
        return response.content

    # -- table reconstruction -------------------------------------------

    @staticmethod
    def rows_from_words(
        words: Sequence[dict[str, Any]], tolerance: float = ROW_TOLERANCE
    ) -> list[list[dict[str, Any]]]:
        """Group words into visual rows by their vertical position.

        Clustered with a tolerance rather than rounded, because a line's
        words are not all at exactly the same `top` — a superscript or a
        different font size shifts one by a point. Rounding splits such a
        line in two, and a half-row of numbers then inherits the name of the
        row above it, which is how one item becomes three.
        """
        rows: list[list[dict[str, Any]]] = []
        current: list[dict[str, Any]] = []
        anchor: float | None = None
        for word in sorted(words, key=lambda w: w["top"]):
            if anchor is None or abs(word["top"] - anchor) <= tolerance:
                if anchor is None:
                    anchor = word["top"]
                current.append(word)
            else:
                rows.append(sorted(current, key=lambda w: w["x0"]))
                current = [word]
                anchor = word["top"]
        if current:
            rows.append(sorted(current, key=lambda w: w["x0"]))
        return rows

    @staticmethod
    def column_centres(
        rows: Sequence[Sequence[dict[str, Any]]], block: tuple[float, float]
    ) -> list[float] | None:
        """Learn the x centre of each column from the complete rows.

        Rows carrying all thirteen numbers define where the columns are; the
        incomplete ones are then read against them. Learned rather than
        hardcoded so that a redesign moves the centres instead of silently
        shifting every value.
        """
        low, high = block
        samples: dict[int, list[float]] = collections.defaultdict(list)
        for row in rows:
            numbers = [
                w for w in row if low <= w["x0"] < high and _is_number(w["text"])
            ]
            if len(numbers) == COLUMN_COUNT:
                for index, word in enumerate(numbers):
                    samples[index].append((word["x0"] + word["x1"]) / 2)
        if len(samples) < COLUMN_COUNT:
            return None
        return [statistics.median(samples[i]) for i in range(COLUMN_COUNT)]

    @staticmethod
    def read_row(
        row: Sequence[dict[str, Any]],
        block: tuple[float, float],
        centres: Sequence[float],
    ) -> tuple[str, dict[int, float]] | None:
        """Split one row into its item name and its numbers, by column.

        A number is only a *value* if it sits inside the table. Item names
        carry digits of their own — "Lg Vanilla Shake … - 24 oz", "Mini
        Churros (5 pc.)" — and snapping those to the nearest column would
        overwrite the serving size with a cup size.
        """
        low, high = block
        words = [w for w in row if low <= w["x0"] < high]
        if not words:
            return None

        spacing = centres[1] - centres[0]
        table_starts = centres[0] - spacing / 2

        values: dict[int, float] = {}
        name_parts: list[str] = []
        for word in words:
            text = word["text"].strip()
            centre = (word["x0"] + word["x1"]) / 2
            if _is_number(text) and centre >= table_starts:
                index = min(
                    range(len(centres)), key=lambda i: abs(centres[i] - centre)
                )
                number = _number(text)
                if number is not None:
                    values[index] = number
            elif not _ALLERGEN_RE.match(_FOOTNOTE_RE.sub("", text)):
                name_parts.append(text)

        name = _FOOTNOTE_RE.sub("", " ".join(name_parts)).strip()
        # A value like "0.5" sometimes extracts as "0" and ".5" with the
        # fragment landing left of the table, where it reads as part of the
        # name: "Cheeseburger .5". Trim any trailing numeric debris.
        name = _NAME_DEBRIS_RE.sub("", name).strip()
        return name, values

    @classmethod
    def fact_from_row(
        cls, name: str, values: dict[int, float], *, source_url: str = ""
    ) -> NutritionFact | None:
        """Build a per-serving fact, refusing rows whose macros do not add up."""
        calories = values.get(CALORIES)
        protein = values.get(PROTEIN)
        # Calories are what make this source checkable: without them the
        # macros cannot be reconciled against anything, so a mis-snapped
        # protein would pass unexamined. A row missing its calorie cell is a
        # row we could not verify, and it is not written.
        if calories is None or protein is None:
            return None

        carbs = values.get(CARBS)
        fat = values.get(TOTAL_FAT)
        if not energy_reconciles(calories, protein, carbs, fat):
            log.warning(
                "Jack in the Box %s: %s kcal does not reconcile with "
                "%sp/%sc/%sf — column alignment suspect, skipping",
                name, calories, protein, carbs, fat,
            )
            return None

        return NutritionFact(
            item_name=name,
            calories=calories,
            protein_g=protein,
            carbs_g=carbs,
            fat_g=fat,
            serving_size_g=values.get(SERVING_G),
            basis=PER_SERVING,
            source_url=source_url,
            # The sheet has no ids. The name is the chain's own identifier
            # for the row, and it is unique within the document.
            chain_item_id=name,
        )

    @staticmethod
    def _drop_repeated_rows(facts: Sequence[NutritionFact]) -> list[NutritionFact]:
        """Collapse rows the sheet prints twice with the same numbers.

        "Chicken Nuggets (4 pc.)" appears under Kids and again under sides,
        identical both times. Keeping both would trip the writer's rule
        against two facts sharing one chain id and lose the item entirely,
        for no reason — they are the same row printed twice.

        Repeats with *different* numbers are left alone deliberately. Those
        are two different products under one name, and picking between them
        is exactly the guess this pipeline refuses to make.
        """
        seen: dict[tuple, NutritionFact] = {}
        for fact in facts:
            key = (
                fact.item_name,
                fact.calories,
                fact.protein_g,
                fact.carbs_g,
                fact.fat_g,
                fact.serving_size_g,
            )
            seen.setdefault(key, fact)
        return list(seen.values())

    def facts_from_pdf(self, data: bytes) -> list[NutritionFact]:
        import pdfplumber  # imported here so the rest of the package needs no PDF stack

        facts: list[NutritionFact] = []
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                words = [
                    w
                    for w in page.extract_words(extra_attrs=["upright"])
                    # Column headers are rotated; only body text is upright.
                    if w.get("upright", True)
                ]
                rows = self.rows_from_words(words)
                for block in BLOCKS:
                    centres = self.column_centres(rows, block)
                    if centres is None:
                        log.warning(
                            "Jack in the Box: no complete rows in block %s — "
                            "layout changed, skipping it", block,
                        )
                        continue
                    # A long item name wraps onto its own line, leaving the
                    # numbers on the next one with nothing beside them but an
                    # allergen code:
                    #
                    #     Chicken Nuggets (4 pc.)
                    #     SMW  61  190  120  13 ...
                    #
                    # so a nameless row of numbers takes the name above it.
                    # Only when it has none of its own — otherwise a section
                    # heading ("Kids") would be glued onto the first item
                    # under it.
                    pending_name = ""
                    for row in rows:
                        read = self.read_row(row, block, centres)
                        if read is None:
                            continue
                        name, values = read
                        if CALORIES not in values and PROTEIN not in values:
                            if name:
                                pending_name = name
                            continue  # a heading or a wrapped name, not an item
                        name = name or pending_name
                        pending_name = ""
                        if not _HAS_LETTER_RE.search(name):
                            continue
                        fact = self.fact_from_row(name, values, source_url=getattr(self, "_pdf_url", PDF_URL))
                        if fact is not None:
                            facts.append(fact)
        return self._drop_repeated_rows(facts)

    # -- driver --------------------------------------------------------

    def iter_facts(self) -> Iterator[NutritionFact]:
        facts = self.facts_from_pdf(self.pdf_bytes())
        log.info("Jack in the Box: %d rows read from the nutrition sheet", len(facts))
        if self.limit:
            facts = facts[: self.limit]
        yield from facts
