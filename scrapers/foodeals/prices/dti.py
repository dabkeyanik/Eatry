"""National typical menu prices from Drive Thru Index.

Drive Thru Index (drivethruindex.com) reads every US restaurant's pickup
prices from each chain's own ordering app daily. Each restaurant has a page
with its full menu, and says how its prices compare with the chain's
typical (median) restaurant on a fixed basket ("5% below the typical Burger
King in the US"). Its figures are "free to quote with attribution"; every
price written from here carries the restaurant page's URL, and the site
credits Drive Thru Index.

How a national price is built, per chain:
  1. From cities.csv (per city, per chain, an index where 100 is the
     national typical restaurant), take cities whose index for the chain is
     within a point or two of 100, at most one per state.
  2. For each, open the chain's page for that state, which links one
     restaurant per city, and then that restaurant's page.
  3. Keep a restaurant only if its own page puts it within
     MAX_BASKET_GAP_PCT of typical.
  4. An item's price is the median across the kept restaurants
     (`median_low`, so it is a price a register actually charged), and only
     when at least MIN_STORES of them sell it.

Why not the per-item pages (/items/<chain>/<item>), which give the true
median across every store? They exist only for each chain's 60 most
popular items, mostly drinks and sides: 126 of the 322 ranked items
(2026-12-27). The restaurant pages cover the whole menu.

Fetching is polite: FETCH_DELAY_S between requests, about 15 requests per
chain. robots.txt allows these pages (it disallows only /api/).
"""

from __future__ import annotations

import csv
import html as html_lib
import io
import re
import statistics
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

BASE = "https://drivethruindex.com"
USER_AGENT = "eatry-price-check (+https://eatry-web.onrender.com/built/)"
FETCH_DELAY_S = 1.5

TARGET_STORES = 5        # stop looking once this many restaurants are kept
MAX_STORE_TRIES = 9      # restaurant pages opened per chain, at most
MAX_REQUESTS = 24        # all pages (state + restaurant) per chain, at most
MAX_BASKET_GAP_PCT = 3   # a kept restaurant is within this of typical
MIN_STORES = 3           # an item needs a price from at least this many
CITY_INDEX_BAND = 2      # cities.csv index within 100 +/- this

# Eatry brand slug -> (cities.csv column prefix, URL slug on the site).
# McDonald's (only the Big Mac), Subway, Panera and Dave's Hot Chicken are
# not covered in the US.
CHAINS: dict[str, tuple[str, str]] = {
    "arby_s": ("arbys", "arbys"),
    "burger_king": ("burgerking", "burger-king"),
    "carl_s_jr": ("carlsjr", "carls-jr"),
    "chick_fil_a": ("chickfila", "chick-fil-a"),
    "del_taco": ("deltaco", "del-taco"),
    "domino_s": ("dominos", "dominos"),
    "el_pollo_loco": ("elpolloloco", "el-pollo-loco"),
    "hardee_s": ("hardees", "hardees"),
    "jack_in_the_box": ("jackinthebox", "jack-in-the-box"),
    "kfc": ("kfc", "kfc"),
    "panda_express": ("pandaexpress", "panda-express"),
    "popeyes": ("popeyes", "popeyes"),
    "raising_cane_s": ("raisingcanes", "raising-canes"),
    "sonic_drive_in": ("sonic", "sonic"),
    "taco_bell": ("tacobell", "taco-bell"),
    "wendy_s": ("wendys", "wendys"),
    "whataburger": ("whataburger", "whataburger"),
    "wingstop": ("wingstop", "wingstop"),
    "zaxby_s": ("zaxbys", "zaxbys"),
}

STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}


def state_slug(code: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", STATE_NAMES[code].lower()).strip("-")


def city_key(name: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", html_lib.unescape(name).lower()))


def name_key(name: str) -> str:
    """How two spellings of one menu name are compared."""
    s = html_lib.unescape(name).lower()
    s = s.replace("&", " and ").replace("½", " half ").replace("’", "'").replace("‘", "'")
    s = re.sub(r"[®™©]", "", s)
    s = s.replace("'", "")
    return " ".join(re.findall(r"[a-z0-9]+", s))


@dataclass
class StoreMenu:
    url: str
    checked_on: date | None
    gap_pct: float | None              # + above typical, - below, None unknown
    prices: dict[str, float] = field(default_factory=dict)  # DTI name -> pickup price


_ROW_RE = re.compile(
    r'<tr><td>(?:<a [^>]*>)?([^<]+)(?:</a>)?</td><td class="num">\$([0-9]+\.[0-9]{2})</td>'
)
_CHECKED_RE = re.compile(r"Pickup prices from the [^<]*? app, checked (\d{4}-\d{2}-\d{2})")
_GAP_RE = re.compile(r"(\d+(?:\.\d+)?)% (below|above) the typical")


def parse_restaurant(page: str, url: str = "") -> StoreMenu:
    """A restaurant page -> its menu. A name the page lists at two
    different prices (sizes it doesn't name) is left out: it can't be
    matched to one item."""
    checked = _CHECKED_RE.search(page)
    gap: float | None = None
    m = _GAP_RE.search(page)
    if m:
        gap = float(m.group(1)) * (-1 if m.group(2) == "below" else 1)
    elif re.search(r"the same as the typical|in line with the typical", page):
        gap = 0.0
    start = page.find("Full menu with prices")
    seen: dict[str, set[float]] = {}
    for name, price in _ROW_RE.findall(page[start:] if start >= 0 else ""):
        seen.setdefault(html_lib.unescape(name).strip(), set()).add(float(price))
    prices = {n: next(iter(p)) for n, p in seen.items() if len(p) == 1}
    return StoreMenu(
        url=url,
        checked_on=date.fromisoformat(checked.group(1)) if checked else None,
        gap_pct=gap,
        prices=prices,
    )


_STATE_ROW_RE = re.compile(
    r'<tr><td><a href="/prices/[^"#]+#[^"]+">([^<]+)</a></td>.*?'
    r'<a href="(/restaurants/us/[^"]+)">',
)


def parse_state_page(page: str) -> dict[str, str]:
    """A chain's state page -> {city key: one restaurant's path}."""
    out: dict[str, str] = {}
    for row in page.split("</tr>"):
        m = _STATE_ROW_RE.search(row + "</tr>")
        if m:
            out.setdefault(city_key(m.group(1)), m.group(2))
    return out


def pick_cities(
    cities_csv: str, csv_key: str, band: int = CITY_INDEX_BAND, per_state: int = 3,
) -> list[tuple[str, str]]:
    """Cities whose index for the chain is within `band` of 100: every
    state's closest city first, then every state's second, and so on (up to
    `per_state`), so a chain in only a few states (Carl's Jr., El Pollo
    Loco) still has enough to choose from while a national chain is spread
    across states. Ties sort by name, so the choice is stable run to run."""
    by_state: dict[str, list[tuple[float, str]]] = {}
    for row in csv.DictReader(io.StringIO(cities_csv)):
        state = (row.get("state") or "").strip().upper()
        city = (row.get("city") or "").strip()
        raw = (row.get(f"{csv_key}_index") or "").strip()
        if state not in STATE_NAMES or not city or not raw:
            continue
        try:
            gap = abs(float(raw) - 100)
        except ValueError:
            continue
        if gap <= band:
            by_state.setdefault(state, []).append((gap, city))
    out: list[tuple[str, str]] = []
    for rank in range(per_state):
        tier = []
        for state, cities in by_state.items():
            cities.sort()
            if rank < len(cities):
                tier.append((cities[rank][0], state, cities[rank][1]))
        out += [(state, city) for _, state, city in sorted(tier)]
    return out


def typical_prices(menus: list[StoreMenu], min_stores: int = MIN_STORES) -> dict[str, tuple[float, int]]:
    """DTI name -> (median_low price, number of restaurants)."""
    by_key: dict[str, list[tuple[str, float]]] = {}
    for menu in menus:
        for name, price in menu.prices.items():
            by_key.setdefault(name_key(name), []).append((name, price))
    out: dict[str, tuple[float, int]] = {}
    for rows in by_key.values():
        if len(rows) >= min_stores:
            name = min(r[0] for r in rows)
            out[name] = (statistics.median_low(r[1] for r in rows), len(rows))
    return out


class Fetcher:
    """GET with a fixed delay between requests and an optional disk cache
    (for development: re-running a proposal shouldn't re-fetch)."""

    def __init__(self, cache_dir: str | Path | None = None, delay_s: float = FETCH_DELAY_S):
        self.cache = Path(cache_dir) if cache_dir else None
        self.delay_s = delay_s
        self._last = 0.0
        self.requests = 0

    def get(self, path: str) -> str:
        if self.cache:
            f = self.cache / (re.sub(r"[^A-Za-z0-9._-]+", "_", path.strip("/")) or "index")
            if f.exists():
                return f.read_text(encoding="utf-8")
        wait = self._last + self.delay_s - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(BASE + path, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                text = resp.read().decode("utf-8")
        finally:
            self._last = time.monotonic()
            self.requests += 1
        if self.cache:
            self.cache.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
        return text


@dataclass
class ChainPrices:
    brand_slug: str
    checked_on: date | None
    stores: list[StoreMenu]
    rejected: list[str]                 # restaurant URLs left out, with why
    prices: dict[str, tuple[float, int]]


def chain_prices(brand_slug: str, cities_csv: str, fetcher: Fetcher) -> ChainPrices:
    csv_key, url_slug = CHAINS[brand_slug]
    stores: list[StoreMenu] = []
    rejected: list[str] = []
    tries = 0
    start = fetcher.requests
    for state, city in pick_cities(cities_csv, csv_key):
        if (len(stores) >= TARGET_STORES or tries >= MAX_STORE_TRIES
                or fetcher.requests - start >= MAX_REQUESTS):
            break
        try:
            links = parse_state_page(fetcher.get(f"/brands/{url_slug}/{state_slug(state)}"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:  # the chain has no page for that state
                continue
            raise
        path = links.get(city_key(city))
        if not path:
            continue
        tries += 1
        menu = parse_restaurant(fetcher.get(path), BASE + path)
        if menu.gap_pct is None or abs(menu.gap_pct) > MAX_BASKET_GAP_PCT:
            rejected.append(f"{BASE + path} (basket {menu.gap_pct}% vs typical)")
        elif not menu.prices:
            rejected.append(f"{BASE + path} (no menu rows)")
        else:
            stores.append(menu)
    dates = [m.checked_on for m in stores if m.checked_on]
    return ChainPrices(
        brand_slug=brand_slug,
        checked_on=min(dates) if dates else None,
        stores=stores,
        rejected=rejected,
        prices=typical_prices(stores),
    )


# ---- matching Eatry's items to Drive Thru Index names ----------------------
#
# A reviewed file per chain, prices/data/dti/<brand_slug>.json, like the
# nutrition pipeline's ffn files: `dti-propose` writes it, a person reviews
# it, and the weekly `dti-prices` run writes prices only for rows whose
# status is "accepted". Statuses:
#   accepted   - write this price (an exact name match is accepted outright)
#   review     - a likely match, waiting for a person
#   excluded   - a person decided the names are different items
#   unmatched  - nothing close on Drive Thru Index's menu
# A re-proposal keeps every accepted or excluded decision.

DATA_DIR = Path(__file__).parent / "data" / "dti"
_COMBO_WORDS = {"meal", "combo", "box", "bundle", "family", "pack", "jr meal", "kids"}


def _tokens(name: str) -> set[str]:
    return set(name_key(name).split())


def _is_combo(name: str) -> bool:
    key = name_key(name)
    return any(re.search(rf"\b{w}\b", key) for w in _COMBO_WORDS)


def propose_matches(
    items: list[tuple[str, str]],
    dti_names: list[str],
    previous: dict[str, dict] | None = None,
) -> list[dict]:
    """items: (canonical_key, name). Returns one row per item."""
    previous = previous or {}
    by_key: dict[str, str] = {}
    for n in dti_names:
        by_key.setdefault(name_key(n), n)
    rows = []
    for ckey, name in items:
        old = previous.get(ckey)
        if old and old.get("status") in ("accepted", "excluded") and old.get("how") != "exact":
            rows.append({**old, "name": name})
            continue
        exact = by_key.get(name_key(name))
        if exact:
            rows.append({"canonical_key": ckey, "name": name, "dti_name": exact,
                         "status": "accepted", "how": "exact"})
            continue
        mine = _tokens(name)
        best, best_score = None, 0.0
        for n in dti_names:
            if _is_combo(n) and not _is_combo(name):
                continue
            theirs = _tokens(n)
            score = len(mine & theirs) / len(mine | theirs) if mine | theirs else 0.0
            if score > best_score or (score == best_score and best and n < best):
                best, best_score = n, score
        if best and best_score >= 0.5:
            rows.append({"canonical_key": ckey, "name": name, "dti_name": best,
                         "status": "review", "how": f"tokens {best_score:.2f}"})
        else:
            rows.append({"canonical_key": ckey, "name": name, "dti_name": None,
                         "status": "unmatched", "how": None})
    return rows


def load_matches(brand_slug: str, data_dir: Path = DATA_DIR) -> list[dict]:
    import json

    path = data_dir / f"{brand_slug}.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))["rows"]


def accepted_prices(rows: list[dict], prices: dict[str, tuple[float, int]]) -> tuple[list[tuple[str, float, bool]], list[str]]:
    """Accepted rows -> ([(canonical_key, price, jump_reviewed)], [names
    whose DTI item had no typical price this run]). `jump_reviewed` is a
    row's "allow_jump": a person checked that a big change from the old
    price is a correction (a stale or promo price), not a mismatch."""
    out, missing = [], []
    for row in rows:
        if row.get("status") != "accepted":
            continue
        hit = prices.get(row["dti_name"])
        if hit is None:
            missing.append(row["name"])
        else:
            out.append((row["canonical_key"], hit[0], bool(row.get("allow_jump"))))
    return out, missing
