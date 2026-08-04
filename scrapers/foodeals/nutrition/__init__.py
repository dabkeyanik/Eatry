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

NUTRITION_SOURCES: dict[str, type[ChainNutritionSource]] = {
    McDonaldsNutritionSource.chain_slug: McDonaldsNutritionSource,
}

__all__ = [
    "PER_100G",
    "PER_SERVING",
    "ChainNutritionSource",
    "LinkResult",
    "NutritionFact",
    "NutritionFetchResult",
    "McDonaldsNutritionSource",
    "NUTRITION_SOURCES",
    "link_facts",
    "token_set",
]
