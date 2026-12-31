from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .registry import SCRAPER_REGISTRY, get_scraper, iter_scrapers
from .storage import DealDataStore

DEFAULT_STORAGE_ROOT = Path(__file__).resolve().parents[1]


def _reset_writer_after_failure(writer):
    """Roll back, and if the connection itself died, reopen it.

    Called from inside an `except` block, so nothing here may raise past it.
    A long chain (dozens of serial USDA lookups) can leave a connection idle
    long enough for the server or a pooler to close it — confirmed live
    during Phase 3 testing (Sonic's menu scrape), where a plain
    `writer.con.rollback()` on a closed connection raised `InterfaceError`
    and took the whole `--chain all` batch down with it. Returns a usable
    writer (possibly a fresh one) or None if reconnecting also failed.
    """
    from .db_writer import DBWriter

    try:
        writer.con.rollback()
        return writer
    except Exception:
        pass
    try:
        writer.close()
    except Exception:
        pass
    try:
        return DBWriter()
    except Exception:
        return None


def _record_run_safely(writer, /, **kwargs) -> None:
    """`run_tracking.record_run`, but a logging failure is never fatal."""
    if writer is None:
        return
    try:
        from .run_tracking import record_run

        record_run(writer.con, **kwargs)
    except Exception as exc:
        print(f"  (failed to record parser_runs: {exc})")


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
        choices=["all", "mcdonalds", "burger_king", "wendys", "jack_in_the_box", "whataburger", "sonic", "carls_jr", "dominos", "chick_fil_a", "taco_bell", "popeyes", "kfc", "panera", "panda_express", "raising_canes", "arbys", "wingstop", "del_taco", "el_pollo_loco", "zaxbys", "subway", "daves_hot_chicken"],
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
        choices=["mcdonalds", "burger_king", "jack_in_the_box", "wendys", "sonic", "whataburger", "taco_bell"],
        help="Chain to evaluate",
    )
    evaluate_parser.set_defaults(func=run_evaluate_deals)

    nutrition_parser = subparsers.add_parser(
        "nutrition",
        help="Re-source nutrition from the chain's own published figures",
    )
    nutrition_parser.add_argument(
        "--chain",
        required=True,
        help="Chain slug with a published-nutrition source",
    )
    nutrition_parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually write. Without this the command is a dry run.",
    )
    nutrition_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Fetch at most N products, for a smoke test",
    )
    nutrition_parser.add_argument(
        "--verbose",
        action="store_true",
        help="List every link and every item left unlinked",
    )
    nutrition_parser.set_defaults(func=run_nutrition_cmd)

    ffn_parser = subparsers.add_parser(
        "ffn-propose",
        help=(
            "Match a chain's menu to fastfoodnutrition.org pages and write a "
            "reviewable proposal file (no database needed)"
        ),
    )
    ffn_parser.add_argument("--chain", required=True, help="Menu chain key, e.g. del_taco")
    ffn_parser.add_argument(
        "--cache-dir",
        default=None,
        help="Keep fetched pages here so a rerun does not crawl again",
    )
    ffn_parser.add_argument(
        "--names",
        default=None,
        help=(
            "Menu names to match, one per line in this file, instead of the "
            "chain's price page — for chains whose scraper builds its items "
            "rather than reading them (Raising Cane's)"
        ),
    )
    ffn_parser.set_defaults(func=run_ffn_propose_cmd)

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

    backfill_parser = subparsers.add_parser(
        "backfill-price-provenance",
        help="Tag existing price observations with their source (roadmap step 1.4)",
    )
    backfill_parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually write. Without this the command is a dry run.",
    )
    backfill_parser.set_defaults(func=run_backfill_price_provenance_cmd)

    dti_propose = subparsers.add_parser(
        "dti-propose",
        help=(
            "Match a chain's ranked items to Drive Thru Index menu names and "
            "write prices/data/dti/<brand>.json for review (no database needed)"
        ),
    )
    dti_propose.add_argument("--chain", required=True, help="Brand slug (e.g. burger_king) or all")
    dti_propose.add_argument("--cache-dir", default=None, help="Keep fetched pages here")
    dti_propose.set_defaults(func=run_dti_propose_cmd)

    dti_prices = subparsers.add_parser(
        "dti-prices",
        help="Write Drive Thru Index typical prices for reviewed matches (dry run unless --write-db)",
    )
    dti_prices.add_argument("--chain", default="all", help="Brand slug (e.g. burger_king) or all")
    dti_prices.add_argument("--write-db", action="store_true", help="Actually write")
    dti_prices.add_argument("--cache-dir", default=None, help="Keep fetched pages here")
    dti_prices.set_defaults(func=run_dti_prices_cmd)

    promo_propose = subparsers.add_parser(
        "promo-propose",
        help=(
            "Read Brand Eating's promotions page with a free model and write "
            "promos/data/brandeating.json for review (reads the database, writes nothing to it)"
        ),
    )
    promo_propose.add_argument("--chain", default="all", help="Brand slug (e.g. popeyes) or all")
    promo_propose.add_argument("--html", default=None, help="Use this saved copy of the page instead of fetching")
    promo_propose.set_defaults(func=run_promo_propose_cmd)

    promo_apply = subparsers.add_parser(
        "promo-apply",
        help="Write the approved entries of promos/data/brandeating.json (dry run unless --write-db)",
    )
    promo_apply.add_argument("--write-db", action="store_true", help="Actually write")
    promo_apply.set_defaults(func=run_promo_apply_cmd)

    freshness_parser = subparsers.add_parser(
        "check-freshness",
        help="Flag ingestion sources that are broken or have gone quiet (roadmap step 3.3)",
    )
    freshness_parser.set_defaults(func=run_check_freshness_cmd)

    return parser


def _dti_chains(arg: str) -> list[str]:
    from .prices import dti

    if arg == "all":
        return list(dti.CHAINS)
    if arg not in dti.CHAINS:
        raise SystemExit(f"Drive Thru Index has no US prices for {arg!r}; have: {', '.join(dti.CHAINS)}")
    return [arg]


def _dti_cities_csv(fetcher) -> str:
    return fetcher.get("/data/cities.csv")


def _ranked_items(brand_slug: str) -> list[tuple[str, str]]:
    """(canonical_key, name) of a brand's ranked items, from the public
    get_top_items RPC with the site's own anon key (website/here.js), so
    proposing needs no database credentials."""
    import json
    import re
    import urllib.request
    from pathlib import Path

    here_js = (Path(__file__).resolve().parents[2] / "website" / "here.js").read_text()
    url = re.search(r"SUPABASE_URL = '([^']+)'", here_js).group(1)
    key = re.search(r"ANON_KEY = '([^']+)'", here_js).group(1)
    out: list[tuple[str, str]] = []
    offset = 0
    while True:
        req = urllib.request.Request(
            url + "/rest/v1/rpc/get_top_items",
            data=json.dumps({
                "p_metric": "protein_per_dollar", "p_top_n": 50,
                "p_offset": offset, "p_brand_slugs": [brand_slug],
            }).encode(),
            headers={"apikey": key, "Authorization": "Bearer " + key,
                     "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            rows = json.load(resp)
        out += [(r["canonical_key"], r["title"]) for r in rows]
        if len(rows) < 50:
            return out
        offset += 50


def run_dti_propose_cmd(args: argparse.Namespace) -> int:
    """Write prices/data/dti/<brand>.json: one row per ranked item."""
    import json

    from .prices import dti

    fetcher = dti.Fetcher(cache_dir=args.cache_dir)
    cities = _dti_cities_csv(fetcher)
    for slug in _dti_chains(args.chain):
        items = _ranked_items(slug)
        cp = dti.chain_prices(slug, cities, fetcher)
        if len(cp.stores) < dti.MIN_STORES:
            print(f"{slug}: only {len(cp.stores)} restaurants near typical; skipped")
            continue
        previous = {r["canonical_key"]: r for r in dti.load_matches(slug)}
        rows = dti.propose_matches(items, list(cp.prices), previous)
        dti.DATA_DIR.mkdir(parents=True, exist_ok=True)
        (dti.DATA_DIR / f"{slug}.json").write_text(
            json.dumps({
                "brand_slug": slug,
                "source": "Drive Thru Index",
                "proposed_on": str(cp.checked_on),
                "stores": [s.url for s in cp.stores],
                "rows": sorted(rows, key=lambda r: (r["status"], r["name"])),
            }, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        counts: dict[str, int] = {}
        for r in rows:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        print(f"{slug}: {len(items)} ranked items, {len(cp.prices)} priced on DTI, {counts}")
    return 0


def run_dti_prices_cmd(args: argparse.Namespace) -> int:
    """Typical prices for each chain's accepted matches; written only with
    --write-db. A chain fails (and is logged as failed) when too few
    restaurants near typical were found or too few accepted items got a
    price, so a site change can't quietly stop prices updating."""
    from .prices import dti
    from .run_tracking import record_standalone_run

    fetcher = dti.Fetcher(cache_dir=args.cache_dir)
    writer = None
    if args.write_db:
        from .db_writer import DBWriter
        writer = DBWriter()
    had_failure = False
    try:
        cities = _dti_cities_csv(fetcher)
        for slug in _dti_chains(args.chain):
            rows = dti.load_matches(slug)
            accepted = [r for r in rows if r.get("status") == "accepted"]
            if not accepted:
                continue
            started_at = datetime.now(timezone.utc)
            try:
                cp = dti.chain_prices(slug, cities, fetcher)
                if len(cp.stores) < dti.MIN_STORES or not cp.checked_on:
                    raise RuntimeError(
                        f"only {len(cp.stores)} restaurants near typical ({cp.rejected})"
                    )
                prices, missing = dti.accepted_prices(rows, cp.prices)
                if len(prices) < len(accepted) / 2:
                    raise RuntimeError(f"only {len(prices)} of {len(accepted)} accepted items priced")
                print(f"{slug}: {len(prices)} prices from {len(cp.stores)} restaurants, "
                      f"checked {cp.checked_on}; no price this run: {missing}")
                if writer:
                    _, url_slug = dti.CHAINS[slug]
                    report = writer.write_external_prices(
                        slug, prices,
                        source_name="Drive Thru Index",
                        source_url=f"{dti.BASE}/brands/{url_slug}",
                        observed_at=str(cp.checked_on),
                    )
                    print(f"  -> db: {report}")
                    record_standalone_run(
                        brand_slug=slug, run_kind="price_scrape",
                        parser_name=f"price_scrape:dti:{slug}", success=True,
                        count=report["written"] + report["unchanged"], started_at=started_at,
                    )
                else:
                    for ckey, price, _ in prices[:5]:
                        print(f"  {ckey}: {price:.2f}")
            except Exception as exc:
                had_failure = True
                print(f"ERROR {slug}: {exc}")
                if writer:
                    record_standalone_run(
                        brand_slug=slug, run_kind="price_scrape",
                        parser_name=f"price_scrape:dti:{slug}", success=False,
                        count=0, started_at=started_at, error_message=str(exc),
                    )
    finally:
        if writer:
            writer.close()
    return 1 if had_failure else 0


def run_nutrition_cmd(args: argparse.Namespace) -> int:
    """Fetch a chain's published nutrition and put it in the database.

    Dry run unless `--apply`. Roadmap phase 1.1. `--apply` runs are logged to
    `parser_runs` (step 3.2), including failures — a bad run should show up
    in the freshness check, not just in whoever happened to be watching the
    terminal.
    """
    from .db_writer import _slugify
    from .nutrition import NUTRITION_SOURCES
    from .nutrition.base import CONFIRMED
    from .nutrition.writer import apply_facts
    from .run_tracking import record_standalone_run

    source_class = NUTRITION_SOURCES.get(args.chain)
    if source_class is None:
        known = ", ".join(sorted(NUTRITION_SOURCES)) or "none yet"
        print(f"ERROR: no published-nutrition source for {args.chain!r}. Have: {known}")
        return 2

    started_at = datetime.now(timezone.utc)
    brand_slug = _slugify(source_class.chain_name)

    try:
        source = source_class(limit=args.limit)
        print(f"Fetching {source.chain_name} published nutrition…")
        fetched = source.fetch()
        print(
            f"  {len(fetched.facts)} items, {fetched.rankable_count} rankable, "
            f"{len(fetched.errors)} errors"
        )
        for message in fetched.errors[:5]:
            print(f"    {message}")

        label = "published" if source.confidence == CONFIRMED else "third-party estimate"
        report = apply_facts(
            brand_slug=brand_slug,
            source_name=f"{source.chain_name} ({label})",
            facts=fetched.facts,
            apply=args.apply,
            confidence=source.confidence,
        )
        print(f"\n{report.summary()}")
        if report.link_result:
            print(f"  links: {report.link_result.summary()}")
        if report.findings.findings:
            print(f"  checks: {report.findings.summary()}")

        if args.verbose and report.link_result:
            print("\nlinked:")
            for link in sorted(report.link_result.links, key=lambda l: l.menu_item_name):
                print(
                    f"  {link.fact.item_name[:38]:40} -> {link.menu_item_name[:34]:36}"
                    f" {link.method}"
                )
            print("\nunlinked:")
            for miss in sorted(report.link_result.unlinked, key=lambda u: u.fact.item_name):
                print(f"  {miss.fact.item_name[:38]:40} {miss.reason}: {miss.detail}")
            for finding in report.findings.errors:
                print(f"  {finding}")

        if not args.apply:
            print("\nDRY RUN — nothing written. Re-run with --apply to commit.")
        else:
            record_standalone_run(
                brand_slug=brand_slug,
                run_kind="nutrition_scrape",
                parser_name=f"nutrition_scrape:{args.chain}",
                success=not report.findings.errors,
                count=len(fetched.facts),
                started_at=started_at,
            )
        return 1 if report.findings.errors else 0
    except Exception as exc:
        print(f"ERROR {args.chain}: {exc}")
        if args.apply:
            record_standalone_run(
                brand_slug=brand_slug,
                run_kind="nutrition_scrape",
                parser_name=f"nutrition_scrape:{args.chain}",
                success=False,
                count=0,
                started_at=started_at,
                error_message=str(exc),
            )
        return 1


def run_ffn_propose_cmd(args: argparse.Namespace) -> int:
    """Crawl, match and write `nutrition/data/ffn/<chain>.json` for review."""
    import json
    from pathlib import Path

    from .nutrition import ffn

    if args.chain not in ffn.FFN_SLUGS:
        print(f"No fastfoodnutrition.org path for {args.chain!r}; add it to ffn.FFN_SLUGS")
        return 1
    if args.names:
        names = [
            line.strip()
            for line in Path(args.names).read_text().splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
    else:
        scrapers, _ = _menu_scraper_registry()
        scraper = scrapers.get(args.chain)
        if scraper is None or not hasattr(scraper, "fetch_menu_items"):
            print(
                f"{args.chain!r} has no price-page item list; pass --names with "
                "the stored menu names, one per line"
            )
            return 1
        names = [name for name, _category in scraper().fetch_menu_items()]
    client = ffn.FfnClient(cache_dir=Path(args.cache_dir) if args.cache_dir else None)
    pages = ffn.crawl(ffn.FFN_SLUGS[args.chain], client)
    proposals = ffn.match(names, pages)

    path = ffn.data_path(args.chain)
    previous = json.loads(path.read_text()) if path.exists() else None
    items = ffn.merge_reviewed(proposals, previous)
    written = ffn.write_proposals(args.chain, items, pages_crawled=len(pages))

    counts: dict[str, int] = {}
    for item in items:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    print(f"{args.chain}: {len(names)} menu items, {len(pages)} nutrition pages")
    for status, n in sorted(counts.items()):
        print(f"  {status:13} {n}")
    print(f"wrote {written}")
    print("Review the 'review' and 'ambiguous' rows; only 'accepted' rows are written.")
    return 0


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
    """Scrape one or all deal chains.

    Each chain is isolated: one chain raising does not stop the rest from
    running, and (with `--write-db`) each chain's outcome is logged to
    `parser_runs` regardless of whether it succeeded — roadmap step 3.2. The
    exit code is 1 if any chain failed, so a scheduled run (step 3.1) shows
    up red instead of silently skipping the rest of the batch.
    """
    from .db_writer import _slugify

    store = DealDataStore(Path(args.root).resolve())
    scrapers = iter_scrapers() if args.chain == "all" else [get_scraper(args.chain)]

    writer = None
    if args.write_db:
        from .db_writer import DBWriter
        writer = DBWriter()

    had_failure = False
    try:
        for scraper in scrapers:
            brand_slug = _slugify(scraper.chain_name)
            started_at = datetime.now(timezone.utc)
            try:
                result = scraper.scrape(store)
                print(
                    f"{result.chain_slug}: sources={result.source_count} "
                    f"deals={result.deal_count} normalized={result.normalized_path}"
                )
                if writer and result.deals:
                    write_result = writer.write_deals(result.chain_name, result.deals)
                    print(f"  -> db: {write_result}")
                if writer:
                    _record_run_safely(
                        writer,
                        brand_slug=brand_slug,
                        run_kind="deal_scrape",
                        parser_name=f"deal_scrape:{scraper.chain_slug}",
                        success=True,
                        count=result.deal_count,
                        started_at=started_at,
                    )
            except Exception as exc:
                had_failure = True
                print(f"ERROR {scraper.chain_slug}: {exc}")
                if writer:
                    writer = _reset_writer_after_failure(writer)
                    _record_run_safely(
                        writer,
                        brand_slug=brand_slug,
                        run_kind="deal_scrape",
                        parser_name=f"deal_scrape:{scraper.chain_slug}",
                        success=False,
                        count=0,
                        started_at=started_at,
                        error_message=str(exc),
                    )
    finally:
        if writer:
            writer.close()

    return 1 if had_failure else 0


#: A scraper with `retire_unlisted` retires items its page no longer lists only
#: when the page gave at least this many priced items.
RETIRE_MIN_PRICED = 20


def _menu_scraper_registry() -> tuple[dict[str, type], dict[str, str]]:
    """(cli-arg-name -> scraper class, cli-arg-name -> its PRICES_URL).

    One place to add a seventeenth chain.

    Paused (2026-12), deliberately absent so neither the weekly run nor
    check-freshness expects them — their modules are kept:
      - hardees (2026-12-26): fastfoodmenuprices.com has no Hardee's page
        of its own; hardees-prices/ redirects to the same combined page, and since
        its 2026-08-28 update that page lists Carl's Jr.'s menu (Famous Star,
        Western Bacon, Big Carl, Chicken Stars). Scraping it as Hardee's wrote
        Carl's Jr. prices onto Hardee's items they share (Monster Biscuit
        $9.09). Hardee's keeps its older prices until it has its own source.

    Not added (2026-12-20): Church's Chicken. Its fastfoodmenuprices.com page
    was last modified 2023-10-27 (every page used here was 2026-08-28) and
    lists a $0.99 chicken sandwich. Prices are stamped with the scrape time,
    so three-year-old prices would read as current and top the rankings.

    Shared by `menu --write-db` (tags new price rows as they're written) and `backfill-price-provenance` (tags
    the rows written before that existed) so the two mappings cannot drift
    apart — roadmap step 1.4.
    """
    from .scrapers.franchises.menu_scrapers import (
        arbys_menu,
        burger_king_menu,
        carls_jr_menu,
        chick_fil_a_menu,
        daves_hot_chicken_menu,
        del_taco_menu,
        dominos_menu,
        el_pollo_loco_menu,
        jack_in_the_box_menu,
        kfc_menu,
        mcdonalds_menu,
        panda_express_menu,
        panera_menu,
        popeyes_menu,
        raising_canes_menu,
        sonic_menu,
        subway_menu,
        taco_bell_menu,
        wendys_menu,
        whataburger_menu,
        wingstop_menu,
        zaxbys_menu,
    )

    scrapers: dict[str, type] = {
        "arbys": arbys_menu.ArbysMenuScraper,
        "mcdonalds": mcdonalds_menu.McDonaldsMenuScraper,
        "burger_king": burger_king_menu.BurgerKingMenuScraper,
        "wendys": wendys_menu.WendysMenuScraper,
        "jack_in_the_box": jack_in_the_box_menu.JackInTheBoxMenuScraper,
        "whataburger": whataburger_menu.WhataburgerMenuScraper,
        "sonic": sonic_menu.SonicMenuScraper,
        "carls_jr": carls_jr_menu.CarlsJrMenuScraper,
        "dominos": dominos_menu.DominosMenuScraper,
        "chick_fil_a": chick_fil_a_menu.ChickFilAMenuScraper,
        "taco_bell": taco_bell_menu.TacoBellMenuScraper,
        "popeyes": popeyes_menu.PopeyesMenuScraper,
        "kfc": kfc_menu.KFCMenuScraper,
        "panera": panera_menu.PaneraMenuScraper,
        "panda_express": panda_express_menu.PandaExpressMenuScraper,
        "raising_canes": raising_canes_menu.RaisingCanesMenuScraper,
        "wingstop": wingstop_menu.WingstopMenuScraper,
        "del_taco": del_taco_menu.DelTacoMenuScraper,
        "el_pollo_loco": el_pollo_loco_menu.ElPolloLocoMenuScraper,
        "zaxbys": zaxbys_menu.ZaxbysMenuScraper,
        "subway": subway_menu.SubwayMenuScraper,
        # A reviewed price list, not a scraped page; its PRICES_URL is the file.
        "daves_hot_chicken": daves_hot_chicken_menu.DavesHotChickenMenuScraper,
    }
    price_sources: dict[str, str] = {
        "arbys": arbys_menu.PRICES_URL,
        "mcdonalds": mcdonalds_menu.PRICES_URL,
        "burger_king": burger_king_menu.PRICES_URL,
        "wendys": wendys_menu.PRICES_URL,
        "jack_in_the_box": jack_in_the_box_menu.PRICES_URL,
        "whataburger": whataburger_menu.PRICES_URL,
        "sonic": sonic_menu.PRICES_URL,
        "carls_jr": carls_jr_menu.PRICES_URL,
        "dominos": dominos_menu.PRICES_URL,
        "chick_fil_a": chick_fil_a_menu.PRICES_URL,
        "taco_bell": taco_bell_menu.PRICES_URL,
        "popeyes": popeyes_menu.PRICES_URL,
        "kfc": kfc_menu.PRICES_URL,
        "panera": panera_menu.PRICES_URL,
        "panda_express": panda_express_menu.PRICES_URL,
        "raising_canes": raising_canes_menu.PRICES_URL,
        "wingstop": wingstop_menu.PRICES_URL,
        "del_taco": del_taco_menu.PRICES_URL,
        "el_pollo_loco": el_pollo_loco_menu.PRICES_URL,
        "zaxbys": zaxbys_menu.PRICES_URL,
        "subway": subway_menu.PRICES_URL,
        "daves_hot_chicken": daves_hot_chicken_menu.PRICES_URL,
    }
    return scrapers, price_sources


def run_menu(args: argparse.Namespace) -> int:
    """Scrape one or all menu chains.

    Same per-chain isolation and `parser_runs` logging as `run_scrape` —
    roadmap step 3.2. One chain's USDA lookup or site change failing does not
    stop the rest of the batch, and the exit code reflects whether anything
    failed.
    """
    from .db_writer import _slugify
    from .scrapers.franchises.menu_scrapers.ffmp import updated_on
    from .usda_client import USDAClient

    menu_scrapers, price_sources = _menu_scraper_registry()
    chains = list(menu_scrapers.keys()) if args.chain == "all" else [args.chain]

    try:
        usda = USDAClient()
    except RuntimeError as exc:
        print(f"ERROR: {exc}")
        return 1

    writer = None
    if args.write_db:
        from .db_writer import DBWriter
        writer = DBWriter()

    had_failure = False
    try:
        for chain in chains:
            brand_slug = _slugify(menu_scrapers[chain].chain_name)
            started_at = datetime.now(timezone.utc)
            try:
                scraper = menu_scrapers[chain]()
                print(f"Scraping {scraper.chain_name} menu...")
                items = scraper.scrape(usda)
                enriched = sum(1 for i in items if i.calories is not None)
                priced = sum(1 for i in items if i.price is not None)
                print(f"  {len(items)} items, {enriched} with nutrition, {priced} with price")
                if not priced:
                    # A page that answers but yields nothing is a block or a
                    # redesign, not a chain with no menu: fail the run.
                    raise RuntimeError("no items with a price (blocked, or the price page changed)")

                if writer:
                    source_url = getattr(scraper, "price_source_url", None) or price_sources.get(chain)
                    write_result = writer.write_menu_items(
                        scraper.chain_name,
                        items,
                        price_source_url=source_url,
                        price_source_name=getattr(scraper, "price_source_name", None),
                        # The source's own "Updated on" date, so unchanged
                        # prices keep their date instead of looking new.
                        observed_at=getattr(scraper, "observed_at", None) or updated_on(source_url),
                    )
                    print(f"  -> db: {write_result}")
                    if getattr(scraper, "retire_unlisted", False):
                        # Only after a full page: a short read must not retire
                        # the rest of the menu.
                        if priced < RETIRE_MIN_PRICED:
                            raise RuntimeError(
                                f"only {priced} priced items; not retiring unlisted items"
                            )
                        retired = writer.retire_unlisted(scraper.chain_name, [i.name for i in items])
                        print(f"  retired {len(retired)} items no longer listed: {retired}")
                if writer:
                    _record_run_safely(
                        writer,
                        brand_slug=brand_slug,
                        run_kind="menu_scrape",
                        parser_name=f"menu_scrape:{chain}",
                        success=True,
                        count=len(items),
                        started_at=started_at,
                    )
            except Exception as exc:
                had_failure = True
                print(f"ERROR {chain}: {exc}")
                if writer:
                    writer = _reset_writer_after_failure(writer)
                    _record_run_safely(
                        writer,
                        brand_slug=brand_slug,
                        run_kind="menu_scrape",
                        parser_name=f"menu_scrape:{chain}",
                        success=False,
                        count=0,
                        started_at=started_at,
                        error_message=str(exc),
                    )
    finally:
        if writer:
            writer.close()

    return 1 if had_failure else 0


def run_backfill_price_provenance_cmd(args: argparse.Namespace) -> int:
    """Tag price observations written before step 1.4 existed.

    Dry run unless `--apply`. Purely additive — sets two columns that are
    NULL today to a value derived from a scraper module constant that
    already existed, so there is nothing here to undo via a restore point.
    """
    from .db_writer import DBWriter, _slugify

    scrapers, price_sources = _menu_scraper_registry()
    by_brand_slug = {
        _slugify(cls.chain_name): price_sources[key]
        for key, cls in scrapers.items()
    }

    writer = DBWriter()
    total_pending = 0
    total_tagged = 0
    try:
        with writer.con.cursor() as cur:
            for brand_slug, source_url in sorted(by_brand_slug.items()):
                cur.execute(
                    """
                    SELECT COUNT(*) AS n
                    FROM menu_item_price_observations p
                    JOIN menu_items mi ON mi.id = p.menu_item_id
                    JOIN brands b ON b.id = mi.brand_id
                    WHERE b.slug = %s AND p.price_source_url IS NULL
                    """,
                    (brand_slug,),
                )
                pending = cur.fetchone()["n"]
                if pending == 0:
                    continue
                total_pending += pending
                print(f"{brand_slug:20} {pending:5} rows -> {source_url}")

                if args.apply:
                    cur.execute(
                        """
                        UPDATE menu_item_price_observations p
                        SET price_source_name = %s,
                            price_source_url = %s
                        FROM menu_items mi
                        JOIN brands b ON b.id = mi.brand_id
                        WHERE p.menu_item_id = mi.id
                          AND b.slug = %s
                          AND p.price_source_url IS NULL
                        """,
                        ("fastfoodmenuprices.com", source_url, brand_slug),
                    )
                    total_tagged += cur.rowcount

        if args.apply:
            writer.con.commit()
            print(f"\nAPPLIED: tagged {total_tagged} rows.")
        else:
            print(
                f"\nDRY RUN — {total_pending} rows would be tagged. "
                "Re-run with --apply to commit."
            )
    finally:
        writer.close()

    return 0


# Sources whose upstream page is known to carry nothing to parse. They still
# run every day (a source can come back), and still show up in the report,
# but "two zero runs in a row" is their expected state, not news — so they
# don't turn the scheduled job red. Each was re-checked live before being
# listed; a red run should mean something *new* broke.
#   burger_king, whataburger — JS app shells, no deal content in the HTML
#   carl_s_jr, hardee_s      — rewards pages, loyalty copy only, no prices
#   sonic_drive_in           — "Featured Deals" section removed in a redesign
#   jack_in_the_box          — the third-party deals page now redirects to a
#                              parked domain's homepage (2026-12-20)
# (architecture.md, "check-freshness audit", has the 2026-08-14 evidence.)
_KNOWN_EMPTY_DEAL_SOURCES = {
    "burger_king",
    "carl_s_jr",
    "hardee_s",
    "jack_in_the_box",
    "sonic_drive_in",
    "whataburger",
}

# Nutrition sources the weekly scrape-menu workflow actually re-fetches.
# Every other entry in NUTRITION_SOURCES is a hand-checked static list
# (estimated tier) or a one-off PDF read — re-running them changes nothing,
# so their silence is not a signal. Wingstop, Del Taco and El Pollo Loco are
# static too, but run weekly so items their menu scrapes add get linked.
# Keep in step with scrape-menu.yml.
_SCHEDULED_NUTRITION_SOURCES = {
    "mcdonalds", "taco_bell", "jack_in_the_box", "wingstop", "del_taco", "el_pollo_loco",
    "raising_cane_s", "zaxbys", "daves_hot_chicken", "carl_s_jr", "subway",
}


def _expected_sources() -> dict[str, set[str]]:
    """Every source the scheduled pipeline runs, by run kind.

    The reference set for the SILENT check: a source that has never once
    written a `parser_runs` row is a source the scheduled pipeline has never
    successfully (or unsuccessfully) reached, which is worse than one that
    ran and failed — a failure at least leaves a record.
    """
    from .db_writer import _slugify
    from .nutrition import NUTRITION_SOURCES
    from .prices import dti

    menu_scrapers, _ = _menu_scraper_registry()
    return {
        "deal_scrape": {_slugify(s.chain_name) for s in iter_scrapers()},
        "menu_scrape": {_slugify(cls.chain_name) for cls in menu_scrapers.values()},
        "nutrition_scrape": {
            _slugify(cls.chain_name)
            for key, cls in NUTRITION_SOURCES.items()
            if key in _SCHEDULED_NUTRITION_SOURCES
        },
        # Chains with reviewed Drive Thru Index matches (scrape-menu.yml).
        "price_scrape": {
            slug for slug in dti.CHAINS
            if any(r.get("status") == "accepted" for r in dti.load_matches(slug))
        },
    }


# How long a source can go without a recorded run before its silence is the
# story, rather than its last result. Weekly cadences (menu, nutrition) get a
# two-day grace window past a week; daily (deals) gets twelve hours past a day.
_EXPECTED_CADENCE = {
    "deal_scrape": timedelta(days=1, hours=12),
    "menu_scrape": timedelta(days=9),
    "nutrition_scrape": timedelta(days=9),
    "price_scrape": timedelta(days=9),
}


def run_check_freshness_cmd(_: argparse.Namespace) -> int:
    """Flag ingestion sources that are broken or have gone quiet (step 3.3).

    Two read-only checks against `parser_runs`:

      BROKEN — the source's latest run failed, or its last two runs both
      parsed zero records. One zero can be a chain genuinely running no
      promotions right now; two in a row, the roadmap's own bar, is not.

      SILENT — a source `foodeals.cli` knows how to run has no `parser_runs`
      row at all, or its latest run is older than that source's expected
      cadence (see `_EXPECTED_CADENCE`).

    Exit code 1 if anything is flagged. There is no Slack/email hook here —
    a scheduled workflow (step 3.1) going red is the alert, via GitHub's own
    failure notifications. See the roadmap writeup for why that is the
    chosen channel rather than a new integration.
    """
    from .db_writer import DBWriter

    writer = DBWriter()
    try:
        with writer.con.cursor() as cur:
            cur.execute(
                """
                SELECT brand_slug, run_kind, success, parsed_deal_count, started_at
                FROM (
                    SELECT brand_slug, run_kind, success, parsed_deal_count, started_at,
                           ROW_NUMBER() OVER (
                               PARTITION BY brand_slug, run_kind
                               ORDER BY started_at DESC
                           ) AS rn
                    FROM parser_runs
                    WHERE brand_slug IS NOT NULL AND run_kind IS NOT NULL
                ) recent
                WHERE rn <= 2
                ORDER BY brand_slug, run_kind, started_at DESC
                """
            )
            rows = cur.fetchall()
    finally:
        writer.close()

    by_source: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        by_source.setdefault((row["brand_slug"], row["run_kind"]), []).append(row)

    now = datetime.now(timezone.utc)
    broken: list[str] = []
    silent: list[str] = []
    dormant: list[str] = []

    for run_kind, expected_slugs in _expected_sources().items():
        for brand_slug in sorted(expected_slugs):
            runs = by_source.get((brand_slug, run_kind), [])
            label = f"{run_kind}:{brand_slug}"

            if not runs:
                silent.append(f"{label} — no run ever recorded")
                continue

            latest = runs[0]
            age = now - latest["started_at"]
            if age > _EXPECTED_CADENCE[run_kind]:
                silent.append(
                    f"{label} — last run {age.days}d ago, expected within "
                    f"{_EXPECTED_CADENCE[run_kind].days}d"
                )
                continue

            if not latest["success"]:
                broken.append(f"{label} — latest run failed")
            elif (
                latest["parsed_deal_count"] == 0
                and len(runs) >= 2
                and runs[1]["parsed_deal_count"] == 0
            ):
                line = f"{label} — last two runs both parsed zero"
                if run_kind == "deal_scrape" and brand_slug in _KNOWN_EMPTY_DEAL_SOURCES:
                    dormant.append(line + " (known empty source)")
                else:
                    broken.append(line)

    print("=" * 72)
    print("INGESTION FRESHNESS — read-only, nothing is written")
    print("=" * 72)
    if broken:
        print(f"\nBROKEN ({len(broken)}):")
        for line in broken:
            print(f"  {line}")
    if silent:
        print(f"\nSILENT ({len(silent)}):")
        for line in silent:
            print(f"  {line}")
    if dormant:
        print(f"\nDORMANT ({len(dormant)}) — expected, not failing the run:")
        for line in dormant:
            print(f"  {line}")
    if not broken and not silent:
        print("\nEverything within cadence and none unexpectedly flat at zero. Clean.")

    return 1 if (broken or silent) else 0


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


def _promo_menu(cur, brand_slug: str):
    """A brand's active menu: name, latest regular price, from the database."""
    from .promos.brandeating import MenuEntry

    cur.execute(
        """
        SELECT b.name AS brand_name, mi.name,
               (SELECT p.price_amount FROM menu_item_price_observations p
                 WHERE p.menu_item_id = mi.id AND p.price_kind = 'base_menu'
                 ORDER BY p.observed_at DESC, p.id DESC LIMIT 1) AS price
          FROM menu_items mi JOIN brands b ON b.id = mi.brand_id
         WHERE b.slug = %s AND mi.is_active
         ORDER BY mi.name
        """,
        (brand_slug,),
    )
    rows = cur.fetchall()
    brand_name = rows[0]["brand_name"] if rows else None
    return brand_name, {r["name"]: MenuEntry(r["name"], float(r["price"]) if r["price"] is not None else None)
                        for r in rows}


def run_promo_propose_cmd(args: argparse.Namespace) -> int:
    """Fetch the page, ask a free model per chain, check every deal by rule,
    and write the review file, keeping earlier approved/rejected decisions.
    Writes nothing to the database."""
    import os
    import time as _time

    import psycopg2
    import psycopg2.extras
    import requests

    from .promos import brandeating as be

    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("OPENROUTER_API_KEY is not set")
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        raise SystemExit("DATABASE_URL is not set")

    if args.html:
        html = Path(args.html).read_text(encoding="utf-8")
    else:
        res = requests.get(be.PAGE_URL, timeout=30, headers={"User-Agent": "Mozilla/5.0 (compatible; Eatry/1.0)"})
        res.raise_for_status()
        html = res.text
    sections = be.extract_sections(html)
    slugs = list(be.SECTIONS) if args.chain == "all" else [args.chain]
    old = be.load_review_file()
    today = be.today_iso()

    entries: list[dict] = []
    failed: list[str] = []
    con = psycopg2.connect(database_url, cursor_factory=psycopg2.extras.RealDictCursor)
    con.set_session(readonly=True)
    session = requests.Session()
    try:
        with con.cursor() as cur:
            for slug in slugs:
                section = be.brand_section(sections, slug)
                brand_name, menu = _promo_menu(cur, slug)
                if not section or not menu:
                    print(f"{slug}: {'no section on the page' if not section else 'no menu'}; skipped")
                    continue
                try:
                    raw, model = be.call_model(brand_name, section, list(menu.values()),
                                               api_key=api_key, session=session)
                except RuntimeError as exc:
                    print(f"{slug}: FAILED {exc}")
                    failed.append(slug)
                    continue
                found = [e for d in raw if isinstance(d, dict)
                         for e in be.check_deal(d, brand_slug=slug, brand_name=brand_name,
                                                section=section, menu=menu, today=today)]
                counts: dict[str, int] = {}
                for e in found:
                    counts[e["status"]] = counts.get(e["status"], 0) + 1
                print(f"{slug}: {len(raw)} deals from {model} -> {counts}")
                entries.extend(found)
                _time.sleep(1.5)
    finally:
        con.close()

    if args.chain != "all" and old:
        # One chain re-read: keep every other chain's entries as they were.
        entries = [e for e in old.get("deals", []) if e["brand_slug"] != args.chain] + entries
    elif failed and old:
        # A chain whose model call failed keeps last run's entries, rather
        # than losing its approvals until the next run.
        entries += [e for e in old.get("deals", []) if e["brand_slug"] in failed]
    merged = be.merge_decisions(entries, old)
    be.write_review_file({
        "source_url": be.PAGE_URL,
        "page_updated": be.page_updated(html),
        "proposed_on": today,
        "how_to_review": (
            "Set \"status\" to \"approved\" or \"rejected\" on \"proposed\" entries "
            "(optionally add \"review_note\"). Only approved entries are written, by promo-apply; "
            "decisions are kept while the page lists the same deal."
        ),
        "deals": merged,
    })
    waiting = sum(1 for e in merged if e["status"] == "proposed")
    print(f"wrote {be.REVIEW_FILE.name}: {len(merged)} entries, {waiting} waiting for review")
    return 1 if failed and len(failed) == len(slugs) else 0


def run_promo_apply_cmd(args: argparse.Namespace) -> int:
    """Approved, unexpired entries -> deals, per chain. Expires only this
    source's earlier deals. Does nothing at all until something is approved."""
    from .promos import brandeating as be

    data = be.load_review_file()
    today = be.today_iso()
    approved = be.approved_entries(data, today)
    if not approved:
        print("promo-apply: nothing approved; no changes")
        return 0
    by_brand: dict[str, list[dict]] = {}
    for entry in approved:
        by_brand.setdefault(entry["brand_slug"], []).append(entry)
    names = {e["brand_slug"]: e["brand_name"] for e in data.get("deals", [])}

    writer = None
    if args.write_db:
        from .db_writer import DBWriter
        writer = DBWriter()
    try:
        for slug in be.SECTIONS:
            entries = by_brand.get(slug, [])
            if slug not in names:
                continue
            records = []
            ids = writer.active_menu_item_ids(slug) if writer else None
            for entry in entries:
                record = be.to_deal_record(entry, page_date=data.get("page_updated"))
                if ids is not None:
                    missing = [i["item_name_text"] for i in record.deal_items if i["item_name_text"] not in ids]
                    if missing:
                        print(f"  {slug}: skipped {record.title!r}: no longer on the menu: {missing}")
                        continue
                    for item in record.deal_items:
                        item["menu_item_id"] = ids[item["item_name_text"]]
                records.append(record)
            print(f"{slug}: {len(records)} approved deals" + ("" if writer else " (dry run)"))
            for record in records:
                print(f"    {record.title} - ${record.headline_price_amount:.2f}")
            if writer:
                result = writer.write_deals(names[slug], records, expire_source_like=be.SOURCE_URL_LIKE)
                print(f"  -> db: {result}")
    finally:
        if writer:
            writer.close()
    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
