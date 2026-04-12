from __future__ import annotations

from abc import ABC

import requests

from foodeals_parser.base import BaseChainParser

from ..models import DealRecord, RawSourceDocument, ScrapeRunResult, SourceDefinition, utc_now_iso
from ..storage import DealDataStore


class BaseFranchiseScraper(ABC):
    chain_slug = ""
    chain_name = ""
    sources: tuple[SourceDefinition, ...] = ()
    parser: BaseChainParser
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
            document = RawSourceDocument(
                chain_slug=self.chain_slug,
                chain_name=self.chain_name,
                crawl_id=crawl_id,
                source_name=source.name,
                source_url=final_url,
                content_type=content_type,
                body=body,
                fetched_at=fetched_at,
                raw_path=str(raw_path),
                metadata={"source_notes": source.notes},
            )
            all_deals.extend(self.parser.parse_document(document))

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
            deals=all_deals,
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
            return (
                response.text,
                response.headers.get("Content-Type", "text/html"),
                response.url,
            )
        except requests.RequestException as exc:
            raise RuntimeError(
                f"Failed to fetch {source.url} for {self.chain_slug}: {exc}"
            ) from exc
