from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from datetime import date

from bs4 import BeautifulSoup, Tag

from foodeals.models import DealRecord, RawSourceDocument


class BaseChainParser(ABC):
    chain_slug = ""
    chain_name = ""

    @abstractmethod
    def parse_document(self, document: RawSourceDocument) -> list[DealRecord]:
        raise NotImplementedError

    def make_soup(self, body: str) -> BeautifulSoup:
        return BeautifulSoup(body, "html.parser")

    def normalize_text(self, text: str) -> str:
        return " ".join(text.split())

    def extract_json_ld_objects(self, soup: BeautifulSoup) -> list[dict]:
        objects: list[dict] = []
        for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
            content = script.string or script.get_text(strip=True)
            if not content:
                continue
            try:
                payload = json.loads(content)
            except json.JSONDecodeError:
                continue
            objects.extend(self._flatten_json_ld(payload))
        return objects

    def _flatten_json_ld(self, payload: object) -> list[dict]:
        if isinstance(payload, dict):
            if "@graph" in payload and isinstance(payload["@graph"], list):
                return [item for item in payload["@graph"] if isinstance(item, dict)]
            return [payload]
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        return []

    def extract_keyword_cards(
        self,
        *,
        soup: BeautifulSoup,
        document: RawSourceDocument,
        class_keywords: list[str],
        confidence: str = "low",
        default_channels: list[str] | None = None,
        blocked_title_tokens: list[str] | None = None,
    ) -> list[DealRecord]:
        deals: list[DealRecord] = []
        seen_titles: set[str] = set()
        default_channels = default_channels or []
        blocked_title_tokens = [token.lower() for token in (blocked_title_tokens or [])]

        for node in soup.find_all(["article", "div", "li", "section"]):
            class_tokens = " ".join(node.get("class", []))
            if not class_tokens:
                continue
            lowered = class_tokens.lower()
            if not any(keyword in lowered for keyword in class_keywords):
                continue

            title = self._extract_title(node)
            summary = self._extract_summary(node)
            full_text = self.normalize_text(" ".join(part for part in [title, summary] if part))

            if not title or not self.looks_like_deal_text(full_text):
                continue
            if title in seen_titles:
                continue
            if any(token in title.lower() for token in blocked_title_tokens):
                continue

            seen_titles.add(title)
            deals.append(
                DealRecord(
                    chain_slug=document.chain_slug,
                    chain_name=document.chain_name,
                    source_name=document.source_name,
                    source_url=document.source_url,
                    title=title,
                    summary=summary,
                    price_text=self.extract_price_text(full_text),
                    offer_text=full_text,
                    redemption_channels=list(default_channels),
                    confidence=confidence,
                    fetched_at=document.fetched_at,
                    raw_attributes={"class_tokens": class_tokens},
                )
            )

        return deals

    def _extract_title(self, node: Tag) -> str:
        for selector in ["h1", "h2", "h3", "h4", "[role='heading']", "strong"]:
            candidate = node.select_one(selector)
            if not candidate:
                continue
            text = self.normalize_text(candidate.get_text(" ", strip=True))
            if text:
                return text
        return ""

    def _extract_summary(self, node: Tag) -> str:
        parts: list[str] = []
        for candidate in node.find_all(["p", "span", "div"], recursive=True):
            text = self.normalize_text(candidate.get_text(" ", strip=True))
            if text and text not in parts:
                parts.append(text)
            if len(parts) >= 3:
                break
        return " ".join(parts)

    def looks_like_deal_text(self, text: str) -> bool:
        lowered = text.lower()
        return any(
            token in lowered
            for token in ["$", "free", "bogo", "deal", "offer", "save", "% off", "combo"]
        )

    def extract_price_text(self, text: str) -> str:
        match = re.search(r"\$\d+(?:\.\d{1,2})?", text)
        return match.group(0) if match else ""

    def is_expired(self, end_at: str | None, fetched_at: str) -> bool:
        if not end_at:
            return False
        try:
            return date.fromisoformat(end_at) < date.fromisoformat(fetched_at[:10])
        except ValueError:
            return False

    def build_structured_deal(
        self,
        *,
        document: RawSourceDocument,
        title: str,
        summary: str = "",
        price_text: str = "",
        offer_text: str = "",
        start_at: str | None = None,
        end_at: str | None = None,
        terms: str = "",
        confidence: str = "confirmed",
        redemption_channels: list[str] | None = None,
        raw_attributes: dict | None = None,
        **extra_fields,
    ) -> DealRecord:
        payload = dict(
            chain_slug=document.chain_slug,
            chain_name=document.chain_name,
            source_name=document.source_name,
            source_url=document.source_url,
            title=title,
            summary=self.normalize_text(summary),
            price_text=price_text,
            offer_text=self.normalize_text(offer_text),
            redemption_channels=redemption_channels or [],
            start_at=start_at,
            end_at=end_at,
            terms=self.normalize_text(terms),
            confidence=confidence,
            fetched_at=document.fetched_at,
            raw_attributes=raw_attributes or {},
        )
        payload.update(extra_fields)
        return DealRecord(**payload)
