# FoodDeals v2 Migration Plan

This plan moves us from the current flat schema in
[backend/schema.sql](/Users/aadit/Downloads/foodeals/backend/schema.sql)
to the richer deal schema in
[backend/schema_v2_deals.sql](/Users/aadit/Downloads/foodeals/backend/schema_v2_deals.sql).

## Goal

Preserve existing menu and nutrition data while upgrading deal storage so we can:

- keep raw scraper/parser provenance
- store structured deal items and conditions
- support future store-level availability and map pins
- rank by macros, price, and redemption friction

## Phase 1: Additive rollout

1. Apply [backend/schema_v2_deals.sql](/Users/aadit/Downloads/foodeals/backend/schema_v2_deals.sql) alongside the current schema.
2. Do not delete or rename any current tables yet.
3. Keep the current API reading old tables until dual-write is stable.

## Phase 2: Seed reference data

1. Insert `brands` from current `restaurants`.
2. Insert `platforms` from current `apps`.
3. Keep existing delivery app seeds and add `chain_app`, `chain_web`, and mapping platforms.

## Phase 3: Backfill menu catalog

Map current tables into the new catalog layer:

- `restaurants.name` -> `brands.name`
- `menu_items` -> v2 `menu_items`
  - `restaurant_id` resolves to `brand_id`
  - `name` becomes `name`
  - normalized name becomes `canonical_key`
  - `category`, `description`, `image_url` move over directly
- `nutrition` -> `menu_item_nutrition`
  - `serving_size_g`, `calories`, `protein_g`, `carbs_g`, `fat_g`, `fiber_g`, `sugar_g`, `sodium_mg`
  - set `nutrition_source_name = 'legacy_backfill'`
  - set `serving_basis = 'unknown'`
- `item_prices` -> `menu_item_price_observations`
  - each old row becomes one observation
  - set `price_kind = 'delivery_menu'`
  - preserve `app_id` by mapping old `apps.id` to new `platforms.id`

## Phase 4: Backfill deals

Backfill old `deals` into the new `deals` table with reduced fidelity:

- `restaurant_id` -> `brand_id`
- `menu_item_id` -> `menu_items.id`
- `deal_type`, `discount_value`, `promo_code`, `min_order`, `starts_at`, `expires_at`
- set:
  - `status = 'active'` if not expired, else `expired`
  - `review_state = 'pending'`
  - `confidence = 'medium'`
  - `source_name = 'legacy_backfill'`
  - `source_url = NULL`
  - `raw_attributes = {"backfilled_from":"legacy_deals"}`

For old rows we cannot reconstruct:

- detailed condition rows
- structured discounted items vs eligible items
- raw source provenance
- parser confidence

Those missing fields should stay null or defaulted.

## Phase 5: Dual-write scrapers

After backfill, switch the scraper writer to the new schema:

1. Menu scrapers write to:
   - `brands`
   - `menu_items`
   - `menu_item_nutrition`
   - `menu_item_price_observations`
2. Deal scrapers write to:
   - `source_definitions`
   - `deals`
   - `deal_menu_items`
   - `deal_conditions`
   - `deal_tags`

Current implementation status:

- [scrapers/foodeals/db_writer.py](/Users/aadit/Downloads/foodeals/scrapers/foodeals/db_writer.py) now targets the v2 tables.
- McDonald's parser now emits structured `deal_items` and `conditions`.

## Phase 6: Read-path migration

Update backend read paths in this order:

1. Add new deal endpoints or views that read `v_active_deal_metrics` and `v_location_deal_cards`.
2. Update search to query:
   - `deals.search_document`
   - `menu_items.search_document`
   - `search_aliases`
3. Once the new read paths are stable, retire old `restaurants`, `item_prices`, `nutrition`, and `deals` usage.

## Phase 7: Final cleanup

Only after the new write path and read path are both stable:

1. freeze old-table writes
2. archive old tables
3. remove old schema dependencies from the backend

## Practical rollout recommendation

For this project, I would do the cutover in this order:

1. Apply v2 schema
2. Run McDonald's menu scraper into v2
3. Run McDonald's deal scraper into v2
4. Validate `deal_menu_items` and `deal_conditions`
5. Build one backend query against v2
6. Expand chain by chain after McDonald's looks good

