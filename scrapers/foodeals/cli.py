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
    scrape_parser.add_argument(
        "--write-db",
        action="store_true",
        help="Write scraped deals into the Supabase database (requires DATABASE_URL in backend/.env)",
    )
    scrape_parser.set_defaults(func=run_scrape)

    menu_parser = subparsers.add_parser("menu", help="Scrape full menu + nutrition via USDA FoodData Central")
    menu_parser.add_argument(
        "--chain",
        required=True,
        choices=["all", "mcdonalds", "burger_king", "wendys", "jack_in_the_box", "whataburger", "sonic", "carls_jr", "hardees", "dominos", "chick_fil_a", "taco_bell", "popeyes", "kfc", "panera", "panda_express", "raising_canes"],
        help="Chain to scrape, or 'all'",
    )
    menu_parser.add_argument(
        "--write-db",
        action="store_true",
        help="Write results into the Supabase database",
    )
    menu_parser.set_defaults(func=run_menu)

    evaluate_parser = subparsers.add_parser(
        "evaluate-deals",
        help="Resolve deal items against menu data and compute ranking metrics in the database",
    )
    evaluate_parser.add_argument(
        "--chain",
        required=True,
        choices=["mcdonalds", "burger_king", "jack_in_the_box", "wendys", "sonic", "whataburger"],
        help="Chain to evaluate",
    )
    evaluate_parser.set_defaults(func=run_evaluate_deals)

    audit_parser = subparsers.add_parser(
        "audit",
        help="Run the verification rules over the live database (read-only)",
    )
    audit_parser.add_argument(
        "--brand",
        default=None,
        help="Limit to one brand slug, e.g. mcdonald_s",
    )
    audit_parser.add_argument(
        "--verbose",
        action="store_true",
        help="Show individual findings rather than counts",
    )
    audit_parser.set_defaults(func=run_audit_cmd)

    fix_parser = subparsers.add_parser(
        "audit-fix",
        help="Show (and with --apply, commit) the corrections the audit implies",
    )
    fix_parser.add_argument("--brand", default=None, help="Limit to one brand slug")
    fix_parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually write. Without this the command is a dry run.",
    )
    fix_parser.set_defaults(func=run_audit_fix_cmd)

    return parser


def run_audit_cmd(args: argparse.Namespace) -> int:
    from .audit import run_audit

    return run_audit(brand=args.brand, verbose=args.verbose)


def run_audit_fix_cmd(args: argparse.Namespace) -> int:
    from .audit import run_fix

    return run_fix(brand=args.brand, apply=args.apply)


def run_list(_: argparse.Namespace) -> int:
    for slug, scraper in sorted(SCRAPER_REGISTRY.items()):
        print(f"{slug}: {scraper.chain_name}")
    return 0


def run_scrape(args: argparse.Namespace) -> int:
    store = DealDataStore(Path(args.root).resolve())
    scrapers = iter_scrapers() if args.chain == "all" else [get_scraper(args.chain)]

    writer = None
    if args.write_db:
        from .db_writer import DBWriter
        writer = DBWriter()

    try:
        for scraper in scrapers:
            result = scraper.scrape(store)
            print(
                f"{result.chain_slug}: sources={result.source_count} "
                f"deals={result.deal_count} normalized={result.normalized_path}"
            )
            if writer and result.deals:
                write_result = writer.write_deals(result.chain_name, result.deals)
                print(f"  -> db: {write_result}")
    finally:
        if writer:
            writer.close()

    return 0


def run_menu(args: argparse.Namespace) -> int:
    from .usda_client import USDAClient
    from .scrapers.franchises.menu_scrapers.mcdonalds_menu import McDonaldsMenuScraper
    from .scrapers.franchises.menu_scrapers.burger_king_menu import BurgerKingMenuScraper
    from .scrapers.franchises.menu_scrapers.wendys_menu import WendysMenuScraper
    from .scrapers.franchises.menu_scrapers.jack_in_the_box_menu import JackInTheBoxMenuScraper
    from .scrapers.franchises.menu_scrapers.whataburger_menu import WhataburgerMenuScraper
    from .scrapers.franchises.menu_scrapers.sonic_menu import SonicMenuScraper
    from .scrapers.franchises.menu_scrapers.carls_jr_menu import CarlsJrMenuScraper
    from .scrapers.franchises.menu_scrapers.hardees_menu import HardeesMenuScraper
    from .scrapers.franchises.menu_scrapers.dominos_menu import DominosMenuScraper
    from .scrapers.franchises.menu_scrapers.chick_fil_a_menu import ChickFilAMenuScraper
    from .scrapers.franchises.menu_scrapers.taco_bell_menu import TacoBellMenuScraper
    from .scrapers.franchises.menu_scrapers.popeyes_menu import PopeyesMenuScraper
    from .scrapers.franchises.menu_scrapers.kfc_menu import KFCMenuScraper
    from .scrapers.franchises.menu_scrapers.panera_menu import PaneraMenuScraper
    from .scrapers.franchises.menu_scrapers.panda_express_menu import PandaExpressMenuScraper
    from .scrapers.franchises.menu_scrapers.raising_canes_menu import RaisingCanesMenuScraper

    MENU_SCRAPERS = {
        "mcdonalds": McDonaldsMenuScraper,
        "burger_king": BurgerKingMenuScraper,
        "wendys": WendysMenuScraper,
        "jack_in_the_box": JackInTheBoxMenuScraper,
        "whataburger": WhataburgerMenuScraper,
        "sonic": SonicMenuScraper,
        "carls_jr": CarlsJrMenuScraper,
        "hardees": HardeesMenuScraper,
        "dominos": DominosMenuScraper,
        "chick_fil_a": ChickFilAMenuScraper,
        "taco_bell": TacoBellMenuScraper,
        "popeyes": PopeyesMenuScraper,
        "kfc": KFCMenuScraper,
        "panera": PaneraMenuScraper,
        "panda_express": PandaExpressMenuScraper,
        "raising_canes": RaisingCanesMenuScraper,
    }

    chains = list(MENU_SCRAPERS.keys()) if args.chain == "all" else [args.chain]

    try:
        usda = USDAClient()
    except RuntimeError as exc:
        print(f"ERROR: {exc}")
        return 1

    writer = None
    if args.write_db:
        from .db_writer import DBWriter
        writer = DBWriter()

    try:
        for chain in chains:
            scraper = MENU_SCRAPERS[chain]()
            print(f"Scraping {scraper.chain_name} menu...")
            items = scraper.scrape(usda)
            enriched = sum(1 for i in items if i.calories is not None)
            priced = sum(1 for i in items if i.price is not None)
            print(f"  {len(items)} items, {enriched} with nutrition, {priced} with price")

            if writer:
                write_result = writer.write_menu_items(scraper.chain_name, items)
                print(f"  -> db: {write_result}")
    finally:
        if writer:
            writer.close()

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


def run_evaluate_deals(args: argparse.Namespace) -> int:
    from .db_writer import DBWriter

    with DBWriter() as writer:
        result = writer.evaluate_deals(get_scraper(args.chain).chain_name)
        print(f"{args.chain}: {result}")

    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
