from __future__ import annotations

import json
import re
from urllib.parse import urljoin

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
    _DOLLAR_RE = re.compile(r"\$(\d+(?:\.\d{1,2})?)")
    _FREE_ITEM_RE = re.compile(r"free\s+(.+?)(?:\s+with|\s+on\s+purchase|$)", re.I)
    _MIN_PURCHASE_RE = re.compile(r"purchase\s+of?\s+\$?(\d+(?:\.\d{1,2})?)", re.I)
    _QTY_ITEM_RE = re.compile(r"(\d+)\s+([A-Z][a-zA-Z\s'.]+?)(?=\s+(?:and|&|\+)\s+\d|\s*$)")
    _BK_MENU_PRODUCTS_RE = re.compile(r"BK_MENU_PRODUCTS\s*=\s*(\{.*?\});", re.S)

    def parse_document(self, document: RawSourceDocument) -> list[DealRecord]:
        if document.source_name == "ffmp_coupons":
            return self._parse_ffmp_coupons(document)
        if document.source_name == "my_coupon_gallery":
            deals = self._parse_malaysia_coupon_gallery(document)
            if deals:
                return deals

        soup = self.make_soup(document.body)
        deals: list[DealRecord] = []
        seen_titles: set[str] = set()

        # BK's public web surfaces are often client-rendered or loyalty-program copy.
        # We only emit records from concrete offer cards with explicit value language,
        # not evergreen Royal Perks rules/FAQ content.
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

    def _parse_malaysia_coupon_gallery(self, document: RawSourceDocument) -> list[DealRecord]:
        match = self._BK_MENU_PRODUCTS_RE.search(document.body)
        if not match:
            return []

        try:
            payload = json.loads(match.group(1))
        except json.JSONDecodeError:
            return []

        deals: list[DealRecord] = []
        for product_id, item in payload.items():
            if not isinstance(item, dict):
                continue

            coupon_code = self.normalize_text(str(item.get("title") or product_id))
            if not coupon_code:
                continue

            image_url = urljoin(document.source_url, str(item.get("image") or ""))
            detail_url_candidate = urljoin(
                document.source_url,
                str(item.get("url") or ""),
            )
            pdf_url = self._extract_coupon_pdf_url(
                str(item.get("description") or ""),
                document.source_url,
            )

            deals.append(
                self.build_structured_deal(
                    document=document,
                    title=f"Coupon {coupon_code}",
                    summary=(
                        f"Show coupon {coupon_code} from Burger King Malaysia to redeem. "
                        "Coupon image required."
                    ),
                    price_text="",
                    offer_text=coupon_code,
                    confidence="confirmed",
                    redemption_channels=["web", "in_store"],
                    deal_type="coupon_image",
                    requires_promo_code=True,
                    raw_attributes={
                        "selector": "BK_MENU_PRODUCTS",
                        "coupon_required": True,
                        "coupon_code": coupon_code,
                        "coupon_image_url": image_url,
                        "claim_url": image_url,
                        "coupon_gallery_url": document.source_url,
                        "coupon_detail_url_candidate": detail_url_candidate,
                        "coupon_pdf_url": pdf_url,
                        "product_id": str(item.get("id") or product_id),
                    },
                )
            )

        return deals

    def _parse_ffmp_coupons(self, document: RawSourceDocument) -> list[DealRecord]:
        soup = self.make_soup(document.body)
        content = soup.select_one(".entry-content, .post-content, main article, #content")
        if not content:
            return []

        deals: list[DealRecord] = []
        seen_titles: set[str] = set()

        for ul in content.select("ul"):
            ul_text = ul.get_text().lower()
            if not any(tok in ul_text for tok in ["$", "free", "bogo", "buy one"]):
                continue
            for li in ul.select("li"):
                title = self.normalize_text(li.get_text(" ", strip=True))
                if not title or title in seen_titles:
                    continue
                if not self.looks_like_deal_text(title):
                    continue
                seen_titles.add(title)
                parsed = self._interpret_bk_offer(title)
                deals.append(
                    self.build_structured_deal(
                        document=document,
                        title=title,
                        summary="",
                        price_text=parsed.pop("price_text", ""),
                        offer_text=title,
                        confidence="medium",
                        redemption_channels=["app", "web"],
                        raw_attributes={"selector": "ul > li", "source": "fastfoodmenuprices"},
                        **parsed,
                    )
                )

        return deals

    def _interpret_bk_offer(self, title: str) -> dict:
        lowered = title.lower()
        parsed: dict = {
            "deal_type": "other",
            "price_text": self.extract_price_text(title),
            "requires_app": True,
        }

        price_match = self._DOLLAR_RE.search(title)
        price = float(price_match.group(1)) if price_match else None

        if "bogo" in lowered:
            parsed["deal_type"] = "bogo"
            item_text = re.sub(r"(?i)^bogo\s+", "", title).strip()
            parsed["deal_items"] = [
                self._deal_item(item_text, "eligible_item"),
                self._deal_item(item_text, "discounted_item"),
            ]
        elif "free" in lowered:
            parsed["deal_type"] = "free_item"
            parsed["headline_price_amount"] = 0.0
            free_match = self._FREE_ITEM_RE.search(title)
            if free_match:
                parsed["deal_items"] = [self._deal_item(free_match.group(1).strip(), "discounted_item")]
            min_match = self._MIN_PURCHASE_RE.search(title)
            if min_match:
                min_val = float(min_match.group(1))
                parsed["min_purchase_amount"] = min_val
                parsed["effective_price_amount"] = min_val
        elif price is not None:
            parsed["deal_type"] = "fixed_price"
            parsed["headline_price_amount"] = price
            parsed["effective_price_amount"] = price
            item_part = re.sub(r"^\$\d+(?:\.\d{1,2})?\s+(?:for\s+)?", "", title, flags=re.I).strip()
            qty_items = self._QTY_ITEM_RE.findall(item_part)
            if qty_items:
                deal_items = []
                for qty_str, item_name in qty_items:
                    deal_items.append({
                        "item_name_text": self._singularize_item(item_name.strip()),
                        "item_role": "discounted_item",
                        "quantity": int(qty_str),
                    })
                parsed["deal_items"] = deal_items
            else:
                parsed["deal_items"] = [self._deal_item(item_part, "discounted_item")]

        return parsed

    def _singularize_item(self, name: str) -> str:
        for plural, singular in [
            ("Sandwiches", "Sandwich"),
            ("Burgers", "Burger"),
            ("Shakes", "Shake"),
            ("Biscuits", "Biscuit"),
            ("Cookies", "Cookie"),
            ("Rolls", "Roll"),
        ]:
            if name.endswith(plural):
                return name[: -len(plural)] + singular
        return name

    def _extract_coupon_pdf_url(self, description_html: str, base_url: str) -> str | None:
        if not description_html:
            return None
        soup = self.make_soup(description_html)
        for anchor in soup.select("a[href]"):
            href = anchor.get("href", "")
            if href.lower().endswith(".pdf"):
                return urljoin(base_url, href)
        return None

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
