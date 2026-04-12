from __future__ import annotations

import argparse
from pathlib import Path

from .registry import SCRAPER_REGISTRY, get_scraper, iter_scrapers
from .storage import DealDataStore

DEFAULT_STORAGE_ROOT = Path(__file__).resolve().parents[1]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Fast-food deal sourcing pipeline")
    subparsers = parser.add_subparsers(dest="command", required=True)

    list_parser = subparsers.add_parser("list", help="List configured scrapers")
    list_parser.set_defaults(func=run_list)

    smoke_parser = subparsers.add_parser(
        "smoke-test",
        help="Fetch and parse all configured chains once",
    )
    smoke_parser.add_argument(
        "--root",
        default=str(DEFAULT_STORAGE_ROOT),
        help="Scraper workspace root where local data/ will be written",
    )
    smoke_parser.set_defaults(func=run_smoke_test)

    scrape_parser = subparsers.add_parser("scrape", help="Run one or more scrapers")
    scrape_parser.add_argument(
        "--chain",
        required=True,
        help="Chain slug to scrape, or 'all'",
        choices=["all", *sorted(SCRAPER_REGISTRY.keys())],
    )
    scrape_parser.add_argument(
        "--root",
        default=str(DEFAULT_STORAGE_ROOT),
        help="Scraper workspace root where local data/ will be written",
    )
    scrape_parser.set_defaults(func=run_scrape)
    return parser


def run_list(_: argparse.Namespace) -> int:
    for slug, scraper in sorted(SCRAPER_REGISTRY.items()):
        print(f"{slug}: {scraper.chain_name}")
    return 0


def run_scrape(args: argparse.Namespace) -> int:
    store = DealDataStore(Path(args.root).resolve())
    scrapers = iter_scrapers() if args.chain == "all" else [get_scraper(args.chain)]

    for scraper in scrapers:
        result = scraper.scrape(store)
        print(
            f"{result.chain_slug}: sources={result.source_count} "
            f"deals={result.deal_count} normalized={result.normalized_path}"
        )
    return 0


def run_smoke_test(args: argparse.Namespace) -> int:
    store = DealDataStore(Path(args.root).resolve())
    exit_code = 0

    for scraper in iter_scrapers():
        try:
            result = scraper.scrape(store)
            print(
                f"OK {result.chain_slug}: sources={result.source_count} "
                f"deals={result.deal_count} normalized={result.normalized_path}"
            )
        except Exception as exc:
            exit_code = 1
            print(f"ERROR {scraper.chain_slug}: {exc}")

    return exit_code


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
