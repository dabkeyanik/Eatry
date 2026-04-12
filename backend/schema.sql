-- Foodeals Database Schema (PostgreSQL / Supabase)
-- Tracks food delivery app items and deals, ranked by nutritional value per dollar

-- Food delivery apps (e.g. DoorDash, Uber Eats, Grubhub)
CREATE TABLE IF NOT EXISTS apps (
    id          SERIAL PRIMARY KEY,
    name        TEXT      NOT NULL UNIQUE,
    website     TEXT,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Restaurants
CREATE TABLE IF NOT EXISTS restaurants (
    id           SERIAL PRIMARY KEY,
    name         TEXT      NOT NULL UNIQUE,
    cuisine_type TEXT,
    created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- A restaurant's presence on a specific app (delivery fee, min order, deep link)
CREATE TABLE IF NOT EXISTS restaurant_app_listings (
    id                SERIAL PRIMARY KEY,
    restaurant_id     INTEGER   NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
    app_id            INTEGER   NOT NULL REFERENCES apps(id) ON DELETE CASCADE,
    external_id       TEXT,
    delivery_fee      NUMERIC,
    min_order_amount  NUMERIC,
    url               TEXT,
    last_updated      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(restaurant_id, app_id)
);

-- Menu items (app-agnostic; prices may vary per app)
CREATE TABLE IF NOT EXISTS menu_items (
    id            SERIAL PRIMARY KEY,
    restaurant_id INTEGER   NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
    name          TEXT      NOT NULL,
    description   TEXT,
    category      TEXT,
    image_url     TEXT,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(restaurant_id, name)
);

-- Price of an item on a specific app (varies by platform)
CREATE TABLE IF NOT EXISTS item_prices (
    id           SERIAL PRIMARY KEY,
    menu_item_id INTEGER   NOT NULL REFERENCES menu_items(id) ON DELETE CASCADE,
    app_id       INTEGER   NOT NULL REFERENCES apps(id) ON DELETE CASCADE,
    price        NUMERIC   NOT NULL,
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(menu_item_id, app_id)
);

-- Nutritional info per menu item
CREATE TABLE IF NOT EXISTS nutrition (
    id             SERIAL PRIMARY KEY,
    menu_item_id   INTEGER   NOT NULL UNIQUE REFERENCES menu_items(id) ON DELETE CASCADE,
    serving_size_g NUMERIC,
    calories       NUMERIC,
    protein_g      NUMERIC,
    carbs_g        NUMERIC,
    fat_g          NUMERIC,
    fiber_g        NUMERIC,
    sugar_g        NUMERIC,
    sodium_mg      NUMERIC,
    last_updated   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Active deals and promotions
CREATE TABLE IF NOT EXISTS deals (
    id             SERIAL PRIMARY KEY,
    app_id         INTEGER REFERENCES apps(id) ON DELETE CASCADE,
    restaurant_id  INTEGER REFERENCES restaurants(id) ON DELETE CASCADE,
    menu_item_id   INTEGER REFERENCES menu_items(id) ON DELETE CASCADE,
    -- deal_type: 'percent_off' | 'fixed_off' | 'bogo' | 'free_delivery' | 'free_item'
    deal_type      TEXT    NOT NULL,
    discount_value NUMERIC,
    promo_code     TEXT,
    min_order      NUMERIC,
    starts_at      TIMESTAMP,
    expires_at     TIMESTAMP,
    created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ─────────────────────────────────────────────
-- Seed data: delivery apps (stable, always present)
-- ─────────────────────────────────────────────

INSERT INTO apps (name, website) VALUES
    ('DoorDash',  'https://www.doordash.com'),
    ('Uber Eats', 'https://www.ubereats.com'),
    ('Grubhub',   'https://www.grubhub.com')
ON CONFLICT (name) DO NOTHING;

-- ─────────────────────────────────────────────
-- Views for ranked value metrics
-- ─────────────────────────────────────────────

CREATE OR REPLACE VIEW v_calories_per_dollar AS
SELECT
    mi.id                                      AS menu_item_id,
    mi.name                                    AS item_name,
    r.name                                     AS restaurant,
    a.name                                     AS app,
    ip.price,
    n.calories,
    ROUND(n.calories   / ip.price, 2)          AS calories_per_dollar,
    ROUND(n.protein_g  / ip.price, 2)          AS protein_per_dollar
FROM menu_items    mi
JOIN restaurants   r  ON r.id  = mi.restaurant_id
JOIN item_prices   ip ON ip.menu_item_id = mi.id
JOIN apps          a  ON a.id  = ip.app_id
JOIN nutrition     n  ON n.menu_item_id  = mi.id
WHERE ip.price > 0 AND n.calories IS NOT NULL;

CREATE OR REPLACE VIEW v_protein_per_dollar AS
SELECT
    mi.id                                      AS menu_item_id,
    mi.name                                    AS item_name,
    r.name                                     AS restaurant,
    a.name                                     AS app,
    ip.price,
    n.protein_g,
    n.calories,
    ROUND(n.protein_g  / ip.price, 2)          AS protein_per_dollar,
    ROUND(n.calories   / ip.price, 2)          AS calories_per_dollar,
    ROUND(ip.price     / n.protein_g, 3)       AS cost_per_protein_g
FROM menu_items    mi
JOIN restaurants   r  ON r.id  = mi.restaurant_id
JOIN item_prices   ip ON ip.menu_item_id = mi.id
JOIN apps          a  ON a.id  = ip.app_id
JOIN nutrition     n  ON n.menu_item_id  = mi.id
WHERE ip.price > 0 AND n.protein_g > 0;

CREATE OR REPLACE VIEW v_active_deals AS
SELECT
    d.id                                       AS deal_id,
    mi.name                                    AS item_name,
    r.name                                     AS restaurant,
    a.name                                     AS app,
    ip.price                                   AS original_price,
    d.deal_type,
    d.discount_value,
    CASE
        WHEN d.deal_type = 'percent_off' THEN ROUND(ip.price * (1 - d.discount_value / 100.0), 2)
        WHEN d.deal_type = 'fixed_off'   THEN ROUND(GREATEST(ip.price - d.discount_value, 0), 2)
        ELSE ip.price
    END                                        AS effective_price,
    n.calories,
    n.protein_g,
    d.promo_code,
    d.expires_at
FROM deals         d
JOIN apps          a  ON a.id  = d.app_id
JOIN menu_items    mi ON mi.id = d.menu_item_id
JOIN restaurants   r  ON r.id  = mi.restaurant_id
JOIN item_prices   ip ON ip.menu_item_id = mi.id AND ip.app_id = d.app_id
LEFT JOIN nutrition n  ON n.menu_item_id = mi.id
WHERE (d.expires_at IS NULL OR d.expires_at > CURRENT_TIMESTAMP);
