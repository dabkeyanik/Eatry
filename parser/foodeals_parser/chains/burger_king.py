from __future__ import annotations

import re

from foodeals.models import DealRecord, RawSourceDocument

from ..base import BaseChainParser


class BurgerKingParser(BaseChainParser):
    chain_slug = "burger_king"
    chain_name = "Burger King"
    _FAQ_RE = re.compile(
        r'<div class="faq-item">.*?<div class="text-block-8">(.*?)</div>.*?<div class="text-block-9">(.*?)</div>.*?</div>',
        re.S,
    )
    _HOW_RE = re.compile(
        r'<h3 class="advant__heading">(.*?)</h3><p class="p mod--advant">(.*?)</p>',
        re.S,
    )

    def parse_document(self, document: RawSourceDocument) -> list[DealRecord]:
        if "royal_perks" in document.source_name:
            deals = self._parse_royal_perks(document)
            if deals:
                return deals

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

    def _parse_royal_perks(self, document: RawSourceDocument) -> list[DealRecord]:
        deals: list[DealRecord] = []
        body = document.body

        for title, summary, extra in self._perk_candidates(body):
            deals.append(
                self.build_structured_deal(
                    document=document,
                    title=title,
                    summary=summary,
                    price_text=extra.pop("price_text", ""),
                    offer_text=" ".join(part for part in [title, summary] if part),
                    confidence="confirmed",
                    redemption_channels=["app", "web"],
                    raw_attributes={
                        "selector": "royal_perks faq/how-it-works",
                        "source_variant": document.source_name,
                    },
                    **extra,
                )
            )

        return deals

    def _perk_candidates(self, body: str) -> list[tuple[str, str, dict]]:
        candidates: list[tuple[str, str, dict]] = []
        seen: set[str] = set()

        for heading, description in self._extract_how_it_works(body):
            heading_text = self.normalize_text(self._strip_tags(heading))
            description_text = self.normalize_text(self._strip_tags(description))
            key = f"{heading_text}|{description_text}"
            if key in seen:
                continue
            seen.add(key)

            lowered = f"{heading_text} {description_text}".lower()
            if "10 crowns for every $1 spent" in lowered:
                candidates.append(
                    (
                        "Earn 10 Crowns for every $1 spent",
                        description_text,
                        {
                            "deal_type": "loyalty_earn_rate",
                            "requires_loyalty": True,
                            "price_text": "$1",
                            "conditions": [
                                self._condition("loyalty", "earn_rate", "Earn rate is 10 Crowns per $1 spent", value_numeric=10, unit="crowns_per_usd"),
                            ],
                        },
                    )
                )
            elif "redeem crowns" in lowered:
                candidates.append(
                    (
                        "Redeem Crowns for BK menu items",
                        description_text,
                        {
                            "deal_type": "loyalty_reward",
                            "requires_loyalty": True,
                            "conditions": [
                                self._condition("loyalty", "reward_redemption", "Redeem Crowns for eligible BK menu items"),
                            ],
                        },
                    )
                )

        for question, answer in self._extract_faqs(body):
            answer_text = self.normalize_text(self._strip_tags(answer))
            key = self.normalize_text(self._strip_tags(question))
            if key in seen:
                continue
            lowered = answer_text.lower()

            if "2x crowns" in lowered and "free whopper" in lowered:
                seen.add(key)
                candidates.append(
                    (
                        "Birthday month 2x Crowns + free birthday item",
                        answer_text,
                        {
                            "deal_type": "birthday_reward",
                            "requires_loyalty": True,
                            "requires_app": True,
                            "deal_items": [
                                self._deal_item("Whopper Jr.", "choice_item"),
                                self._deal_item("Original Chicken Sandwich", "choice_item"),
                                self._deal_item("Cheeseburger", "choice_item"),
                                self._deal_item("8pc Chicken Fries", "choice_item"),
                                self._deal_item("Soft Serve Cup or Cone", "choice_item"),
                            ],
                            "conditions": [
                                self._condition("timing", "birthday_month", "Earn 2x Crowns during your birthday month"),
                                self._condition("timing", "birthday_reward_day", "Free birthday item on your birthday"),
                            ],
                        },
                    )
                )
            elif "one (1) free item redemption per transaction" in lowered:
                seen.add(key)
                candidates.append(
                    (
                        "One free reward redemption per transaction",
                        answer_text,
                        {
                            "deal_type": "reward_redemption_limit",
                            "requires_loyalty": True,
                            "conditions": [
                                self._condition("redemption", "free_item_limit", "One free reward redemption per transaction"),
                                self._condition("timing", "cooldown_minutes", "60-minute cooldown after reward redemption", value_numeric=60, unit="minutes"),
                            ],
                        },
                    )
                )
            elif "one (1) offer redemption per transaction" in lowered:
                seen.add(key)
                candidates.append(
                    (
                        "One offer redemption per transaction",
                        answer_text,
                        {
                            "deal_type": "offer_redemption_limit",
                            "requires_loyalty": True,
                            "conditions": [
                                self._condition("redemption", "offer_limit", "One offer redemption per transaction"),
                                self._condition("timing", "cooldown_minutes", "60-minute cooldown after offer redemption", value_numeric=60, unit="minutes"),
                            ],
                        },
                    )
                )

        return candidates

    def _extract_faqs(self, body: str) -> list[tuple[str, str]]:
        return self._FAQ_RE.findall(body)

    def _extract_how_it_works(self, body: str) -> list[tuple[str, str]]:
        return self._HOW_RE.findall(body)

    def _strip_tags(self, text: str) -> str:
        text = re.sub(r"<br\s*/?>", " ", text)
        text = re.sub(r"<[^>]+>", " ", text)
        text = text.replace("&quot;", '"').replace("&nbsp;", " ")
        return text

    def _condition(
        self,
        condition_group: str,
        condition_type: str,
        display_text: str,
        *,
        value_numeric: float | int | None = None,
        value_text: str | None = None,
        unit: str | None = None,
    ) -> dict:
        payload = {
            "condition_group": condition_group,
            "condition_type": condition_type,
            "display_text": display_text,
        }
        if value_numeric is not None:
            payload["value_numeric"] = value_numeric
        if value_text is not None:
            payload["value_text"] = value_text
        if unit is not None:
            payload["unit"] = unit
        return payload

    def _deal_item(self, item_name_text: str, item_role: str) -> dict:
        return {
            "item_name_text": item_name_text,
            "item_role": item_role,
            "quantity": 1,
        }
