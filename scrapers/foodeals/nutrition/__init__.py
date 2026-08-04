"""Chain-published nutrition sources."""

from .base import (
    PER_100G,
    PER_SERVING,
    ChainNutritionSource,
    NutritionFact,
    NutritionFetchResult,
)
from .linker import LinkResult, link_facts, token_set
from .mcdonalds import McDonaldsNutritionSource
from .taco_bell import TacoBellNutritionSource

NUTRITION_SOURCES: dict[str, type[ChainNutritionSource]] = {
    McDonaldsNutritionSource.chain_slug: McDonaldsNutritionSource,
    TacoBellNutritionSource.chain_slug: TacoBellNutritionSource,
}

__all__ = [
    "PER_100G",
    "PER_SERVING",
    "ChainNutritionSource",
    "LinkResult",
    "NutritionFact",
    "NutritionFetchResult",
    "McDonaldsNutritionSource",
    "TacoBellNutritionSource",
    "NUTRITION_SOURCES",
    "link_facts",
    "token_set",
]
