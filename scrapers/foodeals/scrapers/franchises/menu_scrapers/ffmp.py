"""
ffmp.py — the one parser for fastfoodmenuprices.com, shared by every menu scraper.

Every chain's prices (and, for most chains, its item list) come from one
third-party site. Until 2026-12 each of the 18 menu scrapers carried its own
copy of a parser for that site's old table layout: single-cell `<tr>` section
headers followed by `name | size | price` rows. The site was redesigned around
then, and every copy silently parsed zero rows at once — the scheduled menu
run kept "succeeding" with 0 items per chain for months.

This module replaces those copies with one parser that reads both layouts:

- **Current layout** (`tr.ffmp-menu__row`): one `<table>` per section, the
  section named by the nearest preceding `<h2>/<h3>`. Each row has an
  `.ffmp-menu__item-name` span (followed by a marketing description we
  ignore), an `.ffmp-menu__price` cell, and optionally calories/macros.
- **Legacy layout**, still served by a few secondary pages (McDonald's
  breakfast/McCafé page as of 2026-12): plain rows whose first cell is the
  name and whose first `$x.xx` anywhere in the row is the price.

`FfmpMenuScraper` is the shared scraper built on top: item list + prices from
one page, USDA fallback nutrition, the same exact-then-fuzzy price lookup each
copy had. A chain module subclasses it and overrides only what is actually
chain-specific (its name cleaning, category inference, skip words, sections).

Parsing returns *every* row; deciding which rows are bundles is
`is_bundle_section`'s / the scraper's job, so a change of skip policy never
needs a parser change.
"""

from __future__ import annotations

import difflib
import logging
import re
import unicodedata
from dataclasses import dataclass

import requests
from bs4 import BeautifulSoup

from ....models import MenuItem, utc_now_iso
from ....usda_client import USDAClient

log = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

TRADEMARK_RE = re.compile(r"[®™°*^]")
_PRICE_RE = re.compile(r"\$\s*(\d+(?:\.\d{2})?)")
_MACRO_RE = re.compile(r"(\d+(?:\.\d+)?)")
_LEGACY_HEADER_NAMES = {"food", "item", "items", "menu item", "drinks", "beverages"}

# Sections that sell several items as one purchase. Their rows are not a
# single item's price, so they are never menu items or price candidates.
# Matched against the lowercased section heading, on word boundaries.
_BUNDLE_SECTION_RE = re.compile(
    r"\b(combos?|meals?|bundles?|family|group|tailgates?|catering|feasts?|"
    r"sharing|shareables|pick two|deals?|save on select)\b"
    r"|^(bowl|plate|bigger plate|offers)$"
)
# Sections with no protein to rank: sauces and condiments — unless the
# heading also names sides ("Sides, Sweets, Sauces"), which are real items.
_CONDIMENT_SECTION_RE = re.compile(r"\b(sauces?|condiments|dipping)\b")


@dataclass(frozen=True)
class FfmpRow:
    section: str
    name: str
    price: float
    calories: float | None = None
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None


def _text(el) -> str:
    return " ".join(el.get_text(" ", strip=True).split()) if el is not None else ""


def _clean(raw: str) -> str:
    return " ".join(TRADEMARK_RE.sub("", raw).split())


def _price(raw: str) -> float | None:
    m = _PRICE_RE.search(raw or "")
    if not m:
        return None
    value = float(m.group(1))
    return value if value > 0 else None


def _macro(cell) -> float | None:
    m = _MACRO_RE.search(_text(cell))
    return float(m.group(1)) if m else None


def _section_for(el) -> str:
    heading = el.find_previous(["h2", "h3"])
    return _clean(_text(heading)) if heading is not None else ""


def _parse_current(soup: BeautifulSoup) -> list[FfmpRow]:
    rows: list[FfmpRow] = []
    for tr in soup.select("tr.ffmp-menu__row"):
        name_el = tr.select_one(".ffmp-menu__item-name")
        price = _price(_text(tr.select_one(".ffmp-menu__price")))
        name = _clean(_text(name_el))
        if not name or price is None:
            continue
        rows.append(
            FfmpRow(
                section=_section_for(tr.find_parent("table") or tr),
                name=name,
                price=price,
                calories=_macro(tr.select_one(".ffmp-menu__cal")),
                protein_g=_macro(tr.select_one(".ffmp-menu__protein")),
                carbs_g=_macro(tr.select_one(".ffmp-menu__carbs")),
                fat_g=_macro(tr.select_one(".ffmp-menu__fat")),
            )
        )
    return rows


def _parse_legacy(soup: BeautifulSoup) -> list[FfmpRow]:
    rows: list[FfmpRow] = []
    section = ""
    for tr in soup.find_all("tr"):
        cells = tr.find_all(["td", "th"])
        if not cells:
            continue
        if len(cells) == 1:
            section = _clean(_text(cells[0]))
            continue
        name = _clean(_text(cells[0]))
        price = None
        for cell in cells[1:]:
            price = _price(_text(cell))
            if price is not None:
                break
        if not name or price is None or name.lower() in _LEGACY_HEADER_NAMES:
            continue
        heading = _section_for(tr.find_parent("table") or tr)
        rows.append(FfmpRow(section=section or heading, name=name, price=price))
    return rows


def parse_rows(html: str) -> list[FfmpRow]:
    """Every priced row on one fastfoodmenuprices.com page, in page order."""
    soup = BeautifulSoup(html, "html.parser")
    if soup.select_one("tr.ffmp-menu__row") is not None:
        return _parse_current(soup)
    return _parse_legacy(soup)


class EmptyPage(RuntimeError):
    """A price page answered but held no menu rows: blocked, or redesigned."""


# "Updated on Aug 28, 2026" under each page's title: when the site last
# changed that page's prices. Stored as the price date, so a re-scrape of
# unchanged prices doesn't make them look new.
_UPDATED_RE = re.compile(r"Updated on ([A-Z][a-z]{2,8})\.? (\d{1,2}), (\d{4})")
_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_PAGE_DATES: dict[str, str] = {}


def page_updated_on(html: str) -> str | None:
    """The page's "Updated on" date as an ISO timestamp (noon UTC), or None."""
    m = _UPDATED_RE.search(html)
    month = _MONTHS.get(m.group(1)[:3].lower()) if m else None
    if not month:
        return None
    return f"{int(m.group(3)):04d}-{month:02d}-{int(m.group(2)):02d}T12:00:00+00:00"


def _url_key(url: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", url).rstrip("/")


def note_page(url: str, html: str) -> None:
    """Remember a fetched price page's date, for updated_on()."""
    date = page_updated_on(html)
    if date:
        _PAGE_DATES[_url_key(url)] = date


def updated_on(url: str | None) -> str | None:
    """The "Updated on" date of a price page fetched in this run, if any."""
    return _PAGE_DATES.get(_url_key(url)) if url else None


def fetch_rows(url: str) -> list[FfmpRow]:
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
    resp.raise_for_status()
    note_page(url, resp.text)
    rows = parse_rows(resp.text)
    log.info("Parsed %d priced rows from %s", len(rows), url)
    if not rows:
        raise EmptyPage(f"{url} had no menu rows (blocked, or the page layout changed)")
    return rows


def is_bundle_section(section: str) -> bool:
    return bool(_BUNDLE_SECTION_RE.search(section.lower()))


def is_condiment_section(section: str) -> bool:
    low = section.lower()
    return bool(_CONDIMENT_SECTION_RE.search(low)) and "side" not in low


def default_normalize(name: str) -> str:
    """Lookup key for price matching — the variant most chain modules shared."""
    s = TRADEMARK_RE.sub("", name).lower()
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.split(":")[0]
    s = s.replace("pc.", "piece").replace("pc ", "piece ")
    s = re.sub(r"\bw/\b", "with", s)
    s = re.sub(r"[^a-z0-9 ]", "", s)
    return " ".join(s.split())


_COUNT_WORDS = {"pc", "pcs", "piece", "pieces", "count", "ct"}
_FUZZY_STOP = {"with", "and", "the", "a", "an", "of", "n", "in", "sauce", "or"}


def fuzzy_price_lookup(
    normalized_name: str, price_lookup: dict[str, float], cutoff: float = 0.72
) -> float | None:
    """Best price key for a name the exact lookup missed.

    1. Token-set equality, if exactly one key has it: "sausage mcmuffin with
       egg" -> "sausage egg mcmuffin". difflib alone is order-sensitive and
       preferred "sausage mcmuffin" (no egg, half the price) — found on
       McDonald's breakfast in 2026-08, now shared by every chain.
    2. difflib's closest key, accepted only if it contains *every* content
       word of the query and adds at most one more (menu numbers like
       Whataburger's "#3" don't count). It may add a word ("spicy chicken"
       -> "spicy chicken sandwich"), never drop one, and never add two
       ("sausage biscuit" must not price as "sausage egg cheese biscuit").
       Until 2026-12 any one shared word was enough, which priced Wendy's
       "Spicy Chicken Caesar" salad as the "Spicy Chicken Sandwich" and
       Jack in the Box's "Jr. Bacon Cheeseburger" as the "Jumbo Jack
       Cheeseburger".
    """
    query_words = set(normalized_name.split()) - _FUZZY_STOP
    if query_words:
        same_words = [k for k in price_lookup if set(k.split()) - _FUZZY_STOP == query_words]
        if len(same_words) == 1:
            return price_lookup[same_words[0]]

    matches = difflib.get_close_matches(normalized_name, list(price_lookup), n=1, cutoff=cutoff)
    if not matches:
        return None
    match_words = set(matches[0].split()) - _FUZZY_STOP
    extra = {w for w in match_words - query_words if not w.isdigit()}
    if not query_words or not query_words <= match_words or len(extra) > 1:
        return None
    # A piece count the query doesn't state ("bites" vs "bites 9 pcs") is a
    # size the stored item never committed to — refuse rather than pick one.
    if extra & _COUNT_WORDS:
        return None
    return price_lookup[matches[0]]


class FfmpMenuScraper:
    """A chain whose item list and prices both come from fastfoodmenuprices.com.

    Subclasses set `chain_slug`, `chain_name`, `prices_url`, and override the
    hooks below only where the chain genuinely differs.
    """

    chain_slug: str = ""
    chain_name: str = ""
    prices_url: str = ""
    # Extra pages whose prices fill gaps the main page doesn't price.
    extra_price_urls: tuple[str, ...] = ()
    # A row whose name contains any of these words is a bundle, not an item.
    skip_words: frozenset[str] = frozenset({"meal", "combo", "bundle", "pack", "box"})
    # Leading size words stripped from a price row's name ("Medium Fries").
    size_prefixes: frozenset[str] = frozenset({"small", "medium", "large", "value", "regular"})
    # Section headings (lowercase substrings) skipped beyond the shared rules.
    skip_sections: tuple[str, ...] = ()
    # Section headings (lowercase substrings) kept even if the shared rules skip them.
    keep_sections: tuple[str, ...] = ()

    # --- hooks -----------------------------------------------------------------

    def clean_name(self, raw: str) -> str:
        return _clean(raw)

    def normalize(self, name: str) -> str:
        return default_normalize(name)

    def infer_category(self, name: str, section: str) -> str:
        return section or "Other"

    # --- shared behaviour ------------------------------------------------------

    def skip_section(self, section: str) -> bool:
        low = section.lower()
        if any(k in low for k in self.keep_sections):
            return False
        if any(k in low for k in self.skip_sections):
            return True
        return is_bundle_section(section) or is_condiment_section(section)

    # Lowercase name prefixes that mark an add-on or upgrade, not an item.
    skip_prefixes: tuple[str, ...] = ("upgrade",)
    # Exact lowercase names to skip.
    skip_names: frozenset[str] = frozenset()

    def skip_name(self, name: str) -> bool:
        low = name.lower()
        words = set(re.sub(r"[^a-z0-9 ]", " ", low).split())
        for skip in self.skip_words:
            if (" " in skip and skip in low) or skip in words:
                return True
        return low in self.skip_names or low.startswith(self.skip_prefixes)

    def _rows(self, url: str) -> list[FfmpRow]:
        return [r for r in fetch_rows(url) if not self.skip_section(r.section)]

    def fetch_menu_items(self) -> list[tuple[str, str]]:
        seen: set[str] = set()
        items: list[tuple[str, str]] = []
        for row in self._rows(self.prices_url):
            name = self.clean_name(row.name)
            if not name or self.skip_name(name) or name in seen:
                continue
            seen.add(name)
            items.append((name, self.infer_category(name, row.section)))
        log.info("Found %d unique menu items for %s", len(items), self.chain_name)
        return items

    def _price_key(self, raw_name: str) -> str:
        name = self.clean_name(raw_name)
        words = name.split()
        if len(words) > 1 and words[0].lower() in self.size_prefixes:
            name = " ".join(words[1:])
        return self.normalize(name)

    def fetch_prices(self) -> dict[str, float]:
        """normalized name -> price; the first row seen for a name wins."""
        prices: dict[str, float] = {}
        for url in (self.prices_url, *self.extra_price_urls):
            try:
                rows = self._rows(url)
            except (requests.RequestException, EmptyPage) as exc:
                log.warning("Price page %s failed: %s", url, exc)
                continue
            for row in rows:
                if self.skip_name(row.name):
                    continue
                key = self._price_key(row.name)
                if key and key not in prices:
                    prices[key] = row.price
        log.info("Scraped %d price entries for %s", len(prices), self.chain_name)
        return prices

    def lookup_price(self, name: str, prices: dict[str, float]) -> float | None:
        norm = self.normalize(name)
        return prices.get(norm) or fuzzy_price_lookup(norm, prices)

    def scrape(self, usda: USDAClient) -> list[MenuItem]:
        raw_items = self.fetch_menu_items()
        price_lookup = self.fetch_prices()
        results: list[MenuItem] = []
        fetched_at = utc_now_iso()

        for i, (name, category) in enumerate(raw_items, 1):
            log.info("[%d/%d] Fetching nutrition for: %s", i, len(raw_items), name)
            nutrition = usda.get_nutrition(name, brand=self.chain_name)
            item = MenuItem(
                chain_slug=self.chain_slug,
                chain_name=self.chain_name,
                name=name,
                category=category,
                price=self.lookup_price(name, price_lookup),
                fetched_at=fetched_at,
            )
            if nutrition:
                item.calories = nutrition["calories"]
                item.protein_g = nutrition["protein_g"]
                item.carbs_g = nutrition["carbs_g"]
                item.fat_g = nutrition["fat_g"]
                item.serving_size_g = nutrition["serving_size_g"]
            results.append(item)

        log.info(
            "Enrichment complete: %d/%d nutrition, %d/%d prices",
            sum(1 for r in results if r.calories is not None), len(results),
            sum(1 for r in results if r.price is not None), len(results),
        )
        return results


__all__ = [
    "FfmpRow",
    "FfmpMenuScraper",
    "default_normalize",
    "fetch_rows",
    "fuzzy_price_lookup",
    "is_bundle_section",
    "parse_rows",
]
