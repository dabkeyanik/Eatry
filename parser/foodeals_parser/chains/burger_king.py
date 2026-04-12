from __future__ import annotations

from foodeals.models import DealRecord, RawSourceDocument

from ..base import BaseChainParser


class BurgerKingParser(BaseChainParser):
    chain_slug = "burger_king"
    chain_name = "Burger King"

    def parse_document(self, document: RawSourceDocument) -> list[DealRecord]:
        soup = self.make_soup(document.body)
        deals: list[DealRecord] = []
        seen_titles: set[str] = set()

        # The current Royal Perks page is mostly program copy rather than discrete active coupons.
        # We only emit records if we find concrete offer cards with specific value language.
        for card in soup.select(".benefits-container .benefits-content-block, .offer-card"):
            title = self.normalize_text(card.select_one("h1, h2, h3, h4").get_text(" ", strip=True)) if card.select_one("h1, h2, h3, h4") else ""
            summary = self.normalize_text(card.get_text(" ", strip=True))
            full_text = " ".join(part for part in [title, summary] if part)
            if not title or title in seen_titles:
                continue
            if not any(token in full_text.lower() for token in ["$", "free", "bogo", "% off"]):
                continue

            seen_titles.add(title)
            deals.append(
                self.build_structured_deal(
                    document=document,
                    title=title,
                    summary=summary,
                    price_text=self.extract_price_text(full_text),
                    offer_text=full_text,
                    confidence="medium",
                    redemption_channels=["app", "web"],
                    raw_attributes={"selector": ".benefits-container .benefits-content-block, .offer-card"},
                )
            )

        return deals
