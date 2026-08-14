"""
dominos.py — a narrow "canary" parser for exactly one Domino's deal: the
Weeklong Carryout large 1-topping pizza at $7.99.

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
currently live. Two keys describe this deal and disagree:

  - `tiles.HeroWeekLongCarryout_description` pairs a price with a topping
    count: "All Day. Every Day. Carryout Deal — Large 3-Topping Pizza
    $7.99 Each — Carryout Only". 3-topping, not 1.
  - `tiles.wlc_psc_awareness.toppings` says "CARRYOUT ANY 1-TOPPING" —
    the topping count the DB actually tracks, matching two independent
    live rendered-page reads — but its own `legal` text defers pricing to
    checkout ("Pricing for online orders available at checkout"), so no
    static string pairs "$7.99" with "1-topping".

So this parser doesn't derive the deal from the page at all. It treats
`wlc_psc_awareness.toppings` as a canary: if it still reads "CARRYOUT ANY
1-TOPPING", that re-affirms the hand-verified $7.99/large/1-topping deal
built below. If that text changes or the key disappears, this returns no
deals — `db_writer.write_deals` then expires the brand's active deal
(`status = 'expired'`), pulling it from the app until a human re-verifies
rather than silently continuing to show a claim that can no longer be
checked. See `scrapers/foodeals/nutrition/dominos_pizza.py` for the
nutrition side of this same deal, and `planning/architecture.md`.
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

_EXPECTED_TOPPINGS_TEXT = "CARRYOUT ANY 1-TOPPING"

# Matches the menu item `dominos_menu.py` + `nutrition/dominos_pizza.py`
# already maintain for this exact pizza (large, hand tossed, pepperoni —
# see that module's docstring for why those two defaults were picked).
_ITEM_NAME = "Pepperoni Pizza (Hand Tossed)"
_PRICE = 7.99


class DominosParser(BaseChainParser):
    chain_slug = "dominos"
    chain_name = "Domino's"

    def parse_document(self, document: RawSourceDocument) -> list[DealRecord]:
        toppings_text = self._read_toppings_tile(document.body)
        if not toppings_text or _EXPECTED_TOPPINGS_TEXT not in toppings_text.upper():
            return []

        return [
            self.build_structured_deal(
                document=document,
                title="Large 1-Topping Pizza Carryout Deal",
                summary="Any large 1-topping pizza, carryout only, every day.",
                price_text=f"${_PRICE:.2f}",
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
                headline_price_amount=_PRICE,
                effective_price_amount=_PRICE,
                requires_pickup=True,
                excludes_delivery=True,
                store_scope="national",
                deal_items=[
                    {
                        "item_name_text": _ITEM_NAME,
                        "item_role": "discounted_item",
                        "quantity": 1,
                    }
                ],
                raw_attributes={
                    "i18next_path": "tiles.wlc_psc_awareness.toppings",
                    "canary_text": toppings_text,
                },
            )
        ]

    def _read_toppings_tile(self, body: str) -> str | None:
        match = _NEXT_DATA_RE.search(body)
        if not match:
            return None
        try:
            data = json.loads(match.group(1))
        except json.JSONDecodeError:
            return None

        tiles = (
            data.get("props", {})
            .get("pageProps", {})
            .get("_nextI18Next", {})
            .get("initialI18nStore", {})
            .get("en", {})
            .get("tiles", {})
        )
        awareness = tiles.get("wlc_psc_awareness")
        if not isinstance(awareness, dict):
            return None
        toppings = awareness.get("toppings")
        return toppings if isinstance(toppings, str) else None
