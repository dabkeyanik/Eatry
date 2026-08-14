"""
Domino's pizza (+ two Perfect Combo sides) — deliberate, narrow exceptions
to `dominos.py`'s "no pizza" rule.

`dominos.py`'s own docstring explains why Domino's pizza is excluded from
that source entirely: nutrition sources report toppings individually (a
build-your-own configuration cut into an unknown number of slices), not as
an assembled whole pizza, so pairing one against a per-pizza price would be
a guess. That reasoning still holds in general — this module does not
reopen it for the ~115 pizza rows in the stored menu.

What changed: the user asked specifically to track deals on
`dominos.com/en/deals` — first the "Weeklong Carryout" large 1-topping
pizza ($7.99), later the Mix & Match deal and the Perfect Combo — and
pointed at Domino's own official nutrition PDF rather than a third-party
aggregator. That PDF has the same build-your-own shape as everything else
(crust, sauce, cheese, and each topping given *per one slice*), but for
specific, named configurations that shape stops being a blocker: sum the
four components that make "<size> Hand Tossed, one topping" (crust + sauce
+ "cheese along with other toppings" + the topping) and multiply by that
size's own stated 8 slices, and the result is a real, correctly-assembled
whole-pizza total — not a guess, an addition of numbers the chain itself
publishes for exactly this purpose (it's how Domino's own online nutrition
calculator gets its answer too). The two Perfect Combo sides (Parmesan
Bread Bites, Cinnamon Bread Twists) are simpler still — each is already one
directly-published row, no summing needed.

## The judgment calls this still requires, and why

Neither the 1-topping deal nor Mix & Match pins a crust or topping —
"any crust," "1 topping" / "2-topping" — so defaults had to be picked to
produce one number for each:

- **Hand Tossed** — Domino's own default/standard crust, and the one most
  customers get without specifying otherwise.
- **Pepperoni** — the most commonly ordered topping at any pizza chain, and
  a name a customer recognizes on this row (the same "representative
  choice" logic this project already uses elsewhere, e.g. McDonald's
  beverage aliases naming Coca-Cola for "soft drink").

A different crust or topping gives a different, sometimes meaningfully
different, number — each of these is one honestly-labeled point in that
space, not "the" 1-topping (or 2-topping) pizza. The Perfect Combo's pizza
component names an exact size and topping count ("2 Medium 1-Topping
Pizzas") with no such ambiguity — Pepperoni is still a representative
choice for *which* topping, same reasoning as above, but size and count are
not guesses.

## Why this stays CONFIRMED, not ESTIMATED, and is live-fetched

Every number summed or read here is Domino's own published figure for its
own ingredient/item, not a third party's estimate — the same standard
every other `CONFIRMED` source in this package meets, and `iter_facts()`
downloads and re-parses the current PDF on every call rather than trusting
a snapshot, the same as `mcdonalds.py`/`jack_in_the_box.py`. If Domino's
republishes the guide with different figures, this picks the change up
automatically.

The *deals themselves* (their prices, and — for Mix & Match — the 2-item
minimum) are still hand-entered; `parser/foodeals_parser/chains/dominos.py`
re-checks each one's own canary text on every scrape run rather than
deriving it from this PDF, which has no pricing information at all. The
Perfect Combo deal is the one exception: its own static description string
*does* state a price directly (`$19.99`), so that parser derives it rather
than hand-entering it — see that module's docstring.

## Why this is a separate module, not rows added to `dominos.py`

`ChainNutritionSource.confidence` is one value for everything a source
yields (`base.py`) — `dominos.py` is `ESTIMATED` for its sandwiches, pasta,
salads and wings, and mixing `CONFIRMED` rows into the same class would
either wrongly downgrade this module's rows or wrongly upgrade those. A
second source class, same `chain_name` (so it resolves to the same
`domino_s` brand) but its own `chain_slug` for the CLI (`--chain
domino_s_pizza`), keeps the two tiers honest and independently rerunnable.

## Reading the PDF

Same self-checking shape as `arbys.py`: every ingredient row on the pizza
pages ends in exactly twelve numbers (weight, calories, fat, saturated fat,
trans fat, cholesterol, sodium, carbohydrates, fiber, total sugars, added
sugars, protein — Domino's own column order, different from Arby's, which
has no "added sugars" column but does have "calories from fat"). Each
whole-pizza fact is built from a page titled `_PIZZA_CONFIGS[n].page_title`
and, within it, four specific named rows in their own sections (the crust
under CRUST, Pizza Sauce under SAUCE, Regular Cheese under "CHEESE PIZZA
ALONG WITH OTHER TOPPINGS" — not the "CHEESE ONLY PIZZA" section's own
same-named row, which is a different, larger amount for when there's no
topping to share the pizza with — and the topping under "1 TOPPING PIZZA").
Missing any of the four raises rather than guessing at a partial total.

The sides page ("Sandwiches, Pasta, Chicken & Sides") uses a different row
shape: `<name> <N> pieces <same twelve numbers>` — an explicit serving
count between the name and the numbers, rather than the pizza pages'
`<name> <twelve numbers>` directly. `_row_numbers_after_serving_size`
handles that shape specifically; each side fact is reported at Domino's own
stated serving size (2 pieces for Bread Twists, 4 for Bread Bites), not
scaled to whatever quantity a particular deal needs — deals that need more
(e.g. Perfect Combo's 8-piece Bread Twists) express that with the deal
item's own `quantity`, the same mechanism `deal_linker.py` already uses for
"2 for $5.50"-style multi-unit fixed-price items.

## The Parmesan Stuffed Crust Mix & Match pizza: two toppings, not one

The PSC variant of Mix & Match specifically names "2-topping" pizzas, not
"1 topping" like the plain Mix & Match — so this needs two named topping
rows summed in, not one. The "12" Medium Parmesan Stuffed Crust Pizza"
page has no separate "2 TOPPING PIZZA" section (Domino's own sheet only
ever lists single-topping rows, with the standing note that "additional
toppings will change nutrition values" — i.e. toppings are additive, sum
another row in for each one), so this sums the Parmesan Stuffed Crust
page's own crust + sauce + cheese rows plus *two* topping rows: Pepperoni
(the same representative choice used everywhere else in this module) and
Italian Sausage (a common, recognizable second topping, same "one
honestly-labeled point in a wide space" reasoning, not "the" 2-topping
combination). `parse_named_rows_page` generalizes the single-topping
parser above to accept any number of named rows rather than exactly one
per section, used only for this pizza — the Large/Medium 1-topping configs
are untouched, still going through the original function.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from typing import Iterator

import requests

from .base import CONFIRMED, PER_SERVING, ChainNutritionSource, NutritionFact

DOMINOS_NUTRITION_GUIDE_URL = (
    "https://cache.dominos.com/olo/6_152_7/assets/build/market/US/_en/pdf/"
    "DominosNutritionGuide.pdf"
)

# Domino's own column order on every page this module reads (different
# from Arby's — no "calories from fat" column, but an "added sugars" one).
WEIGHT, CALORIES, TOTAL_FAT, SAT_FAT = 0, 1, 2, 3
TRANS_FAT, CHOLESTEROL, SODIUM, CARBS = 4, 5, 6, 7
FIBER, TOTAL_SUGAR, ADDED_SUGAR, PROTEIN = 8, 9, 10, 11
COLUMN_COUNT = 12

_NUMBER_RE = re.compile(r"^-?\d+(?:\.\d+)?$")
_SLICES_PER_PIZZA = 8

# (section header text as printed, row name as printed) -- topping varies
# per config below, everything else is identical across pizza sizes.
_CRUST_SECTION = "CRUST"
_SAUCE_SECTION = "SAUCE"
_CHEESE_SECTION = "CHEESE PIZZA ALONG WITH OTHER TOPPINGS"
_TOPPING_SECTION = "1 TOPPING PIZZA"
_CHEESE_ONLY_SECTION = "CHEESE ONLY PIZZA"  # excluded on purpose, see docstring


@dataclass(frozen=True)
class _PizzaConfig:
    page_title: str
    item_name: str
    chain_item_id: str
    crust_row: str = "Hand Tossed (Serving Size is 1/8 of Pizza)"
    sauce_row: str = "Pizza Sauce"
    cheese_row: str = "Regular Cheese"
    topping_row: str = "Pepperoni"


# Matches the menu item name `dominos_menu.py`'s regular scrape already
# produces for the large pizza (its "one item per topping x crust"
# pattern), so the nutrition linker upgrades that item in place instead of
# creating a duplicate — this module first shipped with a differently
# worded name ("Large Hand Tossed Pepperoni Pizza") that didn't match and
# did create one; fixed. The medium config's item name is new (no existing
# medium-specific item to match), same naming style.
_PIZZA_CONFIGS = (
    _PizzaConfig(
        page_title='14" Large Hand Tossed and Crunchy Thin Pizza',
        item_name="Pepperoni Pizza (Hand Tossed)",
        chain_item_id="large-hand-tossed-1-topping",
    ),
    _PizzaConfig(
        page_title='12" Medium Hand Tossed Pizza',
        item_name="Medium Hand Tossed Pepperoni Pizza",
        chain_item_id="medium-hand-tossed-1-topping",
    ),
)

# Parmesan Stuffed Crust Mix & Match: two named toppings on their own
# dedicated crust page, not the Hand Tossed 1-topping shape above.
_PSC_PAGE_TITLE = '12" Medium Parmesan Stuffed Crust Pizza'
_PSC_CRUST_ROW = "Parmesan Stuffed Crust (Serving Size is 1/8 of Pizza)"
_PSC_TOPPING_ROWS = ("Pepperoni", "Italian Sausage")
_PSC_ITEM_NAME = "Medium Parmesan Stuffed Crust Pepperoni & Italian Sausage Pizza"
_PSC_CHAIN_ITEM_ID = "medium-psc-2-topping"

_SIDES_PAGE_TITLE = "Sandwiches, Pasta, Chicken & Sides"

# (row name as printed, expected serving-size piece count) -- the piece
# count is asserted against, not trusted blindly, so a sheet layout change
# raises instead of silently mislabeling a serving.
_SIDES_WANTED = {
    "Parmesan Bread Bites": 4,
    "Cinnamon Bread Twists": 2,
}


def _is_number(token: str) -> bool:
    return bool(_NUMBER_RE.match(token))


def _row_numbers(line: str, name: str) -> list[float] | None:
    if not line.startswith(name):
        return None
    tail = line[len(name):].split()
    if len(tail) != COLUMN_COUNT or not all(_is_number(t) for t in tail):
        return None
    return [float(t) for t in tail]


def _row_numbers_after_serving_size(
    line: str, name: str, expected_pieces: int
) -> list[float] | None:
    """`"Cinnamon Bread Twists 2 pieces 70 250 ..." -> the trailing twelve
    numbers, after asserting the serving really is `expected_pieces`
    pieces (the sides page states a piece count per row; the pizza pages
    don't)."""
    if not line.startswith(name):
        return None
    tail = line[len(name):].split()
    if len(tail) != COLUMN_COUNT + 2 or tail[1] != "pieces":
        return None
    if not _is_number(tail[0]) or int(float(tail[0])) != expected_pieces:
        return None
    numbers = tail[2:]
    if not all(_is_number(t) for t in numbers):
        return None
    return [float(t) for t in numbers]


def parse_hand_tossed_pizza_page(text: str) -> dict[str, list[float]]:
    """Pull the four wanted rows (crust/sauce/cheese/topping) out of one
    Hand Tossed pizza page's text -- page-title-agnostic, works the same
    for the Large and Medium pages (both use the identical section/row
    layout, just different per-slice numbers)."""
    found: dict[str, list[float]] = {}
    section_headers = frozenset(
        {_CRUST_SECTION, _SAUCE_SECTION, _CHEESE_SECTION, _TOPPING_SECTION, _CHEESE_ONLY_SECTION}
    )
    wanted_by_section = {
        _CRUST_SECTION: "Hand Tossed (Serving Size is 1/8 of Pizza)",
        _SAUCE_SECTION: "Pizza Sauce",
        _CHEESE_SECTION: "Regular Cheese",
        _TOPPING_SECTION: "Pepperoni",
    }
    section = ""
    for line in text.split("\n"):
        stripped = line.strip()
        # "1 TOPPING PIZZA" carries a trailing parenthetical on the sheet
        # ("... (additional toppings will change nutrition values)"), so
        # this matches by prefix rather than exact line equality.
        header_match = next(
            (h for h in section_headers if stripped.startswith(h)), None
        )
        if header_match is not None:
            section = header_match
            continue
        wanted_name = wanted_by_section.get(section)
        if wanted_name is None:
            continue
        numbers = _row_numbers(stripped, wanted_name)
        if numbers is not None and section not in found:
            found[section] = numbers
    return found


# Backwards-compatible name; kept because it's what the existing regression
# fixture/tests already refer to and the large page is still its main use.
parse_large_hand_tossed_page = parse_hand_tossed_pizza_page


def parse_named_rows_page(text: str, wanted: dict[str, str]) -> dict[str, list[float]]:
    """Generalizes `parse_hand_tossed_pizza_page` from "one row per
    section" to "any number of named rows, each within its own stated
    section" -- needed for the Parmesan Stuffed Crust pizza's *two*
    topping rows (Pepperoni, Italian Sausage), both from the same "1
    TOPPING PIZZA" section. `wanted` is `{row_name: section}`; the return
    dict is keyed by row name, not section (unlike the older function),
    since a section can now map to more than one wanted row.
    """
    found: dict[str, list[float]] = {}
    section_headers = frozenset(wanted.values()) | {_CHEESE_ONLY_SECTION}
    section = ""
    for line in text.split("\n"):
        stripped = line.strip()
        header_match = next(
            (h for h in section_headers if stripped.startswith(h)), None
        )
        if header_match is not None:
            section = header_match
            continue
        for name, wanted_section in wanted.items():
            if name in found or section != wanted_section:
                continue
            numbers = _row_numbers(stripped, name)
            if numbers is not None:
                found[name] = numbers
    return found


def parse_sides_page(text: str) -> dict[str, list[float]]:
    """Pull `_SIDES_WANTED`'s rows out of the sides page's text."""
    found: dict[str, list[float]] = {}
    for line in text.split("\n"):
        stripped = line.strip()
        for name, expected_pieces in _SIDES_WANTED.items():
            if name in found:
                continue
            numbers = _row_numbers_after_serving_size(stripped, name, expected_pieces)
            if numbers is not None:
                found[name] = numbers
    return found


class DominosPizzaNutritionSource(ChainNutritionSource):
    chain_slug = "domino_s_pizza"
    chain_name = "Domino's"
    confidence = CONFIRMED

    def __init__(self, *, limit: int | None = None) -> None:
        self.limit = limit

    def pdf_bytes(self) -> bytes:
        resp = requests.get(
            DOMINOS_NUTRITION_GUIDE_URL, headers={"User-Agent": self.user_agent}, timeout=60
        )
        resp.raise_for_status()
        if not resp.content.startswith(b"%PDF"):
            raise RuntimeError("Domino's nutrition guide URL did not return a PDF")
        return resp.content

    def _pizza_fact(self, pdf, config: _PizzaConfig) -> NutritionFact:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if not text.startswith(config.page_title):
                continue
            rows = parse_hand_tossed_pizza_page(text)
            wanted_sections = {_CRUST_SECTION, _SAUCE_SECTION, _CHEESE_SECTION, _TOPPING_SECTION}
            missing = wanted_sections - set(rows)
            if missing:
                raise RuntimeError(
                    f"Domino's {config.page_title!r} page found, but missing rows: {missing}"
                )
            per_slice = {
                field: sum(rows[section][idx] for section in wanted_sections)
                for field, idx in (
                    ("calories", CALORIES),
                    ("protein_g", PROTEIN),
                    ("fat_g", TOTAL_FAT),
                    ("carbs_g", CARBS),
                )
            }
            whole = {k: round(v * _SLICES_PER_PIZZA, 1) for k, v in per_slice.items()}
            return NutritionFact(
                item_name=config.item_name,
                calories=whole["calories"],
                protein_g=whole["protein_g"],
                carbs_g=whole["carbs_g"],
                fat_g=whole["fat_g"],
                basis=PER_SERVING,
                source_url=DOMINOS_NUTRITION_GUIDE_URL,
                chain_item_id=config.chain_item_id,
            )
        raise RuntimeError(
            f"Domino's nutrition guide has no page titled {config.page_title!r} — layout changed"
        )

    def _psc_two_topping_fact(self, pdf) -> NutritionFact:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if not text.startswith(_PSC_PAGE_TITLE):
                continue
            wanted = {
                _PSC_CRUST_ROW: _CRUST_SECTION,
                "Pizza Sauce": _SAUCE_SECTION,
                "Regular Cheese": _CHEESE_SECTION,
            }
            for topping in _PSC_TOPPING_ROWS:
                wanted[topping] = _TOPPING_SECTION
            rows = parse_named_rows_page(text, wanted)
            missing = set(wanted) - set(rows)
            if missing:
                raise RuntimeError(
                    f"Domino's {_PSC_PAGE_TITLE!r} page found, but missing rows: {missing}"
                )
            per_slice = {
                field: sum(rows[name][idx] for name in wanted)
                for field, idx in (
                    ("calories", CALORIES),
                    ("protein_g", PROTEIN),
                    ("fat_g", TOTAL_FAT),
                    ("carbs_g", CARBS),
                )
            }
            whole = {k: round(v * _SLICES_PER_PIZZA, 1) for k, v in per_slice.items()}
            return NutritionFact(
                item_name=_PSC_ITEM_NAME,
                calories=whole["calories"],
                protein_g=whole["protein_g"],
                carbs_g=whole["carbs_g"],
                fat_g=whole["fat_g"],
                basis=PER_SERVING,
                source_url=DOMINOS_NUTRITION_GUIDE_URL,
                chain_item_id=_PSC_CHAIN_ITEM_ID,
            )
        raise RuntimeError(
            f"Domino's nutrition guide has no page titled {_PSC_PAGE_TITLE!r} — layout changed"
        )

    def _sides_facts(self, pdf) -> list[NutritionFact]:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if not text.startswith(_SIDES_PAGE_TITLE):
                continue
            rows = parse_sides_page(text)
            missing = set(_SIDES_WANTED) - set(rows)
            if missing:
                raise RuntimeError(
                    f"Domino's {_SIDES_PAGE_TITLE!r} page found, but missing rows: {missing}"
                )
            facts = []
            for name, pieces in _SIDES_WANTED.items():
                numbers = rows[name]
                facts.append(
                    NutritionFact(
                        item_name=name,
                        calories=numbers[CALORIES],
                        protein_g=numbers[PROTEIN],
                        carbs_g=numbers[CARBS],
                        fat_g=numbers[TOTAL_FAT],
                        serving_size_g=numbers[WEIGHT],
                        basis=PER_SERVING,
                        source_url=DOMINOS_NUTRITION_GUIDE_URL,
                        chain_item_id=f"sides-{pieces}pc-" + name.lower().replace(" ", "-"),
                    )
                )
            return facts
        raise RuntimeError(
            f"Domino's nutrition guide has no page titled {_SIDES_PAGE_TITLE!r} — layout changed"
        )

    def iter_facts(self) -> Iterator[NutritionFact]:
        import pdfplumber  # imported here so the rest of the package needs no PDF stack

        with pdfplumber.open(io.BytesIO(self.pdf_bytes())) as pdf:
            facts = [self._pizza_fact(pdf, config) for config in _PIZZA_CONFIGS]
            facts.append(self._psc_two_topping_fact(pdf))
            facts.extend(self._sides_facts(pdf))

        if self.limit:
            facts = facts[: self.limit]
        yield from facts
