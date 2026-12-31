"""
Arby's — the chain's own published nutrition, read from its PDF.

Same shape of source as `jack_in_the_box.py`: Arby's publishes calories and
full macros as a PDF ("Arby's Nutrition & Allergen Information (U.S.)"),
linked from `www.arbys.com/nutrition`'s own Contentful-backed page. Unlike
Jack in the Box's sheet, this one is not a rotated two-column layout — every
row is a normal left-to-right line of text, one item per line, so it is read
by text pattern rather than by learning x-position column centres.

## Finding the PDF

`www.arbys.com/nutrition` links to a Contentful asset whose filename
carries a date ("Arbys_Nutritional_and_Allergen_JAN_2027.pdf" as of
December 2026; AUG_2026 before that) — a
signal the file is periodically replaced, not a stable path. `pdf_url()`
re-resolves that link from the live page on every call rather than
hardcoding today's filename, so this source does not go stale the next
time Arby's republishes the sheet under a new name.

## Reading a line

Every row ends in exactly twelve numbers, in this fixed order (read off
the sheet's own header, which is itself printed rotated 90° and therefore
extracts backwards — verified by reconciling column values against known
figures rather than trusted blind):

    serving weight (g), calories, calories from fat, total fat (g),
    saturated fat (g), trans fat (g), cholesterol (mg), sodium (mg),
    total carbohydrate (g), dietary fiber (g), sugars (g), protein (g)

A line with some other count of trailing numbers is not a menu item —
it's a drinks-section row (no serving weight column: sold by cup size,
not grams, so only eleven numbers), a section heading, or one of the
several paragraphs of boilerplate/legal text this sheet carries. Requiring
exactly twelve is what tells items apart from all three without having to
name any of them.

The text before those twelve numbers is the name, cut at "Contains:" or
"Adds" (marks a condiment/topping's per-serving *addition* to whatever
it's put on, not a standalone item) when either is present. A few rows
carry an allergen list with neither marker (e.g. "Crinkle Fries – Small u
– Egg, Milk, Soy...") and are left with that tail still attached to the
name; those don't match a stored item's plain name and simply go unlinked
rather than needing to be parsed perfectly — the linker's own refusal is
the safety net here, the same as every other source in this package.

## The check that makes it safe

Same principle as Jack in the Box's sheet: calories and the three macros
are independent columns of the same row, so `4*protein + 4*carbs +
9*fat ≈ calories` catches a line that got misread (a stray footnote
number pulled into the trailing twelve, a wrapped name merging two rows)
before it's ever written, rather than trusting the column order blindly.
"""

from __future__ import annotations

import io
import logging
import re
from typing import Iterator, Sequence

import requests

from .base import PER_SERVING, ChainNutritionSource, NutritionFact

log = logging.getLogger(__name__)

NUTRITION_PAGE_URL = "https://www.arbys.com/nutrition"

# The nutrition sheet's Contentful link, wherever the page puts it. Until
# December 2026 it sat in a `__NEXT_DATA__` JSON blob; the page then moved to
# Next.js's streamed `self.__next_f` payload and plain `href=` links, which
# broke a parser tied to the blob. The filename ("Arbys_Nutritional_and_
# Allergen_JAN_2027.pdf") is what identifies the right PDF among the page's
# four (gluten-free list, ingredients, allergen alliance sheet), so match on
# that instead of on where it sits.
_PDF_URL_RE = re.compile(
    r'(//assets\.ctfassets\.net/[^"\'\s\\]+?Nutritional_and_Allergen[^"\'\s\\]*?\.pdf)'
)

# Column order, left to right — see module docstring.
SERVING_G, CALORIES, CAL_FROM_FAT, TOTAL_FAT = 0, 1, 2, 3
SAT_FAT, TRANS_FAT, CHOLESTEROL, SODIUM = 4, 5, 6, 7
CARBS, FIBER, SUGARS, PROTEIN = 8, 9, 10, 11
COLUMN_COUNT = 12

_NUMBER_RE = re.compile(r"^-?\d+(?:\.\d+)?\+?$")

ATWATER_TOLERANCE = 0.25
ATWATER_MIN_CALORIES = 50.0


def _is_number(token: str) -> bool:
    return bool(_NUMBER_RE.match(token))


def energy_reconciles(calories: float, protein: float, carbs: float, fat: float) -> bool:
    if calories < ATWATER_MIN_CALORIES:
        return True
    estimate = 4 * protein + 4 * carbs + 9 * fat
    return abs(estimate - calories) / calories <= ATWATER_TOLERANCE


def parse_line(line: str) -> tuple[str, list[float]] | None:
    """Split one line into (name, 12 numbers), or None if it isn't an item row."""
    tokens = line.split()
    if len(tokens) < COLUMN_COUNT + 1:
        return None
    tail = tokens[-COLUMN_COUNT:]
    if not all(_is_number(t) for t in tail):
        return None

    name = " ".join(tokens[: -COLUMN_COUNT])
    cut = re.search(r"\bContains:|\bAdds\b", name)
    if cut:
        name = name[: cut.start()]
    name = name.strip(" •*^–-")
    if not name or not re.search(r"[A-Za-z]", name):
        return None

    numbers = [float(t.rstrip("+")) for t in tail]
    return name, numbers



def find_pdf_link(html: str) -> str:
    """The nutrition sheet's protocol-relative URL, from the page's HTML."""
    match = _PDF_URL_RE.search(html)
    if not match:
        raise RuntimeError("Arby's nutrition page has no nutrition PDF link")
    return match.group(1)

class ArbysNutritionSource(ChainNutritionSource):
    chain_slug = "arbys"
    chain_name = "Arby's"
    # CONFIRMED (base.py's default) — this is Arby's own published PDF,
    # live-fetched, not a third-party estimate.

    def __init__(self, *, limit: int | None = None) -> None:
        self.limit = limit

    def pdf_url(self) -> str:
        resp = requests.get(
            NUTRITION_PAGE_URL, headers={"User-Agent": self.user_agent}, timeout=30
        )
        resp.raise_for_status()
        return "https:" + find_pdf_link(resp.text)

    def pdf_bytes(self, url: str) -> bytes:
        resp = requests.get(url, headers={"User-Agent": self.user_agent}, timeout=60)
        resp.raise_for_status()
        if not resp.content.startswith(b"%PDF"):
            raise RuntimeError(f"{url} did not return a PDF")
        return resp.content

    def facts_from_pdf(self, data: bytes, *, source_url: str) -> list[NutritionFact]:
        import pdfplumber  # imported here so the rest of the package needs no PDF stack

        facts: list[NutritionFact] = []
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                for line in text.split("\n"):
                    parsed = parse_line(line)
                    if parsed is None:
                        continue
                    name, numbers = parsed
                    calories = numbers[CALORIES]
                    protein = numbers[PROTEIN]
                    carbs = numbers[CARBS]
                    fat = numbers[TOTAL_FAT]
                    if not energy_reconciles(calories, protein, carbs, fat):
                        log.warning(
                            "Arby's %s: %s kcal does not reconcile with "
                            "%sp/%sc/%sf — skipping",
                            name, calories, protein, carbs, fat,
                        )
                        continue
                    facts.append(
                        NutritionFact(
                            item_name=name,
                            calories=calories,
                            protein_g=protein,
                            carbs_g=carbs,
                            fat_g=fat,
                            serving_size_g=numbers[SERVING_G] or None,
                            basis=PER_SERVING,
                            source_url=source_url,
                            # The sheet has no ids; the name is unique in it.
                            chain_item_id=name,
                        )
                    )
        return self._drop_repeated_rows(facts)

    @staticmethod
    def _drop_repeated_rows(facts: Sequence[NutritionFact]) -> list[NutritionFact]:
        """Collapse rows the sheet prints twice with the same numbers.

        Several items here (Roast Beef Slider, Potato Cakes, Curly Fries —
        Small, ...) appear once under their own item and again under KIDS
        MENU or another section, identical both times. Keeping both would
        trip the writer's rule against two facts sharing one chain id and
        lose the item entirely, for no reason — same fix as
        `jack_in_the_box.py`'s sheet, which has the identical shape of
        duplication.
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

    def iter_facts(self) -> Iterator[NutritionFact]:
        url = self.pdf_url()
        facts = self.facts_from_pdf(self.pdf_bytes(url), source_url=url)
        log.info("Arby's: %d rows read from the nutrition sheet", len(facts))
        if self.limit:
            facts = facts[: self.limit]
        yield from facts
