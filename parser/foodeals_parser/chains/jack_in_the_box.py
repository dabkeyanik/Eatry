from __future__ import annotations

import re

from bs4 import Tag

from foodeals.models import RawSourceDocument

from ..base import BaseChainParser


class JackInTheBoxParser(BaseChainParser):
    chain_slug = "jack_in_the_box"
    chain_name = "Jack in the Box"

    # "2 for $5.50 Sausage Croissants" — the only title shape on this page
    # precise enough to trust: an exact quantity, an exact total price, one
    # named item. Everything else here (bundle descriptions with no stated
    # price, "typically around $X-$Y" ranges, recaps of promos that have
    # already ended) stays unparsed on purpose — see planning/architecture.md.
    _N_FOR_PRICE_RE = re.compile(r"^(\d+)\s+for\s+\$(\d+(?:\.\d{1,2})?)\s+(.+)$", re.I)
    _PLURAL_SINGULAR = [
        ("Croissants", "Croissant"),
        ("Wraps", "Wrap"),
        ("Tacos", "Taco"),
        ("Sandwiches", "Sandwich"),
        ("Cheeseburgers", "Cheeseburger"),
        ("Burgers", "Burger"),
    ]

    def parse_document(self, document: RawSourceDocument) -> list:
        soup = self.make_soup(document.body)
        deals: list = []
        seen_titles: set[str] = set()

        for heading in soup.select("h2, h3"):
            title = self.normalize_text(heading.get_text(" ", strip=True))
            if not title or title in seen_titles:
                continue
            if not self._looks_like_candidate_title(title):
                continue

            summary = self._extract_following_summary(heading)
            offer_text = " ".join(part for part in [title, summary] if part)
            if not self.looks_like_deal_text(offer_text):
                continue

            seen_titles.add(title)
            extra = self._interpret_fixed_price_multi(title)
            deals.append(
                self.build_structured_deal(
                    document=document,
                    title=title,
                    summary=summary,
                    price_text=self.extract_price_text(offer_text),
                    offer_text=offer_text,
                    confidence="medium",
                    redemption_channels=["web", "app"],
                    raw_attributes={"selector": "h2/h3 + following paragraph"},
                    **extra,
                )
            )

        return deals

    def _interpret_fixed_price_multi(self, title: str) -> dict:
        match = self._N_FOR_PRICE_RE.match(title)
        if not match:
            return {}
        quantity = int(match.group(1))
        price = float(match.group(2))
        item_name = self._singularize_item(match.group(3).strip())
        return {
            "deal_type": "fixed_price",
            "headline_price_amount": price,
            "effective_price_amount": price,
            "deal_items": [
                {"item_name_text": item_name, "item_role": "discounted_item", "quantity": quantity}
            ],
        }

    def _singularize_item(self, name: str) -> str:
        for plural, singular in self._PLURAL_SINGULAR:
            if name.endswith(plural):
                return name[: -len(plural)] + singular
        return name

    def _looks_like_candidate_title(self, title: str) -> bool:
        lowered = title.lower()
        blocked = [
            "current jack in the box deals",
            "customer service",
            "limited-time menu items",
            "market-specific testing",
            "spring 2026 sales",
            "munchies under",
            "combo deals & specials",
            "current limited-time & promotional offers",
        ]
        if any(token in lowered for token in blocked):
            return False
        return any(
            token in lowered
            for token in ["$", "deal", "munchie meal", "jack pack", "two tacos", "croissant", "wrap", "jumbo", "big deal meal"]
        )

    def _extract_following_summary(self, heading: Tag) -> str:
        parts: list[str] = []
        for sibling in heading.find_next_siblings():
            if sibling.name in {"h2", "h3"}:
                break
            if sibling.name == "p":
                text = self.normalize_text(sibling.get_text(" ", strip=True))
                if text and text not in parts:
                    parts.append(text)
            if len(parts) >= 2:
                break
        return " ".join(parts)
