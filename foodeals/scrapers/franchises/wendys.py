from __future__ import annotations

from datetime import date

from ..base import BaseFranchiseScraper
from ...models import DealRecord, SourceDefinition


class WendysScraper(BaseFranchiseScraper):
    chain_slug = "wendys"
    chain_name = "Wendy's"
    sources = (
        SourceDefinition(
            name="offers_coupons",
            url="https://www.wendys.com/offers-coupons",
            notes="Public Wendy's offers and coupons page.",
        ),
    )

    def parse_source(
        self,
        *,
        source: SourceDefinition,
        body: str,
        source_url: str,
        fetched_at: str,
    ) -> list[DealRecord]:
        soup = self.make_soup(body)
        deals: list[DealRecord] = []
        fetched_date = date.fromisoformat(fetched_at[:10])

        for item in self.extract_json_ld_objects(soup):
            if item.get("@type") != "Product":
                continue

            title = str(item.get("name", "")).strip()
            if not title:
                continue

            summary = str(item.get("description", "")).strip()
            offers = item.get("offers", {})
            if isinstance(offers, list):
                offer = offers[0] if offers else {}
            elif isinstance(offers, dict):
                offer = offers
            else:
                offer = {}

            availability_end = offer.get("availabilityEnds")
            if availability_end:
                try:
                    if date.fromisoformat(availability_end) < fetched_date:
                        continue
                except ValueError:
                    pass

            price = str(offer.get("price", "")).strip()
            price_text = f"${price}" if price else ""
            deals.append(
                self.build_structured_deal(
                    source=source,
                    source_url=source_url,
                    fetched_at=fetched_at,
                    title=title,
                    summary=summary,
                    price_text=price_text,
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
            class_keywords=["offer", "coupon", "deal", "promo"],
            source=source,
            source_url=source_url,
            fetched_at=fetched_at,
            default_channels=["app", "web"],
        )
