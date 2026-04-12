# Deal Sourcing Architecture

We want a pipeline that keeps fast-food deal data isolated, inspectable, and easy to evolve chain by chain.

## Layers

### 1. Source inventory

For each franchise we track:

- the public offers page
- rewards or coupon landing pages
- future location pages or store locators

Each franchise gets its own scraper module because the HTML shape, embedded metadata, and deal wording differ across chains.

### 2. Raw fetch and snapshot

Every crawl writes raw source material before parsing:

- `scrapers/data/raw/<chain>/<crawl_id>/<source>.html`
- `scrapers/data/raw/<chain>/<crawl_id>/<source>.metadata.json`

This lets us:

- debug selector drift when a site changes
- re-parse historical snapshots without re-fetching
- compare public page changes over time

### 3. Franchise parser

Each scraper:

- fetches the configured source pages
- writes raw source documents locally
- passes those raw documents into the parser layer
- returns normalized `DealRecord` objects

The initial starter set is burger-heavy:

- McDonald's
- Burger King
- Wendy's
- Jack in the Box
- Carl's Jr.
- Hardee's
- Sonic Drive-In
- Whataburger

### 4. Normalization

Every parsed deal is written to:

- `scrapers/data/normalized/<chain>/<crawl_id>.json`
- `scrapers/data/normalized/<chain>/latest.json`

This is the contract the future API layer will read.

Minimum deal fields:

- chain name and slug
- source page name and URL
- title and summary
- price text or offer text
- redemption channel
- date window if present
- terms if present
- confidence

### 5. Quality gate

Before we expose deals to users we should add:

- duplicate detection
- expiry filtering
- low-confidence review queue
- location applicability checks

### 6. Future downstream layers

Once deal sourcing is stable, the next layers are:

- location matching against nearby stores
- API endpoints for search and filters
- mobile UI and map handoff

## Why raw and normalized data are separate

We do not want downstream app code reading live HTML directly. Scrapers are brittle by nature, so we isolate them from the rest of the product:

- raw snapshots are for scraper debugging
- normalized JSON is for product features
- a future database importer should read normalized outputs after parsing

## Parser boundary

The parser now lives in the top-level `parser/` folder.

Current flow:

- scraper fetches HTML
- scraper stores raw snapshot
- parser consumes a `RawSourceDocument`
- parser emits normalized deals

Future flow:

- scraper fetches HTML
- scraper stores raw snapshot or raw database record
- database layer stores raw source documents
- parser reads raw records from the database
- parser emits normalized deals into a downstream table

That separation keeps the rest of the app stable even when one franchise parser breaks.
