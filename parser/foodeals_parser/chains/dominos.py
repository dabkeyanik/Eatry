"""
dominos.py — narrow "canary" parsers for specific Domino's deals, currently
four: the Weeklong Carryout large 1-topping pizza ($7.99), the Mix & Match
deal ($6.99 each, any 2+), the Perfect Combo ($19.99, four named items), and
the Parmesan Stuffed Crust Mix & Match ($10.99 each, any 2+).

## Why a canary, not a self-deriving price parser

`dominos.com/en/deals` looks unscrapeable at a glance (stripping `<script>`
tags leaves ~0 characters of body text), but it isn't: the page's
`__NEXT_DATA__` script embeds a real i18next translation store at
`props.pageProps._nextI18Next.initialI18nStore.en.tiles` — genuine,
`json.loads`-able JSON, no headless browser needed.

The problem is what's *in* that store. It's a flat bag of translation
strings shared across many components and campaigns — including clearly
stale ones (dated regional promos like "$5.99 ... Valid May 2nd - May
8th", old rewards copy) — with no field marking which entries are
currently live, and it never once pairs a per-item Mix & Match price with
its "2 or more" quantity condition, or the 1-topping deal's price with its
topping count, in the same string. Two keys describe the 1-topping deal and
disagree outright:

  - `tiles.HeroWeekLongCarryout_description` pairs a price with a topping
    count: "All Day. Every Day. Carryout Deal — Large 3-Topping Pizza
    $7.99 Each — Carryout Only". 3-topping, not 1.
  - `tiles.wlc_psc_awareness.toppings` says "CARRYOUT ANY 1-TOPPING" —
    the topping count the DB actually tracks, matching two independent
    live rendered-page reads — but its own `legal` text defers pricing to
    checkout ("Pricing for online orders available at checkout"), so no
    static string pairs "$7.99" with "1-topping".

So neither parser below derives its deal's price from the page. Each
treats one specific, narrow static string as a canary: if it's still
exactly what's expected, that re-affirms the matching hand-verified deal
built below. If the text changes or the key disappears, that deal is
dropped from this run's output — `db_writer.write_deals` then expires it
(`status = 'expired'`), pulling it from the app until a human re-verifies,
rather than silently continuing to show a claim that can no longer be
checked. See `scrapers/foodeals/nutrition/dominos_pizza.py` for the
nutrition side of the 1-topping deal, and `planning/architecture.md`.

## Mix & Match's item list, and why only one representative item

Both live rendered-page reads (2026-08-14) describe eligible items as
"any two or more medium 2-topping pizzas, sides, and desserts" — a wide,
informally-bounded category ("sides and desserts" names nothing specific),
not a short enumerated list like the Perfect Combo deal's four named items
(`tiles.1999PerfectCombo_description`, not built here — needs new medium-
pizza/bread-bites/twists/soda menu items and nutrition this session didn't
build). Rather than invent a specific side or dessert nobody confirmed is
actually on the current list, this uses the one item both reads named
explicitly and consistently — a pizza — and reuses the same representative
choice already established for the 1-topping deal (`Pepperoni Pizza (Hand
Tossed)`, `nutrition/dominos_pizza.py`'s hand-tossed/pepperoni defaults),
same "one honestly-labeled point in a wide space" judgment call, not "the"
Mix & Match item. `deals.minimum_quantity` records the real 2-item minimum
even though the per-item price this evaluates doesn't depend on it — see
`deal_linker.py`'s `_build_fixed_price_options` docstring for why a flat
per-item price needs no combinatorial evaluator here.

## Perfect Combo: the one Domino's deal that doesn't need hand-verification

`tiles.1999PerfectCombo_description` is unlike every other Domino's tile
checked so far — it's a single, complete, internally-consistent sentence
naming exact quantities and a real price together: "2 Medium 1-Topping
Pizzas, 16-piece Parmesan Bread Bites, 8 Piece Cinnamon Bread Twists and a
2 Liter of Coke for $19.99." So this deal's price is *derived* from the
page (`_PRICE_RE` against this one string), re-verified every run along
with the item list, rather than hand-entered like the other two. The
pizza's topping (Pepperoni) is still a representative choice, same
reasoning and same module as the other two deals — size and count ("2
Medium 1-Topping") are not. The 2-liter Coca-Cola is listed as an
`included_item` for visibility (it's genuinely part of what you get); it
gets its own placeholder menu item (`db_writer.py` creates one for any
deal item text that doesn't resolve to an existing item) but deliberately
carries no nutrition or price of its own. Domino's own nutrition PDF has
no beverage pages at all (checked directly), and the one Coke item already
in this DB is a single ~20oz bottle, not 2 liters, so pointing at that
item would silently misrepresent the serving size rather than just omit
an unknown one. Contributes nothing to the option's price or nutrition
totals as a result -- the conservative direction to be wrong in.

## Parmesan Stuffed Crust Mix & Match: same shape, its own tile and price

`tiles.psc_mix_and_match_tile` is the PSC counterpart of the plain Mix &
Match's two keys, bundled into one nested tile instead of two flat ones:
`choose_two_or_more` ("Choose 2 or more") is this deal's quantity canary,
and `psc_mix_and_match` ("Parmesan Stuffed Crust Mix And Match") confirms
it's still this specific deal. Same absence as everywhere else on this
page: nothing here states the $10.99 price, which is hand-verified from a
live rendered-page read (2026-08-14) instead. Eligible items are "2-topping
Parmesan Stuffed Crust Pizzas" specifically — narrower than the plain Mix &
Match's "pizzas, sides, and desserts," but still not one exact SKU, so this
reuses the same representative-item reasoning: `nutrition/dominos_pizza.py`
sums a Medium Parmesan Stuffed Crust pizza with two named toppings
(Pepperoni, Italian Sausage — the second is a new judgment call this deal
specifically needed, see that module's docstring for why).
"""

from __future__ import annotations

import json
import re

from foodeals.models import DealRecord, RawSourceDocument

from ..base import BaseChainParser

_NEXT_DATA_RE = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
    re.S,
)

# Matches the menu items `dominos_menu.py` + `nutrition/dominos_pizza.py`
# already maintain for these exact pizzas (large / medium, hand tossed,
# pepperoni — see that module's docstring for why those defaults were
# picked).
_REPRESENTATIVE_PIZZA = "Pepperoni Pizza (Hand Tossed)"
_REPRESENTATIVE_MEDIUM_PIZZA = "Medium Hand Tossed Pepperoni Pizza"
_REPRESENTATIVE_PSC_PIZZA = "Medium Parmesan Stuffed Crust Pepperoni & Italian Sausage Pizza"

_PERFECT_COMBO_PRICE_RE = re.compile(r"\$(\d+\.\d{2})")
_PERFECT_COMBO_EXPECTED_PARTS = (
    "2 Medium 1-Topping Pizzas",
    "16-piece Parmesan Bread Bites",
    "8 Piece Cinnamon Bread Twists",
    "2 Liter of Coke",
)


class DominosParser(BaseChainParser):
    chain_slug = "dominos"
    chain_name = "Domino's"

    def parse_document(self, document: RawSourceDocument) -> list[DealRecord]:
        tiles = self._read_tiles(document.body)
        deals: list[DealRecord] = []

        one_topping = self._build_one_topping_deal(document, tiles)
        if one_topping is not None:
            deals.append(one_topping)

        mix_and_match = self._build_mix_and_match_deal(document, tiles)
        if mix_and_match is not None:
            deals.append(mix_and_match)

        perfect_combo = self._build_perfect_combo_deal(document, tiles)
        if perfect_combo is not None:
            deals.append(perfect_combo)

        psc_mix_and_match = self._build_psc_mix_and_match_deal(document, tiles)
        if psc_mix_and_match is not None:
            deals.append(psc_mix_and_match)

        return deals

    def _build_one_topping_deal(
        self, document: RawSourceDocument, tiles: dict
    ) -> DealRecord | None:
        expected = "CARRYOUT ANY 1-TOPPING"
        awareness = tiles.get("wlc_psc_awareness")
        toppings_text = awareness.get("toppings") if isinstance(awareness, dict) else None
        if not isinstance(toppings_text, str) or expected not in toppings_text.upper():
            return None

        price = 7.99
        return self.build_structured_deal(
            document=document,
            title="Large 1-Topping Pizza Carryout Deal",
            summary="Any large 1-topping pizza, carryout only, every day.",
            price_text=f"${price:.2f}",
            offer_text=(
                f'dominos.com "wlc_psc_awareness" tile: {toppings_text!r} — '
                "hand-verified at $7.99, carryout only, all day every day "
                "(Weeklong Carryout Deal)."
            ),
            terms=(
                "Carryout only. Price is hand-verified, not read from the "
                "page automatically — dominos.com does not publish it in "
                "static form paired with the topping count. This deal is "
                "re-affirmed each run only while the site's own "
                '"CARRYOUT ANY 1-TOPPING" copy is still present; see the '
                "module docstring."
            ),
            confidence="confirmed",
            redemption_channels=["web", "in_store"],
            deal_type="fixed_price",
            headline_price_amount=price,
            effective_price_amount=price,
            requires_pickup=True,
            excludes_delivery=True,
            store_scope="national",
            deal_items=[
                {
                    "item_name_text": _REPRESENTATIVE_PIZZA,
                    "item_role": "discounted_item",
                    "quantity": 1,
                }
            ],
            raw_attributes={
                "i18next_path": "tiles.wlc_psc_awareness.toppings",
                "canary_text": toppings_text,
            },
        )

    def _build_mix_and_match_deal(
        self, document: RawSourceDocument, tiles: dict
    ) -> DealRecord | None:
        expected = "CHOOSE ANY 2 OR MORE"
        quantity_text = tiles.get("choose_any_2_or_more")
        deal_name = tiles.get("mix_match_deal")
        if not isinstance(quantity_text, str) or expected not in quantity_text.upper():
            return None
        if not isinstance(deal_name, str) or "mix & match" not in deal_name.lower():
            return None

        price = 6.99
        return self.build_structured_deal(
            document=document,
            title="Mix & Match Deal",
            summary=(
                "Any 2 or more medium 2-topping pizzas, sides, and "
                "desserts, $6.99 each."
            ),
            price_text=f"${price:.2f}",
            offer_text=(
                f'dominos.com tiles: mix_match_deal={deal_name!r}, '
                f"choose_any_2_or_more={quantity_text!r} — hand-verified "
                "at $6.99 each, 2-item minimum."
            ),
            terms=(
                "2-item minimum across eligible pizzas, sides, and "
                "desserts (participation and exact eligible items vary by "
                "store). Price is hand-verified, not read from the page "
                "automatically — dominos.com never pairs a dollar amount "
                'with "2 or more" in static form. Re-affirmed each run '
                'only while the site\'s own "Choose Any 2 or More" copy is '
                "still present; see the module docstring for why only one "
                "representative pizza is priced here, not the full "
                "pizzas/sides/desserts list."
            ),
            confidence="confirmed",
            redemption_channels=["web", "in_store"],
            deal_type="mix_and_match",
            headline_price_amount=price,
            effective_price_amount=price,
            minimum_quantity=2,
            store_scope="national",
            deal_items=[
                {
                    "item_name_text": _REPRESENTATIVE_PIZZA,
                    "item_role": "discounted_item",
                    "quantity": 1,
                }
            ],
            raw_attributes={
                "i18next_path": "tiles.choose_any_2_or_more",
                "canary_text": quantity_text,
            },
        )

    def _build_perfect_combo_deal(
        self, document: RawSourceDocument, tiles: dict
    ) -> DealRecord | None:
        description = tiles.get("1999PerfectCombo_description")
        if not isinstance(description, str):
            return None
        if not all(part in description for part in _PERFECT_COMBO_EXPECTED_PARTS):
            return None
        price_match = _PERFECT_COMBO_PRICE_RE.search(description)
        if not price_match:
            return None
        price = float(price_match.group(1))

        return self.build_structured_deal(
            document=document,
            title="Perfect Combo Deal",
            summary=description,
            price_text=f"${price:.2f}",
            offer_text=(
                f'dominos.com "1999PerfectCombo_description" tile: '
                f"{description!r}"
            ),
            terms=(
                "No substitutions permitted (per dominos.com). Pizza "
                "topping is a representative choice (Pepperoni), not "
                "specified by the deal itself; size and count (2 Medium "
                "1-Topping) are not. The 2-Liter Coca-Cola is listed but "
                "carries no price or nutrition data -- it isn't in "
                "Domino's own nutrition guide, and no other confirmed "
                "source for its exact packaging was checked. Unlike this "
                "chain's other deals, the price above is derived directly "
                "from the page's own description text, re-verified every "
                "run, not hand-entered; see the module docstring."
            ),
            confidence="confirmed",
            redemption_channels=["web", "in_store"],
            deal_type="bundle_price",
            headline_price_amount=price,
            effective_price_amount=price,
            store_scope="national",
            deal_items=[
                {
                    "item_name_text": _REPRESENTATIVE_MEDIUM_PIZZA,
                    "item_role": "included_item",
                    "quantity": 2,
                },
                {
                    "item_name_text": "Parmesan Bread Bites",
                    "item_role": "included_item",
                    "quantity": 4,
                },
                {
                    "item_name_text": "Cinnamon Bread Twists",
                    "item_role": "included_item",
                    "quantity": 4,
                },
                {
                    "item_name_text": "2-Liter Coca-Cola",
                    "item_role": "included_item",
                    "quantity": 1,
                },
            ],
            raw_attributes={
                "i18next_path": "tiles.1999PerfectCombo_description",
                "canary_text": description,
                "price_derived_from_page": True,
            },
        )

    def _build_psc_mix_and_match_deal(
        self, document: RawSourceDocument, tiles: dict
    ) -> DealRecord | None:
        expected = "CHOOSE 2 OR MORE"
        psc_tile = tiles.get("psc_mix_and_match_tile")
        quantity_text = psc_tile.get("choose_two_or_more") if isinstance(psc_tile, dict) else None
        deal_name = psc_tile.get("psc_mix_and_match") if isinstance(psc_tile, dict) else None
        if not isinstance(quantity_text, str) or expected not in quantity_text.upper():
            return None
        if not isinstance(deal_name, str) or "parmesan stuffed crust" not in deal_name.lower():
            return None

        price = 10.99
        return self.build_structured_deal(
            document=document,
            title="Parmesan Stuffed Crust Mix & Match Deal",
            summary="Any 2 or more 2-topping Parmesan Stuffed Crust pizzas, $10.99 each.",
            price_text=f"${price:.2f}",
            offer_text=(
                f'dominos.com "psc_mix_and_match_tile" tile: '
                f"psc_mix_and_match={deal_name!r}, "
                f"choose_two_or_more={quantity_text!r} — hand-verified at "
                "$10.99 each, 2-item minimum."
            ),
            terms=(
                "2-item minimum across eligible Parmesan Stuffed Crust "
                "pizzas (participation varies by store). Price is "
                "hand-verified, not read from the page automatically -- "
                "dominos.com never pairs a dollar amount with \"2 or "
                'more" in static form. Re-affirmed each run only while '
                'the site\'s own "Choose 2 or more" copy is still present; '
                "see the module docstring for why only one representative "
                "2-topping pizza is priced here, not every eligible "
                "combination."
            ),
            confidence="confirmed",
            redemption_channels=["web", "in_store"],
            deal_type="mix_and_match",
            headline_price_amount=price,
            effective_price_amount=price,
            minimum_quantity=2,
            store_scope="national",
            deal_items=[
                {
                    "item_name_text": _REPRESENTATIVE_PSC_PIZZA,
                    "item_role": "discounted_item",
                    "quantity": 1,
                }
            ],
            raw_attributes={
                "i18next_path": "tiles.psc_mix_and_match_tile.choose_two_or_more",
                "canary_text": quantity_text,
            },
        )

    def _read_tiles(self, body: str) -> dict:
        match = _NEXT_DATA_RE.search(body)
        if not match:
            return {}
        try:
            data = json.loads(match.group(1))
        except json.JSONDecodeError:
            return {}

        tiles = (
            data.get("props", {})
            .get("pageProps", {})
            .get("_nextI18Next", {})
            .get("initialI18nStore", {})
            .get("en", {})
            .get("tiles", {})
        )
        return tiles if isinstance(tiles, dict) else {}
