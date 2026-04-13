# Franchise Scraper Method: Wendy's First

This is the working method we should use for every new franchise scraper, starting with Wendy's.

## Goal

For each chain, we want to move from:

- raw public web pages

to:

- normalized deals
- structured discounted items
- structured conditions
- trustworthy confidence and freshness

The chain-specific work should live in the scraper and parser layers. Everything after that should stay shared.

## Shared Layers vs Custom Layers

### Shared layers

These should stay consistent across all franchises:

- raw snapshot storage
- normalized `DealRecord` output
- local JSON output paths
- database write path
- downstream linking, evaluation, and ranking

### Custom layers per franchise

These are the parts we should expect to customize for every chain:

1. `Source selection`
2. `Fetcher strategy`
3. `Parser rules`
4. `Deal interpretation`
5. `Freshness and trust rules`

## The 5 Custom Franchise Layers

### 1. Source selection

First, find the public surfaces that actually contain usable current offers.

Typical source candidates:

- official offers page
- rewards page
- promo/news page
- store locator or store page
- embedded JSON in public pages

What we want:

- current active deals
- explicit item names
- usable terms
- visible validity windows

What we want to avoid:

- generic rewards-program marketing copy
- stale JSON-LD
- pages that describe the app but not actual offers

### 2. Fetcher strategy

Once the source is chosen, decide how to fetch it.

Possible approaches:

- plain `requests` + `bs4` for static HTML
- HTML plus embedded script extraction
- browser rendering only if JS is required
- future cookie or location handling if the page changes by region

Fetcher outputs should always be:

- raw HTML or JSON body
- metadata file
- crawl id

### 3. Parser rules

Every franchise should have its own parser module.

Parser responsibilities:

- select deal cards or embedded offer objects
- extract title, summary, terms, price text, source metadata
- detect stale or expired content
- reject weak non-deal marketing content

Preferred parsing order:

1. structured embedded data
2. stable chain-specific selectors
3. careful heuristic fallback

### 4. Deal interpretation

This is where marketing copy becomes structured product data.

For each chain we want to infer:

- `deal_type`
- `deal_items`
- `conditions`
- `requires_app`
- `requires_loyalty`
- `requires_new_user`
- `min_purchase_amount`
- `minimum_quantity`
- `bundle_price`
- `free_item`
- `buy one add one`

This is chain-specific because each brand words deals differently.

### 5. Freshness and trust rules

Before we trust a chain, we need chain-specific filters for:

- stale structured data
- expired offers
- “participating locations only” ambiguity
- pages that mention rewards generally but not a redeemable offer

When in doubt, return `0` deals rather than fake precision.

## Wendy's Starting Plan

Wendy's is a good example because we already know the current public page is fetchable, but the visible structured data is misleading and stale.

### Wendy's custom layer status

#### Source selection

Current issue:

- the existing public source appears to expose stale structured data

Next source candidates to inspect:

- official offers/coupons page
- rewards or app offer landing page
- promo/news modules on the public site
- embedded JSON blobs in the live HTML rather than only JSON-LD

What Wendy's needs:

- a source that exposes current rotating offers, not historical promo metadata

#### Fetcher strategy

Likely first pass:

- keep `requests` + `bs4`
- save the full page
- inspect inline scripts and hidden data blobs

Escalate to browser fetch only if:

- the real offers are injected client-side
- or a location selection gate hides the deal content

#### Parser rules

Wendy's parser should look for:

- deal teaser cards
- promo modules
- hidden script payloads
- expiry text
- legal terms blocks

Wendy's parser should explicitly reject:

- outdated JSON-LD promotions
- loyalty program explainer text with no actual redeemable offer

#### Deal interpretation

Wendy's likely deal patterns:

- free item with purchase
- app-only offer
- combo or meal discount
- breakfast-specific offers
- percentage or fixed-price item offers

The parser should extract:

- discounted item name
- required purchase if present
- one-time or account-limited usage
- app-only status
- participating-location wording

#### Freshness and trust rules

For Wendy's, freshness is the critical custom rule.

We should require at least one of:

- explicit current date window
- recent source wording clearly tied to an active promo
- strong current page placement with no expired terms

We should reject:

- offers with clearly expired dates
- old promo metadata still living in page markup

## Implementation Checklist For Any New Franchise

1. Find the best public source URL.

## Franchise Flags

### Burger King

Current status:

- official BK web pages are being fetched and stored
- the live `bk.com/offers`, `bk.com/offerterms`, and `bk.com/terms` responses are client-rendered shells in plain HTTP fetches
- the current normalized BK output is coming from `campaign.bk.com/royal-perks`

Important flag:

- Burger King is not primarily a `bs4 selector` problem right now
- Burger King needs a dedicated app/API or browser-context fetch layer to reach the concrete coupon cards shown in the BK web experience

What is safe today:

- keep the Royal Perks fallback records
- keep all current BK source URLs stored locally
- do not pretend the exact meal coupons are already being scraped

Next Burger King layer:

- inspect the BK web app request flow
- identify the required region/context headers or browser session state
- then add a BK-specific API/browser fetcher before further parser work
2. Save raw snapshots from that source.
3. Confirm whether the useful data is static HTML, embedded JSON, or JS-rendered.
4. Build a chain-specific parser.
5. Add chain-specific freshness filters.
6. Parse item names and conditions into the shared schema.
7. Validate output manually in the visualizer.
8. Only then move to item linking and evaluation.

## Working Rule

For each new franchise, do not try to solve:

- source finding
- parsing
- interpretation
- freshness

all generically.

Those are the custom layers.

What should stay generic is everything after normalized deals are produced.
