from __future__ import annotations

import html
import re

from bs4 import Tag

from foodeals.models import DealRecord, RawSourceDocument

from ..base import BaseChainParser


class WendysParser(BaseChainParser):
    chain_slug = "wendys"
    chain_name = "Wendy's"
    _DOLLAR_RE = re.compile(r"\$(\d+(?:\.\d{1,2})?)")
    _PURCHASE_RE = re.compile(r"w/\s*\$(\d+(?:\.\d{1,2})?)\s*purchase", re.IGNORECASE)
    _WEEKDAY_RE = re.compile(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", re.IGNORECASE)
    # "$1 Off Crispy Chicken or 4-piece Nuggets w/ $5 Purchase" -- an
    # either/or discount, same shape as "6pc nuggs"/"any size fry" below but
    # naming items those hardcoded phrases don't catch.
    _OFF_ITEMS_RE = re.compile(r"\boff\s+(.+?)\s+w/", re.IGNORECASE)
    # "Free Small Chili w/ $5 Purchase" -- anchored at the start so it never
    # matches "Wendy's Wednesday - Free 6pc Nuggs w/..." (that's the
    # "6pc nuggs" branch's job); a title starting with "Free " names exactly
    # one item, this one.
    _FREE_ITEM_NAME_RE = re.compile(r"^free\s+(.+?)\s+w/", re.IGNORECASE)
    # "99-cent Any Size Soft Drink w/ Qualifying Purchase" -- a real fixed
    # price with no "$" in it at all, so it fell through every branch above
    # and landed as `deal_type: "other"` with no price and no deal_items.
    _CENT_PRICE_RE = re.compile(r"\b(\d+)-cent\b", re.IGNORECASE)

    def parse_document(self, document: RawSourceDocument) -> list[DealRecord]:
        soup = self.make_soup(document.body)
        preferred_titles = self._extract_preferred_titles(document.body)
        deals = self._parse_highlight_cards(soup, document, preferred_titles)
        if deals:
            return deals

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

        return self.extract_keyword_cards(
            soup=soup,
            document=document,
            class_keywords=["offer", "coupon", "deal", "promo"],
            default_channels=["app", "web"],
        )

    def _parse_highlight_cards(
        self,
        soup,
        document: RawSourceDocument,
        preferred_titles: list[str],
    ) -> list[DealRecord]:
        deals: list[DealRecord] = []
        seen_titles: set[str] = set()

        cards = soup.select("div.list-item")
        if not cards:
            cards = soup.select("div.content-item")
        if not cards:
            cards = soup.select("div.brick--highlight-card")

        for index, card in enumerate(cards):
            title = self._extract_title(card, preferred_titles[index] if index < len(preferred_titles) else "")
            if not title or title in seen_titles:
                continue

            claim_link = card.select_one(".field--name-field-highlightcard-cta a[href]")
            if not claim_link:
                continue

            summary = self._extract_summary(card, title)
            parsed = self._interpret_offer(title, summary)

            seen_titles.add(title)
            deals.append(
                self.build_structured_deal(
                    document=document,
                    title=title,
                    summary=summary,
                    price_text=parsed.get("price_text", ""),
                    offer_text=" ".join(part for part in [title, summary] if part),
                    confidence="confirmed",
                    redemption_channels=["app", "web"],
                    raw_attributes={
                        "selector": "div.brick--highlight-card",
                        "claim_url": claim_link["href"],
                        "image_alt": self._extract_image_alt(card),
                    },
                    **{key: value for key, value in parsed.items() if key != "price_text"},
                )
            )

        return deals

    def _extract_title(self, card: Tag, preferred_title: str = "") -> str:
        if preferred_title:
            return preferred_title
        candidates: list[str] = []
        for selector in (
            ".field--name-field-highlightcard-cardheading .field__item",
            ".field--name-field-highlightcard-thumbheading .field__item",
            ".blazy__caption--description",
        ):
            node = card.select_one(selector)
            if node:
                text = self.normalize_text(node.get_text(" ", strip=True))
                if text:
                    candidates.append(text)
        if not candidates:
            return ""
        return max(candidates, key=len)

    def _extract_preferred_titles(self, body: str) -> list[str]:
        patterns = (
            r'field--name-field-highlightcard-thumbheading[^>]*field__item">(.*?)</div>',
            r'field--name-field-highlightcard-cardheading[^>]*field__item">(.*?)</div>',
        )
        for pattern in patterns:
            matches = re.findall(pattern, body, flags=re.S)
            cleaned = [
                self.normalize_text(html.unescape(re.sub(r"<[^>]+>", " ", match)).strip())
                for match in matches
            ]
            cleaned = [value for value in cleaned if value]
            if cleaned:
                unique_in_order: list[str] = []
                for value in cleaned:
                    if value not in unique_in_order:
                        unique_in_order.append(value)
                return unique_in_order
        return []

    def _extract_summary(self, card: Tag, title: str) -> str:
        image_alt = self._extract_image_alt(card)
        if image_alt and image_alt != title:
            normalized_alt = self.normalize_text(image_alt.replace(" w/ Purchase", "").replace("Friday -", "Fryday -"))
            normalized_title = self.normalize_text(title.replace(" w/ $5 Purchase", "").replace("Friday -", "Fryday -"))
            if normalized_alt == normalized_title:
                return ""
            return image_alt
        caption = card.select_one(".blazy__caption--description")
        caption_text = self.normalize_text(caption.get_text(" ", strip=True)) if caption else ""
        return "" if caption_text == title else caption_text

    def _extract_image_alt(self, card: Tag) -> str:
        image = card.select_one("img[alt]")
        if not image:
            return ""
        return self.normalize_text(image.get("alt", "").strip())

    def _interpret_offer(self, title: str, summary: str) -> dict:
        text = " ".join(part for part in [title, summary] if part)
        lowered = text.lower()
        conditions: list[dict] = []
        deal_items: list[dict] = []
        parsed: dict = {
            "deal_type": "other",
            "price_text": self.extract_price_text(text),
            "store_scope": "national",
            "requires_app": True,
            "requires_loyalty": True,
        }

        conditions.append(
            self._condition(
                condition_group="redemption",
                condition_type="app_or_rewards_store",
                display_text="Claim through Wendy's app or rewards store",
            )
        )

        if "free" in lowered:
            parsed["deal_type"] = "free_item"
            parsed["headline_price_amount"] = 0.0
            parsed["effective_price_amount"] = 0.0

        if "off" in lowered and "$" in text:
            parsed["deal_type"] = "fixed_off"
            amount = self._extract_first_amount(text)
            if amount is not None:
                parsed["discount_amount"] = amount
                parsed["price_text"] = self._format_price(amount)

        if "combo" in lowered:
            deal_items.append(self._deal_item("Premium Combo", "discounted_item"))
            conditions.append(
                self._condition(
                    condition_group="pricing",
                    condition_type="combo_only",
                    display_text="Applies to Premium Combo orders",
                )
            )

        if "20+ purchase" in lowered:
            parsed["min_purchase_amount"] = 20.0
            conditions.append(
                self._condition(
                    condition_group="pricing",
                    condition_type="min_purchase_amount",
                    operator_text=">=",
                    value_numeric=20.0,
                    unit="USD",
                    display_text="Requires $20 purchase",
                )
            )

        min_purchase = self._extract_purchase_amount(text)
        if min_purchase is not None:
            parsed["min_purchase_amount"] = min_purchase
            parsed["effective_price_amount"] = min_purchase
            conditions.append(
                self._condition(
                    condition_group="pricing",
                    condition_type="min_purchase_amount",
                    operator_text=">=",
                    value_numeric=min_purchase,
                    unit="USD",
                    display_text=f"Requires ${min_purchase:g} purchase",
                )
            )

        weekday = self._extract_weekday(text)
        if weekday:
            conditions.append(
                self._condition(
                    condition_group="timing",
                    condition_type="weekday_offer",
                    value_text=weekday,
                    display_text=f"Offer tied to {weekday.title()}",
                )
            )

        if "6pc nuggs" in lowered or "6pc nuggets" in lowered:
            deal_items.append(self._deal_item("6 piece Chicken Nuggets", "discounted_item"))

        if "any size fry" in lowered:
            deal_items.append(self._deal_item("Any Size Fry", "discounted_item"))

        cent_match = self._CENT_PRICE_RE.search(text)
        if cent_match:
            amount = int(cent_match.group(1)) / 100
            parsed["deal_type"] = "fixed_price"
            parsed["headline_price_amount"] = amount
            parsed["effective_price_amount"] = amount
            parsed["price_text"] = self._format_price(amount)

        if "any size soft drink" in lowered:
            deal_items.append(self._deal_item("Any Size Soft Drink", "discounted_item"))

        # "$1 Off Crispy Chicken or 4-piece Nuggets w/ $5 Purchase" -- title
        # names an either/or pair; each becomes its own `discounted_item`,
        # same pattern `_build_fixed_off_options`/`_build_free_item_options`
        # already use elsewhere (one option per component, best one wins).
        off_match = self._OFF_ITEMS_RE.search(title)
        if off_match:
            for item_name in off_match.group(1).split(" or "):
                clean = item_name.strip()
                if clean:
                    deal_items.append(self._deal_item(clean, "discounted_item"))

        free_match = self._FREE_ITEM_NAME_RE.match(title)
        if free_match:
            clean = free_match.group(1).strip()
            if clean:
                deal_items.append(self._deal_item(clean, "discounted_item"))

        parsed["deal_items"] = deal_items
        parsed["conditions"] = conditions
        return parsed

    def _condition(
        self,
        *,
        condition_group: str,
        condition_type: str,
        display_text: str,
        operator_text: str | None = None,
        value_text: str | None = None,
        value_numeric: float | int | None = None,
        unit: str | None = None,
    ) -> dict:
        condition = {
            "condition_group": condition_group,
            "condition_type": condition_type,
            "display_text": display_text,
        }
        if operator_text is not None:
            condition["operator_text"] = operator_text
        if value_text is not None:
            condition["value_text"] = value_text
        if value_numeric is not None:
            condition["value_numeric"] = value_numeric
        if unit is not None:
            condition["unit"] = unit
        return condition

    def _deal_item(self, item_name_text: str, item_role: str) -> dict:
        return {
            "item_name_text": item_name_text,
            "item_role": item_role,
            "quantity": 1,
        }

    def _extract_first_amount(self, text: str) -> float | None:
        match = self._DOLLAR_RE.search(text)
        if not match:
            return None
        return float(match.group(1))

    def _extract_purchase_amount(self, text: str) -> float | None:
        match = self._PURCHASE_RE.search(text)
        if not match:
            return None
        return float(match.group(1))

    def _extract_weekday(self, text: str) -> str:
        match = self._WEEKDAY_RE.search(text)
        if not match:
            return ""
        return match.group(1).lower()

    def _format_price(self, amount: float) -> str:
        if amount.is_integer():
            return f"${int(amount)}"
        return f"${amount:.2f}"
