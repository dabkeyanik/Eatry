# Running Eatry on the web

The Flutter app builds and runs in a browser. Same codebase, same Supabase
backend — no separate frontend.

The site root (`/`) is owned by the marketing/SEO site (`website/`, plain
static HTML — Flutter renders to canvas and isn't crawlable, see "SEO"
below). This app is mounted at **`/app`**: `main.dart` calls
`usePathUrlStrategy()` for path-based (non-hash) routing, and it's built
with `--base-href=/app/` so its own asset/route resolution expects to be
served from that sub-path. `routing.dart`'s deal/brand link patterns are
`/app/deals/<id>` and `/app/brand/<slug>` accordingly.

## Build

```bash
flutter build web --base-href=/app/ --dart-define-from-file=.env
```

Output lands in `build/web/`. Local dev with hot reload (no `/app` prefix
needed locally — that's a production-serving concern, not a routing one):

```bash
flutter run -d chrome --dart-define-from-file=.env
```

## Deploying

`build/web/` is a static bundle — any static host works, so long as it's
served from a path matching whatever `--base-href` it was built with.

**One required host setting: SPA rewrites.** Deal links like `/app/deals/1234`
are client-side routes with no file on disk, so an unconfigured host returns
404 and every shared link dies. Render does not read `web/_redirects` (that
covers Cloudflare Pages/Netlify only) — it's covered by `render.yaml` instead.

### Render

[`render.yaml`](../render.yaml) at the repo root defines one combined
service (`eatry-web`) serving the marketing site at `/` and this app at
`/app`. In Render: **New → Blueprint**, point it at this repo, and it will
prompt for `SUPABASE_URL` and `SUPABASE_ANON_KEY` (the gitignored `.env` is
never needed).

The blueprint's `buildCommand` runs the repo-root
[`tool/render_build.sh`](../tool/render_build.sh), which assembles the
combined output; that script delegates the Flutter half to this directory's
own [`tool/render_build.sh`](tool/render_build.sh), which fetches a Flutter
SDK (Render's build image has none) and is **pinned to Flutter 3.41.7**
rather than tracking `stable`, so a Flutter release cannot silently change
what production builds from — bump that constant deliberately.

The blueprint also sets `SKIP_INSTALL_DEPS=true`: the repo root has a
`pyproject.toml`, and without it Render tries to install Python dependencies
before the build command runs.

First deploy takes a few minutes, most of it cloning the Flutter SDK.

Google sign-in on web needs no extra setup beyond what a plain Flutter web
deploy already required (see below) — deliberately, since a Supabase
dashboard change isn't always something this project can make on demand.

## Google sign-in and Supabase's redirect allowlist

Google OAuth returns to a URL, and Supabase only honours URLs on its
allowlist. `_googleCallbackUrl` in `api_service.dart` deliberately sends web
users back to the **bare origin** (`Uri.base.origin` + `/`), not `/app/` —
even though `/app/` is where the app actually lives now. Two reasons:

1. The bare origin is the URL that was already on the allowlist from before
   the marketing site took over `/` — nothing new to add for an existing
   deploy.
2. Adding `/app/` requires a Supabase dashboard change, which isn't always
   available to make on demand.

Instead, the marketing homepage (`website/generate.py`'s
`OAUTH_FORWARD_SCRIPT`, inlined into `website/index.html`) detects an OAuth
callback landing on it — `?code=...` in the query string, since
`supabase_flutter` defaults to the PKCE flow (GoTrue's own
`_isAuthCallbackDeeplink` check) — and forwards to `/app/` client-side,
preserving the query string/hash. The Flutter app's own Supabase client
picks up the session there exactly as it would have if Google had redirected
directly to `/app/`.

If the allowlist is empty or wrong (e.g. a fresh Supabase project, or a new
custom domain), add the **bare origins**, no `/app/` suffix, in
**Supabase → Authentication → URL Configuration → Redirect URLs**:

```
http://localhost:PORT/          # whatever port `flutter run -d chrome` picks
https://eatry-web.onrender.com/ # your actual Render URL
https://your-domain.com/        # any custom domain
```

(Local dev has no marketing site in front of it — `flutter run -d chrome`
serves the app at the bare origin directly, so the forward script isn't
needed there; the callback lands on the running app either way.)

The mobile builds keep using `com.foodeals.app://login-callback/`; the app picks
the right one per platform, so this does not affect iOS or Android.

## Behaviour that differs from mobile

| Area | On web |
| --- | --- |
| Delivery buttons | A browser cannot open the DoorDash/Uber Eats **app**, so these open the web listing instead. |
| Uber Eats from a shared link | `get_deal_detail` does not return `store_external_id`, which the Uber deep link needs. Reached from a deal link (rather than tapped from a list), Uber Eats shows "couldn't open"; DoorDash still works via the brand slug. |
| Location | Uses the browser Geolocation API, which requires HTTPS (localhost is exempt) and shows the browser's own permission prompt. |
| SMS share | `sms:` links are a no-op on most desktop browsers. |
| Layout | Content is capped at 520px and centred on wide screens; the layouts are phone-first. |
| SEO | Flutter renders to canvas, so pages are not crawlable and link previews are generic — see the static Open Graph tags in `web/index.html`. This is why `/` is owned by the separate, plain-HTML marketing site (`website/`) instead — see [`website/README.md`](../website/README.md). |
