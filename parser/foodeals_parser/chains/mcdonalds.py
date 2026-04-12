from __future__ import annotations

from foodeals.models import DealRecord, RawSourceDocument

from ..base import BaseChainParser


class McDonaldsParser(BaseChainParser):
    chain_slug = "mcdonalds"
    chain_name = "McDonald's"

    def parse_document(self, document: RawSourceDocument) -> list[DealRecord]:
        soup = self.make_soup(document.body)
        deals: list[DealRecord] = []
        seen_titles: set[str] = set()

        # McDonald's exposes deal content in top-level teaser blocks on the public deals page.
        for card in soup.select("div.teaser[class*='publication']"):
            title_node = card.select_one(".cmp-teaser__title")
            if not title_node:
                continue

            title = self.normalize_text(title_node.get_text(" ", strip=True))
            if not title or title in seen_titles:
                continue

            description_node = card.select_one(".cmp-teaser__description")
            action_node = card.select_one(".cmp-teaser__action-container")
            summary = (
                self.normalize_text(description_node.get_text(" ", strip=True))
                if description_node
                else ""
            )
            action_text = (
                self.normalize_text(action_node.get_text(" ", strip=True))
                if action_node
                else ""
            )
            offer_text = " ".join(part for part in [title, summary, action_text] if part)
            if not self.looks_like_deal_text(offer_text):
                continue

            seen_titles.add(title)
            deals.append(
                self.build_structured_deal(
                    document=document,
                    title=title,
                    summary=summary,
                    price_text=self.extract_price_text(offer_text),
                    offer_text=offer_text,
                    confidence="confirmed",
                    redemption_channels=["app"],
                    raw_attributes={"selector": "div.teaser[class*='publication']"},
                )
            )

        return deals
