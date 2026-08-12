from __future__ import annotations

import re

from foodeals.models import RawSourceDocument

from ..base import BaseChainParser


class TacoBellParser(BaseChainParser):
    chain_slug = "taco_bell"
    chain_name = "Taco Bell"

    # Taco Bell's own offers-and-deals page (tacobell.com/offers-and-deals) has
    # zero priced offers in its static HTML -- just a "join Rewards to unlock
    # a free item on the app" CTA, the same loyalty-marketing-copy dead end
    # Carl's Jr./Hardee's hit (see planning/architecture.md). brandeating.com's
    # per-chain promotions page is a real, dated, third-party fallback with
    # genuine "$X for Y" deal text -- same trust tier as JITB's fallback page,
    # and it happens to carry many other chains too (not pursued here; only
    # Taco Bell's section had deal text specific enough to structure).
    _QTY_FOR_PRICE_RE = re.compile(r"(\d+)\s+([a-z][\w' ]*?)\s+for\s+\$(\d+(?:\.\d{1,2})?)", re.I)
    _ITEM_FOR_PRICE_RE = re.compile(r"([A-Z][\w' ]*?)\s+for\s+\$(\d+(?:\.\d{1,2})?)")

    def parse_document(self, document: RawSourceDocument) -> list:
        soup = self.make_soup(document.body)
        anchor = soup.find(id="tacobell")
        if anchor is None:
            return []
        content = anchor.find_next_sibling("div")
        if content is None:
            return []

        deals_marker = content.find("b", string=lambda text: bool(text) and text.strip() == "Deals")
        if deals_marker is None:
            return []
        deals_li = deals_marker.find_parent("li")
        deals_ul = deals_li.find_next_sibling("ul") if deals_li else None
        if deals_ul is None:
            return []

        deals: list = []
        seen_titles: set[str] = set()
        for li in deals_ul.find_all("li"):
            # Direct text nodes only -- skips nested "(details)"/"(review)"
            # links so they don't pollute the title/offer text.
            text = self.normalize_text("".join(li.find_all(string=True, recursive=False)))
            if not text or "$" not in text or text in seen_titles:
                continue
            seen_titles.add(text)

            extra = self._interpret(text)
            deals.append(
                self.build_structured_deal(
                    document=document,
                    title=text,
                    price_text=self.extract_price_text(text),
                    offer_text=text,
                    confidence="medium",
                    redemption_channels=["web", "app"],
                    raw_attributes={"selector": "div#tacobell Deals li"},
                    **extra,
                )
            )
        return deals

    def _interpret(self, text: str) -> dict:
        # "4 drinks for $5" -- an explicit quantity, mirrors JITB's N-for-price
        # shape but the item name here is generic ("drinks"), not a specific
        # menu item, so it leans on a representative alias at evaluation time.
        match = self._QTY_FOR_PRICE_RE.search(text)
        if match:
            quantity = int(match.group(1))
            item_name = match.group(2).strip()
            price = float(match.group(3))
            return {
                "deal_type": "fixed_price",
                "headline_price_amount": price,
                "effective_price_amount": price,
                "deal_items": [
                    {"item_name_text": item_name, "item_role": "discounted_item", "quantity": quantity}
                ],
            }

        # "Medium Fountain Drink or Freeze for $1" -- an "either/or" choice at
        # one fixed price. Each option becomes its own discounted_item; which
        # one is "best" falls out of the shared best-option selection every
        # other fixed_price deal already goes through, same as _build_bogo_options.
        match = self._ITEM_FOR_PRICE_RE.search(text)
        if match:
            price = float(match.group(2))
            item_names = [name.strip() for name in match.group(1).split(" or ") if name.strip()]
            if item_names:
                return {
                    "deal_type": "fixed_price",
                    "headline_price_amount": price,
                    "effective_price_amount": price,
                    "deal_items": [
                        {"item_name_text": name, "item_role": "discounted_item", "quantity": 1}
                        for name in item_names
                    ],
                }

        # "$7 Build Your Own Luxe Cravings Box", "$15.00 Meal for 2" -- real
        # priced deals, but "Build Your Own X"/"Meal for N" name a bundle
        # concept, not a discrete scraped menu item (same unresolvable shape
        # as Wendy's "Premium Combo" -- see deal_linker.py). Captured for
        # visibility with no deal_items rather than guessing at one.
        return {}
