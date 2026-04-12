# FoodDeals Feature Table

This document turns the current product idea into a concrete feature set we can build toward.

## Product Goal

Help a user find the best nearby fast-food deal for what they want right now, compare options quickly, and hand off to a maps app to go get it.

## Core Feature Table

| Feature | User Value | Inputs / Data Needed | MVP? | Notes |
| --- | --- | --- | --- | --- |
| Nearby deal list | Fast way to browse what is available around them | User location, deal records, store locations | Yes | This is the core homepage. |
| Map with deal pins/icons | Visual discovery of where deals are clustered | Geocoded store locations, deal-to-store mapping, brand icon set | Yes | Show chain icon, price badge, and deal count per pin. |
| Deal detail card | Lets user inspect terms before leaving the app | Deal summary, expiry, source, redemption rules, store info | Yes | Needs app-only and participating-location warnings. |
| Filters | Lets user narrow quickly | Distance, chain, price, calories, protein, meal type, open-now status | Yes | Start with distance, chain, price, open now, and sort. |
| Sort options | Helps answer different intents | Distance, cheapest, highest protein, best value, newest | Yes | Keep sort set small at first. |
| Map handoff | Gets user to the store fast | Store address, lat/lng, maps deep link | Yes | Open Apple Maps, Google Maps, or Waze. |
| Search by food intent | Lets user type what they want instead of browsing | Query parser, item tags, chain menu vocabulary, ranking engine | Yes | Example: `chicken pizza`, `cheap burger`, `high protein breakfast`. |
| “Best deal nearby” ranking | Returns one strongest option for a user query | Query intent, store distance, active deals, nutrition, price, friction | Yes | This is the heart of smart search. |
| Macros per item/deal | Adds real decision support | Calories, protein, carbs, fat, serving size | Yes | Must be tied to menu items, not just deal titles. |
| Price per calorie | Good for budget / bulk-eating users | Effective price, calories | Yes | Needs a clean “effective price” definition. |
| Price per protein gram | Great for gym / high-protein use cases | Effective price, protein grams | Yes | One of the strongest differentiators for the app. |
| Effective deal price | Shows real spend, not misleading promo price | Deal terms, required purchase, bundle structure | Yes | Example: “free fries with $2 purchase” should not look like free lunch. |
| Redemption friction badge | Helps users avoid annoying offers | App required, new-user-only, loyalty required, min purchase | Yes | Very important for trust. |
| Deal freshness badge | Builds confidence in the data | Last fetched time, parser confidence, expiry date | Yes | Show “updated 2h ago” and confidence flags. |
| Participating-location confidence | Prevents wasted trips | National vs participating only, store-level match confidence | Yes | Critical for franchise-heavy chains. |
| Open now / breakfast now filters | Stops dead-end clicks | Store hours, menu window, local time | Yes | A high-impact practical filter. |
| Dietary tags | Makes search and filtering more useful | Vegetarian, spicy, chicken, beef, breakfast, dessert tags | Later | Lightweight tagging is enough initially. |
| Compare mode | Lets users evaluate 2-3 offers side by side | Price, macros, distance, terms | Later | Very good for power users. |
| Favorites / saved stores | Makes repeat usage stickier | User profile, stored preferences | Later | Good retention feature. |
| Alerts / notifications | Brings users back when a good deal appears | Watched brands, saved search terms, location | Later | Useful after data quality is solid. |
| Meal-goal presets | Faster than manual filters | Preset rankers: cheapest, highest protein, under 500 cal | Later | Could live above filters. |
| Combo / bundle breakdown | Explains exactly what the deal includes | Bundle structure, included items, sizes | Later | Especially important for combo meals. |
| Pickup method tags | Adds context to store choice | Drive-thru, dine-in, pickup, delivery support | Later | Nice if location pages expose it. |
| Admin QA console | Keeps bad deals from reaching users | Raw snapshots, parsed deals, confidence, manual override | Later | Internally critical even if not user-facing. |

## Smart Search

### Example user queries

- `chicken pizza`
- `cheap burger`
- `best protein under $10`
- `breakfast near me`
- `low calorie lunch`

### Recommended smart-search flow

1. Parse the query into intent:
   - item words: `chicken`, `pizza`
   - constraints: `under $10`, `high protein`, `low calorie`
   - context: `near me`, `open now`, `breakfast`
2. Expand with menu synonyms:
   - `burger` -> cheeseburger, double cheeseburger, whopper
   - `chicken` -> nuggets, sandwich, wrap, tenders
   - `pizza` -> pizza, slices, personal pizza
3. Pull all active nearby deals that match one or more intent tags.
4. Score each result using a weighted ranking formula.
5. Return:
   - one “best deal nearby”
   - 3 to 5 alternates
   - why the top result won

### Ranking signals for “best nearby deal”

| Signal | Why it matters |
| --- | --- |
| Query match strength | A `chicken` result should outrank a generic combo. |
| Distance | Nearby should usually beat slightly better but much farther away. |
| Effective price | Real out-of-pocket spend matters more than headline promo copy. |
| Price per protein gram | Excellent signal for gym / value seekers. |
| Price per calorie | Excellent signal for budget / bulk seekers. |
| Total protein | Important for high-protein queries. |
| Total calories | Important for low-calorie queries. |
| Open now | Closed stores should be heavily penalized or excluded. |
| Redemption friction | New-user-only or app-only deals should rank lower if alternatives are easier. |
| Deal freshness / confidence | More trustworthy deals should rank higher. |

### Suggested output shape for top result

- `Best nearby deal`
- chain and store name
- distance
- effective price
- calories and protein
- price per calorie
- price per protein gram
- short reason: `Best match for chicken under $10, open now, 1.2 miles away`

## Derived Metrics We Should Calculate

| Metric | Formula |
| --- | --- |
| Effective price | Actual required spend to redeem the offer |
| Discount amount | Regular menu price - effective price |
| Discount percent | Discount amount / regular menu price |
| Price per calorie | Effective price / calories |
| Price per protein gram | Effective price / protein grams |
| Protein per 100 calories | `(protein / calories) * 100` |
| Value score | Weighted blend of price, distance, nutrition, and friction |

## Non-Obvious Features Worth Adding

| Feature | Why it is useful |
| --- | --- |
| “Worth the drive?” score | Prevents users from driving 20 minutes to save 50 cents. |
| New-user-only badge | Avoids frustrating first-time-only offers. |
| App-required badge | Helps users decide if the deal is worth the friction. |
| Minimum-spend badge | Makes misleading offers less misleading. |
| “Best budget bulk” mode | Great for users optimizing calories per dollar. |
| “Best gym mode” | Great for users optimizing protein per dollar. |
| “Late-night only” view | Useful because fast food is highly time-sensitive. |
| “What changed today” feed | Strong repeat-visit hook once data gets fresh enough. |
| Search explanations | Builds trust in smart search rankings. |
| Store confidence / availability note | Helpful when franchises vary in participation. |

## Recommended MVP Cut

If we want the first version to feel sharp without sprawling, I would build:

1. Nearby list
2. Map with deal pins
3. Filters: distance, chain, price, open now
4. Search by item intent
5. Best nearby deal result
6. Deal detail view
7. Map handoff
8. Macros
9. Price per calorie
10. Price per protein gram
11. App-required and minimum-spend badges
12. Freshness and confidence badges

## What Comes Right After MVP

1. Favorites
2. Alerts
3. Compare mode
4. Meal-goal presets
5. Stronger dietary tagging
6. Better query understanding with synonyms and category expansion
