from __future__ import annotations

from foodeals.models import DealRecord, RawSourceDocument

from ..base import BaseChainParser


class WendysParser(BaseChainParser):
    chain_slug = "wendys"
    chain_name = "Wendy's"

    def parse_document(self, document: RawSourceDocument) -> list[DealRecord]:
        soup = self.make_soup(document.body)
        deals: list[DealRecord] = []

        for item in self.extract_json_ld_objects(soup):
            if item.get("@type") != "Product":
                continue

            title = self.normalize_text(str(item.get("name", "")).strip())
            if not title:
                continue

            summary = self.normalize_text(str(item.get("description", "")).strip())
            offers = item.get("offers", {})
            if isinstance(offers, list):
                offer = offers[0] if offers else {}
            elif isinstance(offers, dict):
                offer = offers
            else:
                offer = {}

            availability_end = offer.get("availabilityEnds")
            if self.is_expired(availability_end, document.fetched_at):
                continue

            price = str(offer.get("price", "")).strip()
            deals.append(
                self.build_structured_deal(
                    document=document,
                    title=title,
                    summary=summary,
                    price_text=f"${price}" if price else "",
                    offer_text=summary,
                    start_at=offer.get("availabilityStarts"),
                    end_at=availability_end,
                    confidence="confirmed",
                    redemption_channels=["app", "web"],
                    raw_attributes=item,
                )
            )

        if deals:
            return deals

        return self.extract_keyword_cards(
            soup=soup,
            document=document,
            class_keywords=["offer", "coupon", "deal", "promo"],
            default_channels=["app", "web"],
        )
