from __future__ import annotations

import calendar
import re
from datetime import date

from bs4 import BeautifulSoup, Tag

from foodeals.models import DealRecord, RawSourceDocument

from ..base import BaseChainParser


class McDonaldsParser(BaseChainParser):
    chain_slug = "mcdonalds"
    chain_name = "McDonald's"

    _TRADEMARK_RE = re.compile(r"[®™]")
    _DOLLAR_RE = re.compile(r"\$(\d+(?:\.\d{1,2})?)")

    def parse_document(self, document: RawSourceDocument) -> list[DealRecord]:
        soup = self.make_soup(document.body)
        deals: list[DealRecord] = []
        seen_titles: set[str] = set()

        for card in soup.select("div.teaser[class*='publication']"):
            title_node = card.select_one(".cmp-teaser__title")
            if not title_node:
                continue

            title = self.normalize_text(title_node.get_text(" ", strip=True))
            if not title or title in seen_titles:
                continue

            description_node = card.select_one(".cmp-teaser__description")
            action_node = card.select_one(".cmp-teaser__action-container")
            action_text = (
                self.normalize_text(action_node.get_text(" ", strip=True))
                if action_node
                else ""
            )
            summary, terms = self._extract_summary_and_terms(description_node)
            offer_text = " ".join(
                part for part in [title, summary, terms, action_text] if part
            )
            if not self.looks_like_deal_text(offer_text):
                continue

            parsed = self._parse_deal_structure(
                title=title,
                summary=summary,
                terms=terms,
                action_text=action_text,
                description_node=description_node,
                document=document,
            )
            price_text = parsed.pop("price_text", "") or self.extract_price_text(offer_text)
            raw_attributes = {
                "selector": "div.teaser[class*='publication']",
                "list_items": parsed.pop("list_items", []),
                "bold_items": parsed.pop("bold_items", []),
                **parsed.pop("raw_attributes", {}),
            }

            seen_titles.add(title)
            deals.append(
                self.build_structured_deal(
                    document=document,
                    title=title,
                    summary=summary,
                    price_text=price_text,
                    offer_text=offer_text,
                    terms=terms,
                    confidence="confirmed",
                    redemption_channels=["app"],
                    raw_attributes=raw_attributes,
                    **parsed,
                )
            )

        return deals

    def _extract_summary_and_terms(self, description_node: Tag | None) -> tuple[str, str]:
        if description_node is None:
            return "", ""

        clone = BeautifulSoup(str(description_node), "html.parser")
        terms_parts: list[str] = []
        for legal in clone.select(".legal-pub"):
            text = self.normalize_text(legal.get_text(" ", strip=True))
            if text:
                terms_parts.append(text)
            legal.extract()

        summary = self.normalize_text(clone.get_text(" ", strip=True))
        terms = self.normalize_text(" ".join(terms_parts))
        return summary, terms

    def _parse_deal_structure(
        self,
        *,
        title: str,
        summary: str,
        terms: str,
        action_text: str,
        description_node: Tag | None,
        document: RawSourceDocument,
    ) -> dict:
        list_items = self._extract_list_items(description_node)
        bold_items = self._extract_bold_items(description_node)
        all_text = " ".join(part for part in [title, summary, terms, action_text] if part)
        lowered = all_text.lower()

        conditions: list[dict] = []
        deal_items: list[dict] = []

        parsed: dict = {
            "deal_type": "other",
            "price_text": "",
            "store_scope": "national",
            "list_items": list_items,
            "bold_items": bold_items,
        }

        if "in the app" in lowered or "download the app" in lowered or "order in the app" in lowered:
            parsed["requires_app"] = True
            conditions.append(
                self._condition(
                    condition_group="redemption",
                    condition_type="app_only",
                    display_text="Redeem in the McDonald's app",
                )
            )

        if "must opt in to rewards" in lowered:
            parsed["requires_loyalty"] = True
            conditions.append(
                self._condition(
                    condition_group="eligibility",
                    condition_type="rewards_opt_in",
                    display_text="Must opt in to Rewards",
                    raw_text=terms,
                )
            )

        if "new app users" in lowered or "new here?" in lowered:
            parsed["requires_new_user"] = True
            conditions.append(
                self._condition(
                    condition_group="eligibility",
                    condition_type="new_user_only",
                    display_text="Only for new app users",
                )
            )

        if "offer valid 1x" in lowered or "one time use" in lowered:
            parsed["one_time_use"] = True
            conditions.append(
                self._condition(
                    condition_group="redemption",
                    condition_type="one_time_use",
                    display_text="One-time use",
                    raw_text=terms,
                )
            )

        if "limited time" in lowered:
            parsed["limited_time"] = True
            conditions.append(
                self._condition(
                    condition_group="timing",
                    condition_type="limited_time",
                    display_text="Limited time deal",
                    raw_text=terms or summary,
                )
            )

        if "equal or lesser value" in lowered:
            parsed["equal_or_lesser_value"] = True
            conditions.append(
                self._condition(
                    condition_group="pricing",
                    condition_type="equal_or_lesser_value",
                    display_text="Second item must be equal or lesser value",
                    raw_text=terms,
                )
            )

        if "excludes delivery" in lowered:
            parsed["excludes_delivery"] = True
            conditions.append(
                self._condition(
                    condition_group="fulfillment",
                    condition_type="excludes_delivery",
                    display_text="Not valid for delivery",
                    raw_text=terms,
                )
            )

        if "participating" in lowered or "participation" in lowered:
            parsed["participating_locations_only"] = True
            parsed["store_scope"] = "participating_locations"
            conditions.append(
                self._condition(
                    condition_group="availability",
                    condition_type="participating_locations_only",
                    display_text="Only at participating locations",
                    raw_text=terms,
                )
            )

        if "last day of the month" in lowered:
            inferred_end = self._infer_month_end(document.fetched_at)
            parsed["end_at"] = inferred_end
            conditions.append(
                self._condition(
                    condition_group="timing",
                    condition_type="valid_through",
                    operator_text="<=",
                    value_text=inferred_end,
                    display_text=f"Valid through {inferred_end}",
                    raw_text=terms,
                )
            )

        min_purchase = self._extract_amount(r"purchase of \$(\d+(?:\.\d{1,2})?)\+?", all_text)
        if min_purchase is not None:
            parsed["min_purchase_amount"] = min_purchase
            conditions.append(
                self._condition(
                    condition_group="pricing",
                    condition_type="min_purchase_amount",
                    operator_text=">=",
                    value_numeric=min_purchase,
                    unit="USD",
                    display_text=f"Requires at least ${min_purchase:g} purchase",
                    raw_text=summary,
                )
            )

        title_lower = title.lower()
        if "free snack wrap" in title_lower:
            parsed["deal_type"] = "free_item"
            parsed["headline_price_amount"] = 0.0
            parsed["effective_price_amount"] = min_purchase
            parsed["price_text"] = "$0"
            for item_name in self._extract_snack_wrap_options(summary):
                deal_items.append(
                    self._deal_item(
                        item_name_text=item_name,
                        item_role="discounted_item",
                        selection_group="snack_wrap_choice",
                        discount_kind="free",
                        benefit_price_amount=0.0,
                        notes="Choose one Snack Wrap flavor for free",
                    )
                )
        elif "meal deals" in title_lower:
            parsed["deal_type"] = "bundle_price"
            parsed["meal_deal"] = True
            conditions.append(
                self._condition(
                    condition_group="pricing",
                    condition_type="meal_deal",
                    display_text="Meal deal bundle",
                    raw_text=summary,
                )
            )
            prices: list[float] = []
            for item_name in self._extract_bundle_items(bold_items):
                deal_items.append(
                    self._deal_item(
                        item_name_text=item_name,
                        item_role="included_item",
                    )
                )
            for choice_name, price in self._extract_meal_deal_choices(list_items):
                prices.append(price)
                deal_items.append(
                    self._deal_item(
                        item_name_text=choice_name,
                        item_role="choice_item",
                        selection_group="meal_deal_choice",
                        discount_kind="bundle_price",
                        benefit_price_amount=price,
                        notes="Choose one sandwich for the meal deal bundle",
                    )
                )
            if prices:
                parsed["headline_price_amount"] = min(prices)
                parsed["effective_price_amount"] = min(prices)
                parsed["price_text"] = self._format_price(min(prices))
        elif "buy one, add one $1" in title_lower:
            parsed["deal_type"] = "add_on_price"
            parsed["headline_price_amount"] = 1.0
            parsed["minimum_quantity"] = 2
            parsed["price_text"] = "$1"
            conditions.append(
                self._condition(
                    condition_group="pricing",
                    condition_type="minimum_quantity",
                    operator_text=">=",
                    value_numeric=2,
                    unit="items",
                    display_text="Buy one eligible item and add a second for $1",
                    raw_text=summary,
                )
            )
            daypart = self._extract_daypart(title_lower)
            if daypart:
                conditions.append(
                    self._condition(
                        condition_group="timing",
                        condition_type="daypart",
                        value_text=daypart,
                        display_text=daypart.replace("_", " ").title(),
                    )
                )
            group_name = daypart or "eligible_items"
            for item_name in list_items:
                clean_name = self._clean_item_name(item_name)
                deal_items.append(
                    self._deal_item(
                        item_name_text=clean_name,
                        item_role="eligible_item",
                        selection_group=group_name,
                    )
                )
                deal_items.append(
                    self._deal_item(
                        item_name_text=clean_name,
                        item_role="discounted_item",
                        selection_group=group_name,
                        discount_kind="fixed_price",
                        benefit_price_amount=1.0,
                        notes="Second eligible item priced at $1",
                    )
                )
        elif "mcvalue" in title_lower:
            parsed["deal_type"] = "value_menu"
            parsed["meal_deal"] = "meal deal" in lowered
            base_price = self._extract_amount(r"meal deals starting at \$(\d+(?:\.\d{1,2})?)", all_text)
            if base_price is not None:
                parsed["headline_price_amount"] = base_price
                parsed["price_text"] = self._format_price(base_price)
            parsed["raw_attributes"] = {
                "suboffers": self._extract_mcvalue_suboffers(all_text),
            }

        parsed["conditions"] = conditions
        parsed["deal_items"] = deal_items
        return parsed

    def _extract_list_items(self, description_node: Tag | None) -> list[str]:
        if description_node is None:
            return []
        return [
            self._clean_item_name(node.get_text(" ", strip=True))
            for node in description_node.select("ol li, ul li")
            if self.normalize_text(node.get_text(" ", strip=True))
        ]

    def _extract_bold_items(self, description_node: Tag | None) -> list[str]:
        if description_node is None:
            return []
        return [
            self._clean_item_name(node.get_text(" ", strip=True))
            for node in description_node.find_all("b")
            if self.normalize_text(node.get_text(" ", strip=True))
        ]

    def _extract_snack_wrap_options(self, summary: str) -> list[str]:
        match = re.search(
            r"free\s+(.+?)\s+on your first purchase",
            summary,
            flags=re.IGNORECASE,
        )
        phrase = self.normalize_text(match.group(1)) if match else "Ranch or Spicy Snack Wrap"
        if phrase.endswith("Snack Wrap") and " or " in phrase:
            prefix = phrase[: -len("Snack Wrap")].strip()
            return [
                self._clean_item_name(f"{option} Snack Wrap")
                for option in prefix.split(" or ")
                if option.strip()
            ]
        return [self._clean_item_name(option) for option in phrase.split(" or ") if option.strip()]

    def _extract_bundle_items(self, bold_items: list[str]) -> list[str]:
        bundle_items: list[str] = []
        for item in bold_items:
            if "meal deal" in item.lower():
                continue
            bundle_items.append(self._clean_item_name(item))
        return bundle_items[:3]

    def _extract_meal_deal_choices(self, list_items: list[str]) -> list[tuple[str, float]]:
        choices: list[tuple[str, float]] = []
        for item in list_items:
            price = self._extract_first_price(item)
            if price is None:
                continue
            clean_name = re.sub(r"\bfor \$\d+(?:\.\d{1,2})?\b", "", item, flags=re.IGNORECASE)
            clean_name = re.sub(r"\bstarting at \$\d+(?:\.\d{1,2})?\*?", "", clean_name, flags=re.IGNORECASE)
            clean_name = re.sub(r"\bthe new\b", "", clean_name, flags=re.IGNORECASE)
            clean_name = re.sub(r"\bthe\b", "", clean_name, flags=re.IGNORECASE)
            clean_name = re.sub(r"\bmeal deal\b", "", clean_name, flags=re.IGNORECASE)
            clean_name = self._clean_item_name(clean_name)
            if clean_name:
                choices.append((clean_name, price))
        return choices

    def _extract_mcvalue_suboffers(self, text: str) -> list[str]:
        patterns = [
            r"Meal Deals starting at \$\d+(?:\.\d{1,2})?",
            r"Buy one, Add one for \$\d+(?:\.\d{1,2})? all day long",
            r"App Exclusive Deals",
        ]
        found: list[str] = []
        for pattern in patterns:
            match = re.search(pattern, text, flags=re.IGNORECASE)
            if match:
                found.append(self.normalize_text(match.group(0)))
        return found

    def _extract_daypart(self, title_lower: str) -> str:
        if "breakfast" in title_lower:
            return "breakfast"
        if "late night" in title_lower and "lunch" in title_lower:
            return "lunch_to_late_night"
        if "late night" in title_lower:
            return "late_night"
        if "lunch" in title_lower:
            return "lunch"
        return ""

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
        raw_text: str | None = None,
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
        if raw_text:
            condition["raw_text"] = self.normalize_text(raw_text)
        return condition

    def _deal_item(
        self,
        *,
        item_name_text: str,
        item_role: str,
        quantity: float = 1,
        selection_group: str | None = None,
        discount_kind: str | None = None,
        benefit_price_amount: float | None = None,
        notes: str | None = None,
    ) -> dict:
        item = {
            "item_name_text": self._clean_item_name(item_name_text),
            "item_role": item_role,
            "quantity": quantity,
        }
        if selection_group:
            item["selection_group"] = selection_group
        if discount_kind:
            item["discount_kind"] = discount_kind
        if benefit_price_amount is not None:
            item["benefit_price_amount"] = benefit_price_amount
        if notes:
            item["notes"] = notes
        return item

    def _clean_item_name(self, text: str) -> str:
        cleaned = self._TRADEMARK_RE.sub("", text)
        cleaned = cleaned.replace("*", "")
        return self.normalize_text(cleaned.strip(" ,.:;"))

    def _extract_amount(self, pattern: str, text: str) -> float | None:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if not match:
            return None
        return float(match.group(1))

    def _extract_first_price(self, text: str) -> float | None:
        match = self._DOLLAR_RE.search(text)
        if not match:
            return None
        return float(match.group(1))

    def _format_price(self, amount: float) -> str:
        if amount.is_integer():
            return f"${int(amount)}"
        return f"${amount:.2f}"

    def _infer_month_end(self, fetched_at: str) -> str:
        current = date.fromisoformat(fetched_at[:10])
        last_day = calendar.monthrange(current.year, current.month)[1]
        return current.replace(day=last_day).isoformat()
