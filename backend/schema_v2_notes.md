# FoodDeals Schema v2 Notes

This note captures what exists today and why `schema_v2_deals.sql` is shaped the way it is.

## Current nutrition schema

The current nutrition model is spread across three places:

1. [backend/schema.sql](/Users/aadit/Downloads/foodeals/backend/schema.sql)
   - `nutrition` is a single row per `menu_item_id`
   - fields today: `serving_size_g`, `calories`, `protein_g`, `carbs_g`, `fat_g`, `fiber_g`, `sugar_g`, `sodium_mg`

2. [scrapers/foodeals/models.py](/Users/aadit/Downloads/foodeals/scrapers/foodeals/models.py)
   - `MenuItem` directly carries `calories`, `protein_g`, `carbs_g`, `fat_g`, `serving_size_g`, and `price`

3. [scrapers/foodeals/nutritionix.py](/Users/aadit/Downloads/foodeals/scrapers/foodeals/nutritionix.py)
   - USDA enrichment returns `calories`, `protein_g`, `carbs_g`, `fat_g`, `serving_size_g`
   - the important caveat is that USDA fast-food values may be stored `per 100g`, not `per serving`

## What the current schema does well

- It already captures the core macro fields we need.
- It is simple enough for quick enrichment from menu scrapers.
- It supports the current `calories per dollar` and `protein per dollar` views.

## What the current schema is missing

For the product we described, the current schema is too thin in a few important ways:

- `restaurants` mixes brand-level identity with what should really become store locations.
- `deals` has no title, summary, terms, source URL, freshness, confidence, or review state.
- There is no raw-source table between scraping and parsing.
- There is no clean way to map a deal to one or more menu items.
- There is no place to store deal item roles such as `eligible_item`, `discounted_item`, or `included_item`.
- There is no store-level deal applicability table for `participating locations`.
- Nutrition has no `serving_basis`, provenance, or confidence field.
- There is no first-class tagging layer for search and filters.
- There is no smart-search alias table for things like `burger -> cheeseburger / whopper`.
- There is no structured condition table for things like `app only`, `one time use`, `equal or lesser value`, or `minimum purchase`.

## Design goals for v2

The new schema aims to support:

- raw scraper snapshots in the database
- parser runs and parser provenance
- brand-level catalog plus store-level location data
- menu-item nutrition with provenance and serving basis
- deal friction fields like `app_required`, `new_user_only`, and `min_purchase`
- explicit discounted items plus condition rows for BOGO, add-one-for-$1, meal deals, and free-item offers
- store-level availability confidence
- tags for filtering and smart search
- derived deal metrics such as:
  - effective price
  - discount amount
  - discount percent
  - price per calorie
  - price per protein gram
  - protein per 100 calories

## Biggest conceptual change

The most important change is this split:

- `brands` = McDonald's, Wendy's, Burger King
- `brand_locations` = actual nearby stores shown on the map
- `menu_items` = brand-level food catalog
- `deals` = canonical offer records
- `deal_menu_items` = how a deal maps onto the food catalog

That separation is what makes map pins, nutrition-aware deal ranking, and `best nearby deal` search all fit together cleanly.
