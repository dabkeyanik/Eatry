from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass(frozen=True, slots=True)
class SourceDefinition:
    name: str
    url: str
    notes: str = ""
    timeout_seconds: int = 20


@dataclass(slots=True)
class DealRecord:
    chain_slug: str
    chain_name: str
    source_name: str
    source_url: str
    title: str
    summary: str = ""
    price_text: str = ""
    offer_text: str = ""
    redemption_channels: list[str] = field(default_factory=list)
    start_at: str | None = None
    end_at: str | None = None
    terms: str = ""
    store_scope: str = "national"
    confidence: str = "low"
    fetched_at: str = field(default_factory=utc_now_iso)
    raw_attributes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class RawSourceDocument:
    chain_slug: str
    chain_name: str
    crawl_id: str
    source_name: str
    source_url: str
    content_type: str
    body: str
    fetched_at: str
    raw_path: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class MenuItem:
    chain_slug: str
    chain_name: str
    name: str
    category: str = ""
    description: str = ""
    calories: float | None = None
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None
    serving_size_g: float | None = None
    price: float | None = None
    fetched_at: str = field(default_factory=utc_now_iso)


@dataclass(slots=True)
class ScrapeRunResult:
    chain_slug: str
    chain_name: str
    crawl_id: str
    fetched_at: str
    source_count: int
    deal_count: int
    raw_paths: list[str] = field(default_factory=list)
    normalized_path: str = ""
    deals: list[Any] = field(default_factory=list)  # list[DealRecord], typed as Any to avoid circular ref
