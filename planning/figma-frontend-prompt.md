# FoodDeals Figma Frontend Prompt

Use the prompt below to generate a high-fidelity mobile frontend concept for the FoodDeals app in Figma.

## Prompt

Design a polished, modern mobile app called `FoodDeals` that helps users find the best nearby fast-food deals, compare value, nutrition, and distance, then hand off to a maps app to go get the deal.

Create a consumer-facing iPhone app concept with a strong product feel, not a generic wireframe. The app should feel practical, fast, trustworthy, and a little bold. Avoid a bland startup dashboard look. Prioritize scanability, deal confidence, and food-driven visual appeal.

### Core Product Concept

The app finds local fast-food deals near the user and helps them answer:

- What is the best deal near me right now?
- Which deal best matches what I want to eat?
- Which option gives me the best calories or protein for the money?
- Which store is worth driving to?

### Visual Direction

- Mobile-first iOS app design
- Bright, energetic, food-friendly visual system
- Clean typography with strong hierarchy
- Modern cards, soft radius, crisp shadows, confident color use
- Use branded chain icons or placeholder brand chips for restaurants
- Do not make it look purple-heavy or overly dark
- Use an intentional mix of warm neutrals, bright deal highlights, and clean map colors
- The UI should feel premium but fast, like a real consumer app that people would actually use weekly

### Main Screens To Design

#### 1. Home / Nearby Deals

Design the primary screen where users land.

Include:

- top search bar with placeholder like `Search chicken, pizza, burgers, protein...`
- location chip showing current area
- quick filter chips:
  - Open now
  - Under $10
  - High protein
  - Low calorie
  - Closest
- featured module called `Best deal nearby`
- scrollable list of nearby deal cards
- bottom navigation

Each deal card should show:

- restaurant logo or icon
- store name
- distance
- deal title
- short description
- effective price
- calories
- protein grams
- price per calorie
- price per protein gram
- badges like:
  - App required
  - New user only
  - Open now
  - Updated 2h ago

Make the cards visually rich and easy to compare at a glance.

#### 2. Map View

Design a map screen with deal pins.

Include:

- branded map pins or icons for each chain
- small price badges on pins where helpful
- a bottom sheet with the selected deal
- toggle between `Map` and `List`
- floating filter button
- small legend or visual cues for best-value vs closest

The map should feel useful, not decorative.

#### 3. Search Results / Smart Search

Design a screen for a search like `chicken pizza`.

The UI should show:

- parsed search intent near the top
- one highlighted `Best match nearby`
- explanation text like:
  - `Best match for chicken under $10, open now, 1.2 miles away`
- alternate results below
- ability to sort by:
  - Best match
  - Cheapest
  - Highest protein
  - Closest

This screen should make the ranking feel intelligent and transparent.

#### 4. Deal Detail Screen

Design a detailed view for one deal.

Include:

- large deal header
- restaurant branding
- store location and hours
- redemption requirements
- deal confidence / freshness
- nutrition breakdown:
  - calories
  - protein
  - carbs
  - fat
- value breakdown:
  - effective price
  - price per calorie
  - price per protein gram
  - estimated savings
- CTA buttons:
  - Open in Maps
  - View Source
  - Save Deal

This screen should feel credible and practical, not flashy.

#### 5. Filters Screen / Bottom Sheet

Design a filter experience that feels powerful but simple.

Include:

- distance slider
- chain selection
- price range
- calorie range
- protein minimum
- open now toggle
- app-only allowed toggle
- new-user deals toggle
- meal type tags:
  - breakfast
  - burger
  - chicken
  - pizza
  - dessert

#### 6. Saved / Watchlist Screen

Design a screen for saved deals or favorite searches.

Include:

- saved deals
- favorite chains
- saved search intents like:
  - cheap burger
  - high protein lunch
  - breakfast under $6

### Information Architecture

Use a bottom navigation with tabs such as:

- Home
- Map
- Search
- Saved
- Profile

### Product Behaviors To Reflect In The UI

- Deals can be app-only
- Deals may require a minimum spend
- Some deals are only for participating locations
- Freshness matters and should be visible
- Distance should influence perceived value
- Nutrition and value metrics are first-class features, not hidden details

### Key Metrics To Surface In The Design

Make these metrics feel native to the UI:

- effective price
- calories
- protein grams
- price per calorie
- price per protein gram
- distance
- estimated savings

### Tone of Copy

Use concise, product-ready interface copy.
The tone should feel helpful, sharp, and trustworthy.
Avoid goofy marketing language.

### Design Goal

The final concept should clearly communicate that this is not just a coupon app.
It is a smart local food decision app that combines deals, nutrition, distance, and search intent to help users choose the best option fast.

Make it feel like a launch-ready startup product with real differentiation.
