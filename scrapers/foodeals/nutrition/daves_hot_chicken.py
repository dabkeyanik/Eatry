"""
Dave's Hot Chicken published nutrition.

Dave's posts a four-page PDF, "DAVE'S HOT CHICKEN - NUTRITION INFORMATION",
lab-tested by NewWellness (revised 3/16/26 as of 2026-12). The store site's
/nutrition-information/ page redirects to the current file, so the PDF's own
address (it changes with each revision) is never hard-coded. The site
answers 403 to a client without a browser user agent.

## Reading it

Pages 1-3 are one plain table: a name, a serving weight ("570g"), then
eleven numbers (calories, fat calories, total fat, saturated fat, trans fat,
cholesterol, sodium, carbs, fiber, sugar, protein). `extract_text()` keeps
each row on one line, so rows are read by pattern, not by position. One
long name wraps ("... Not Hot & Lite" / "182g ..." / "Mild Spice"); a row
that starts with its serving weight takes its name from the line before and
the line after.

Page 4 (Dave's Hot Mozz) is skipped: it has no serving column and some rows
are missing a value, so there is no safe way to tell which number is which.

## Which spice level

Every chicken item has two rows: "Not Hot & Lite Mild" and "Mild-Reaper".
Protein is the same; Mild-Reaper is 5-15% more calories, from the spice
oil. Eatry uses **Mild-Reaper**, the row that covers Medium, the level most
people order (decided 2026-12-24). Top-Loaded Fries has "Not Hot" and
"Med/Hot Spice" instead; the Med/Hot row is used for the same reason.

## Names

The combos are listed as "Dave's #1" ... "#5", which say nothing about what
comes in them, so they are renamed to what the menu board calls them. The
contents follow from the protein column (tender 25 g, slider 31 g, fries
6 g) and match fastfoodnutrition.org's names:

    #1  Two Tenders & Fries    25 + 25 + 6 = 56 g
    #2  Two Sliders & Fries    31 + 31 + 6 = 68 g
    #3  Slider, Tender & Fries 31 + 25 + 6 = 62 g
    #4  One Slider & Fries     31 + 6      = 37 g
    #5  One Tender & Fries     25 + 6      = 31 g

The price list (`menu_scrapers/data/daves_hot_chicken_prices.json`) uses
the same names, so each fact links to its item by exact name.

Sauces, cups, ketchup, the cheese slice and cheese sauce are condiments,
and the 40-piece Hot Box is a sharing size; none are emitted. Neither is
the Large Top-Loaded Buffalo Mac (2,960 kcal, over 1 kg): a sharing size,
over the one-serving calorie ceiling the writer's checks enforce.
"""

from __future__ import annotations

import io
import logging
import re
from typing import Iterator

import requests

from .base import PER_SERVING, ChainNutritionSource, NutritionFact
from .jack_in_the_box import energy_reconciles

log = logging.getLogger(__name__)

NUTRITION_URL = "https://store.daveshotchicken.com/nutrition-information/"

#: Pages read, 0-based. Page 4 (index 3) is the Hot Mozz sheet; see above.
PAGES = (0, 1, 2)

_NUM = r"<?\s*\d+(?:\.\d+)?"
_ROW_RE = re.compile(
    rf"^(?P<name>.*?)\s*(?P<serving>\d+)g\s+(?P<nums>(?:{_NUM}\s+){{10}}{_NUM})\s*$"
)
_SPICE_LOW = ("not hot & lite mild spice", "not hot")
_SPICE_KEEP = ("mild-reaper spice", "med/hot spice")

RENAMES = {
    "dave's #1": "#1 Two Tenders & Fries",
    "dave's #2": "#2 Two Sliders & Fries",
    "dave's #3": "#3 Slider, Tender & Fries",
    "dave's #4": "#4 One Slider & Fries",
    "dave's #5": "#5 One Tender & Fries",
    "dave's not chicken #1": "Not Chicken #1 Two Tenders & Fries",
    "dave's not chicken #2": "Not Chicken #2 Two Sliders & Fries",
    "dave's not chicken #3": "Not Chicken #3 Slider, Tender & Fries",
    "dave's not chicken #4": "Not Chicken #4 One Slider & Fries",
    "dave's not chicken #5": "Not Chicken #5 One Tender & Fries",
    "dave's bites 10 pc": "10 Dave's Bites",
    "dave's bites 10 pc w/fries": "10 Dave's Bites & Fries",
    "single slider (no sides)": "Single Slider",
    "single tender (no sides)": "Single Tender",
    "single not chicken slider (no sides)": "Single Not Chicken Slider",
    "not chicken bites (no sides)": "Not Chicken Bites",
    "top-loaded fries": "Top-Loaded Fries",
    # Its siblings are "w/Mikes Hot Honey" and "w/Spicy BBQ"; with "Sauce"
    # last, the classifier reads the whole item as a condiment.
    "10 saucy bites w/buffalo sauce": "10 Saucy Bites w/Buffalo",
}

_SKIP_RE = re.compile(
    r"sauce|ranch|ketchup|cheese slice|dipper|packet|hot box", re.I
)
#: Sharing sizes by weight, not by name: over the one-serving ceiling.
_SKIP_NAMES = {"top-loaded buffalo mac (large)"}


def _number(text: str) -> float:
    return float(text.replace("<", "").strip())


def parse_lines(lines: list[str]) -> list[tuple[str, float, list[float]]]:
    """(raw name, serving g, the eleven numbers) for every table row.

    A row with no name before its serving weight is a wrapped row: its name
    is the line before plus the line after.
    """
    rows: list[tuple[str, float, list[float]]] = []
    for i, line in enumerate(lines):
        line = line.replace("’", "'").strip()
        m = _ROW_RE.match(line)
        if not m:
            continue
        name = m.group("name").strip()
        if not name:
            before = lines[i - 1].strip() if i > 0 else ""
            after = lines[i + 1].strip() if i + 1 < len(lines) else ""
            name = f"{before} {after}".strip()
        nums = [_number(n) for n in re.findall(_NUM, m.group("nums"))]
        if len(nums) != 11:
            continue
        rows.append((name.replace("’", "'"), float(m.group("serving")), nums))
    return rows


def _spice(name: str) -> tuple[str, str | None]:
    """(name without its spice suffix, 'keep' | 'drop' | None)."""
    base, sep, tail = name.rpartition(",")
    if not sep:
        return name, None
    low = tail.strip().lower()
    if low in _SPICE_KEEP:
        return base.strip(), "keep"
    if low in _SPICE_LOW:
        return base.strip(), "drop"
    return name, None


def facts_from_rows(
    rows: list[tuple[str, float, list[float]]], source_url: str = NUTRITION_URL
) -> list[NutritionFact]:
    facts: list[NutritionFact] = []
    seen: set[str] = set()
    for raw, serving, nums in rows:
        base, spice = _spice(raw)
        if spice == "drop":
            continue
        if base.lower() in _SKIP_NAMES:
            continue
        if _SKIP_RE.search(base) and "saucy bites" not in base.lower():
            continue
        name = RENAMES.get(base.lower(), base)
        if name.lower() in seen:
            log.warning("Dave's: duplicate row %r skipped", raw)
            continue
        calories, _fat_cal, fat, _sat, _trans, _chol, _sodium, carbs, _fiber, _sugar, protein = nums
        if not energy_reconciles(calories, protein, carbs, fat):
            log.warning("Dave's: %r fails the calorie check, skipped", raw)
            continue
        seen.add(name.lower())
        facts.append(
            NutritionFact(
                item_name=name,
                calories=calories,
                protein_g=protein,
                carbs_g=carbs,
                fat_g=fat,
                serving_size_g=serving,
                basis=PER_SERVING,
                source_url=source_url,
            )
        )
    return facts


class DavesHotChickenNutritionSource(ChainNutritionSource):
    chain_slug = "daves_hot_chicken"
    chain_name = "Dave's Hot Chicken"

    def __init__(self, *, limit: int | None = None) -> None:
        #: Cap the number of facts, for smoke tests (`cli nutrition --limit`).
        self.limit = limit

    def _pdf(self) -> tuple[bytes, str]:
        resp = requests.get(
            NUTRITION_URL, headers={"User-Agent": self.user_agent}, timeout=60
        )
        resp.raise_for_status()
        if not resp.content.startswith(b"%PDF"):
            raise RuntimeError(f"{NUTRITION_URL} did not return a PDF ({resp.url})")
        return resp.content, resp.url

    def iter_facts(self) -> Iterator[NutritionFact]:
        import pdfplumber

        content, url = self._pdf()
        lines: list[str] = []
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for index in PAGES:
                if index < len(pdf.pages):
                    lines.extend((pdf.pages[index].extract_text() or "").splitlines())
        facts = facts_from_rows(parse_lines(lines), source_url=url)
        log.info("Dave's Hot Chicken: %d facts from %s", len(facts), url)
        yield from facts[: self.limit] if self.limit else facts
