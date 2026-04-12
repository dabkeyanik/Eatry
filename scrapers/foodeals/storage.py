from __future__ import annotations

import json
from pathlib import Path

from .models import DealRecord, SourceDefinition, utc_now_iso


class DealDataStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.raw_root = root / "data" / "raw"
        self.normalized_root = root / "data" / "normalized"
        self.ensure_layout()

    def ensure_layout(self) -> None:
        self.raw_root.mkdir(parents=True, exist_ok=True)
        self.normalized_root.mkdir(parents=True, exist_ok=True)

    def save_raw_snapshot(
        self,
        *,
        chain_slug: str,
        crawl_id: str,
        source: SourceDefinition,
        final_url: str,
        content_type: str,
        body: str,
    ) -> Path:
        chain_dir = self.raw_root / chain_slug / crawl_id
        chain_dir.mkdir(parents=True, exist_ok=True)

        suffix = ".html" if "html" in content_type else ".txt"
        body_path = chain_dir / f"{source.name}{suffix}"
        body_path.write_text(body, encoding="utf-8")

        metadata_path = chain_dir / f"{source.name}.metadata.json"
        metadata = {
            "source_name": source.name,
            "source_url": source.url,
            "final_url": final_url,
            "content_type": content_type,
            "saved_at": utc_now_iso(),
            "body_path": str(body_path),
        }
        metadata_path.write_text(
            json.dumps(metadata, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        return body_path

    def save_normalized_deals(
        self,
        *,
        chain_slug: str,
        chain_name: str,
        crawl_id: str,
        fetched_at: str,
        deals: list[DealRecord],
    ) -> Path:
        chain_dir = self.normalized_root / chain_slug
        chain_dir.mkdir(parents=True, exist_ok=True)

        payload = {
            "chain_slug": chain_slug,
            "chain_name": chain_name,
            "crawl_id": crawl_id,
            "generated_at": utc_now_iso(),
            "fetched_at": fetched_at,
            "deal_count": len(deals),
            "deals": [deal.to_dict() for deal in deals],
        }

        crawl_path = chain_dir / f"{crawl_id}.json"
        latest_path = chain_dir / "latest.json"

        serialized = json.dumps(payload, indent=2, sort_keys=True)
        crawl_path.write_text(serialized, encoding="utf-8")
        latest_path.write_text(serialized, encoding="utf-8")
        return crawl_path
