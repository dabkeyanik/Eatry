"""
Third-party nutrition from fastfoodnutrition.org, proposed by a tool and
accepted by a person.

Until now a chain without its own nutrition disclosure got a hand-written
module (`del_taco.py`, `wingstop.py`, ...): someone fetched each item page,
copied the numbers into a list, and decided which page belonged to which
menu row. The copying was the slow part, and it is the part a script does
better. The deciding is the part a script does worse, so it stays a
person's job — but the script can do most of it and say how sure it is.

    python -m foodeals.cli ffn-propose --chain del_taco

1. Reads the chain's menu names from its price page (no database needed).
2. Crawls the chain's item pages on fastfoodnutrition.org, one request per
   1.2 s, following variant pages ("with Red Sauce") one level down.
3. Matches each menu name to a page, deterministically:
   - **exact**: same identity tokens (`linker.token_set`) — accepted.
   - **fuzzy**: token overlap at least `FUZZY_MIN` and clearly ahead of the
     runner-up by `FUZZY_MARGIN` — proposed, waiting for review.
   - **ambiguous**: two pages equally good, or a page with variants the
     name does not choose between — waiting for review.
   - **unmatched**: nothing close; the nearest pages are listed.
4. Checks every number it would accept: all four macros present, and
   `4P + 4C + 9F` within `ATWATER_TOLERANCE` of the stated calories.
5. Writes `nutrition/data/ffn/<chain>.json`, which is committed.

The weekly pipeline reads only that file (`FfnFileNutritionSource`): no
crawling, no matching, nothing that can change between two runs unless a
commit changed it. A reviewer edits `status` to `accepted` or `excluded`
and sets `"reviewed": true`; a later `ffn-propose` keeps every reviewed
entry as it is.

Nothing here invents a number: every figure in the file is one the page
printed, and every accepted row names the page it came from.
"""

from __future__ import annotations

import html as html_lib
import json
import logging
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

import requests

from .base import ESTIMATED, PER_SERVING, ChainNutritionSource, NutritionFact
from .linker import token_set

log = logging.getLogger(__name__)

SITE = "https://fastfoodnutrition.org"
DATA_DIR = Path(__file__).resolve().parent / "data" / "ffn"

#: Menu chain key (as `cli menu --chain`) -> the site's chain path.
FFN_SLUGS: dict[str, str] = {
    "wingstop": "wingstop",
    "del_taco": "del-taco",
    "el_pollo_loco": "el-pollo-loco",
    "raising_canes": "raising-canes",
    "zaxbys": "zaxbys",
    "subway": "subway",
    "carls_jr": "carls-jr",
}

#: How far `4P + 4C + 9F` may sit from the page's calories. The hand-checked
#: modules used 6-7%; a page outside this is a typo or a different serving.
ATWATER_TOLERANCE = 0.07

#: Token-overlap (Jaccard) a fuzzy match needs, and its lead over the next
#: page. Both are deliberately strict: a fuzzy match only goes to review,
#: but a review list full of noise does not get reviewed.
FUZZY_MIN = 0.6
FUZZY_MARGIN = 0.15

ACCEPTED = "accepted"
REVIEW = "review"
AMBIGUOUS = "ambiguous"
UNMATCHED = "unmatched"
FAILED_CHECK = "failed_check"
EXCLUDED = "excluded"

_REQUEST_DELAY = 1.2
_USER_AGENT = "Mozilla/5.0 (compatible; EatryNutritionBot/1.0)"

# Index rows: <li class="filter_target" ... title="Name"><div><a ... href="/chain/item">
_INDEX_ITEM_RE = re.compile(
    r'<li class="filter_target"[^>]*title="([^"]+)"[^>]*>.*?href="(/[a-z0-9-]+/[a-z0-9-]+)"',
    re.S,
)
_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_RE = re.compile(r"<script.*?</script>|<style.*?</style>", re.S)


@dataclass
class Page:
    """One nutrition panel on the site."""

    name: str
    path: str
    calories: float | None = None
    protein_g: float | None = None
    fat_g: float | None = None
    carbs_g: float | None = None
    serving: str | None = None
    updated: str | None = None

    def complete(self) -> bool:
        return None not in (self.calories, self.protein_g, self.fat_g, self.carbs_g)

    def atwater_gap(self) -> float | None:
        """Relative gap between the macros' energy and the stated calories."""
        if not self.complete() or not self.calories:
            return None
        energy = 4 * self.protein_g + 4 * self.carbs_g + 9 * self.fat_g  # type: ignore[operator]
        return energy / self.calories - 1


# -- parsing -----------------------------------------------------------------


def _text(fragment: str) -> str:
    return " ".join(html_lib.unescape(_TAG_RE.sub(" ", fragment)).split())


#: Chain-page links that are tools or lists, not items.
_INDEX_UTILITY_SLUGS = frozenset({
    "calculator", "healthy", "weight-watchers", "popular", "gluten-free",
    "keto", "low-carb", "vegetarian", "vegan", "allergens", "discontinued",
})


def parse_index(page_html: str, chain_path: str) -> list[tuple[str, str]]:
    """(name, path) for every item the chain page lists, first listing wins."""
    seen: dict[str, str] = {}
    for title, path in _INDEX_ITEM_RE.findall(page_html):
        if not path.startswith(f"/{chain_path}/"):
            continue
        seen.setdefault(path, html_lib.unescape(title).strip())
    if not seen:
        # Some chain pages (Subway, 2026-12) list items as plain links,
        # `<a href="/subway/tuna">Tuna`, with names escaped twice.
        link_re = re.compile(r'<a href="(/' + re.escape(chain_path) + r'/[a-z0-9-]+)">([^<]+)')
        for path, title in link_re.findall(page_html):
            if path.rsplit("/", 1)[1] in _INDEX_UTILITY_SLUGS:
                continue
            name = html_lib.unescape(html_lib.unescape(title)).strip()
            if name:
                seen.setdefault(path, name)
    return [(name, path) for path, name in seen.items()]


def parse_item(page_html: str, path: str) -> tuple[dict[str, Any], list[tuple[str, str]]]:
    """The panel's values, and the item's variant pages as (label, path).

    An item with variants ("with Red Sauce" / "with Green Sauce") has no
    panel of its own worth using; its variants do.
    """
    variants: dict[str, str] = {}
    for sub, inner in re.findall(
        r'<a[^>]+href="(' + re.escape(path) + r'/[a-z0-9-]+)"[^>]*>(.*?)</a>', page_html, re.S
    ):
        label = _text(inner)
        # The first, short link is the variant's tab label ("with Red Sauce").
        if sub not in variants and label and len(label) <= 60:
            variants[sub] = label
    text = _text(_SCRIPT_RE.sub(" ", page_html))

    def grab(pattern: str) -> str | None:
        match = re.search(pattern, text)
        return match.group(1) if match else None

    def number(pattern: str) -> float | None:
        raw = grab(pattern)
        return float(raw) if raw is not None else None

    values = {
        "updated": grab(r"Updated: ([0-9/]+)"),
        "serving": grab(r"Serving Size (.{1,30}?) Calories"),
        "calories": number(r"Calories (\d+(?:\.\d+)?) See"),
        "fat_g": number(r"Total Fat ([\d.]+)g"),
        "carbs_g": number(r"Total Carbohydrates ([\d.]+)g"),
        "protein_g": number(r"Protein ([\d.]+)g"),
    }
    return values, [(label, sub) for sub, label in variants.items()]


# -- fetching ----------------------------------------------------------------


class FfnClient:
    """Polite GET with an optional on-disk cache, so a rerun costs nothing."""

    def __init__(self, *, cache_dir: Path | None = None, delay: float = _REQUEST_DELAY) -> None:
        self.cache_dir = cache_dir
        self.delay = delay
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": _USER_AGENT})

    def get(self, path: str) -> str:
        cached = self.cache_dir / (path.strip("/").replace("/", "__") + ".html") if self.cache_dir else None
        if cached and cached.exists():
            return cached.read_text()
        if self.delay:
            time.sleep(self.delay)
        response = self._session.get(SITE + path, timeout=30)
        response.raise_for_status()
        if cached:
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_text(response.text)
        return response.text


def crawl(chain_path: str, client: FfnClient) -> list[Page]:
    """Every panel for a chain, variants expanded into their own pages."""
    pages: list[Page] = []
    for name, path in parse_index(client.get(f"/{chain_path}"), chain_path):
        try:
            values, variants = parse_item(client.get(path), path)
        except requests.RequestException as exc:
            log.warning("ffn %s: %s", path, exc)
            continue
        if not variants:
            pages.append(Page(name=name, path=path, **values))
            continue
        for label, sub in variants:
            try:
                sub_values, _ = parse_item(client.get(sub), sub)
            except requests.RequestException as exc:
                log.warning("ffn %s: %s", sub, exc)
                continue
            pages.append(Page(name=f"{name} {label}", path=sub, **sub_values))
    return pages


# -- matching ----------------------------------------------------------------

# Words a page name carries that say nothing about which item it is.
# "piece"/"pc": "Chicken Fingerz 5 Piece" is the stored "5 Chicken Fingerz".
_PAGE_NOISE = frozenset({"with", "piece", "pieces", "pc", "pcs"})


def _singular(token: str) -> str:
    """'fingers' -> 'finger', 'wings' -> 'wing'; 'glass' stays. Applied to both
    sides, so a crude rule is enough: it only has to agree with itself."""
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _tokens(name: str) -> frozenset[str]:
    return frozenset(_singular(t) for t in token_set(name) - _PAGE_NOISE)


# "1 burrito", "1 basket of fries", "1 mini quesadilla": a serving that is one
# of something, which is what a per-item price buys. "51g" or "269g" says
# nothing about which size the menu's price is for (Donut Bites, Iced
# Coffee), so an exact name alone does not settle it. Nor does "1 serving",
# which is how the site labels every Zaxby's page: Fried Pickles at 860 kcal
# is a shareable basket, and only a person can say the price is for that.
_ONE_UNIT_RE = re.compile(r"^\s*1\s+(?!servings?\b)[a-z]", re.I)


def _one_unit(serving: str | None) -> bool:
    return bool(serving and _ONE_UNIT_RE.match(serving))


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


@dataclass
class Proposal:
    menu_name: str
    status: str
    method: str = ""
    score: float = 0.0
    page: dict[str, Any] | None = None
    candidates: list[dict[str, Any]] = field(default_factory=list)
    note: str = ""
    reviewed: bool = False


def _page_ref(page: Page, score: float) -> dict[str, Any]:
    return {"name": page.name, "path": page.path, "score": round(score, 2)}


def _checked(proposal: Proposal, page: Page) -> Proposal:
    """Refuse a page whose numbers don't hold together, whatever matched it."""
    if not page.complete():
        proposal.status, proposal.note = FAILED_CHECK, "panel is missing a macro"
        return proposal
    gap = page.atwater_gap()
    if gap is not None and abs(gap) > ATWATER_TOLERANCE:
        proposal.status = FAILED_CHECK
        proposal.note = f"4P+4C+9F is {gap:+.0%} from the stated calories"
    return proposal


def match_one(menu_name: str, pages: Sequence[Page]) -> Proposal:
    target = _tokens(menu_name)
    scored = sorted(
        ((_jaccard(target, _tokens(p.name)), p) for p in pages),
        key=lambda pair: (-pair[0], pair[1].path),
    )
    top = [ref for ref in (_page_ref(p, s) for s, p in scored[:3]) if ref["score"] > 0]

    exact = [p for s, p in scored if s == 1.0]
    if len(exact) == 1:
        page = exact[0]
        if not _one_unit(page.serving):
            return _checked(
                Proposal(menu_name, REVIEW, "exact", 1.0, asdict(page), top,
                         f"serving is {page.serving!r}, not one item: check the "
                         "price is for this size"),
                page,
            )
        return _checked(
            Proposal(menu_name, ACCEPTED, "exact", 1.0, asdict(page), top), page
        )
    if len(exact) > 1:
        return Proposal(menu_name, AMBIGUOUS, "exact", 1.0, None, top,
                        "several pages have exactly these words")

    if not scored or scored[0][0] < FUZZY_MIN:
        return Proposal(menu_name, UNMATCHED, "", scored[0][0] if scored else 0.0, None, top)

    best_score, best = scored[0]
    runner_up = scored[1][0] if len(scored) > 1 else 0.0
    if best_score - runner_up < FUZZY_MARGIN:
        return Proposal(menu_name, AMBIGUOUS, "fuzzy", best_score, None, top,
                        "the two closest pages score too close to choose")
    return _checked(
        Proposal(menu_name, REVIEW, "fuzzy", best_score, asdict(best), top), best
    )


def match(menu_names: Iterable[str], pages: Sequence[Page]) -> list[Proposal]:
    proposals = [match_one(name, pages) for name in menu_names]
    # One page standing in for two different menu rows is the fan-out bug the
    # USDA lookup had; send both back to a person.
    by_path: dict[str, list[Proposal]] = {}
    for p in proposals:
        if p.page and p.status in (ACCEPTED, REVIEW):
            by_path.setdefault(p.page["path"], []).append(p)
    for shared in by_path.values():
        if len(shared) < 2:
            continue
        exact = [p for p in shared if p.method == "exact"]
        keeper = exact[0] if len(exact) == 1 else None
        for p in shared:
            if p is keeper:
                continue
            p.status = AMBIGUOUS
            p.note = (
                f"this page is the exact match for {keeper.menu_name!r}"
                if keeper
                else "the same page matched several menu items"
            )
            p.page = None
    return proposals


# -- the file ----------------------------------------------------------------


def data_path(chain: str) -> Path:
    return DATA_DIR / f"{chain}.json"


def merge_reviewed(fresh: list[Proposal], previous: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Fresh proposals, except where a person already decided."""
    kept = {
        e["menu_name"]: e
        for e in (previous or {}).get("items", [])
        if e.get("reviewed")
    }
    out = [kept.pop(p.menu_name, None) or asdict(p) for p in fresh]
    # A reviewed row whose menu item has since left the price page stays, so
    # the decision is not lost if it comes back; it simply links to nothing.
    out.extend(kept.values())
    return out


def write_proposals(chain: str, items: list[dict[str, Any]], *, pages_crawled: int) -> Path:
    counts: dict[str, int] = {}
    for item in items:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    doc = {
        "chain": chain,
        "source": f"{SITE}/{FFN_SLUGS[chain]}",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "pages_crawled": pages_crawled,
        "counts": dict(sorted(counts.items())),
        "how_to_review": (
            "Set status to 'accepted' or 'excluded' and reviewed to true. "
            "Only 'accepted' rows are written; reviewed rows survive a rerun."
        ),
        "items": sorted(items, key=lambda e: (e["status"] != ACCEPTED, e["menu_name"].lower())),
    }
    path = data_path(chain)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    return path


_GRAMS_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(?:g|grams?)\s*$", re.I)


def serving_grams(serving: str | None) -> float | None:
    """'304g' / '341 grams' -> 304.0 / 341.0; '1 wrap' or None -> None.

    Passed on as the fact's serving weight: a stated weight per serving is
    what tells the writer's per-100 g check this row is per serving (a light
    menu of six-inch subs otherwise looks like per-100 g figures).
    """
    m = _GRAMS_RE.match(serving or "")
    return float(m.group(1)) if m else None


def accepted_facts(doc: dict[str, Any]) -> Iterator[NutritionFact]:
    for item in doc.get("items", []):
        page = item.get("page") or {}
        if item.get("status") != ACCEPTED or not page:
            continue
        yield NutritionFact(
            item_name=item["menu_name"],
            calories=page.get("calories"),
            protein_g=page.get("protein_g"),
            carbs_g=page.get("carbs_g"),
            fat_g=page.get("fat_g"),
            serving_size_g=serving_grams(page.get("serving")),
            basis=PER_SERVING,
            source_url=SITE + page["path"],
            chain_item_id=page["path"],
        )


class FfnFileNutritionSource(ChainNutritionSource):
    """A chain's reviewed fastfoodnutrition.org rows, read from its file.

    Subclass with `chain_slug`, `chain_name` and `ffn_chain` (the key in
    `FFN_SLUGS`, also the file name).
    """

    confidence = ESTIMATED
    ffn_chain: str = ""

    def __init__(self, *, limit: int | None = None) -> None:
        self.limit = limit

    def iter_facts(self) -> Iterator[NutritionFact]:
        doc = json.loads(data_path(self.ffn_chain).read_text())
        facts = list(accepted_facts(doc))
        yield from (facts[: self.limit] if self.limit else facts)
