"""
Chain-published nutrition — the authoritative source.

Replaces USDA FoodData Central lookups for chain menu items. USDA is a
database of *generic* foods, so using it to answer "how much protein is in a
Big Mac" forces a fuzzy name match, and that match is what put 13.49 g of
protein on sixteen different McDonald's items including a ketchup packet.

Chains publish this themselves, and in the US they are required to: the FDA
menu labeling rule covers restaurant chains with 20 or more locations. That
makes chain-published nutrition authoritative, public, stable, and — the part
that matters most here — attached to the chain's own item identity, so there
is nothing to fuzzy match.

## Basis

Every value carried here is **per serving**, because prices are per serving.
The previous pipeline stored per-100 g values against per-item prices, so
every protein-per-dollar figure in the product was a ratio of two different
units. It fails silently, because per-100 g numbers look reasonable alone:

    Big Mac, stored     257 kcal   11.8 g protein   <- per 100 g
    Big Mac, published  580 kcal   25.0 g protein   <- per serving

`NutritionFact.basis` records which one a value is, so the mistake cannot be
made again without saying so out loud.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Iterator

PER_SERVING = "per_serving"
PER_100G = "per_100g"

#: Written to `menu_item_nutrition.nutrition_confidence`.
#:
#: CONFIRMED is the chain publishing its own number under an FDA labelling
#: requirement — every source in this package except `wendys.py` is this
#: tier, and it is what stops the USDA path overwriting these rows later.
#:
#: ESTIMATED is for a source that is not the chain's own disclosure — a
#: third-party compilation, used only when no chain-published route exists.
#: `get_top_items` admits both tiers so the item still ranks, but the JSON
#: it returns carries the real tier through so the app can label it rather
#: than presenting it as equally authoritative.
CONFIRMED = "confirmed"
ESTIMATED = "estimated"


@dataclass(frozen=True)
class NutritionFact:
    """One item's nutrition, as the chain publishes it."""

    item_name: str
    calories: float | None
    protein_g: float | None
    carbs_g: float | None = None
    fat_g: float | None = None
    serving_size_g: float | None = None

    #: Which basis the numbers above are on. Ranking requires PER_SERVING.
    basis: str = PER_SERVING

    #: Where it came from, for provenance and for re-checking later.
    source_url: str = ""
    chain_item_id: str = ""

    def __post_init__(self) -> None:
        if self.basis not in (PER_SERVING, PER_100G):
            raise ValueError(f"unknown basis {self.basis!r}")

    @property
    def is_rankable(self) -> bool:
        """Usable as the numerator of a per-item metric."""
        return (
            self.basis == PER_SERVING
            and self.calories is not None
            and self.protein_g is not None
        )

    def to_per_serving(self) -> "NutritionFact":
        """Convert a per-100 g fact using the serving weight, if we have one.

        Returns self when already per serving. Raises when the conversion is
        impossible, rather than guessing — a wrong serving weight is how the
        original bug would come back.
        """
        if self.basis == PER_SERVING:
            return self
        if not self.serving_size_g:
            raise ValueError(
                f"cannot convert {self.item_name!r} to per serving: "
                "no serving weight"
            )
        scale = self.serving_size_g / 100.0
        return NutritionFact(
            item_name=self.item_name,
            calories=None if self.calories is None else round(self.calories * scale, 1),
            protein_g=None if self.protein_g is None else round(self.protein_g * scale, 1),
            carbs_g=None if self.carbs_g is None else round(self.carbs_g * scale, 1),
            fat_g=None if self.fat_g is None else round(self.fat_g * scale, 1),
            serving_size_g=self.serving_size_g,
            basis=PER_SERVING,
            source_url=self.source_url,
            chain_item_id=self.chain_item_id,
        )


@dataclass
class NutritionFetchResult:
    chain_slug: str
    facts: list[NutritionFact] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def rankable_count(self) -> int:
        return sum(1 for f in self.facts if f.is_rankable)


class ChainNutritionSource(ABC):
    """A chain's own published nutrition."""

    chain_slug: str = ""
    chain_name: str = ""

    #: Written to every fact this source produces. Override to ESTIMATED on
    #: a source that is not the chain's own disclosure — see the constants'
    #: doc comment above.
    confidence: str = CONFIRMED

    user_agent = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )

    @abstractmethod
    def iter_facts(self) -> Iterator[NutritionFact]:
        """Yield one fact per menu item."""

    def fetch(self) -> NutritionFetchResult:
        result = NutritionFetchResult(chain_slug=self.chain_slug)
        for fact in self.iter_facts():
            if fact.basis != PER_SERVING:
                try:
                    fact = fact.to_per_serving()
                except ValueError as exc:
                    result.errors.append(str(exc))
                    continue
            result.facts.append(fact)
        return result
