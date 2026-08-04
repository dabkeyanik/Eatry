-- Phase 2.3 — populate `search_aliases`, and give it a reader.
--
-- The table has existed since the schema was written and had 0 rows: nothing
-- ever wrote to it, and nothing ever read from it. Both are fixed here on the
-- data side; `ApiService.getTopItems`/`getTopDeals` on the client now expand a
-- search query through this table before scoring (see `expandQueryWithAliases`
-- in `api_service.dart`).
--
-- ## Why a function and not `.from('search_aliases').select(...)`
--
-- Every public-data table in this database — brands, menu_items, deals,
-- restaurants, this one, all of them — has row-level security ON with ZERO
-- policies: `relrowsecurity = true`, no row in `pg_policies`. That is not a
-- gap specific to this table; it is the whole app's actual security posture,
-- found while checking why a direct anon-key REST read of `search_aliases`
-- came back empty against a table just confirmed to hold 5 rows. The same
-- probe against `brands` and `tags` came back empty too — which is not new
-- breakage, it is why `ApiService.getBrands()` already falls back to
-- `_fallbackBrands()` on an empty result, just never diagnosed. RLS-enabled-
-- no-policy on public data is a defensible default (every read has to go
-- through a vetted function), but it means a direct `.from(...)` read of any
-- of these tables is silent dead code, not a working shortcut.
-- `get_search_aliases()` below is the same workaround `get_top_items` and
-- `get_nearby_restaurants` already use for exactly this reason.
--
-- Fixing the underlying policy gap for `brands`/`menu_items`/etc. is a
-- separate, security-sensitive decision across many tables and is out of
-- scope here — this migration only adds a reader for the one table this
-- step needs.
--
-- ## Why these six rows and not more
--
-- Every phrase here was checked against the real corpus rather than guessed.
-- "dlt" is a genuine, verified gap: Taco Bell's own item is titled "Nacho
-- Cheese Doritos Locos Tacos", which shares not one substring with what
-- people actually type. It is currently in the confirmed-nutrition,
-- rankable corpus (66 items), so this one has an effect today.
--
-- "whopper", "baconator" and "frosty" are the roadmap's own cited examples
-- (see product-roadmap.md §2.3). They resolve nothing yet — Burger King and
-- Wendy's have no confirmed per-serving nutrition (roadmap §1.1: Wendy's
-- publishes nothing to the open web; Burger King's only public dataset is
-- the UK menu, rejected in §1.3) — but `get_top_deals` is not restricted to
-- the three confirmed brands, so these can already surface a deal on the
-- Map tab, and they stop being dead weight the moment Phase 1.1 reaches
-- either brand.
--
-- "big mac" is added anyway, alongside the three above, purely so the table
-- matches what the roadmap line actually asked for. It has no effect on
-- search today: "Big Mac" is already the item's own stored name, and a
-- substring match already finds it without help.
--
-- Deliberately not populated: every concept `search_aliases` could hold that
-- the client already covers by other means (burger/chicken/fries/breakfast/
-- dessert/drink concept groups, brand-name spellings) lives in
-- `api_service.dart`'s hardcoded maps. Duplicating those into rows here
-- would be busywork with no reader that needs it — `search_aliases` earns
-- its rows by covering what a substring match cannot, not by restating it.

INSERT INTO search_aliases (phrase, canonical_phrase, alias_kind, tag_id, notes)
VALUES
    ('dlt', 'doritos locos tacos', 'menu_vocab', NULL,
     'Taco Bell. Verified gap: "Nacho Cheese Doritos Locos Tacos" shares no '
     'substring with "dlt". Live in the 66-item rankable corpus today. '
     'tag_id left NULL: no taco/food_type tag exists in `tags` to link it '
     'to, and guessing one would be worse than leaving it unlinked.'),
    ('whopper', 'burger', 'menu_vocab',
     (SELECT id FROM tags WHERE slug = 'burger'),
     'Burger King. Not yet in the item corpus (§1.1) — resolves via '
     'get_top_deals only, until Burger King nutrition is confirmed.'),
    ('baconator', 'burger', 'menu_vocab',
     (SELECT id FROM tags WHERE slug = 'burger'),
     'Wendy''s. Same status as whopper: deals only, until §1.1 reaches it.'),
    ('frosty', 'dessert', 'menu_vocab',
     (SELECT id FROM tags WHERE slug = 'dessert'),
     'Wendy''s. Same status as whopper: deals only, until §1.1 reaches it.'),
    ('big mac', 'big mac', 'menu_vocab',
     (SELECT id FROM tags WHERE slug = 'burger'),
     'McDonald''s. Already the item''s literal stored name — added only so '
     'this table matches the roadmap''s own cited example.')
ON CONFLICT (phrase) DO NOTHING;

CREATE OR REPLACE FUNCTION get_search_aliases()
RETURNS TABLE (phrase TEXT, canonical_phrase TEXT)
LANGUAGE SQL STABLE SECURITY DEFINER
SET search_path = public, extensions AS $$
    SELECT phrase, canonical_phrase FROM search_aliases;
$$;

GRANT EXECUTE ON FUNCTION get_search_aliases() TO anon, authenticated;
