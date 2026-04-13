from __future__ import annotations

import json
import re

from foodeals.models import RawSourceDocument

from ..base import BaseChainParser


class SonicParser(BaseChainParser):
    chain_slug = "sonic"
    chain_name = "Sonic Drive-In"

    _NEXT_DATA_RE = re.compile(
        r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
        re.S,
    )
    _DATE_UNTIL_RE = re.compile(
        r"Valid\s+([A-Za-z]+\s+\d{1,2},\s+\d{4})\s+and\s+([A-Za-z]+\s+\d{1,2},\s+\d{4})",
        re.I,
    )
    _THROUGH_RE = re.compile(r"through\s+([A-Za-z]+\s+\d{1,2},\s+\d{4})", re.I)
    _MIN_SPEND_RE = re.compile(r"spend\s+\$?(\d+(?:\.\d{1,2})?)", re.I)

    def parse_document(self, document: RawSourceDocument) -> list:
        payload = self._extract_next_data(document.body)
        if not payload:
            return []

        sections = (
            payload.get("props", {})
            .get("pageProps", {})
            .get("page", {})
            .get("fields", {})
            .get("section", [])
        )

        deals: list = []
        seen_titles: set[str] = set()

        for section in sections:
            fields = section.get("fields", {})
            if fields.get("name") != "Featured Deals":
                continue

            for card in fields.get("cards", []):
                parsed = self._parse_card(card)
                if not parsed:
                    continue
                title = parsed["title"]
                if title in seen_titles:
                    continue
                seen_titles.add(title)
                deals.append(
                    self.build_structured_deal(
                        document=document,
                        title=title,
                        summary=parsed["summary"],
                        price_text=parsed["price_text"],
                        offer_text=parsed["offer_text"],
                        terms=parsed["terms"],
                        confidence="confirmed",
                        redemption_channels=["app", "web"],
                        **parsed["extra_fields"],
                    )
                )

        return deals

    def _extract_next_data(self, body: str) -> dict | None:
        match = self._NEXT_DATA_RE.search(body)
        if not match:
            return None
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            return None

    def _parse_card(self, card: dict) -> dict | None:
        fields = card.get("fields", {})
        title_entries = fields.get("title", [])
        title = ""
        if title_entries:
            title = self.normalize_text(title_entries[0].get("fields", {}).get("text", ""))
        if not title:
            title = self.normalize_text(fields.get("name", ""))
        summary = self.normalize_text(fields.get("description", ""))
        terms = self.normalize_text(
            fields.get("descriptionCTA", {}).get("fields", {}).get("message", "")
        )
        offer_text = " ".join(part for part in [title, summary, terms] if part)
        if not title or not self.looks_like_deal_text(offer_text):
            return None

        extra_fields: dict = {
            "deal_type": "other",
            "store_scope": "participating_locations" if "participating" in terms.lower() else "national",
            "raw_attributes": {
                "selector": "__NEXT_DATA__/Featured Deals",
                "internal_title": fields.get("internalTitle"),
                "cta_text": fields.get("primaryCTAText"),
                "cta_action": fields.get("primaryCTAAction", {}).get("fields", {}).get("action"),
                "image_url": fields.get("image", {}).get("url"),
            },
        }

        conditions: list[dict] = []
        deal_items: list[dict] = []
        lowered = offer_text.lower()

        if "promo code delivery" in lowered or "promo code delivery" in summary.lower():
            extra_fields["deal_type"] = "free_delivery"
            extra_fields["requires_delivery"] = True
            extra_fields["requires_app"] = True
            extra_fields["requires_promo_code"] = True
            conditions.append(
                self._condition("redemption", "promo_code", "Requires promo code DELIVERY", value_text="DELIVERY")
            )
            min_spend = self._extract_min_spend(terms or summary)
            if min_spend is not None:
                extra_fields["min_purchase_amount"] = min_spend
                conditions.append(
                    self._condition(
                        "pricing",
                        "min_purchase_amount",
                        f"Requires at least ${min_spend:g} spend",
                        operator_text=">=",
                        value_numeric=min_spend,
                        unit="USD",
                    )
                )
        elif "$1.99" in offer_text and "float" in offer_text.lower():
            extra_fields["deal_type"] = "fixed_price"
            extra_fields["headline_price_amount"] = 1.99
            extra_fields["effective_price_amount"] = 1.99
            for item in [
                "Small Float",
                "Coca-Cola Float",
                "Dr Pepper Float",
                "Barq's Root Beer Float",
                "Fanta Float",
            ]:
                deal_items.append(self._deal_item(item, "discounted_item"))
        elif "$1.99" in title and "cheeseburger" in offer_text.lower():
            extra_fields["deal_type"] = "fixed_price"
            extra_fields["headline_price_amount"] = 1.99
            extra_fields["effective_price_amount"] = 1.99
            deal_items.append(self._deal_item("Jr Double Cheeseburger", "discounted_item"))

        if "today only" in lowered:
            extra_fields["limited_time"] = True
            conditions.append(
                self._condition("timing", "today_only", "Today only")
            )

        date_range = self._extract_end_date(terms)
        if date_range:
            extra_fields["end_at"] = date_range
            conditions.append(
                self._condition("timing", "valid_through", f"Valid through {date_range}", operator_text="<=", value_text=date_range)
            )

        extra_fields["conditions"] = conditions
        extra_fields["deal_items"] = deal_items

        return {
            "title": title,
            "summary": summary,
            "price_text": self.extract_price_text(title) or self.extract_price_text(terms),
            "offer_text": offer_text,
            "terms": terms,
            "extra_fields": extra_fields,
        }

    def _extract_end_date(self, text: str) -> str | None:
        if not text:
            return None
        through = self._THROUGH_RE.search(text)
        if through:
            return through.group(1)
        valid = self._DATE_UNTIL_RE.search(text)
        if valid:
            return valid.group(2)
        return None

    def _extract_min_spend(self, text: str) -> float | None:
        match = self._MIN_SPEND_RE.search(text or "")
        if not match:
            return None
        return float(match.group(1))

    def _condition(
        self,
        condition_group: str,
        condition_type: str,
        display_text: str,
        *,
        operator_text: str | None = None,
        value_text: str | None = None,
        value_numeric: float | None = None,
        unit: str | None = None,
    ) -> dict:
        payload = {
            "condition_group": condition_group,
            "condition_type": condition_type,
            "display_text": display_text,
        }
        if operator_text is not None:
            payload["operator_text"] = operator_text
        if value_text is not None:
            payload["value_text"] = value_text
        if value_numeric is not None:
            payload["value_numeric"] = value_numeric
        if unit is not None:
            payload["unit"] = unit
        return payload

    def _deal_item(self, item_name_text: str, item_role: str) -> dict:
        return {
            "item_name_text": item_name_text,
            "item_role": item_role,
            "quantity": 1,
        }
