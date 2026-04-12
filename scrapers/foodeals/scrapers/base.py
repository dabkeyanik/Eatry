from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod

import requests
from bs4 import BeautifulSoup, Tag

from ..models import DealRecord, ScrapeRunResult, SourceDefinition, utc_now_iso
from ..storage import DealDataStore


class BaseFranchiseScraper(ABC):
    chain_slug = ""
    chain_name = ""
    sources: tuple[SourceDefinition, ...] = ()
    user_agent = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )

    def scrape(self, store: DealDataStore) -> ScrapeRunResult:
        fetched_at = utc_now_iso()
        crawl_id = fetched_at.replace(":", "").replace("-", "")
        raw_paths: list[str] = []
        all_deals: list[DealRecord] = []

        for source in self.sources:
            body, content_type, final_url = self.fetch_source(source)
            raw_path = store.save_raw_snapshot(
                chain_slug=self.chain_slug,
                crawl_id=crawl_id,
                source=source,
                final_url=final_url,
                content_type=content_type,
                body=body,
            )
            raw_paths.append(str(raw_path))
            all_deals.extend(
                self.parse_source(
                    source=source,
                    body=body,
                    source_url=final_url,
                    fetched_at=fetched_at,
                )
            )

        normalized_path = store.save_normalized_deals(
            chain_slug=self.chain_slug,
            chain_name=self.chain_name,
            crawl_id=crawl_id,
            fetched_at=fetched_at,
            deals=all_deals,
        )

        return ScrapeRunResult(
            chain_slug=self.chain_slug,
            chain_name=self.chain_name,
            crawl_id=crawl_id,
            fetched_at=fetched_at,
            source_count=len(self.sources),
            deal_count=len(all_deals),
            raw_paths=raw_paths,
            normalized_path=str(normalized_path),
        )

    def fetch_source(self, source: SourceDefinition) -> tuple[str, str, str]:
        try:
            response = requests.get(
                source.url,
                headers={
                    "User-Agent": self.user_agent,
                    "Accept-Language": "en-US,en;q=0.9",
                },
                timeout=source.timeout_seconds,
            )
            response.raise_for_status()
            return response.text, response.headers.get("Content-Type", "text/html"), response.url
        except requests.RequestException as exc:
            raise RuntimeError(
                f"Failed to fetch {source.url} for {self.chain_slug}: {exc}"
            ) from exc

    @abstractmethod
    def parse_source(
        self,
        *,
        source: SourceDefinition,
        body: str,
        source_url: str,
        fetched_at: str,
    ) -> list[DealRecord]:
        raise NotImplementedError

    def make_soup(self, body: str) -> BeautifulSoup:
        return BeautifulSoup(body, "html.parser")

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
        class_keywords: list[str],
        source: SourceDefinition,
        source_url: str,
        fetched_at: str,
        confidence: str = "low",
        default_channels: list[str] | None = None,
    ) -> list[DealRecord]:
        deals: list[DealRecord] = []
        seen_titles: set[str] = set()
        default_channels = default_channels or []

        for node in soup.find_all(["article", "div", "li", "section"]):
            class_tokens = " ".join(node.get("class", []))
            if not class_tokens:
                continue
            lowered = class_tokens.lower()
            if not any(keyword in lowered for keyword in class_keywords):
                continue

            title = self._extract_title(node)
            summary = self._extract_summary(node)
            full_text = " ".join(part for part in [title, summary] if part).strip()

            if not title or not self.looks_like_deal_text(full_text):
                continue
            if title in seen_titles:
                continue

            seen_titles.add(title)
            deals.append(
                DealRecord(
                    chain_slug=self.chain_slug,
                    chain_name=self.chain_name,
                    source_name=source.name,
                    source_url=source_url,
                    title=title,
                    summary=summary,
                    price_text=self.extract_price_text(full_text),
                    offer_text=full_text,
                    redemption_channels=list(default_channels),
                    confidence=confidence,
                    fetched_at=fetched_at,
                    raw_attributes={"class_tokens": class_tokens},
                )
            )

        return deals

    def _extract_title(self, node: Tag) -> str:
        for selector in ["h1", "h2", "h3", "h4", "[role='heading']", "strong"]:
            candidate = node.select_one(selector)
            if not candidate:
                continue
            text = candidate.get_text(" ", strip=True)
            if text:
                return text
        return ""

    def _extract_summary(self, node: Tag) -> str:
        parts: list[str] = []
        for candidate in node.find_all(["p", "span", "div"], recursive=True):
            text = candidate.get_text(" ", strip=True)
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

    def build_structured_deal(
        self,
        *,
        source: SourceDefinition,
        source_url: str,
        fetched_at: str,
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
    ) -> DealRecord:
        return DealRecord(
            chain_slug=self.chain_slug,
            chain_name=self.chain_name,
            source_name=source.name,
            source_url=source_url,
            title=title,
            summary=summary,
            price_text=price_text,
            offer_text=offer_text,
            redemption_channels=redemption_channels or [],
            start_at=start_at,
            end_at=end_at,
            terms=terms,
            confidence=confidence,
            fetched_at=fetched_at,
            raw_attributes=raw_attributes or {},
        )
