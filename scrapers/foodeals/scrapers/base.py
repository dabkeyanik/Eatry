from __future__ import annotations

import time
from abc import ABC

import requests

from foodeals_parser.base import BaseChainParser

from ..models import DealRecord, RawSourceDocument, ScrapeRunResult, SourceDefinition, utc_now_iso
from ..storage import DealDataStore

# Only network-transient failures are worth retrying — a timeout or a
# refused/reset connection is plausibly a one-off blip, so retrying is
# likely to succeed. An HTTPError (404, 429, 500, ...) is a real signal
# about the request itself and retrying it 3x just delays the same failure
# — that should surface immediately so `check-freshness` catches it.
_RETRYABLE_EXCEPTIONS = (requests.exceptions.Timeout, requests.exceptions.ConnectionError)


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

    # 3 attempts total, growing delay between retries — enough to ride out
    # a genuinely transient timeout without turning a slow-but-alive page
    # into a multi-minute hang. Does NOT help with a sustained block: this
    # comment used to describe the McDonald's daily scrape's 2026-08-11/12
    # failure as "a single `ReadTimeout`, no site change," but it kept
    # failing every retry, every day, through 2026-08-14 — an ongoing
    # bot-mitigation stall (see `franchises/mcdonalds.py`), not a one-off.
    fetch_attempts = 3
    fetch_retry_delay_seconds = 3

    def fetch_source(self, source: SourceDefinition) -> tuple[str, str, str]:
        last_exc: requests.RequestException | None = None
        for attempt in range(self.fetch_attempts):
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
            except _RETRYABLE_EXCEPTIONS as exc:
                last_exc = exc
                if attempt < self.fetch_attempts - 1:
                    time.sleep(self.fetch_retry_delay_seconds * (attempt + 1))
            except requests.RequestException as exc:
                raise RuntimeError(
                    f"Failed to fetch {source.url} for {self.chain_slug}: {exc}"
                ) from exc

        raise RuntimeError(
            f"Failed to fetch {source.url} for {self.chain_slug} after "
            f"{self.fetch_attempts} attempts: {last_exc}"
        ) from last_exc
