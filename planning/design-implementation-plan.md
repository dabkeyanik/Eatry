# Eatry Redesign — Implementation Plan

Plan for building the Figma Make redesign (`Design Interface.make`, exported
2026-08-03) into the Flutter app.

The `.make` file is a zip. The design lives in `ai_chat.json` as a React
prototype: `src/app/App.tsx` (~1,200 lines, every screen), `src/styles/theme.css`
(tokens) and `src/styles/fonts.css`. Extract with any unzip tool — the TSX is the
real spec, more precise than the `canvas.fig` render.

---

## 1. What the redesign actually changes

The brand is unchanged: coral, peach and the lilac background all survive. What
changes is **hierarchy**. Today every element on a deal card reads at the same
weight. The redesign makes the *value ranking* the hero:

- Each card leads with its **rank** (`#1`, `#2`) in large mono type, colour-coded
  gold / silver / bronze for the top three.
- Each card ends with the **metric value** for the active ranking mode, also in
  large mono coral, with its unit underneath (`g/$`, `kcal/$`, `score`).
- Price, savings, protein and calories become supporting detail.

Numbers are set in **JetBrains Mono**, body copy in **DM Sans**. That single
choice does most of the work — it makes the metrics read as data rather than as
marketing.

---

## 2. Design tokens

| Token | Value | Use |
| --- | --- | --- |
| Coral | `#F67754` | Primary, metric values, active states |
| Peach | `#F0C1B4` | Input fills, secondary buttons |
| Lilac | `#F7F3FB` | App background, stat-block fills |
| White | `#FFFFFF` | Cards, surfaces |
| Chip | `#ECECEC` | Neutral chips, progress track |
| Green | `#2D9B6F` | Savings, success, protein stat |
| Amber | `#E8A020` | Calories stat, warnings |
| Blue | `#4A90D9` | Data-viz accent |
| Destructive | `#E53935` | Errors |
| Rank 1/2/3 | `#C9A227` / `#7A8590` / `#B87250` | Rank numerals (coral past 3rd) |

Radii: cards `24`, inner blocks `16`, inputs `16`, buttons/chips fully rounded.
Card shadow: `0 2px 12px rgba(0,0,0,0.05)`.

Type scale (DM Sans unless noted):

| Role | Size / weight |
| --- | --- |
| Display | 36 / 800 |
| Heading | 24 / 800 |
| Subhead | 18 / 700 |
| Body semibold | 15 / 600 |
| Body | 14 / 400 |
| Caption | 12 / 500 |
| Micro label | 10 / 700, uppercase, wide tracking |
| Metric value | 24–42 / 700–900, **JetBrains Mono** |

---

## 3. Gap analysis — design vs. what the backend can supply

This is the part that decides scope. Sorted by risk.

### 3.1 "Lean score /100" — needs a product decision. Blocking.

The design shows a 0–100 **Lean score** with a gradient progress bar on the deal
detail, and uses it as a ranking mode. Nothing in the backend produces it.

Today `lean_protein` maps to `protein_per_calorie` (`api_service.dart`
`_mapMetric`), which is a small decimal — the live API returns `0.058` for a
Wendy's deal. It cannot be shown as "72/100".

The mock values are not a straight ratio either: McDouble is 22 g / 400 kcal =
0.055, but the design labels it `72`. So the score is invented and **we have to
define it**. Options:

1. **Fixed-scale normalisation** (recommended). Map `protein_per_calorie` from a
   realistic range onto 0–100 — roughly `0.02 → 0`, `0.10 → 100`, clamped. Stable
   across sessions, comparable between screens, computable client-side with no
   migration.
2. **Min–max across the result set.** Best deal always 100. Simple, but a deal's
   score changes as the list changes, which is confusing on the detail screen.
3. **Compute in Postgres** and return it from `get_top_deals` / `get_deal_detail`.
   Cleanest long-term, needs a migration and a backfill.

Start with option 1 behind a single function so it can move server-side later.
**Someone needs to pick the bounds** — they're a product judgement about what
counts as a lean meal.

### 3.2 Third ranking mode — small

Design exposes three modes: Lean Protein, Protein/$, Calories/$. The app only
renders two chips (`home_screen.dart` ~line 1013). `calories_per_dollar` is
already supported end to end — this is adding a chip.

### 3.3 City name in the header — medium

Design headers read `📍 San Francisco, CA`. The app has lat/lng from geolocator
but never reverse-geocodes. Either add the `geocoding` package (note: browser
support is limited, so web needs a fallback), or replace with a neutral label
like "Deals near you". Recommend the latter for now.

### 3.4 Filter button — defer

The deals list has a `Filter` control. There is no filter API beyond
`p_brand_slugs`. Either build filters properly (backend work) or leave it out —
do not ship a dead button.

### 3.5 Notification bell — defer

Header shows a bell, and More Hub has a "Deal alerts" toggle. There is no push
infrastructure. Leave the toggle as a stored preference; omit the bell.

### 3.6 Available with no backend work

- **Rank position** — `overall_rank` / `brand_rank` already returned.
- **Savings %** — `savings / regular_price`.
- **Protein / calorie chips** — on `DealSummary`.
- **Evaluated-options rows** (per-option protein, kcal, price, g/$) — all on
  `DealOptionResult`.
- **Badges** — derive from `requiresApp`, `requiresLoyalty`, `dealType ==
  'coupon_image'`.

---

## 4. Phases

### Phase 0 — Foundation

1. Bundle **DM Sans** (300–800) and **JetBrains Mono** (400–700) into
   `assets/fonts/` and declare them in `pubspec.yaml`. Do **not** rely on the
   Google Fonts CDN the prototype uses — it breaks offline, adds a render-blocking
   request on web, and mobile can't use it at all.
2. Replace `lib/constants.dart` with `lib/theme/tokens.dart` (colours, radii,
   spacing, type scale) plus `lib/theme/app_theme.dart` building a Material 3
   `ThemeData`. Keep the old `primary` / `body` names as deprecated aliases so the
   app keeps compiling while screens migrate.
3. Add `leanScore(double? proteinPerCalorie)` in one place (§3.1).

Nothing visual ships here. Everything after depends on it.

### Phase 1 — Component library (`lib/widgets/`)

Build and unit-test in isolation before touching screens:

| Widget | Notes |
| --- | --- |
| `DealCard` | The centrepiece. Rank numeral, brand/title, price row, nutrition chips, metric value. Needs a `compact` variant for the map sheet. |
| `BadgeChip` | Outlined pill + icon: app required / coupon / loyalty. |
| `StatBlock` | Micro label + mono value + unit, tinted fill. |
| `MetricValue` | Mono numeral + unit, shared by card and detail. |
| `LeanScoreBar` | Label, `n/100`, peach→coral gradient track. |
| `PillButton` | Primary / secondary / tertiary, loading + disabled states. |
| `AppTextField` | Peach fill, 16 radius, optional leading icon, error state. |
| `RankModeSelector` | Segmented chips, used on search and map. |
| `EmptyState` | Emoji, title, subtitle — four variants for the Saved tabs. |
| `SkeletonCard` | Shimmer placeholder replacing today's spinners. |

`lib/widgets/responsive.dart` already exists and matches the design's desktop
rule (520px centred column for app screens, full width for marketing), so it
carries over unchanged.

### Phase 2 — Screens

Ordered by value. Each is independently shippable.

1. **Home — Search.** The main event. New header, coral hero card with embedded
   search + ranking chips, quick-search row, `N deals ranked by X` count, list of
   `DealCard`s. Wire the third ranking mode.
2. **Deal Detail.** Header with brand/title + save/share, hero price card with
   savings % and large rank numeral, three `StatBlock`s, lean-score bar,
   evaluated-options list, then actions (Claim, DoorDash/Uber Eats, Share).
3. **Saved / Activity.** Four tabs (Saved, Activity, Claimed, Archived) with a
   designed empty state each.
4. **Landing.** Restyle to the new type scale; the two-column desktop layout
   already built stays.
5. **Login / Signup.** New inputs and buttons; the desktop card already exists.
6. **Profile Setup.** Restyle the 4-step wizard, emoji tag grid, goal cards.
7. **More Hub.** Grouped settings list in the new card style.
8. **Home — Map.** Last: pins carry rank badges, and the bottom sheet uses the
   compact card. Most fiddly, least changed by the redesign.

### Phase 3 — States

The prototype designs loading, empty and error explicitly. Apply across all data
screens: skeletons instead of spinners, designed empties, and a real error state
(the Supabase outage on 2026-08-03 showed what users would otherwise get).

### Phase 4 — Verification

- Widget tests per component (rank colours, metric formatting, badge derivation).
- Golden tests for `DealCard` in all three ranking modes.
- Extend `test/responsive_layout_test.dart` to the rebuilt screens.
- Re-check every screen at 390×844 and 1440×900.
- Full `flutter analyze` + `flutter test` before each phase merges.

---

## 5. Sequencing note

Phase 0 and 1 are prerequisites for everything. Phase 2 items are independent of
each other, so screens can ship one per PR rather than as one large rewrite —
worth doing, since the app is live on Render and each merge auto-deploys.

## 6. Open questions

1. **Lean score bounds** (§3.1) — blocking for the ranking mode and detail bar.
2. **Filter** — build it, or drop it from the design?
3. **City name** — add reverse geocoding, or use "Deals near you"?
4. **Dark theme** — the prototype is light-only. In scope?
