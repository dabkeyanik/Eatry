"""
db_writer.py — writes scraped DealRecords into the Foodeals PostgreSQL database.

Loads DATABASE_URL from backend/.env (same connection the API uses).

What it writes per DealRecord:
  - restaurants   : get-or-created by chain name
  - menu_items    : upserted by (restaurant_id, title)
  - item_prices   : upserted against every known app if a price is parseable
  - deals         : delete-then-reinsert per chain so stale promos don't linger

What it does NOT write (requires Nutritionix integration):
  - nutrition     : calories, protein, carbs, fat
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

from .models import DealRecord, MenuItem

# Load from backend/.env if DATABASE_URL isn't already in the environment
_BACKEND_ENV = Path(__file__).resolve().parents[2] / "backend" / ".env"
load_dotenv(_BACKEND_ENV, override=False)


@dataclass
class WriteResult:
    chain_name: str
    restaurants_inserted: int = 0
    menu_items_inserted: int = 0
    item_prices_upserted: int = 0
    deals_inserted: int = 0
    skipped_no_price: int = 0

    def __str__(self) -> str:
        return (
            f"restaurants={self.restaurants_inserted} "
            f"menu_items={self.menu_items_inserted} "
            f"item_prices={self.item_prices_upserted} "
            f"deals={self.deals_inserted} "
            f"skipped_no_price={self.skipped_no_price}"
        )


def _parse_price(price_text: str) -> float | None:
    """Extract the first dollar amount from text like '$3.99' or 'Starting at $4.79'."""
    match = re.search(r"\$(\d+(?:\.\d{1,2})?)", price_text)
    return float(match.group(1)) if match else None


def _infer_deal_type(deal: DealRecord) -> str:
    """Classify the deal type from its text."""
    text = (deal.offer_text + " " + deal.title).lower()
    if "bogo" in text or "buy one" in text:
        return "bogo"
    if "free deliver" in text:
        return "free_delivery"
    if "free" in text:
        return "free_item"
    if "% off" in text:
        return "percent_off"
    return "fixed_off"


class DBWriter:
    def __init__(self) -> None:
        database_url = os.environ.get("DATABASE_URL", "").strip()
        if not database_url:
            raise RuntimeError(
                f"DATABASE_URL not set. Add it to {_BACKEND_ENV} or set it as an environment variable."
            )
        self.con = psycopg2.connect(
            database_url,
            cursor_factory=psycopg2.extras.RealDictCursor,
        )

    def close(self) -> None:
        self.con.close()

    def __enter__(self) -> DBWriter:
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def write_deals(self, chain_name: str, deals: list[DealRecord]) -> WriteResult:
        """
        Write a batch of DealRecords for one chain into the database.

        Restaurants and menu_items are get-or-created (safe to re-run).
        item_prices are upserted (price updated on each run).
        deals are deleted then re-inserted so expired promos are removed automatically.
        """
        result = WriteResult(chain_name=chain_name)

        with self.con.cursor() as cur:
            # Cache all known delivery apps {app_name: app_id}
            cur.execute("SELECT id, name FROM apps ORDER BY name")
            apps: dict[str, int] = {row["name"]: row["id"] for row in cur.fetchall()}

            restaurant_id = self._get_or_create_restaurant(cur, chain_name, result)

            # Delete stale deals before reinserting fresh ones
            cur.execute("DELETE FROM deals WHERE restaurant_id = %s", (restaurant_id,))

            for deal in deals:
                item_id = self._upsert_menu_item(cur, restaurant_id, deal, result)
                self._upsert_item_prices(cur, item_id, apps, deal, result)
                self._insert_deal(cur, restaurant_id, item_id, apps, deal, result)

        self.con.commit()
        return result

    def write_menu_items(self, chain_name: str, items: list[MenuItem]) -> WriteResult:
        """
        Write a batch of MenuItem objects (with nutrition) into the database.

        Inserts/updates: restaurants, menu_items, nutrition.
        Does NOT touch item_prices — use the deals scraper for pricing.
        """
        result = WriteResult(chain_name=chain_name)

        with self.con.cursor() as cur:
            cur.execute("SELECT id, name FROM apps ORDER BY name")
            apps: dict[str, int] = {row["name"]: row["id"] for row in cur.fetchall()}

            restaurant_id = self._get_or_create_restaurant(cur, chain_name, result)

            for item in items:
                item_id = self._upsert_menu_item_from_menu(cur, restaurant_id, item, result)
                if item.calories is not None:
                    self._upsert_nutrition(cur, item_id, item)
                if item.price is not None:
                    self._upsert_item_prices(cur, item_id, apps, item, result)

        self.con.commit()
        return result

    def _upsert_menu_item_from_menu(
        self, cur, restaurant_id: int, item: MenuItem, result: WriteResult
    ) -> int:
        cur.execute("""
            INSERT INTO menu_items (restaurant_id, name, category)
            VALUES (%s, %s, %s)
            ON CONFLICT (restaurant_id, name) DO UPDATE
                SET category = EXCLUDED.category
        """, (restaurant_id, item.name, item.category or None))
        if cur.rowcount:
            result.menu_items_inserted += 1

        cur.execute(
            "SELECT id FROM menu_items WHERE restaurant_id = %s AND name = %s",
            (restaurant_id, item.name),
        )
        return cur.fetchone()["id"]

    def _upsert_nutrition(self, cur, item_id: int, item: MenuItem) -> None:
        cur.execute("""
            INSERT INTO nutrition (menu_item_id, calories, protein_g, carbs_g, fat_g, serving_size_g)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (menu_item_id) DO UPDATE
                SET calories      = EXCLUDED.calories,
                    protein_g     = EXCLUDED.protein_g,
                    carbs_g       = EXCLUDED.carbs_g,
                    fat_g         = EXCLUDED.fat_g,
                    serving_size_g = EXCLUDED.serving_size_g,
                    last_updated  = NOW()
        """, (item_id, item.calories, item.protein_g, item.carbs_g, item.fat_g, item.serving_size_g))

    # ── private helpers ───────────────────────────────────────────────────────

    def _get_or_create_restaurant(self, cur, name: str, result: WriteResult) -> int:
        cur.execute("SELECT id FROM restaurants WHERE name = %s", (name,))
        row = cur.fetchone()
        if row:
            return row["id"]
        cur.execute(
            "INSERT INTO restaurants (name, cuisine_type) VALUES (%s, %s) RETURNING id",
            (name, "Fast Food"),
        )
        result.restaurants_inserted += 1
        return cur.fetchone()["id"]

    def _upsert_menu_item(self, cur, restaurant_id: int, deal: DealRecord, result: WriteResult) -> int:
        cur.execute("""
            INSERT INTO menu_items (restaurant_id, name, description)
            VALUES (%s, %s, %s)
            ON CONFLICT (restaurant_id, name) DO NOTHING
        """, (restaurant_id, deal.title, deal.summary or None))
        if cur.rowcount:
            result.menu_items_inserted += 1

        cur.execute(
            "SELECT id FROM menu_items WHERE restaurant_id = %s AND name = %s",
            (restaurant_id, deal.title),
        )
        return cur.fetchone()["id"]

    def _upsert_item_prices(
        self,
        cur,
        item_id: int,
        apps: dict[str, int],
        deal_or_item,
        result: WriteResult,
    ) -> None:
        # Accept either a DealRecord (has price_text) or a MenuItem (has price)
        if hasattr(deal_or_item, "price_text"):
            price = _parse_price(deal_or_item.price_text)
        else:
            price = deal_or_item.price

        if price is None:
            result.skipped_no_price += 1
            return
        for app_id in apps.values():
            cur.execute("""
                INSERT INTO item_prices (menu_item_id, app_id, price)
                VALUES (%s, %s, %s)
                ON CONFLICT (menu_item_id, app_id)
                DO UPDATE SET price = EXCLUDED.price, last_updated = NOW()
            """, (item_id, app_id, price))
            result.item_prices_upserted += 1

    def _insert_deal(
        self,
        cur,
        restaurant_id: int,
        item_id: int,
        apps: dict[str, int],
        deal: DealRecord,
        result: WriteResult,
    ) -> None:
        # Associate with the first known app; NULL if no apps are seeded yet
        app_id = next(iter(apps.values()), None)
        cur.execute("""
            INSERT INTO deals (restaurant_id, menu_item_id, app_id, deal_type, starts_at, expires_at)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            restaurant_id,
            item_id,
            app_id,
            _infer_deal_type(deal),
            deal.start_at,
            deal.end_at,
        ))
        result.deals_inserted += 1
