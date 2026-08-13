# website/

Eatry's marketing + SEO site. Plain, hand-written static HTML/CSS — no
build step, no framework. Deployed as its own Render static site
(`eatry-site` in `render.yaml`), separate from the Flutter app (`eatry-web`).

## Why this exists as a separate service

`food_deals/` (the Flutter app) renders to canvas, so it isn't crawlable and
its link previews are generic — see `food_deals/WEB.md`. This site exists to
be the crawlable, shareable surface: real HTML a search engine and a link
preview can read, sourced from the same ranking data the app shows.

## Current state

Homepage only (`index.html`), implementing the design from the Eatry Figma
Make file. Content on it (deal titles, prices, metrics) is static placeholder
copy matching that design — not yet wired to live Supabase data.

Planned next (not built yet):
- `/deals` — full ranked deal index, pulling from `get_top_deals`
- `/deals/<brand>` — per-brand rankings
- `/deals/<slug>` — individual deal detail, matching the app's share-link content
- `/about` — methodology page

Once those exist, `index.html`'s nav (`/deals`, `/about`, footer `/privacy`,
`/terms`) will resolve; right now those links 404.

## Assets

`fonts/` and `favicon.png`/`og-image.png` are copied from
`food_deals/assets/fonts/` and `food_deals/web/` respectively, so the site
uses the exact same type and brand marks as the app rather than
approximations. If those change in the Flutter app, copy them here again.
