-- =============================================================================
-- Foodeals Database Schema (PostgreSQL / Supabase)
-- =============================================================================
--
-- SECTIONS
--   1.  Extensions & shared utilities
--   2.  Brands & platforms          — chains and ordering platforms we track
--   3.  Data sourcing               — crawl sources, raw HTML, parser runs
--   4.  Taxonomy                    — tags and search aliases
--   5.  Locations                   — store locations, hours, platform listings
--   6.  Menu                        — items, nutrition, price observations
--   7.  Deals                       — scraped promotions and their conditions
--   8.  Deal evaluation             — pre-computed protein/$ and calorie/$ rankings
--   9.  Social                      — user profiles, friends, saves, activity feed
--  10.  Indexes
--  11.  Triggers
--  12.  Views
--  13.  Seed data
-- =============================================================================


-- =============================================================================
-- 1. Extensions & shared utilities
-- =============================================================================
-- pgcrypto   — gen_random_uuid(), used for social table PKs
-- pg_trgm    — trigram indexes for fast fuzzy search on aliases / usernames
-- postgis    — geography type + spatial index for nearby-restaurant queries

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS postgis;

-- Reusable trigger function: bumps updated_at to NOW() on every UPDATE.
-- Applied to most mutable tables via triggers in section 11.
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;


-- =============================================================================
-- 2. Brands & platforms
-- =============================================================================
-- brands    — the fast-food chains we track (McDonald's, BK, Wendy's, …)
-- platforms — ordering surfaces (chain app, chain web, DoorDash, Uber Eats, …)

CREATE TABLE IF NOT EXISTS brands (
    id                  BIGSERIAL PRIMARY KEY,
    slug                TEXT NOT NULL UNIQUE,         -- e.g. "mcdonald_s"
    name                TEXT NOT NULL UNIQUE,         -- e.g. "McDonald's"
    category            TEXT NOT NULL DEFAULT 'fast_food',
    website_url         TEXT,
    ios_app_url         TEXT,
    android_app_url     TEXT,
    logo_url            TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS platforms (
    id                  BIGSERIAL PRIMARY KEY,
    slug                TEXT NOT NULL UNIQUE,
    name                TEXT NOT NULL UNIQUE,
    -- chain_app / chain_web = the brand's own ordering surface
    -- delivery_marketplace  = DoorDash, Uber Eats, etc.
    -- mapping               = Apple Maps, Google Maps, Waze
    platform_kind       TEXT NOT NULL,
    website_url         TEXT,
    deep_link_template  TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (platform_kind IN (
        'chain_app', 'chain_web', 'delivery_marketplace', 'in_store', 'mapping'
    ))
);


-- =============================================================================
-- 3. Data sourcing
-- =============================================================================
-- source_definitions   — per-brand crawl targets (URL, method, cadence)
-- raw_source_documents — one row per crawl; stores raw HTML body
-- parser_runs          — LLM-extraction audit log (success/failure, deal count)

CREATE TABLE IF NOT EXISTS source_definitions (
    id                      BIGSERIAL PRIMARY KEY,
    brand_id                BIGINT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    source_name             TEXT NOT NULL,
    source_kind             TEXT NOT NULL,
    source_url              TEXT NOT NULL,
    notes                   TEXT,
    parser_name             TEXT,
    parser_version          TEXT,
    fetch_method            TEXT NOT NULL DEFAULT 'http',
    crawl_frequency_minutes INTEGER,
    is_active               BOOLEAN NOT NULL DEFAULT TRUE,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (brand_id, source_name),
    CHECK (source_kind IN (
        'offers_page', 'rewards_page', 'location_page', 'menu_page', 'api', 'manual'
    )),
    CHECK (fetch_method IN ('http', 'browser', 'manual'))
);

CREATE TABLE IF NOT EXISTS raw_source_documents (
    id                      BIGSERIAL PRIMARY KEY,
    brand_id                BIGINT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    source_definition_id    BIGINT NOT NULL REFERENCES source_definitions(id) ON DELETE CASCADE,
    crawl_id                TEXT NOT NULL,
    fetched_at              TIMESTAMPTZ NOT NULL,
    final_url               TEXT NOT NULL,
    http_status             INTEGER,
    content_type            TEXT,
    fetch_method            TEXT NOT NULL DEFAULT 'http',
    raw_storage_path        TEXT,
    body_text               TEXT NOT NULL,
    body_sha256             TEXT,
    metadata                JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (fetch_method IN ('http', 'browser', 'manual'))
);

-- `raw_source_document_id` is nullable and stays NULL on every row written
-- today: the FK assumes a raw-HTML-per-crawl pipeline nothing here
-- implements (same dead-FK call as `source_document_id` on price
-- observations, migration `20260804000007`). `brand_slug`/`run_kind`
-- (migration `20260804000009`, Phase 3.2) are what queries actually key off.
CREATE TABLE IF NOT EXISTS parser_runs (
    id                      BIGSERIAL PRIMARY KEY,
    raw_source_document_id  BIGINT REFERENCES raw_source_documents(id) ON DELETE CASCADE,
    brand_slug              TEXT,
    run_kind                TEXT,
    parser_name             TEXT NOT NULL,
    parser_version          TEXT,
    success                 BOOLEAN NOT NULL DEFAULT TRUE,
    error_message           TEXT,
    parsed_deal_count       INTEGER NOT NULL DEFAULT 0,
    started_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at            TIMESTAMPTZ,
    CHECK (run_kind IS NULL OR run_kind IN ('deal_scrape', 'menu_scrape', 'nutrition_scrape', 'price_scrape'))
);

CREATE INDEX IF NOT EXISTS idx_parser_runs_brand_kind_started
    ON parser_runs (brand_slug, run_kind, started_at DESC);


-- =============================================================================
-- 4. Taxonomy
-- =============================================================================
-- tags           — filterable/searchable labels (food_type, deal_attribute, …)
-- search_aliases — synonym map so "nuggets" → "chicken nuggets", etc.

CREATE TABLE IF NOT EXISTS tags (
    id                  BIGSERIAL PRIMARY KEY,
    slug                TEXT NOT NULL UNIQUE,
    label               TEXT NOT NULL,
    tag_group           TEXT NOT NULL,
    description         TEXT,
    is_filterable       BOOLEAN NOT NULL DEFAULT TRUE,
    is_searchable       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (tag_group IN (
        'food_type', 'protein_source', 'meal_time', 'dietary',
        'deal_attribute', 'store_attribute', 'ranking'
    ))
);

CREATE TABLE IF NOT EXISTS search_aliases (
    id                  BIGSERIAL PRIMARY KEY,
    phrase              TEXT NOT NULL UNIQUE,
    canonical_phrase    TEXT NOT NULL,
    alias_kind          TEXT NOT NULL,
    tag_id              BIGINT REFERENCES tags(id) ON DELETE SET NULL,
    notes               TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (alias_kind IN ('synonym', 'spelling', 'query_expansion', 'menu_vocab'))
);


-- =============================================================================
-- 5. Locations
-- =============================================================================
-- brand_locations            — individual store addresses + lat/lng (PostGIS)
-- location_hours             — per-store operating hours by day & hour type
-- location_platform_listings — store's presence on DoorDash / Uber Eats, etc.
-- location_tags              — store-level attribute flags

CREATE TABLE IF NOT EXISTS brand_locations (
    id                      BIGSERIAL PRIMARY KEY,
    brand_id                BIGINT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    external_location_id    TEXT,
    store_name              TEXT,
    address_line_1          TEXT NOT NULL,
    address_line_2          TEXT,
    city                    TEXT NOT NULL,
    state_code              TEXT,
    postal_code             TEXT,
    country_code            TEXT NOT NULL DEFAULT 'US',
    phone                   TEXT,
    timezone_name           TEXT,
    latitude                DOUBLE PRECISION NOT NULL,
    longitude               DOUBLE PRECISION NOT NULL,
    -- geo is auto-computed from lat/lng and used by PostGIS nearby queries
    geo                     GEOGRAPHY(POINT, 4326)
                                GENERATED ALWAYS AS (
                                    ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::GEOGRAPHY
                                ) STORED,
    supports_drive_thru     BOOLEAN,
    supports_pickup         BOOLEAN,
    supports_delivery       BOOLEAN,
    supports_dine_in        BOOLEAN,
    location_status         TEXT NOT NULL DEFAULT 'active',
    last_verified_at        TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (brand_id, external_location_id),
    CHECK (location_status IN ('active', 'temporarily_closed', 'permanently_closed', 'unknown'))
);

CREATE TABLE IF NOT EXISTS location_hours (
    id                  BIGSERIAL PRIMARY KEY,
    location_id         BIGINT NOT NULL REFERENCES brand_locations(id) ON DELETE CASCADE,
    day_of_week         SMALLINT NOT NULL,   -- 0=Sunday … 6=Saturday
    opens_at_local      TIME,
    closes_at_local     TIME,
    is_closed           BOOLEAN NOT NULL DEFAULT FALSE,
    is_overnight        BOOLEAN NOT NULL DEFAULT FALSE,
    hour_type           TEXT NOT NULL DEFAULT 'standard',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (location_id, day_of_week, hour_type),
    CHECK (day_of_week BETWEEN 0 AND 6),
    CHECK (hour_type IN ('standard', 'breakfast', 'late_night', 'holiday'))
);

CREATE TABLE IF NOT EXISTS location_platform_listings (
    id                      BIGSERIAL PRIMARY KEY,
    location_id             BIGINT NOT NULL REFERENCES brand_locations(id) ON DELETE CASCADE,
    platform_id             BIGINT NOT NULL REFERENCES platforms(id) ON DELETE CASCADE,
    external_id             TEXT,
    listing_url             TEXT,
    delivery_fee_amount     NUMERIC(10, 2),
    min_order_amount        NUMERIC(10, 2),
    last_seen_at            TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (location_id, platform_id)
);

CREATE TABLE IF NOT EXISTS location_tags (
    location_id         BIGINT NOT NULL REFERENCES brand_locations(id) ON DELETE CASCADE,
    tag_id              BIGINT NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (location_id, tag_id)
);


-- =============================================================================
-- 6. Menu
-- =============================================================================
-- menu_items                   — canonical item per brand (e.g. "Big Mac" @ McDonald's)
-- menu_item_aliases            — alternate names used for deal-text matching
-- menu_item_nutrition          — USDA-sourced macros (one row per item)
-- menu_item_price_observations — price history; multiple rows per item (by date/platform)

CREATE TABLE IF NOT EXISTS menu_items (
    id                          BIGSERIAL PRIMARY KEY,
    brand_id                    BIGINT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    canonical_key               TEXT NOT NULL,
    slug                        TEXT,
    name                        TEXT NOT NULL,
    description                 TEXT,
    category                    TEXT,
    subcategory                 TEXT,
    item_kind                   TEXT NOT NULL DEFAULT 'unknown',
    is_food                     BOOLEAN NOT NULL DEFAULT TRUE,
    is_beverage                 BOOLEAN NOT NULL DEFAULT FALSE,
    protein_ranking_eligible    BOOLEAN NOT NULL DEFAULT TRUE,
    -- 'manual' means a human ruled on the four columns above and the menu
    -- scraper must not overwrite them. The classifier reads item names and has
    -- no rule that finds the head noun, so it splits identical products:
    -- "Avocado Ranch Sauce" is a condiment, "Spicy Ranch" beside it was food.
    classification_source       TEXT NOT NULL DEFAULT 'classifier',
    serving_size_text           TEXT,
    is_active                   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (brand_id, canonical_key),
    CHECK (item_kind IN (
        'entree', 'side', 'dessert', 'beverage', 'shake', 'sauce',
        'combo', 'breakfast', 'snack', 'unknown'
    )),
    CHECK (classification_source IN ('classifier', 'manual'))
);

CREATE TABLE IF NOT EXISTS menu_item_aliases (
    id                  BIGSERIAL PRIMARY KEY,
    brand_id            BIGINT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    menu_item_id        BIGINT NOT NULL REFERENCES menu_items(id) ON DELETE CASCADE,
    alias_text          TEXT NOT NULL,
    normalized_alias    TEXT NOT NULL,
    alias_type          TEXT NOT NULL DEFAULT 'manual',
    confidence          TEXT NOT NULL DEFAULT 'confirmed',
    notes               TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (brand_id, normalized_alias, menu_item_id),
    CHECK (alias_type IN ('manual', 'exact', 'fuzzy', 'representative', 'parser_hint')),
    CHECK (confidence IN ('low', 'medium', 'high', 'confirmed'))
);

CREATE TABLE IF NOT EXISTS menu_item_nutrition (
    id                      BIGSERIAL PRIMARY KEY,
    menu_item_id            BIGINT NOT NULL UNIQUE REFERENCES menu_items(id) ON DELETE CASCADE,
    nutrition_source_name   TEXT,
    nutrition_source_url    TEXT,
    serving_basis           TEXT NOT NULL DEFAULT 'unknown',
    serving_size_g          NUMERIC(10, 2),
    serving_size_text       TEXT,
    calories                NUMERIC(10, 2),
    protein_g               NUMERIC(10, 2),
    carbs_g                 NUMERIC(10, 2),
    fat_g                   NUMERIC(10, 2),
    fiber_g                 NUMERIC(10, 2),
    sugar_g                 NUMERIC(10, 2),
    sodium_mg               NUMERIC(10, 2),
    cholesterol_mg          NUMERIC(10, 2),
    saturated_fat_g         NUMERIC(10, 2),
    trans_fat_g             NUMERIC(10, 2),
    nutrition_confidence    TEXT NOT NULL DEFAULT 'medium',
    raw_payload             JSONB NOT NULL DEFAULT '{}'::JSONB,
    last_verified_at        TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (serving_basis IN ('per_item', 'per_serving', 'per_100g', 'unknown')),
    -- 'estimated' is a third-party-sourced figure (not the chain's own
    -- disclosure) — see scrapers/foodeals/nutrition/base.py and wendys.py.
    -- get_top_items admits it alongside 'confirmed', labeled on the card.
    CHECK (nutrition_confidence IN ('low', 'medium', 'high', 'confirmed', 'estimated'))
);

CREATE TABLE IF NOT EXISTS menu_item_price_observations (
    id                      BIGSERIAL PRIMARY KEY,
    menu_item_id            BIGINT NOT NULL REFERENCES menu_items(id) ON DELETE CASCADE,
    location_id             BIGINT REFERENCES brand_locations(id) ON DELETE CASCADE,
    platform_id             BIGINT REFERENCES platforms(id) ON DELETE CASCADE,
    -- base_menu = standard in-store price; others reflect platform-specific pricing
    price_kind              TEXT NOT NULL DEFAULT 'base_menu',
    price_amount            NUMERIC(10, 2) NOT NULL,
    currency_code           TEXT NOT NULL DEFAULT 'USD',
    observed_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- `source_document_id` is unused: nothing in the pipeline writes
    -- `raw_source_documents` rows for any table, price included, so the FK is
    -- always NULL. `price_source_name`/`price_source_url` are the inline
    -- alternative that actually gets populated, mirroring
    -- `menu_item_nutrition.nutrition_source_name/url` (roadmap step 1.4).
    source_document_id      BIGINT REFERENCES raw_source_documents(id) ON DELETE SET NULL,
    price_source_name       TEXT,
    price_source_url        TEXT,
    is_estimated            BOOLEAN NOT NULL DEFAULT FALSE,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (price_kind IN (
        'base_menu', 'app_menu', 'delivery_menu', 'pickup_menu', 'combo_reference'
    ))
);


-- Store prices read from walk-in page photos: see
-- supabase/migrations/20261223000001_photo_prices.sql (price_submissions,
-- photo_reads, submit_prices, get_store_prices, get_price_accuracy).


-- =============================================================================
-- 7. Deals
-- =============================================================================
-- deals                    — scraped promotional offers, one row per canonical deal
-- deal_menu_items          — items that compose a deal (what you get / what you buy)
-- deal_conditions          — structured constraints (min spend, day restrictions, etc.)
-- deal_tags                — many-to-many tag labels on deals
-- deal_location_availability — per-store participation status

CREATE TABLE IF NOT EXISTS deals (
    id                                      BIGSERIAL PRIMARY KEY,
    brand_id                                BIGINT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    source_document_id                      BIGINT REFERENCES raw_source_documents(id) ON DELETE SET NULL,
    canonical_key                           TEXT UNIQUE,
    title                                   TEXT,
    short_title                             TEXT,
    summary                                 TEXT,
    offer_text                              TEXT,
    terms                                   TEXT,
    source_name                             TEXT,
    source_url                              TEXT,
    deal_type                               TEXT NOT NULL,
    store_scope                             TEXT NOT NULL DEFAULT 'national',
    status                                  TEXT NOT NULL DEFAULT 'active',
    review_state                            TEXT NOT NULL DEFAULT 'pending',
    confidence                              TEXT NOT NULL DEFAULT 'medium',
    parser_confidence_score                 NUMERIC(5, 4),
    location_participation_confidence       NUMERIC(5, 4),
    price_text                              TEXT,
    headline_value_text                     TEXT,
    headline_price_amount                   NUMERIC(10, 2),
    effective_price_amount                  NUMERIC(10, 2),
    discount_amount                         NUMERIC(10, 2),
    discount_percent                        NUMERIC(6, 2),
    requires_app                            BOOLEAN NOT NULL DEFAULT FALSE,
    requires_loyalty                        BOOLEAN NOT NULL DEFAULT FALSE,
    requires_new_user                       BOOLEAN NOT NULL DEFAULT FALSE,
    requires_promo_code                     BOOLEAN NOT NULL DEFAULT FALSE,
    requires_delivery                       BOOLEAN NOT NULL DEFAULT FALSE,
    requires_pickup                         BOOLEAN NOT NULL DEFAULT FALSE,
    requires_dine_in                        BOOLEAN NOT NULL DEFAULT FALSE,
    excludes_delivery                       BOOLEAN NOT NULL DEFAULT FALSE,
    one_time_use                            BOOLEAN NOT NULL DEFAULT FALSE,
    equal_or_lesser_value                   BOOLEAN NOT NULL DEFAULT FALSE,
    limited_time                            BOOLEAN NOT NULL DEFAULT FALSE,
    meal_deal                               BOOLEAN NOT NULL DEFAULT FALSE,
    min_purchase_amount                     NUMERIC(10, 2),
    min_order_amount                        NUMERIC(10, 2),
    minimum_quantity                        INTEGER,
    reward_points_required                  INTEGER,
    start_at                                TIMESTAMPTZ,
    end_at                                  TIMESTAMPTZ,
    first_seen_at                           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at                            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    freshness_checked_at                    TIMESTAMPTZ,
    review_notes                            TEXT,
    raw_attributes                          JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_at                              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at                              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS deal_menu_items (
    id                      BIGSERIAL PRIMARY KEY,
    deal_id                 BIGINT NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    menu_item_id            BIGINT REFERENCES menu_items(id) ON DELETE SET NULL,
    item_name_text          TEXT NOT NULL,
    -- item_role distinguishes what the user buys vs. what they get free/discounted
    item_role               TEXT NOT NULL,
    quantity                NUMERIC(10, 2) NOT NULL DEFAULT 1,
    size_text               TEXT,
    selection_group         TEXT,
    discount_kind           TEXT,
    benefit_price_amount    NUMERIC(10, 2),
    benefit_text            TEXT,
    match_confidence        TEXT NOT NULL DEFAULT 'medium',
    notes                   TEXT,
    -- resolution columns added post-launch via ALTER TABLE (kept here for reference)
    resolved_via_alias_id   BIGINT REFERENCES menu_item_aliases(id) ON DELETE SET NULL,
    resolution_method       TEXT,
    resolution_score        NUMERIC(5, 4),
    resolution_notes        TEXT,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (item_role IN (
        'primary_item', 'included_item', 'bonus_item', 'bundle_item',
        'required_purchase_item', 'choice_item', 'eligible_item', 'discounted_item'
    )),
    CHECK (discount_kind IS NULL OR discount_kind IN (
        'free', 'fixed_price', 'percent_off', 'bundle_price', 'fixed_discount'
    )),
    CHECK (match_confidence IN ('low', 'medium', 'high', 'confirmed'))
);

ALTER TABLE deal_menu_items
    ADD COLUMN IF NOT EXISTS resolved_via_alias_id BIGINT REFERENCES menu_item_aliases(id) ON DELETE SET NULL;
ALTER TABLE deal_menu_items
    ADD COLUMN IF NOT EXISTS resolution_method TEXT;
ALTER TABLE deal_menu_items
    ADD COLUMN IF NOT EXISTS resolution_score NUMERIC(5, 4);
ALTER TABLE deal_menu_items
    ADD COLUMN IF NOT EXISTS resolution_notes TEXT;

CREATE TABLE IF NOT EXISTS deal_conditions (
    id                  BIGSERIAL PRIMARY KEY,
    deal_id             BIGINT NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    condition_group     TEXT NOT NULL,
    condition_type      TEXT NOT NULL,
    operator_text       TEXT,
    value_text          TEXT,
    value_numeric       NUMERIC(12, 4),
    unit                TEXT,
    display_text        TEXT NOT NULL,
    raw_text            TEXT,
    sort_order          INTEGER NOT NULL DEFAULT 0,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS deal_tags (
    deal_id             BIGINT NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    tag_id              BIGINT NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (deal_id, tag_id)
);

CREATE TABLE IF NOT EXISTS deal_location_availability (
    id                              BIGSERIAL PRIMARY KEY,
    deal_id                         BIGINT NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    location_id                     BIGINT NOT NULL REFERENCES brand_locations(id) ON DELETE CASCADE,
    availability_status             TEXT NOT NULL DEFAULT 'unknown',
    availability_confidence         NUMERIC(5, 4),
    applies_all_day                 BOOLEAN NOT NULL DEFAULT TRUE,
    valid_days_of_week              SMALLINT[],
    valid_start_time_local          TIME,
    valid_end_time_local            TIME,
    last_checked_at                 TIMESTAMPTZ,
    notes                           TEXT,
    created_at                      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at                      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (deal_id, location_id),
    CHECK (availability_status IN ('active', 'inactive', 'unknown'))
);


-- =============================================================================
-- 8. Deal evaluation
-- =============================================================================
-- deal_evaluated_options       — pre-computed best options per deal with
--                                protein/$, calories/$, protein/calorie metrics
--                                and best_* flags for quick ranking queries
-- deal_evaluated_option_items  — line-item breakdown of each evaluated option

CREATE TABLE IF NOT EXISTS deal_evaluated_options (
    id                                  BIGSERIAL PRIMARY KEY,
    deal_id                             BIGINT NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    option_key                          TEXT NOT NULL,
    option_label                        TEXT NOT NULL,
    evaluation_method                   TEXT NOT NULL,
    pricing_basis                       TEXT NOT NULL DEFAULT 'deal_components_only',
    nutrition_basis                     TEXT NOT NULL DEFAULT 'resolved_components_only',
    estimated_out_of_pocket_amount      NUMERIC(10, 2),
    regular_menu_total_amount           NUMERIC(10, 2),
    estimated_savings_amount            NUMERIC(10, 2),
    total_calories                      NUMERIC(10, 2),
    total_protein_g                     NUMERIC(10, 2),
    protein_per_dollar                  NUMERIC(12, 6),
    protein_per_calorie                 NUMERIC(12, 6),
    calories_per_dollar                 NUMERIC(12, 6),
    value_score                         NUMERIC(12, 6),
    confidence_score                    NUMERIC(5, 4),
    completeness_score                  NUMERIC(5, 4),
    price_component_count               INTEGER NOT NULL DEFAULT 0,
    resolved_price_component_count      INTEGER NOT NULL DEFAULT 0,
    nutrition_component_count           INTEGER NOT NULL DEFAULT 0,
    resolved_nutrition_component_count  INTEGER NOT NULL DEFAULT 0,
    is_best_value                       BOOLEAN NOT NULL DEFAULT FALSE,
    is_best_protein_per_dollar          BOOLEAN NOT NULL DEFAULT FALSE,
    is_best_protein_per_calorie         BOOLEAN NOT NULL DEFAULT FALSE,
    notes                               TEXT,
    raw_payload                         JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_at                          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at                          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (deal_id, option_key)
);

CREATE TABLE IF NOT EXISTS deal_evaluated_option_items (
    id                          BIGSERIAL PRIMARY KEY,
    deal_evaluated_option_id    BIGINT NOT NULL REFERENCES deal_evaluated_options(id) ON DELETE CASCADE,
    deal_menu_item_id           BIGINT REFERENCES deal_menu_items(id) ON DELETE SET NULL,
    menu_item_id                BIGINT REFERENCES menu_items(id) ON DELETE SET NULL,
    item_name_text              TEXT NOT NULL,
    item_role                   TEXT NOT NULL,
    quantity                    NUMERIC(10, 2) NOT NULL DEFAULT 1,
    unit_price_amount           NUMERIC(10, 2),
    total_price_amount          NUMERIC(10, 2),
    calories                    NUMERIC(10, 2),
    protein_g                   NUMERIC(10, 2),
    contributes_to_price        BOOLEAN NOT NULL DEFAULT TRUE,
    contributes_to_nutrition    BOOLEAN NOT NULL DEFAULT TRUE,
    notes                       TEXT,
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- =============================================================================
-- 9. Social
-- =============================================================================
-- All social tables use UUID PKs tied to Supabase Auth (auth.users.id).
-- Row Level Security (RLS) is enabled on every table so users only see
-- their own data or data from accepted friends.
--
-- Tables:
--   profiles      — public user profile (display name, username, avatar)
--   friendships   — friend requests and accepted connections
--   saved_deals   — deals a user has bookmarked
--   feed_events   — activity log powering the friends feed
--
-- Auto-profile: create_profile_for_new_user() fires after auth.users INSERT
-- so every signup immediately has a profile row.
-- =============================================================================

-- ── profiles ─────────────────────────────────────────────────────────────────
-- One row per Supabase Auth user. user_id is the same UUID as auth.users.id.
-- username must be unique and URL-safe (lowercase alphanumeric + underscores).

CREATE TABLE IF NOT EXISTS profiles (
    user_id             UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    username            TEXT NOT NULL UNIQUE,
    display_name        TEXT NOT NULL DEFAULT '',
    avatar_url          TEXT,
    bio                 TEXT,
    -- Onboarding preferences (set during profile setup, editable later)
    food_preferences    TEXT[] NOT NULL DEFAULT '{}',  -- e.g. {burger,chicken,pizza}
    goal                TEXT,                          -- save_money | high_protein | lean_gains | big_portions | best_value
    share_claimed_meals BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (username ~ '^[a-z0-9_]{3,30}$')
);

ALTER TABLE profiles
    ADD COLUMN IF NOT EXISTS share_claimed_meals BOOLEAN NOT NULL DEFAULT TRUE;

ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;

-- Anyone logged in can read any profile (needed to look up friends by username)
DROP POLICY IF EXISTS profiles_select ON profiles;
CREATE POLICY profiles_select ON profiles
    FOR SELECT TO authenticated
    USING (TRUE);

-- Users can only insert / update / delete their own profile
DROP POLICY IF EXISTS profiles_insert ON profiles;
CREATE POLICY profiles_insert ON profiles
    FOR INSERT TO authenticated
    WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS profiles_update ON profiles;
CREATE POLICY profiles_update ON profiles
    FOR UPDATE TO authenticated
    USING (user_id = auth.uid());

DROP POLICY IF EXISTS profiles_delete ON profiles;
CREATE POLICY profiles_delete ON profiles
    FOR DELETE TO authenticated
    USING (user_id = auth.uid());


-- ── friendships ──────────────────────────────────────────────────────────────
-- A directed friend request: requester_id → addressee_id.
-- Once accepted both parties are considered friends.
-- status: pending → accepted (or declined / blocked).
-- Enforced unique pair so duplicate requests are rejected at DB level.

CREATE TABLE IF NOT EXISTS friendships (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    requester_id    UUID NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
    addressee_id    UUID NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
    status          TEXT NOT NULL DEFAULT 'pending',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- prevent duplicate pairs in either direction
    UNIQUE (requester_id, addressee_id),
    CHECK (requester_id <> addressee_id),
    CHECK (status IN ('pending', 'accepted', 'declined', 'blocked'))
);

ALTER TABLE friendships ENABLE ROW LEVEL SECURITY;

-- Users can see any friendship row they are a party to
DROP POLICY IF EXISTS friendships_select ON friendships;
CREATE POLICY friendships_select ON friendships
    FOR SELECT TO authenticated
    USING (requester_id = auth.uid() OR addressee_id = auth.uid());

-- Only the requester can create a friend request
DROP POLICY IF EXISTS friendships_insert ON friendships;
CREATE POLICY friendships_insert ON friendships
    FOR INSERT TO authenticated
    WITH CHECK (requester_id = auth.uid());

-- Only the addressee can accept/decline; either party can block or delete
DROP POLICY IF EXISTS friendships_update ON friendships;
CREATE POLICY friendships_update ON friendships
    FOR UPDATE TO authenticated
    USING (requester_id = auth.uid() OR addressee_id = auth.uid());

DROP POLICY IF EXISTS friendships_delete ON friendships;
CREATE POLICY friendships_delete ON friendships
    FOR DELETE TO authenticated
    USING (requester_id = auth.uid() OR addressee_id = auth.uid());


-- ── saved_deals ──────────────────────────────────────────────────────────────
-- A user bookmarks a deal. Writes to feed_events are handled by the app
-- (or a DB trigger — see below) when a deal is saved.

CREATE TABLE IF NOT EXISTS saved_deals (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
    deal_id     BIGINT NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    saved_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, deal_id)
);

ALTER TABLE saved_deals ENABLE ROW LEVEL SECURITY;

-- Users can only see, add, or remove their own saved deals.
-- Friends see saves via the feed_events table + v_friends_feed view.
DROP POLICY IF EXISTS saved_deals_select ON saved_deals;
CREATE POLICY saved_deals_select ON saved_deals
    FOR SELECT TO authenticated
    USING (user_id = auth.uid());

DROP POLICY IF EXISTS saved_deals_insert ON saved_deals;
CREATE POLICY saved_deals_insert ON saved_deals
    FOR INSERT TO authenticated
    WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS saved_deals_delete ON saved_deals;
CREATE POLICY saved_deals_delete ON saved_deals
    FOR DELETE TO authenticated
    USING (user_id = auth.uid());


-- ── claimed_deals ────────────────────────────────────────────────────────────
-- One row per claimed / eaten deal instance, optionally rated.
-- shared_with_friends snapshots the profile privacy setting at claim time.

CREATE TABLE IF NOT EXISTS claimed_deals (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
    deal_id             BIGINT NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    rating              SMALLINT,
    shared_with_friends BOOLEAN NOT NULL DEFAULT TRUE,
    claimed_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    archived_at         TIMESTAMPTZ,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (rating IS NULL OR rating BETWEEN 1 AND 5)
);

ALTER TABLE claimed_deals ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS claimed_deals_select ON claimed_deals;
CREATE POLICY claimed_deals_select ON claimed_deals
    FOR SELECT TO authenticated
    USING (user_id = auth.uid());

DROP POLICY IF EXISTS claimed_deals_insert ON claimed_deals;
CREATE POLICY claimed_deals_insert ON claimed_deals
    FOR INSERT TO authenticated
    WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS claimed_deals_update ON claimed_deals;
CREATE POLICY claimed_deals_update ON claimed_deals
    FOR UPDATE TO authenticated
    USING (user_id = auth.uid());

DROP POLICY IF EXISTS claimed_deals_delete ON claimed_deals;
CREATE POLICY claimed_deals_delete ON claimed_deals
    FOR DELETE TO authenticated
    USING (user_id = auth.uid());


-- ── archived_deals ───────────────────────────────────────────────────────────
-- User-specific hidden deals, typically for one-time offers that were claimed.

CREATE TABLE IF NOT EXISTS archived_deals (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
    deal_id     BIGINT NOT NULL REFERENCES deals(id) ON DELETE CASCADE,
    reason      TEXT NOT NULL DEFAULT 'manual',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, deal_id)
);

ALTER TABLE archived_deals ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS archived_deals_select ON archived_deals;
CREATE POLICY archived_deals_select ON archived_deals
    FOR SELECT TO authenticated
    USING (user_id = auth.uid());

DROP POLICY IF EXISTS archived_deals_insert ON archived_deals;
CREATE POLICY archived_deals_insert ON archived_deals
    FOR INSERT TO authenticated
    WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS archived_deals_delete ON archived_deals;
CREATE POLICY archived_deals_delete ON archived_deals
    FOR DELETE TO authenticated
    USING (user_id = auth.uid());


-- ── feed_events ───────────────────────────────────────────────────────────────
-- Append-only activity log. One row per action (saved a deal, shared a deal,
-- became friends). The v_friends_feed view filters this to self + accepted friends.
--
-- event_type values:
--   saved_deal     — actor saved deal_id
--   shared_deal    — actor shared deal_id (e.g. sent a deep link)
--   claimed_deal   — actor claimed / ate deal_id
--   ate_deal       — legacy alias kept for backward compatibility
--   became_friends — actor and target_user_id are now friends

CREATE TABLE IF NOT EXISTS feed_events (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id        UUID NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
    event_type      TEXT NOT NULL,
    deal_id         BIGINT REFERENCES deals(id) ON DELETE SET NULL,
    deal_rating     SMALLINT,
    target_user_id  UUID REFERENCES profiles(user_id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (event_type IN ('saved_deal', 'shared_deal', 'claimed_deal', 'ate_deal', 'became_friends')),
    CHECK (deal_rating IS NULL OR deal_rating BETWEEN 1 AND 5)
);

ALTER TABLE feed_events
    ADD COLUMN IF NOT EXISTS deal_rating SMALLINT;

-- Older databases may already have a stricter or differently named event_type
-- check constraint. Replace any event_type-related check so rerunning
-- schema.sql actually repairs the live table instead of leaving stale checks.
DO $$
DECLARE
    feed_event_check_name TEXT;
BEGIN
    FOR feed_event_check_name IN
        SELECT c.conname
        FROM pg_constraint c
        WHERE c.conrelid = 'public.feed_events'::regclass
          AND c.contype = 'c'
          AND pg_get_constraintdef(c.oid) ILIKE '%event_type%'
    LOOP
        EXECUTE format(
            'ALTER TABLE public.feed_events DROP CONSTRAINT IF EXISTS %I',
            feed_event_check_name
        );
    END LOOP;
END;
$$;

ALTER TABLE public.feed_events
    ADD CONSTRAINT feed_events_event_type_check
    CHECK (event_type IN (
        'saved_deal',
        'shared_deal',
        'claimed_deal',
        'ate_deal',
        'became_friends'
    )) NOT VALID;

ALTER TABLE feed_events ENABLE ROW LEVEL SECURITY;

-- Users see their own events plus events from accepted friends.
-- This uses a subquery to resolve the accepted-friends set at query time.
DROP POLICY IF EXISTS feed_events_select ON feed_events;
CREATE POLICY feed_events_select ON feed_events
    FOR SELECT TO authenticated
    USING (
        actor_id = auth.uid()
        OR actor_id IN (
            SELECT CASE
                WHEN f.requester_id = auth.uid() THEN f.addressee_id
                ELSE f.requester_id
            END
            FROM friendships f
            WHERE (f.requester_id = auth.uid() OR f.addressee_id = auth.uid())
              AND f.status = 'accepted'
        )
    );

-- Users can only insert events where they are the actor
DROP POLICY IF EXISTS feed_events_insert ON feed_events;
CREATE POLICY feed_events_insert ON feed_events
    FOR INSERT TO authenticated
    WITH CHECK (actor_id = auth.uid());


-- ── auto-create profile on signup ─────────────────────────────────────────────
-- Fires after a new row is inserted into auth.users (i.e. on every signup).
-- Generates a default username from the email prefix + first 6 chars of UUID.
-- The user can update their username and display_name later.

CREATE OR REPLACE FUNCTION create_profile_for_new_user()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO public.profiles (user_id, username, display_name)
    VALUES (
        NEW.id,
        LOWER(REGEXP_REPLACE(SPLIT_PART(NEW.email, '@', 1), '[^a-z0-9_]', '_', 'g'))
            || '_' || SUBSTRING(REPLACE(NEW.id::TEXT, '-', ''), 1, 6),
        COALESCE(
            NEW.raw_user_meta_data->>'full_name',
            NEW.raw_user_meta_data->>'name',
            SPLIT_PART(NEW.email, '@', 1)
        )
    )
    ON CONFLICT (user_id) DO NOTHING;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

DROP TRIGGER IF EXISTS trg_create_profile_on_signup ON auth.users;
CREATE TRIGGER trg_create_profile_on_signup
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION create_profile_for_new_user();

-- ── auto-emit feed event when a deal is saved ─────────────────────────────────
-- Fires after INSERT on saved_deals so the feed_events log stays in sync
-- without requiring the client to make a second API call.

CREATE OR REPLACE FUNCTION emit_saved_deal_event()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO public.feed_events (actor_id, event_type, deal_id)
    VALUES (NEW.user_id, 'saved_deal', NEW.deal_id);
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

DROP TRIGGER IF EXISTS trg_saved_deal_feed_event ON saved_deals;
CREATE TRIGGER trg_saved_deal_feed_event
    AFTER INSERT ON saved_deals
    FOR EACH ROW EXECUTE FUNCTION emit_saved_deal_event();

-- ── auto-emit feed event when a deal is claimed and shareable ───────────────

CREATE OR REPLACE FUNCTION emit_claimed_deal_event()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.shared_with_friends THEN
        INSERT INTO public.feed_events (actor_id, event_type, deal_id, deal_rating)
        VALUES (NEW.user_id, 'claimed_deal', NEW.deal_id, NEW.rating);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

DROP TRIGGER IF EXISTS trg_claimed_deal_feed_event ON claimed_deals;
CREATE TRIGGER trg_claimed_deal_feed_event
    AFTER INSERT ON claimed_deals
    FOR EACH ROW EXECUTE FUNCTION emit_claimed_deal_event();

-- ── auto-emit feed event when a friendship is accepted ────────────────────────

CREATE OR REPLACE FUNCTION emit_became_friends_event()
RETURNS TRIGGER AS $$
BEGIN
    -- Only fire when status transitions to 'accepted'
    IF NEW.status = 'accepted' AND OLD.status <> 'accepted' THEN
        INSERT INTO public.feed_events (actor_id, event_type, target_user_id)
        VALUES (NEW.requester_id, 'became_friends', NEW.addressee_id);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

DROP TRIGGER IF EXISTS trg_became_friends_feed_event ON friendships;
CREATE TRIGGER trg_became_friends_feed_event
    AFTER UPDATE ON friendships
    FOR EACH ROW EXECUTE FUNCTION emit_became_friends_event();


-- =============================================================================
-- 10. Indexes
-- =============================================================================

-- ── Deal & menu lookup ────────────────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_menu_items_brand_name
    ON menu_items (brand_id, name);

CREATE INDEX IF NOT EXISTS idx_menu_item_aliases_brand_alias
    ON menu_item_aliases (brand_id, normalized_alias);

CREATE INDEX IF NOT EXISTS idx_menu_item_price_observations_lookup
    ON menu_item_price_observations (menu_item_id, location_id, platform_id, observed_at DESC);

CREATE INDEX IF NOT EXISTS idx_deals_brand_status
    ON deals (brand_id, status, end_at);

CREATE INDEX IF NOT EXISTS idx_deal_conditions_deal_id
    ON deal_conditions (deal_id, condition_type);

CREATE INDEX IF NOT EXISTS idx_deal_menu_items_deal_id
    ON deal_menu_items (deal_id, item_role, selection_group);

CREATE INDEX IF NOT EXISTS idx_deal_evaluated_options_deal_id
    ON deal_evaluated_options (deal_id);

CREATE INDEX IF NOT EXISTS idx_deal_evaluated_options_best_flags
    ON deal_evaluated_options (
        is_best_value,
        is_best_protein_per_dollar,
        is_best_protein_per_calorie
    );

CREATE INDEX IF NOT EXISTS idx_brand_locations_geo
    ON brand_locations USING GIST (geo);

CREATE INDEX IF NOT EXISTS idx_raw_source_documents_brand_fetched_at
    ON raw_source_documents (brand_id, fetched_at DESC);

CREATE INDEX IF NOT EXISTS idx_search_aliases_phrase_trgm
    ON search_aliases USING GIN (phrase gin_trgm_ops);

-- ── Social ────────────────────────────────────────────────────────────────────

-- Fast username lookup (add-friend search)
CREATE INDEX IF NOT EXISTS idx_profiles_username_trgm
    ON profiles USING GIN (username gin_trgm_ops);

-- Pending friend requests for a user ("X wants to be your friend")
CREATE INDEX IF NOT EXISTS idx_friendships_addressee_status
    ON friendships (addressee_id, status);

-- All friendships for a user (both directions)
CREATE INDEX IF NOT EXISTS idx_friendships_requester
    ON friendships (requester_id);

-- User's saved deals list ordered by most-recently saved
CREATE INDEX IF NOT EXISTS idx_saved_deals_user
    ON saved_deals (user_id, saved_at DESC);

CREATE INDEX IF NOT EXISTS idx_claimed_deals_user
    ON claimed_deals (user_id, claimed_at DESC);

CREATE INDEX IF NOT EXISTS idx_archived_deals_user
    ON archived_deals (user_id, created_at DESC);

-- Feed query: events ordered by recency for a set of actor_ids
CREATE INDEX IF NOT EXISTS idx_feed_events_actor_time
    ON feed_events (actor_id, created_at DESC);

-- Global recency index for admin / analytics
CREATE INDEX IF NOT EXISTS idx_feed_events_created_at
    ON feed_events (created_at DESC);


-- =============================================================================
-- 11. Triggers
-- =============================================================================
-- updated_at bumps for mutable tables. Social table triggers are defined
-- inline in section 9 above.

DROP TRIGGER IF EXISTS trg_brands_updated_at ON brands;
CREATE TRIGGER trg_brands_updated_at
    BEFORE UPDATE ON brands FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_platforms_updated_at ON platforms;
CREATE TRIGGER trg_platforms_updated_at
    BEFORE UPDATE ON platforms FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_source_definitions_updated_at ON source_definitions;
CREATE TRIGGER trg_source_definitions_updated_at
    BEFORE UPDATE ON source_definitions FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_tags_updated_at ON tags;
CREATE TRIGGER trg_tags_updated_at
    BEFORE UPDATE ON tags FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_search_aliases_updated_at ON search_aliases;
CREATE TRIGGER trg_search_aliases_updated_at
    BEFORE UPDATE ON search_aliases FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_brand_locations_updated_at ON brand_locations;
CREATE TRIGGER trg_brand_locations_updated_at
    BEFORE UPDATE ON brand_locations FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_location_hours_updated_at ON location_hours;
CREATE TRIGGER trg_location_hours_updated_at
    BEFORE UPDATE ON location_hours FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_location_platform_listings_updated_at ON location_platform_listings;
CREATE TRIGGER trg_location_platform_listings_updated_at
    BEFORE UPDATE ON location_platform_listings FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_menu_items_updated_at ON menu_items;
CREATE TRIGGER trg_menu_items_updated_at
    BEFORE UPDATE ON menu_items FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_menu_item_aliases_updated_at ON menu_item_aliases;
CREATE TRIGGER trg_menu_item_aliases_updated_at
    BEFORE UPDATE ON menu_item_aliases FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_menu_item_nutrition_updated_at ON menu_item_nutrition;
CREATE TRIGGER trg_menu_item_nutrition_updated_at
    BEFORE UPDATE ON menu_item_nutrition FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_deals_updated_at ON deals;
CREATE TRIGGER trg_deals_updated_at
    BEFORE UPDATE ON deals FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_deal_location_availability_updated_at ON deal_location_availability;
CREATE TRIGGER trg_deal_location_availability_updated_at
    BEFORE UPDATE ON deal_location_availability FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_deal_evaluated_options_updated_at ON deal_evaluated_options;
CREATE TRIGGER trg_deal_evaluated_options_updated_at
    BEFORE UPDATE ON deal_evaluated_options FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_profiles_updated_at ON profiles;
CREATE TRIGGER trg_profiles_updated_at
    BEFORE UPDATE ON profiles FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_friendships_updated_at ON friendships;
CREATE TRIGGER trg_friendships_updated_at
    BEFORE UPDATE ON friendships FOR EACH ROW EXECUTE FUNCTION set_updated_at();

DROP TRIGGER IF EXISTS trg_claimed_deals_updated_at ON claimed_deals;
CREATE TRIGGER trg_claimed_deals_updated_at
    BEFORE UPDATE ON claimed_deals FOR EACH ROW EXECUTE FUNCTION set_updated_at();


-- =============================================================================
-- 12. Views
-- =============================================================================

-- v_active_deal_metrics — active deals with rolled-up nutrition from deal_menu_items
CREATE OR REPLACE VIEW v_active_deal_metrics
WITH (security_invoker=on) AS
WITH included_nutrition AS (
    SELECT
        dmi.deal_id,
        SUM(COALESCE(n.calories, 0) * dmi.quantity)
            FILTER (WHERE dmi.item_role IN (
                'primary_item', 'included_item', 'bonus_item', 'bundle_item', 'discounted_item'
            )) AS total_calories,
        SUM(COALESCE(n.protein_g, 0) * dmi.quantity)
            FILTER (WHERE dmi.item_role IN (
                'primary_item', 'included_item', 'bonus_item', 'bundle_item', 'discounted_item'
            )) AS total_protein_g,
        SUM(COALESCE(n.carbs_g, 0) * dmi.quantity)
            FILTER (WHERE dmi.item_role IN (
                'primary_item', 'included_item', 'bonus_item', 'bundle_item', 'discounted_item'
            )) AS total_carbs_g,
        SUM(COALESCE(n.fat_g, 0) * dmi.quantity)
            FILTER (WHERE dmi.item_role IN (
                'primary_item', 'included_item', 'bonus_item', 'bundle_item', 'discounted_item'
            )) AS total_fat_g
    FROM deal_menu_items dmi
    LEFT JOIN menu_item_nutrition n ON n.menu_item_id = dmi.menu_item_id
    GROUP BY dmi.deal_id
)
SELECT
    d.id                                        AS deal_id,
    b.id                                        AS brand_id,
    b.name                                      AS brand_name,
    d.title,
    d.summary,
    d.deal_type,
    d.store_scope,
    d.confidence,
    d.effective_price_amount,
    d.discount_amount,
    d.discount_percent,
    n.total_calories,
    n.total_protein_g,
    n.total_carbs_g,
    n.total_fat_g,
    CASE
        WHEN d.effective_price_amount > 0 AND COALESCE(n.total_calories, 0) > 0
            THEN ROUND(d.effective_price_amount / n.total_calories, 4)
    END                                         AS price_per_calorie,
    CASE
        WHEN d.effective_price_amount > 0 AND COALESCE(n.total_protein_g, 0) > 0
            THEN ROUND(d.effective_price_amount / n.total_protein_g, 4)
    END                                         AS price_per_protein_g,
    CASE
        WHEN COALESCE(n.total_calories, 0) > 0 AND COALESCE(n.total_protein_g, 0) > 0
            THEN ROUND((n.total_protein_g / n.total_calories) * 100.0, 4)
    END                                         AS protein_per_100_calories,
    d.requires_app,
    d.requires_loyalty,
    d.requires_new_user,
    d.requires_promo_code,
    d.min_purchase_amount,
    d.start_at,
    d.end_at,
    d.last_seen_at
FROM deals d
JOIN brands b ON b.id = d.brand_id
LEFT JOIN included_nutrition n ON n.deal_id = d.id
WHERE d.status = 'active'
  AND (d.end_at IS NULL OR d.end_at > NOW());


-- v_best_deal_rankings — evaluated options with brand info for ranking screens
CREATE OR REPLACE VIEW v_best_deal_rankings
WITH (security_invoker=on) AS
SELECT
    deo.id                            AS deal_option_id,
    deo.deal_id,
    d.brand_id,
    b.slug                            AS brand_slug,
    b.name                            AS brand_name,
    d.title                           AS deal_title,
    deo.option_label,
    deo.evaluation_method,
    deo.pricing_basis,
    deo.nutrition_basis,
    deo.estimated_out_of_pocket_amount,
    deo.regular_menu_total_amount,
    deo.estimated_savings_amount,
    deo.total_calories,
    deo.total_protein_g,
    deo.protein_per_dollar,
    deo.protein_per_calorie,
    deo.calories_per_dollar,
    deo.value_score,
    deo.confidence_score,
    deo.completeness_score,
    deo.is_best_value,
    deo.is_best_protein_per_dollar,
    deo.is_best_protein_per_calorie,
    d.requires_app,
    d.requires_loyalty,
    d.requires_new_user,
    d.one_time_use,
    d.min_purchase_amount,
    d.start_at,
    d.end_at,
    d.last_seen_at
FROM deal_evaluated_options deo
JOIN deals d ON d.id = deo.deal_id
JOIN brands b ON b.id = d.brand_id
WHERE d.status = 'active'
  AND (d.end_at IS NULL OR d.end_at > NOW());


-- v_friends_feed — activity feed for the current user and their accepted friends.
-- Uses security_invoker so auth.uid() resolves to the querying user.
-- Returns the 200 most recent events with deal context pre-joined.
CREATE OR REPLACE VIEW v_friends_feed
WITH (security_invoker=on) AS
SELECT
    fe.id                                       AS event_id,
    fe.actor_id,
    p.display_name                              AS actor_display_name,
    p.username                                  AS actor_username,
    p.avatar_url                                AS actor_avatar_url,
    fe.event_type,
    fe.deal_id,
    d.title                                     AS deal_title,
    d.deal_type,
    b.name                                      AS brand_name,
    b.slug                                      AS brand_slug,
    -- cheapest/best evaluated option for context
    deo.estimated_out_of_pocket_amount          AS deal_price,
    deo.protein_per_dollar,
    -- for became_friends events
    tp.username                                 AS target_username,
    tp.display_name                             AS target_display_name,
    fe.created_at,
    fe.deal_rating
FROM feed_events fe
JOIN profiles p  ON p.user_id  = fe.actor_id
LEFT JOIN deals d ON d.id      = fe.deal_id
LEFT JOIN brands b ON b.id     = d.brand_id
LEFT JOIN LATERAL (
    -- grab the best-ranked option for this deal for feed preview
    SELECT estimated_out_of_pocket_amount, protein_per_dollar
    FROM   deal_evaluated_options
    WHERE  deal_id = fe.deal_id
    ORDER  BY protein_per_dollar DESC NULLS LAST
    LIMIT  1
) deo ON TRUE
LEFT JOIN profiles tp ON tp.user_id = fe.target_user_id
WHERE
    -- own events
    fe.actor_id = auth.uid()
    OR
    -- accepted friends' events
    fe.actor_id IN (
        SELECT CASE
            WHEN f.requester_id = auth.uid() THEN f.addressee_id
            ELSE f.requester_id
        END
        FROM friendships f
        WHERE (f.requester_id = auth.uid() OR f.addressee_id = auth.uid())
          AND f.status = 'accepted'
    )
ORDER BY fe.created_at DESC
LIMIT 200;


-- =============================================================================
-- 13. Supabase RPC API
-- =============================================================================

-- These functions are the mobile API layer for a Supabase-only client.
-- They intentionally return JSON shaped like the former FastAPI /v2 payloads so
-- Flutter can move between backend strategies without rewriting screens.

DROP FUNCTION IF EXISTS get_top_items(TEXT, INTEGER, INTEGER, TEXT[], TEXT[], NUMERIC, DOUBLE PRECISION, DOUBLE PRECISION, INTEGER);
DROP FUNCTION IF EXISTS get_top_deals(TEXT, INTEGER, INTEGER, TEXT[], TEXT[], BOOLEAN);
DROP FUNCTION IF EXISTS get_deal_detail(BIGINT, TEXT);
DROP FUNCTION IF EXISTS get_nearby_restaurants(DOUBLE PRECISION, DOUBLE PRECISION, INTEGER, INTEGER, TEXT, TEXT[]);

-- get_top_items was never actually added here, despite every migration that
-- has touched it since (supabase/migrations/20260804000004_get_top_items.sql
-- onward) — added now rather than left missing, current as of
-- supabase/migrations/20260812000002_deal_adjusted_item_ranking.sql, which
-- has the full rationale for the deal-price merge below.
CREATE OR REPLACE FUNCTION get_top_items(
    p_metric TEXT DEFAULT 'protein_per_dollar',
    p_top_n INTEGER DEFAULT 10,
    p_offset INTEGER DEFAULT 0,
    p_brand_slugs TEXT[] DEFAULT NULL,
    p_item_kinds TEXT[] DEFAULT NULL,
    p_max_price NUMERIC DEFAULT NULL,
    p_latitude DOUBLE PRECISION DEFAULT NULL,
    p_longitude DOUBLE PRECISION DEFAULT NULL,
    p_radius_m INTEGER DEFAULT NULL
)
RETURNS SETOF JSONB
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = public, extensions
AS $$
WITH latest_price AS (
    -- One price per item: the most recent standard menu price. Platform
    -- prices (delivery, app) are a different question and are left out
    -- rather than averaged into this one.
    SELECT DISTINCT ON (p.menu_item_id)
           p.menu_item_id,
           p.price_amount,
           p.observed_at,
           p.is_estimated
    FROM menu_item_price_observations p
    WHERE p.price_kind = 'base_menu'
      AND p.price_amount > 0
    ORDER BY p.menu_item_id, p.observed_at DESC, p.id DESC
),
active_deal AS (
    -- The badge. One deal per item — the most recently starting active one,
    -- since an item carrying two promotions still gets one badge. Separate
    -- from deal_price_per_item below on purpose — see migration comment.
    SELECT DISTINCT ON (dmi.menu_item_id)
           dmi.menu_item_id,
           d.id    AS deal_id,
           d.title AS deal_title,
           d.deal_type,
           d.requires_app,
           d.requires_loyalty
    FROM deal_menu_items dmi
    JOIN deals d ON d.id = dmi.deal_id
    WHERE dmi.menu_item_id IS NOT NULL
      AND d.status = 'active'
      AND (d.end_at IS NULL OR d.end_at > NOW())
    ORDER BY dmi.menu_item_id, d.start_at DESC NULLS LAST, d.id DESC
),
deal_price_per_item AS (
    -- The cheapest qualifying single-item deal price per item, if any. See
    -- 20260812000002_deal_adjusted_item_ranking.sql for exactly what
    -- "qualifying" excludes and why.
    SELECT DISTINCT ON (deoi.menu_item_id)
           deoi.menu_item_id,
           deo.estimated_out_of_pocket_amount AS deal_price,
           d.id                                AS deal_id,
           d.title                             AS deal_title
    FROM deal_evaluated_options deo
    JOIN deal_evaluated_option_items deoi
        ON deoi.deal_evaluated_option_id = deo.id
       AND deoi.item_role = 'discounted_item'
       AND deoi.contributes_to_price
    JOIN deals d ON d.id = deo.deal_id
    WHERE d.status = 'active'
      AND (d.end_at IS NULL OR d.end_at > NOW())
      AND d.review_state = 'auto_approved'
      AND deo.evaluation_method <> 'basket_optimization'
      AND deo.price_component_count = 1
      AND deoi.menu_item_id IS NOT NULL
      AND deo.estimated_out_of_pocket_amount > 0
    ORDER BY deoi.menu_item_id, deo.estimated_out_of_pocket_amount ASC, deo.id
),
origin AS (
    -- Empty when either coordinate is missing — every join/filter below that
    -- depends on it degrades to "not requested" rather than "no results" in
    -- that case, via the LEFT JOIN and the WHERE clause's first disjunct.
    SELECT ST_SetSRID(ST_MakePoint(p_longitude, p_latitude), 4326)::GEOGRAPHY AS geo
    WHERE p_latitude IS NOT NULL AND p_longitude IS NOT NULL
),
nearby_brand AS (
    -- Nearest active location per brand, within radius. Same clamp
    -- (250 m..20 km, default 4 km) and `location_status = 'active'` filter
    -- as `get_nearby_restaurants` — but no `active_brand_deals` join.
    SELECT DISTINCT ON (bl.brand_id)
        bl.brand_id,
        ST_Distance(bl.geo, origin.geo) AS distance_m,
        COALESCE(NULLIF(bl.store_name, ''), b.name) AS location_name,
        CONCAT_WS(', ',
            NULLIF(bl.address_line_1, ''),
            NULLIF(bl.city, ''),
            NULLIF(bl.state_code, ''),
            NULLIF(bl.postal_code, '')
        ) AS location_address
    FROM brand_locations bl
    JOIN brands b ON b.id = bl.brand_id
    CROSS JOIN origin
    WHERE bl.location_status = 'active'
      AND ST_DWithin(
          bl.geo,
          origin.geo,
          GREATEST(250, LEAST(COALESCE(p_radius_m, 4000), 20000))
      )
    ORDER BY bl.brand_id, distance_m
),
rankable AS (
    SELECT
        mi.id                       AS item_id,
        mi.canonical_key,
        mi.name                     AS item_name,
        mi.item_kind,
        mi.category,
        b.slug                      AS brand_slug,
        b.name                      AS brand_name,
        -- LEAST() ignores NULL arguments in Postgres and only returns NULL
        -- when both are NULL — exactly "regular price, or deal price, or
        -- whichever one exists, or neither".
        LEAST(lp.price_amount, dpi.deal_price)      AS price,
        lp.price_amount                              AS regular_price,
        lp.observed_at              AS price_observed_at,
        lp.is_estimated             AS price_is_estimated,
        (dpi.deal_price IS NOT NULL
            AND (lp.price_amount IS NULL OR dpi.deal_price < lp.price_amount)
        )                            AS price_is_deal,
        dpi.deal_id                  AS price_deal_id,
        dpi.deal_title                AS price_deal_title,
        n.calories,
        n.protein_g,
        n.carbs_g,
        n.fat_g,
        n.serving_size_g,
        n.nutrition_source_name,
        n.nutrition_source_url,
        n.nutrition_confidence,
        n.last_verified_at,
        n.protein_g / LEAST(lp.price_amount, dpi.deal_price)  AS protein_per_dollar,
        n.calories  / LEAST(lp.price_amount, dpi.deal_price)  AS calories_per_dollar,
        n.protein_g / NULLIF(n.calories, 0)                    AS protein_per_calorie,
        ad.deal_id,
        ad.deal_title,
        ad.deal_type,
        ad.requires_app,
        ad.requires_loyalty,
        nb.distance_m               AS nearest_location_distance_m,
        nb.location_name            AS nearest_location_name,
        nb.location_address         AS nearest_location_address
    FROM menu_items mi
    JOIN brands b               ON b.id = mi.brand_id
    JOIN menu_item_nutrition n  ON n.menu_item_id = mi.id
    LEFT JOIN latest_price lp        ON lp.menu_item_id = mi.id
    LEFT JOIN deal_price_per_item dpi ON dpi.menu_item_id = mi.id
    LEFT JOIN active_deal ad    ON ad.menu_item_id = mi.id
    LEFT JOIN nearby_brand nb   ON nb.brand_id = mi.brand_id
    WHERE n.nutrition_confidence IN ('confirmed', 'estimated')
      AND n.serving_basis = 'per_serving'
      AND n.calories IS NOT NULL
      AND n.protein_g IS NOT NULL
      AND mi.is_active
      AND mi.is_food
      AND mi.protein_ranking_eligible
      AND NOT mi.is_beverage
      -- Replaces the old inner-join-on-latest_price exclusion, now that an
      -- item can be rankable on deal price alone with no regular price.
      AND LEAST(lp.price_amount, dpi.deal_price) IS NOT NULL
      -- No location requested → every brand passes. Location requested →
      -- only brands with an active location in range survive.
      AND (
          (p_latitude IS NULL OR p_longitude IS NULL)
          OR nb.brand_id IS NOT NULL
      )
),
scored AS (
    SELECT *,
        CASE p_metric
            WHEN 'calories_per_dollar' THEN calories_per_dollar
            WHEN 'protein_per_calorie' THEN protein_per_calorie
            ELSE protein_per_dollar
        END AS metric_value
    FROM rankable
),
ranked AS (
    -- item_id breaks ties so paging is stable. Rounded chain figures collide
    -- constantly — McDonald's alone has several items at exactly 5.7 g/$ —
    -- and without a tiebreak the same item can appear on two pages or none.
    SELECT *,
        RANK() OVER (ORDER BY metric_value DESC NULLS LAST) AS rank_overall,
        RANK() OVER (
            PARTITION BY brand_slug
            ORDER BY metric_value DESC NULLS LAST
        ) AS rank_brand
    FROM scored
    WHERE metric_value IS NOT NULL
),
filtered AS (
    SELECT *
    FROM ranked
    WHERE (p_brand_slugs IS NULL OR brand_slug = ANY(p_brand_slugs))
      AND (p_item_kinds  IS NULL OR item_kind  = ANY(p_item_kinds))
      -- Effective (possibly deal-adjusted) price — "under $5" should
      -- include an item a deal gets there, not just its regular price.
      AND (p_max_price   IS NULL OR price <= p_max_price)
    ORDER BY metric_value DESC NULLS LAST, item_id
    LIMIT GREATEST(1, LEAST(COALESCE(p_top_n, 10), 50))
    OFFSET GREATEST(0, COALESCE(p_offset, 0))
)
SELECT jsonb_build_object(
    'item_id', item_id::TEXT,
    'canonical_key', canonical_key,
    'title', item_name,
    'item_kind', item_kind,
    'category', category,
    'brand', jsonb_build_object('slug', brand_slug, 'name', brand_name),
    'brand_slug', brand_slug,
    'brand_name', brand_name,
    -- Effective price — what the metrics below are actually computed from.
    'price', price,
    'regular_price', regular_price,
    -- Both returned so a card can qualify the price instead of implying it
    -- was checked nearby. Until Phase 5 these are always true / April 2026.
    'price_is_estimated', price_is_estimated,
    'price_observed_at', price_observed_at,
    'price_is_deal', price_is_deal,
    'price_deal', CASE WHEN price_is_deal THEN jsonb_build_object(
        'deal_id', price_deal_id::TEXT,
        'title', COALESCE(price_deal_title, '')
    ) ELSE NULL END,
    'calories', calories,
    'protein_g', protein_g,
    'carbs_g', carbs_g,
    'fat_g', fat_g,
    'serving_size_g', serving_size_g,
    'nutrition', jsonb_build_object(
        'source_name', nutrition_source_name,
        'source_url', nutrition_source_url,
        'basis', 'per_serving',
        -- No longer hardcoded — 'confirmed' (chain-published) or
        -- 'estimated' (third-party), so the app can label the difference.
        'confidence', nutrition_confidence,
        'last_verified_at', last_verified_at
    ),
    'metrics', jsonb_build_object(
        'protein_per_dollar', protein_per_dollar,
        'calories_per_dollar', calories_per_dollar,
        'protein_per_calorie', protein_per_calorie
    ),
    'ranks', jsonb_build_object(
        'overall', rank_overall,
        'brand', rank_brand
    ),
    -- Any active deal on this item, independent of whether it's the one
    -- driving `price` above.
    'deal', CASE WHEN deal_id IS NULL THEN NULL ELSE jsonb_build_object(
        'deal_id', deal_id::TEXT,
        'title', COALESCE(deal_title, ''),
        'deal_type', deal_type,
        'requires_app', requires_app,
        'requires_loyalty', requires_loyalty
    ) END,
    -- Availability, not a checked-nearby price (see header comment). NULL
    -- when no location was requested, or when this brand had none in range
    -- (impossible to reach here in the latter case — see `rankable`'s WHERE).
    'nearest_location', CASE WHEN nearest_location_distance_m IS NULL THEN NULL ELSE jsonb_build_object(
        'distance_m', nearest_location_distance_m,
        'name', nearest_location_name,
        'address', nearest_location_address
    ) END
)
FROM filtered;
$$;

CREATE OR REPLACE FUNCTION get_top_deals(
    p_metric TEXT DEFAULT 'protein_per_dollar',
    p_top_n INTEGER DEFAULT 10,
    p_offset INTEGER DEFAULT 0,
    p_brand_slugs TEXT[] DEFAULT NULL,
    p_deal_types TEXT[] DEFAULT NULL,
    p_requires_app BOOLEAN DEFAULT NULL
)
RETURNS SETOF JSONB
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = public, extensions
AS $$
WITH all_options AS (
    SELECT
        d.id                                AS deal_id,
        d.title                             AS raw_title,
        d.deal_type,
        d.requires_app,
        d.requires_loyalty,
        d.raw_attributes,
        b.slug                              AS brand_slug,
        b.name                              AS brand_name,
        deo.id                              AS option_id,
        deo.option_label,
        deo.estimated_out_of_pocket_amount  AS out_of_pocket,
        deo.regular_menu_total_amount       AS regular_price,
        deo.estimated_savings_amount        AS savings,
        deo.total_calories,
        deo.total_protein_g,
        deo.protein_per_dollar,
        deo.calories_per_dollar,
        deo.protein_per_calorie,
        CASE p_metric
            WHEN 'calories_per_dollar' THEN deo.calories_per_dollar
            WHEN 'protein_per_calorie' THEN deo.protein_per_calorie
            ELSE deo.protein_per_dollar
        END                                 AS metric_value
    FROM deal_evaluated_options deo
    JOIN deals  d ON d.id = deo.deal_id
    JOIN brands b ON b.id = d.brand_id
    WHERE d.status = 'active'
      AND (d.end_at IS NULL OR d.end_at > NOW())
      -- Synthetic baskets are excluded from the ranking. A min-spend offer
      -- ("$3 off $20+") names no item, so the linker invents a basket that
      -- reaches the threshold. That basket is a worked example, not an offer
      -- anyone made: it belongs on the deal's detail page, not competing for
      -- the #1 slot against real priced items. See MAX_BASKET_DISTINCT_ITEMS
      -- in scrapers/foodeals/deal_linker.py.
      AND deo.evaluation_method <> 'basket_optimization'
),
best_options AS (
    SELECT DISTINCT ON (deal_id) *
    FROM all_options
    WHERE metric_value IS NOT NULL
    ORDER BY deal_id, metric_value DESC NULLS LAST
),
ranked AS (
    SELECT *,
        RANK() OVER (ORDER BY metric_value DESC NULLS LAST) AS rank_overall,
        RANK() OVER (
            PARTITION BY brand_slug
            ORDER BY metric_value DESC NULLS LAST
        ) AS rank_brand
    FROM best_options
),
filtered AS (
    SELECT *
    FROM ranked
    WHERE (p_brand_slugs IS NULL OR brand_slug = ANY(p_brand_slugs))
      AND (p_deal_types IS NULL OR deal_type = ANY(p_deal_types))
      AND (p_requires_app IS NULL OR requires_app = p_requires_app)
    ORDER BY rank_overall
    LIMIT GREATEST(1, LEAST(COALESCE(p_top_n, 10), 50))
    OFFSET GREATEST(0, COALESCE(p_offset, 0))
)
SELECT jsonb_build_object(
    'deal_id', deal_id::TEXT,
    'option_id', option_id::TEXT,
    'title', COALESCE(raw_title, ''),
    'raw_title', COALESCE(raw_title, ''),
    'option_label', option_label,
    'brand', jsonb_build_object('slug', brand_slug, 'name', brand_name),
    'brand_slug', brand_slug,
    'brand_name', brand_name,
    'deal_type', deal_type,
    'requires_app', requires_app,
    'requires_loyalty', requires_loyalty,
    'out_of_pocket', out_of_pocket,
    'regular_price', regular_price,
    'savings', savings,
    'total_calories', total_calories,
    'total_protein_g', total_protein_g,
    'metrics', jsonb_build_object(
        'protein_per_dollar', protein_per_dollar,
        'calories_per_dollar', calories_per_dollar,
        'protein_per_calorie', protein_per_calorie
    ),
    'ranks', jsonb_build_object(
        'overall', rank_overall,
        'brand', rank_brand
    ),
    'coupon_links', CASE
        WHEN raw_attributes ? 'coupon_links' THEN raw_attributes->'coupon_links'
        ELSE jsonb_build_object(
            'code', raw_attributes->>'coupon_code',
            'image_url', raw_attributes->>'coupon_image_url',
            'pdf_url', raw_attributes->>'coupon_pdf_url',
            'gallery_url', raw_attributes->>'coupon_gallery_url',
            'claim_url', raw_attributes->>'coupon_claim_url',
            'detail_url_candidate', raw_attributes->>'detail_url_candidate'
        )
    END
)
FROM filtered;
$$;


-- `discounted_item` (Phase 2.5, migration `20260804000008`) is the one line
-- item a discount targets (`deal_evaluated_option_items.item_role =
-- 'discounted_item'`), resolved to a real menu item when the linker matched
-- one, plus that item's own standalone price/metrics for comparison against
-- the option's deal-adjusted numbers. Bundle-shaped options with no single
-- discounted item return NULL here rather than guessing.
CREATE OR REPLACE FUNCTION get_deal_detail(
    p_deal_id BIGINT,
    p_metric TEXT DEFAULT 'protein_per_dollar'
)
RETURNS JSONB
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = public, extensions
AS $$
WITH deal_row AS (
    SELECT
        d.id,
        d.title,
        d.deal_type,
        d.requires_app,
        d.requires_loyalty,
        d.min_purchase_amount,
        d.summary,
        d.raw_attributes,
        b.slug AS brand_slug,
        b.name AS brand_name
    FROM deals d
    JOIN brands b ON b.id = d.brand_id
    WHERE d.id = p_deal_id
      AND d.status = 'active'
      AND (d.end_at IS NULL OR d.end_at > NOW())
),
global_ranks AS (
    SELECT
        deo.id AS option_id,
        deo.deal_id,
        RANK() OVER (
            ORDER BY CASE p_metric
                WHEN 'calories_per_dollar' THEN deo.calories_per_dollar
                WHEN 'protein_per_calorie' THEN deo.protein_per_calorie
                ELSE deo.protein_per_dollar
            END DESC NULLS LAST
        ) AS rank_overall,
        RANK() OVER (
            PARTITION BY d.brand_id
            ORDER BY CASE p_metric
                WHEN 'calories_per_dollar' THEN deo.calories_per_dollar
                WHEN 'protein_per_calorie' THEN deo.protein_per_calorie
                ELSE deo.protein_per_dollar
            END DESC NULLS LAST
        ) AS rank_brand
    FROM deal_evaluated_options deo
    JOIN deals d ON d.id = deo.deal_id
    WHERE d.status = 'active'
      AND (d.end_at IS NULL OR d.end_at > NOW())
),
option_rows AS (
    SELECT
        gr.option_id,
        gr.rank_overall,
        gr.rank_brand,
        deo.option_label,
        deo.estimated_out_of_pocket_amount AS out_of_pocket,
        deo.regular_menu_total_amount AS regular_price,
        deo.estimated_savings_amount AS savings,
        deo.total_calories,
        deo.total_protein_g,
        deo.protein_per_dollar,
        deo.calories_per_dollar,
        deo.protein_per_calorie
    FROM global_ranks gr
    JOIN deal_evaluated_options deo ON deo.id = gr.option_id
    WHERE gr.deal_id = p_deal_id
),
discounted_item AS (
    -- At most one per option: checked live, every option currently has 0 or
    -- 1 `discounted_item` rows, never more. DISTINCT ON is the tiebreak for
    -- if that ever stops holding, not the expected path.
    SELECT DISTINCT ON (deoi.deal_evaluated_option_id)
        deoi.deal_evaluated_option_id AS option_id,
        mi.id                         AS item_id,
        mi.canonical_key,
        mi.name                       AS item_title,
        b.slug                        AS brand_slug,
        b.name                        AS brand_name,
        lp.price_amount               AS regular_price,
        lp.is_estimated                AS regular_price_is_estimated,
        metric.protein_per_dollar,
        metric.calories_per_dollar,
        metric.protein_per_calorie
    FROM deal_evaluated_option_items deoi
    JOIN option_rows opt ON opt.option_id = deoi.deal_evaluated_option_id
    JOIN menu_items mi ON mi.id = deoi.menu_item_id
    JOIN brands b ON b.id = mi.brand_id
    LEFT JOIN LATERAL (
        SELECT p.price_amount, p.is_estimated
        FROM menu_item_price_observations p
        WHERE p.menu_item_id = mi.id
          AND p.price_kind = 'base_menu'
          AND p.price_amount > 0
        ORDER BY p.observed_at DESC, p.id DESC
        LIMIT 1
    ) lp ON TRUE
    LEFT JOIN LATERAL (
        -- Same rankable gate as `get_top_items`: only a `confirmed`,
        -- `per_serving` item with a real base-menu price gets a number here.
        SELECT
            n.protein_g / NULLIF(lp.price_amount, 0) AS protein_per_dollar,
            n.calories  / NULLIF(lp.price_amount, 0) AS calories_per_dollar,
            n.protein_g / NULLIF(n.calories, 0)      AS protein_per_calorie
        FROM menu_item_nutrition n
        WHERE n.menu_item_id = mi.id
          AND n.nutrition_confidence = 'confirmed'
          AND n.serving_basis = 'per_serving'
          AND n.calories IS NOT NULL
          AND n.protein_g IS NOT NULL
          AND lp.price_amount IS NOT NULL
          AND mi.is_food
          AND mi.protein_ranking_eligible
          AND NOT mi.is_beverage
    ) metric ON TRUE
    WHERE deoi.item_role = 'discounted_item'
    ORDER BY deoi.deal_evaluated_option_id, deoi.id
),
option_json AS (
    SELECT jsonb_agg(
        jsonb_build_object(
            'option_id', opt.option_id::TEXT,
            'option_label', opt.option_label,
            'out_of_pocket', opt.out_of_pocket,
            'regular_price', opt.regular_price,
            'savings', opt.savings,
            'total_calories', opt.total_calories,
            'total_protein_g', opt.total_protein_g,
            'metrics', jsonb_build_object(
                'protein_per_dollar', opt.protein_per_dollar,
                'calories_per_dollar', opt.calories_per_dollar,
                'protein_per_calorie', opt.protein_per_calorie
            ),
            'ranks', jsonb_build_object(
                'overall', opt.rank_overall,
                'brand', opt.rank_brand
            ),
            'items', COALESCE(items.items, '[]'::JSONB),
            'discounted_item', CASE WHEN di.item_id IS NULL THEN NULL ELSE jsonb_build_object(
                'item_id', di.item_id::TEXT,
                'canonical_key', di.canonical_key,
                'title', di.item_title,
                'brand_slug', di.brand_slug,
                'brand_name', di.brand_name,
                'regular_price', di.regular_price,
                'regular_price_is_estimated', di.regular_price_is_estimated,
                'metrics', CASE
                    WHEN di.protein_per_dollar IS NULL
                     AND di.calories_per_dollar IS NULL
                     AND di.protein_per_calorie IS NULL THEN NULL
                    ELSE jsonb_build_object(
                        'protein_per_dollar', di.protein_per_dollar,
                        'calories_per_dollar', di.calories_per_dollar,
                        'protein_per_calorie', di.protein_per_calorie
                    )
                END
            ) END
        )
        ORDER BY opt.rank_overall
    ) AS options
    FROM option_rows opt
    LEFT JOIN LATERAL (
        SELECT jsonb_agg(
            jsonb_build_object(
                'name', COALESCE(mi.name, deoi.item_name_text, ''),
                'role', COALESCE(deoi.item_role, ''),
                'quantity', COALESCE(deoi.quantity, 1),
                'unit_price', deoi.unit_price_amount,
                'calories', deoi.calories,
                'protein_g', deoi.protein_g
            )
            ORDER BY deoi.id
        ) AS items
        FROM deal_evaluated_option_items deoi
        LEFT JOIN menu_items mi ON mi.id = deoi.menu_item_id
        WHERE deoi.deal_evaluated_option_id = opt.option_id
    ) items ON TRUE
    LEFT JOIN discounted_item di ON di.option_id = opt.option_id
)
SELECT jsonb_build_object(
    'deal_id', deal_row.id::TEXT,
    'title', COALESCE(deal_row.title, ''),
    'raw_title', COALESCE(deal_row.title, ''),
    'brand', jsonb_build_object('slug', deal_row.brand_slug, 'name', deal_row.brand_name),
    'brand_slug', deal_row.brand_slug,
    'brand_name', deal_row.brand_name,
    'deal_type', deal_row.deal_type,
    'requires_app', deal_row.requires_app,
    'requires_loyalty', deal_row.requires_loyalty,
    'min_purchase_amount', deal_row.min_purchase_amount,
    'summary', deal_row.summary,
    'coupon_links', CASE
        WHEN deal_row.raw_attributes ? 'coupon_links' THEN deal_row.raw_attributes->'coupon_links'
        ELSE jsonb_build_object(
            'code', deal_row.raw_attributes->>'coupon_code',
            'image_url', deal_row.raw_attributes->>'coupon_image_url',
            'pdf_url', deal_row.raw_attributes->>'coupon_pdf_url',
            'gallery_url', deal_row.raw_attributes->>'coupon_gallery_url',
            'claim_url', deal_row.raw_attributes->>'coupon_claim_url',
            'detail_url_candidate', deal_row.raw_attributes->>'detail_url_candidate'
        )
    END,
    'options', COALESCE(option_json.options, '[]'::JSONB)
)
FROM deal_row
CROSS JOIN option_json;
$$;


CREATE OR REPLACE FUNCTION get_nearby_restaurants(
    p_latitude DOUBLE PRECISION,
    p_longitude DOUBLE PRECISION,
    p_radius_m INTEGER DEFAULT 4000,
    p_limit INTEGER DEFAULT 25,
    p_keyword TEXT DEFAULT NULL,
    p_brand_slugs TEXT[] DEFAULT NULL
)
RETURNS SETOF JSONB
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = public, extensions
AS $$
WITH origin AS (
    SELECT ST_SetSRID(ST_MakePoint(p_longitude, p_latitude), 4326)::GEOGRAPHY AS geo
),
active_brand_deals AS (
    SELECT DISTINCT d.brand_id
    FROM deals d
    JOIN deal_evaluated_options deo ON deo.deal_id = d.id
    WHERE d.status = 'active'
      AND (d.end_at IS NULL OR d.end_at > NOW())
),
matches AS (
    SELECT
        bl.id,
        COALESCE(NULLIF(bl.store_name, ''), b.name) AS name,
        b.name AS brand,
        b.slug AS brand_slug,
        TRUE AS has_deals,
        CONCAT_WS(', ',
            NULLIF(bl.address_line_1, ''),
            NULLIF(bl.city, ''),
            NULLIF(bl.state_code, ''),
            NULLIF(bl.postal_code, '')
        ) AS address,
        bl.latitude,
        bl.longitude,
        ST_Distance(bl.geo, origin.geo) AS distance_m
    FROM brand_locations bl
    JOIN brands b ON b.id = bl.brand_id
    JOIN active_brand_deals abd ON abd.brand_id = bl.brand_id
    CROSS JOIN origin
    WHERE bl.location_status = 'active'
      AND ST_DWithin(bl.geo, origin.geo, GREATEST(250, LEAST(COALESCE(p_radius_m, 4000), 20000)))
      AND (p_brand_slugs IS NULL OR b.slug = ANY(p_brand_slugs))
      AND (
          NULLIF(TRIM(COALESCE(p_keyword, '')), '') IS NULL
          OR bl.store_name ILIKE ('%' || TRIM(p_keyword) || '%')
          OR b.name ILIKE ('%' || TRIM(p_keyword) || '%')
          OR bl.address_line_1 ILIKE ('%' || TRIM(p_keyword) || '%')
      )
    ORDER BY distance_m
    LIMIT GREATEST(1, LEAST(COALESCE(p_limit, 25), 100))
)
SELECT jsonb_build_object(
    'name', name,
    'brand', brand,
    'brand_slug', brand_slug,
    'has_deals', has_deals,
    'address', address,
    'latitude', latitude,
    'longitude', longitude,
    'distance_m', distance_m
)
FROM matches;
$$;

GRANT EXECUTE ON FUNCTION get_top_items(TEXT, INTEGER, INTEGER, TEXT[], TEXT[], NUMERIC, DOUBLE PRECISION, DOUBLE PRECISION, INTEGER) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION get_top_deals(TEXT, INTEGER, INTEGER, TEXT[], TEXT[], BOOLEAN) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION get_deal_detail(BIGINT, TEXT) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION get_nearby_restaurants(DOUBLE PRECISION, DOUBLE PRECISION, INTEGER, INTEGER, TEXT, TEXT[]) TO anon, authenticated;


-- =============================================================================
-- 14. Seed data
-- =============================================================================

INSERT INTO platforms (slug, name, platform_kind, website_url) VALUES
    ('chain_app',   'Chain App',      'chain_app',              NULL),
    ('chain_web',   'Chain Website',  'chain_web',              NULL),
    ('doordash',    'DoorDash',       'delivery_marketplace',   'https://www.doordash.com'),
    ('uber_eats',   'Uber Eats',      'delivery_marketplace',   'https://www.ubereats.com'),
    ('grubhub',     'Grubhub',        'delivery_marketplace',   'https://www.grubhub.com'),
    ('apple_maps',  'Apple Maps',     'mapping',                'https://maps.apple.com'),
    ('google_maps', 'Google Maps',    'mapping',                'https://maps.google.com'),
    ('waze',        'Waze',           'mapping',                'https://www.waze.com')
ON CONFLICT (slug) DO NOTHING;

INSERT INTO tags (slug, label, tag_group, description) VALUES
    ('burger',          'Burger',           'food_type',        'Burger-style menu items and deals'),
    ('pizza',           'Pizza',            'food_type',        'Pizza items and pizza-centered deals'),
    ('chicken',         'Chicken',          'food_type',        'Chicken sandwiches, nuggets, tenders, and wraps'),
    ('fries',           'Fries',            'food_type',        'Fries and potato side items'),
    ('breakfast',       'Breakfast',        'meal_time',        'Breakfast menu items or breakfast-time deals'),
    ('meal_deal',       'Meal Deal',        'deal_attribute',   'Bundle or meal-deal style promotion'),
    ('dessert',         'Dessert',          'meal_time',        'Dessert and sweet treat items'),
    ('drink',           'Drink',            'food_type',        'Drinks, shakes, coffees, and fountain items'),
    ('beef',            'Beef',             'protein_source',   'Beef-based items'),
    ('vegetarian',      'Vegetarian',       'dietary',          'Vegetarian-friendly items'),
    ('spicy',           'Spicy',            'dietary',          'Items or deals marketed as spicy'),
    ('app_required',    'App Required',     'deal_attribute',   'Requires the official app to redeem'),
    ('coupon_required', 'Coupon Required',  'deal_attribute',   'Requires showing or scanning a coupon image/code to redeem'),
    ('loyalty_required','Loyalty Required', 'deal_attribute',   'Requires a rewards account'),
    ('new_user_only',   'New User Only',    'deal_attribute',   'Only valid for first-time users'),
    ('one_time_use',    'One Time Use',     'deal_attribute',   'Only valid once per user or account'),
    ('limited_time',    'Limited Time',     'deal_attribute',   'Limited-time promotion'),
    ('min_purchase',    'Minimum Purchase', 'deal_attribute',   'Requires a minimum spend or order size'),
    ('delivery_only',   'Delivery Only',    'deal_attribute',   'Only available for delivery'),
    ('pickup_only',     'Pickup Only',      'deal_attribute',   'Only available for pickup'),
    ('late_night',      'Late Night',       'meal_time',        'Late-night relevant menu items or deals'),
    ('high_protein',    'High Protein',     'ranking',          'Useful for protein-focused ranking and presets'),
    ('low_calorie',     'Low Calorie',      'ranking',          'Useful for lower-calorie ranking and presets')
ON CONFLICT (slug) DO NOTHING;
