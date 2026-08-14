"""
Domino's pizza — one deliberate, narrow exception to `dominos.py`'s "no
pizza" rule.

`dominos.py`'s own docstring explains why Domino's pizza is excluded from
that source entirely: nutrition sources report toppings individually (a
build-your-own configuration cut into an unknown number of slices), not as
an assembled whole pizza, so pairing one against a per-pizza price would be
a guess. That reasoning still holds in general — this module does not
reopen it for the ~115 pizza rows in the stored menu.

What changed: the user asked specifically to track one deal —
`dominos.com/en/deals`'s "Weeklong Carryout" large 1-topping pizza,
$7.99, carryout only — and pointed at Domino's own official nutrition PDF
rather than a third-party aggregator. That PDF has the same build-your-own
shape as everything else (crust, sauce, cheese, and each topping given
*per one slice*, 1/8 of a 14" Large), but for exactly one configuration
that shape stops being a blocker: sum the four components that make
"Large Hand Tossed, one topping" (crust + sauce + "cheese along with other
toppings" + the topping) and multiply by the pizza's own stated 8 slices,
and the result is a real, correctly-assembled whole-pizza total — not a
guess, an addition of numbers the chain itself publishes for exactly this
purpose (it's how Domino's own online nutrition calculator gets its
answer too).

## The two choices this still requires, and why

The deal doesn't pin a crust or a topping — "any crust," "1 topping" — so
two defaults had to be picked to produce one number:

- **Hand Tossed** — Domino's own default/standard crust, and the one most
  customers get without specifying otherwise.
- **Pepperoni** — the most commonly ordered topping at any pizza chain, and
  a name a customer recognizes on this row (the same "representative
  choice" logic this project already uses elsewhere, e.g. McDonald's
  beverage aliases naming Coca-Cola for "soft drink").

A different crust or topping gives a different, sometimes meaningfully
different, number — this is one honestly-labeled point in that space, not
"the" 1-topping pizza.

## Why this stays CONFIRMED, not ESTIMATED, and is live-fetched

Every number summed here is Domino's own published figure for its own
ingredient, not a third party's estimate — the same standard every other
`CONFIRMED` source in this package meets, and `iter_facts()` downloads and
re-parses the current PDF on every call rather than trusting a snapshot,
the same as `mcdonalds.py`/`jack_in_the_box.py`. If Domino's republishes
the guide with different per-ingredient figures, this picks the change up
automatically.

The *deal itself* ($7.99, carryout only) is still hand-entered, but not
for the reason once written here — `dominos.com/en/deals` turned out to
be scrapeable after all; its `__NEXT_DATA__` blob embeds a real, parseable
i18next translation store (`parser/foodeals_parser/chains/dominos.py`
reads it). The blocker is what's *in* that store: it mixes live copy with
stale/historical campaign strings with nothing marking which is current,
and the one static string that does pair a price with a topping count
says "3-Topping", not "1-Topping" — contradicting two independent
rendered-page reads. So the price stays hand-verified; the deal parser
instead re-checks, on every run, that the store's
`tiles.wlc_psc_awareness.toppings` string still says "CARRYOUT ANY
1-TOPPING" and pulls the deal from view automatically if that stops being
true. The judgment calls above (crust, topping) are a separate thing —
which configuration to price, not whether to trust the numbers — and
`arbys.py`'s shake-size default and KFC's mashed-potatoes-with-gravy
default make the identical kind of call without either module being
downgraded for it.

## Why this is a separate module, not a row added to `dominos.py`

`ChainNutritionSource.confidence` is one value for everything a source
yields (`base.py`) — `dominos.py` is `ESTIMATED` for its sandwiches, pasta,
salads and wings, and mixing a `CONFIRMED` pizza row into the same class
would either wrongly downgrade this row or wrongly upgrade those. A
second source class, same `chain_name` (so it resolves to the same
`domino_s` brand) but its own `chain_slug` for the CLI (`--chain
domino_s_pizza`), keeps the two tiers honest and independently rerunnable.

## Reading the page

Same self-checking shape as `arbys.py`: every ingredient row on this sheet
ends in exactly twelve numbers (weight, calories, fat, saturated fat,
trans fat, cholesterol, sodium, carbohydrates, fiber, total sugars, added
sugars, protein — Domino's own column order, different from Arby's, which
has no "added sugars" column but does have "calories from fat"). The
sheet is read for the one page titled "14" Large Hand Tossed and Crunchy
Thin Pizza" and, within it, four specific named rows in their own
sections (Hand Tossed under CRUST, Pizza Sauce under SAUCE, Regular Cheese
under "CHEESE PIZZA ALONG WITH OTHER TOPPINGS" — not the "CHEESE ONLY
PIZZA" section's own same-named row, which is a different, larger amount
for when there's no topping to share the pizza with — and Pepperoni under
"1 TOPPING PIZZA"). Missing any of the four raises rather than guessing
at a partial total.
"""

from __future__ import annotations

import io
import re
from typing import Iterator

import requests

from .base import CONFIRMED, PER_SERVING, ChainNutritionSource, NutritionFact

DOMINOS_NUTRITION_GUIDE_URL = (
    "https://cache.dominos.com/olo/6_152_7/assets/build/market/US/_en/pdf/"
    "DominosNutritionGuide.pdf"
)

_PAGE_TITLE = '14" Large Hand Tossed and Crunchy Thin Pizza'

# Domino's own column order on this sheet (different from Arby's — no
# "calories from fat" column, but an "added sugars" one).
WEIGHT, CALORIES, TOTAL_FAT, SAT_FAT = 0, 1, 2, 3
TRANS_FAT, CHOLESTEROL, SODIUM, CARBS = 4, 5, 6, 7
FIBER, TOTAL_SUGAR, ADDED_SUGAR, PROTEIN = 8, 9, 10, 11
COLUMN_COUNT = 12

_NUMBER_RE = re.compile(r"^-?\d+(?:\.\d+)?$")
_SLICES_PER_LARGE_PIZZA = 8
# Matches the existing menu item name `dominos_menu.py` already produces
# for this exact pizza (its "one item per topping x crust" pattern) so the
# nutrition linker upgrades that item in place instead of creating a
# duplicate — this module first shipped with a differently-worded name
# ("Large Hand Tossed Pepperoni Pizza") that didn't match and did create
# a duplicate; fixed here.
_ITEM_NAME = "Pepperoni Pizza (Hand Tossed)"

# (section header text as printed, row name as printed)
_WANTED = {
    "CRUST": "Hand Tossed (Serving Size is 1/8 of Pizza)",
    "SAUCE": "Pizza Sauce",
    "CHEESE PIZZA ALONG WITH OTHER TOPPINGS": "Regular Cheese",
    "1 TOPPING PIZZA": "Pepperoni",
}
_SECTION_HEADERS = frozenset(_WANTED) | {"CHEESE ONLY PIZZA"}


def _is_number(token: str) -> bool:
    return bool(_NUMBER_RE.match(token))


def _row_numbers(line: str, name: str) -> list[float] | None:
    if not line.startswith(name):
        return None
    tail = line[len(name):].split()
    if len(tail) != COLUMN_COUNT or not all(_is_number(t) for t in tail):
        return None
    return [float(t) for t in tail]


def parse_large_hand_tossed_page(text: str) -> dict[str, list[float]]:
    """Pull the four wanted rows out of the Large Hand Tossed page's text."""
    found: dict[str, list[float]] = {}
    section = ""
    for line in text.split("\n"):
        stripped = line.strip()
        # "1 TOPPING PIZZA" carries a trailing parenthetical on the sheet
        # ("... (additional toppings will change nutrition values)"), so
        # this matches by prefix rather than exact line equality.
        header_match = next(
            (h for h in _SECTION_HEADERS if stripped.startswith(h)), None
        )
        if header_match is not None:
            section = header_match
            continue
        wanted_name = _WANTED.get(section)
        if wanted_name is None:
            continue
        numbers = _row_numbers(stripped, wanted_name)
        if numbers is not None and section not in found:
            found[section] = numbers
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

    def fact_from_pdf(self, data: bytes) -> NutritionFact:
        import pdfplumber  # imported here so the rest of the package needs no PDF stack

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                if not text.startswith(_PAGE_TITLE):
                    continue
                rows = parse_large_hand_tossed_page(text)
                missing = set(_WANTED) - set(rows)
                if missing:
                    raise RuntimeError(
                        f"Domino's Large Hand Tossed page found, but missing rows: {missing}"
                    )
                per_slice = {
                    field: sum(rows[section][idx] for section in _WANTED)
                    for field, idx in (
                        ("calories", CALORIES),
                        ("protein_g", PROTEIN),
                        ("fat_g", TOTAL_FAT),
                        ("carbs_g", CARBS),
                    )
                }
                whole = {k: round(v * _SLICES_PER_LARGE_PIZZA, 1) for k, v in per_slice.items()}
                return NutritionFact(
                    item_name=_ITEM_NAME,
                    calories=whole["calories"],
                    protein_g=whole["protein_g"],
                    carbs_g=whole["carbs_g"],
                    fat_g=whole["fat_g"],
                    basis=PER_SERVING,
                    source_url=DOMINOS_NUTRITION_GUIDE_URL,
                    chain_item_id="large-hand-tossed-1-topping",
                )
        raise RuntimeError(
            f"Domino's nutrition guide has no page titled {_PAGE_TITLE!r} — layout changed"
        )

    def iter_facts(self) -> Iterator[NutritionFact]:
        facts = [self.fact_from_pdf(self.pdf_bytes())]
        if self.limit:
            facts = facts[: self.limit]
        yield from facts
