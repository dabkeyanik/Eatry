from __future__ import annotations

import argparse
import json
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

try:
    import psycopg2
    import psycopg2.extras
except ModuleNotFoundError:  # pragma: no cover - optional local dependency
    psycopg2 = None

try:
    from dotenv import load_dotenv
except ModuleNotFoundError:  # pragma: no cover - optional local dependency
    def load_dotenv(*_args, **_kwargs):
        return False


PROJECT_ROOT = Path(__file__).resolve().parents[1]
VISUALIZER_ROOT = Path(__file__).resolve().parent
SCRAPER_ROOT = PROJECT_ROOT / "scrapers"
NORMALIZED_ROOT = SCRAPER_ROOT / "data" / "normalized"
RAW_ROOT = SCRAPER_ROOT / "data" / "raw"
BACKEND_ENV = PROJECT_ROOT / "backend" / ".env"

load_dotenv(BACKEND_ENV, override=False)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def load_json(path: Path) -> dict:
    return json.loads(read_text(path))


def chain_name_from_slug(slug: str) -> str:
    return slug.replace("_", " ").title()


def chain_slugs() -> list[str]:
    slugs: set[str] = set()
    if NORMALIZED_ROOT.exists():
        for path in NORMALIZED_ROOT.iterdir():
            if path.is_dir():
                slugs.add(path.name)
    if RAW_ROOT.exists():
        for path in RAW_ROOT.iterdir():
            if path.is_dir():
                slugs.add(path.name)
    return sorted(slugs)


def crawl_files_for_chain(chain_slug: str) -> list[Path]:
    chain_dir = NORMALIZED_ROOT / chain_slug
    if not chain_dir.exists():
        return []
    return sorted(
        [
            path
            for path in chain_dir.glob("*.json")
            if path.name != "latest.json"
        ],
        reverse=True,
    )


def latest_payload_for_chain(chain_slug: str) -> dict | None:
    latest_path = NORMALIZED_ROOT / chain_slug / "latest.json"
    if not latest_path.exists():
        return None
    return load_json(latest_path)


def load_chain_payload(chain_slug: str, crawl_id: str | None = None) -> dict | None:
    chain_dir = NORMALIZED_ROOT / chain_slug
    if not chain_dir.exists():
        return None

    if crawl_id:
        target_path = chain_dir / f"{crawl_id}.json"
    else:
        target_path = chain_dir / "latest.json"

    if target_path.exists():
        return load_json(target_path)

    crawl_files = crawl_files_for_chain(chain_slug)
    if crawl_files:
        return load_json(crawl_files[0])
    return None


def available_crawls(chain_slug: str) -> list[dict]:
    crawls: list[dict] = []
    for crawl_file in crawl_files_for_chain(chain_slug):
        payload = load_json(crawl_file)
        crawls.append(
            {
                "crawl_id": payload.get("crawl_id", crawl_file.stem),
                "deal_count": payload.get("deal_count", 0),
                "fetched_at": payload.get("fetched_at"),
                "generated_at": payload.get("generated_at"),
            }
        )
    return crawls


def raw_sources_for_chain(chain_slug: str, crawl_id: str) -> list[dict]:
    crawl_dir = RAW_ROOT / chain_slug / crawl_id
    if not crawl_dir.exists():
        return []

    sources: list[dict] = []
    metadata_files = sorted(crawl_dir.glob("*.metadata.json"))
    for metadata_path in metadata_files:
        metadata = load_json(metadata_path)
        body_path = Path(metadata["body_path"])
        preview = ""
        if body_path.exists():
            body_text = read_text(body_path)
            preview = body_text[:6000]
        sources.append(
            {
                "source_name": metadata.get("source_name", body_path.stem),
                "source_url": metadata.get("source_url", ""),
                "final_url": metadata.get("final_url", ""),
                "content_type": metadata.get("content_type", ""),
                "saved_at": metadata.get("saved_at", ""),
                "body_file": body_path.name,
                "metadata": metadata,
                "preview": preview,
                "raw_url": (
                    f"/api/raw?chain={chain_slug}&crawl_id={crawl_id}&file={body_path.name}"
                ),
            }
        )
    return sources


def build_overview() -> dict:
    chains = []
    total_deals = 0

    for slug in chain_slugs():
        latest_payload = latest_payload_for_chain(slug)
        raw_chain_dir = RAW_ROOT / slug
        raw_crawl_count = 0
        if raw_chain_dir.exists():
            raw_crawl_count = len([path for path in raw_chain_dir.iterdir() if path.is_dir()])

        if latest_payload:
            deal_count = latest_payload.get("deal_count", 0)
            total_deals += deal_count
            chains.append(
                {
                    "slug": slug,
                    "name": latest_payload.get("chain_name", chain_name_from_slug(slug)),
                    "deal_count": deal_count,
                    "latest_crawl_id": latest_payload.get("crawl_id"),
                    "fetched_at": latest_payload.get("fetched_at"),
                    "raw_crawl_count": raw_crawl_count,
                }
            )
        else:
            chains.append(
                {
                    "slug": slug,
                    "name": chain_name_from_slug(slug),
                    "deal_count": 0,
                    "latest_crawl_id": None,
                    "fetched_at": None,
                    "raw_crawl_count": raw_crawl_count,
                }
            )

    return {
        "chains": chains,
        "total_chains": len(chains),
        "total_deals": total_deals,
    }


def build_chain_response(chain_slug: str, crawl_id: str | None = None) -> dict:
    payload = load_chain_payload(chain_slug, crawl_id)
    crawls = available_crawls(chain_slug)

    selected_crawl_id = crawl_id
    if not selected_crawl_id and payload:
        selected_crawl_id = payload.get("crawl_id")

    raw_sources = raw_sources_for_chain(chain_slug, selected_crawl_id) if selected_crawl_id else []

    return {
        "chain_slug": chain_slug,
        "chain_name": payload.get("chain_name", chain_name_from_slug(chain_slug)) if payload else chain_name_from_slug(chain_slug),
        "selected_crawl_id": selected_crawl_id,
        "available_crawls": crawls,
        "normalized": payload,
        "raw_sources": raw_sources,
    }


def _database_url() -> str | None:
    value = os.environ.get("DATABASE_URL", "").strip()
    return value or None


def load_evaluated_rankings(chain_slug: str) -> dict:
    if psycopg2 is None:
        return {
            "available": False,
            "reason": "Install psycopg2 to load DB-backed ranking data.",
            "best": {},
            "all": [],
        }

    database_url = _database_url()
    if not database_url:
        return {"available": False, "reason": "DATABASE_URL not configured", "best": {}, "all": []}

    query = """
        SELECT
            deal_title,
            option_label,
            evaluation_method,
            pricing_basis,
            nutrition_basis,
            estimated_out_of_pocket_amount,
            regular_menu_total_amount,
            estimated_savings_amount,
            total_calories,
            total_protein_g,
            protein_per_dollar,
            protein_per_calorie,
            calories_per_dollar,
            value_score,
            confidence_score,
            completeness_score,
            is_best_value,
            is_best_protein_per_dollar,
            is_best_protein_per_calorie
        FROM v_best_deal_rankings
        WHERE brand_slug = %s
        ORDER BY deal_title, option_label
    """

    with psycopg2.connect(database_url, cursor_factory=psycopg2.extras.RealDictCursor) as con:
        with con.cursor() as cur:
            cur.execute(query, (chain_slug,))
            rows = [dict(row) for row in cur.fetchall()]

    best = {}
    for row in rows:
        if row.get("is_best_value"):
            best["value"] = row
        if row.get("is_best_protein_per_dollar"):
            best["protein_per_dollar"] = row
        if row.get("is_best_protein_per_calorie"):
            best["protein_per_calorie"] = row

    return {
        "available": True,
        "reason": None,
        "best": best,
        "all": rows,
    }


def content_type_for_path(path: Path) -> str:
    if path.suffix == ".css":
        return "text/css; charset=utf-8"
    if path.suffix == ".js":
        return "application/javascript; charset=utf-8"
    if path.suffix == ".html":
        return "text/html; charset=utf-8"
    return "text/plain; charset=utf-8"


class ViewerHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path == "/":
            return self.serve_file(VISUALIZER_ROOT / "index.html")
        if path in {"/app.js", "/styles.css"}:
            return self.serve_file(VISUALIZER_ROOT / path.lstrip("/"))
        if path == "/api/overview":
            return self.serve_json(build_overview())
        if path.startswith("/api/chains/"):
            chain_slug = path.removeprefix("/api/chains/")
            return self.serve_json(build_chain_response(chain_slug, first_query_value(query, "crawl_id")))
        if path.startswith("/api/evaluated/"):
            chain_slug = path.removeprefix("/api/evaluated/")
            return self.serve_json(load_evaluated_rankings(chain_slug))
        if path == "/api/raw":
            return self.serve_raw_file(query)

        return self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def serve_raw_file(self, query: dict[str, list[str]]) -> None:
        chain_slug = first_query_value(query, "chain")
        crawl_id = first_query_value(query, "crawl_id")
        filename = first_query_value(query, "file")
        if not chain_slug or not crawl_id or not filename:
            self.send_error(HTTPStatus.BAD_REQUEST, "Missing raw file query parameters")
            return

        file_path = RAW_ROOT / chain_slug / crawl_id / filename
        if not file_path.exists():
            self.send_error(HTTPStatus.NOT_FOUND, "Raw file not found")
            return

        body = read_text(file_path).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def serve_file(self, path: Path) -> None:
        if not path.exists():
            self.send_error(HTTPStatus.NOT_FOUND, "Static file not found")
            return

        body = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type_for_path(path))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def serve_json(self, payload: dict) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return


def first_query_value(query: dict[str, list[str]], key: str) -> str | None:
    values = query.get(key)
    return values[0] if values else None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Local viewer for FoodDeals scraper output")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind")
    parser.add_argument("--port", default=8123, type=int, help="Port to bind")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    server = ThreadingHTTPServer((args.host, args.port), ViewerHandler)
    print(f"Viewer running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
