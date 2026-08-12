"""
Chick-fil-A US published nutrition.

One request, no per-product crawl: `/nutrition-allergens` is a WordPress
page built on the Block Interactivity API, which means the table it renders
client-side is also serialized server-side into a `<script type=
"application/json" id="wp-script-module-data-@wordpress/interactivity">`
block, as `state["nutrition-allergens-table-store"]["tableData"]["nutrition"]`
— a list of menu sections, each a list of items, each already carrying
Calories/Protein/Carbohydrates/Fat as plain per-serving numbers (there is no
per-100 g figure anywhere on this page to confuse with it, unlike
McDonald's). No JS rendering needed; `requests.get` sees the same JSON a
browser would hydrate from.

Every item with its own `sub_items` (a sized or topped variant, e.g. "8 ct
Chick-fil-A® Nuggets") also has its own top-level `fields` — Chick-fil-A
populates the parent with a copy of the smallest/first variant's numbers, so
a stored row named as the bare product ("Chick-fil-A Nuggets", no count)
still gets a fact to exact-key against. Both the parent and every sub_item
are yielded; the linker's exact/token rules decide which stored rows they
apply to; nothing here filters by menu section or renames anything.

Some items are listed twice — e.g. "Chick-fil-A® Nuggets" appears under
both "Entrées" and "Catering Entrées" with the same `ID`; "Chocolate Chunk
Cookie" appears once standalone and once nested inside a combo listing,
with two *different* IDs but identical numbers either way. `iter_facts()`
dedupes on (name, calories, protein, carbs, fat) rather than on `ID`, since
two facts that agree on all of those are the same published fact regardless
of which WP post carried them — and a page-structure duplicate is exactly
the ambiguous-claim shape `linker.py` refuses to resolve, so leaving it
in would silently drop an otherwise-clean exact-key match.

## Known gap: most of the salad family

Chick-fil-A's own naming is "Market Salad w/ <protein>" / "Cobb Salad w/
<protein>" / "Spicy Southwest Salad w/ <protein>". The stored menu carries
these as "Grilled Market Salad w/ <protein>" — an extra "Grilled" token
that only cancels out by coincidence when the protein qualifier is itself
"Grilled Filet" (token-set equality doesn't care that the stored name's
"Grilled" modifies the salad and the source's modifies the filet, so
"w/ Grilled Filet (Cold/Warm)" and "w/ Spicy Grilled Filet (Cold)" link
fine). Everywhere the qualifier doesn't already contain "Grilled" — "w/
Nuggets", "w/ Chick-n-Strips", "w/ No Chicken" — the stored row's extra
token has nothing to cancel against and stays unlinked; "w/ Chick-fil-A
Filet" has no source counterpart at all (the source only has "w/ Grilled
Filet" and "w/ Spicy Grilled Filet", not a plain "w/ Chick-fil-A Filet").
Renaming either side to force these would be exactly the kind of guess
this pipeline refuses to make, so they stay unlinked rather than risk a
protein figure attached to the wrong variant.
"""

from __future__ import annotations

import json
import re
from typing import Any, Iterator

import requests

from .base import PER_SERVING, ChainNutritionSource, NutritionFact

NUTRITION_URL = "https://www.chick-fil-a.com/nutrition-allergens"

_DATA_SCRIPT_RE = re.compile(
    r'<script type="application/json" '
    r'id="wp-script-module-data-@wordpress/interactivity">(.*?)</script>',
    re.S,
)

_CALORIES = "Calories"
_PROTEIN = "Protein (g)"
_CARBS = "Carbohydrates (g)"
_FAT = "Fat (g)"


def _number(raw: Any) -> float | None:
    """Parse a field value. Handles the JSON's native ints/floats and any
    stray string like "N/A"."""
    if raw is None or isinstance(raw, (dict, list)):
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    text = str(raw).strip().replace(",", "")
    if not text:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    return float(match.group()) if match else None


def fact_from_item(item: dict[str, Any]) -> NutritionFact | None:
    """Build a fact from one `tableData.nutrition[*].items[*]` entry (or one
    of its `sub_items`) — same shape either way."""
    title = (item.get("title") or "").strip()
    fields = item.get("fields") or []
    if not title or not fields:
        return None

    values = {f.get("label"): f.get("value") for f in fields}
    calories = _number(values.get(_CALORIES))
    protein_g = _number(values.get(_PROTEIN))
    if calories is None and protein_g is None:
        return None

    return NutritionFact(
        item_name=title,
        calories=calories,
        protein_g=protein_g,
        carbs_g=_number(values.get(_CARBS)),
        fat_g=_number(values.get(_FAT)),
        basis=PER_SERVING,
        source_url=item.get("link") or NUTRITION_URL,
        chain_item_id=str(item.get("ID") or ""),
    )


class ChickFilANutritionSource(ChainNutritionSource):
    chain_slug = "chick_fil_a"
    chain_name = "Chick-fil-A"

    def __init__(self, *, limit: int | None = None) -> None:
        #: Cap the number of facts yielded, for smoke tests.
        self.limit = limit
        self._session = requests.Session()
        self._session.headers.update(
            {"User-Agent": self.user_agent, "Accept-Language": "en-US,en;q=0.9"}
        )

    def _fetch_sections(self) -> list[dict[str, Any]]:
        response = self._session.get(NUTRITION_URL, timeout=30)
        response.raise_for_status()
        match = _DATA_SCRIPT_RE.search(response.text)
        if match is None:
            raise ValueError(
                "chick-fil-a.com/nutrition-allergens: interactivity data "
                "block not found — page structure may have changed"
            )
        payload = json.loads(match.group(1))
        store = payload["state"]["nutrition-allergens-table-store"]
        return store["tableData"]["nutrition"]

    def iter_facts(self) -> Iterator[NutritionFact]:
        sections = self._fetch_sections()
        seen: set[tuple[str, float | None, float | None, float | None, float | None]] = set()
        yielded = 0
        for section in sections:
            for item in section.get("items", []):
                for entry in (item, *item.get("sub_items", [])):
                    fact = fact_from_item(entry)
                    if fact is None:
                        continue
                    # Same name and same numbers means the same published
                    # fact, however many times the page's own structure
                    # repeats it (a section and its "Catering" counterpart,
                    # or a combo listing that nests a component with an
                    # unrelated ID). A different ID alone is not a reason to
                    # treat it as a second, disagreeing source.
                    dedup_key = (
                        fact.item_name,
                        fact.calories,
                        fact.protein_g,
                        fact.carbs_g,
                        fact.fat_g,
                    )
                    if dedup_key in seen:
                        continue
                    seen.add(dedup_key)
                    yield fact
                    yielded += 1
                    if self.limit and yielded >= self.limit:
                        return
