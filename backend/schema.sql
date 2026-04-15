-- Foodeals Database Schema (PostgreSQL / Supabase) — V2
-- Tracks fast-food menu items, nutrition, prices, and deals.

-- ─────────────────────────────────────────────
-- Extensions
-- ─────────────────────────────────────────────

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS postgis;

-- ─────────────────────────────────────────────
-- updated_at trigger
-- ─────────────────────────────────────────────

CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- ─────────────────────────────────────────────
-- Core tables
-- ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS brands (
    id                  BIGSERIAL PRIMARY KEY,
    slug                TEXT NOT NULL UNIQUE,
    name                TEXT NOT NULL UNIQUE,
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
    platform_kind       TEXT NOT NULL,
    website_url         TEXT,
    deep_link_template  TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (platform_kind IN (
        'chain_app', 'chain_web', 'delivery_marketplace', 'in_store', 'mapping'
    ))
);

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
    day_of_week         SMALLINT NOT NULL,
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

CREATE TABLE IF NOT EXISTS parser_runs (
    id                      BIGSERIAL PRIMARY KEY,
    raw_source_document_id  BIGINT NOT NULL REFERENCES raw_source_documents(id) ON DELETE CASCADE,
    parser_name             TEXT NOT NULL,
    parser_version          TEXT,
    success                 BOOLEAN NOT NULL DEFAULT TRUE,
    error_message           TEXT,
    parsed_deal_count       INTEGER NOT NULL DEFAULT 0,
    started_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at            TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS menu_items (
    id                  BIGSERIAL PRIMARY KEY,
    brand_id            BIGINT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    canonical_key       TEXT NOT NULL,
    slug                TEXT,
    name                TEXT NOT NULL,
    description         TEXT,
    category            TEXT,
    subcategory         TEXT,
    item_kind           TEXT NOT NULL DEFAULT 'unknown',
    is_food             BOOLEAN NOT NULL DEFAULT TRUE,
    is_beverage         BOOLEAN NOT NULL DEFAULT FALSE,
    protein_ranking_eligible BOOLEAN NOT NULL DEFAULT TRUE,
    serving_size_text   TEXT,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (brand_id, canonical_key),
    CHECK (item_kind IN (
        'entree', 'side', 'dessert', 'beverage', 'shake', 'sauce',
        'combo', 'breakfast', 'snack', 'unknown'
    ))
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
    CHECK (nutrition_confidence IN ('low', 'medium', 'high', 'confirmed'))
);

CREATE TABLE IF NOT EXISTS menu_item_price_observations (
    id                      BIGSERIAL PRIMARY KEY,
    menu_item_id            BIGINT NOT NULL REFERENCES menu_items(id) ON DELETE CASCADE,
    location_id             BIGINT REFERENCES brand_locations(id) ON DELETE CASCADE,
    platform_id             BIGINT REFERENCES platforms(id) ON DELETE CASCADE,
    price_kind              TEXT NOT NULL DEFAULT 'base_menu',
    price_amount            NUMERIC(10, 2) NOT NULL,
    currency_code           TEXT NOT NULL DEFAULT 'USD',
    observed_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    source_document_id      BIGINT REFERENCES raw_source_documents(id) ON DELETE SET NULL,
    is_estimated            BOOLEAN NOT NULL DEFAULT FALSE,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (price_kind IN (
        'base_menu', 'app_menu', 'delivery_menu', 'pickup_menu', 'combo_reference'
    ))
);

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
    item_role               TEXT NOT NULL,
    quantity                NUMERIC(10, 2) NOT NULL DEFAULT 1,
    size_text               TEXT,
    selection_group         TEXT,
    discount_kind           TEXT,
    benefit_price_amount    NUMERIC(10, 2),
    benefit_text            TEXT,
    match_confidence        TEXT NOT NULL DEFAULT 'medium',
    notes                   TEXT,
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

-- ─────────────────────────────────────────────
-- Indexes
-- ─────────────────────────────────────────────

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

-- ─────────────────────────────────────────────
-- Triggers
-- ─────────────────────────────────────────────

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

-- ─────────────────────────────────────────────
-- Views
-- ─────────────────────────────────────────────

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

-- ─────────────────────────────────────────────
-- Seed data
-- ─────────────────────────────────────────────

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
