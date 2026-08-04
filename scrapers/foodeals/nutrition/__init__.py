"""Chain-published nutrition sources."""

from .base import (
    PER_100G,
    PER_SERVING,
    ChainNutritionSource,
    NutritionFact,
    NutritionFetchResult,
)
from .mcdonalds import McDonaldsNutritionSource

NUTRITION_SOURCES: dict[str, type[ChainNutritionSource]] = {
    McDonaldsNutritionSource.chain_slug: McDonaldsNutritionSource,
}

__all__ = [
    "PER_100G",
    "PER_SERVING",
    "ChainNutritionSource",
    "NutritionFact",
    "NutritionFetchResult",
    "McDonaldsNutritionSource",
    "NUTRITION_SOURCES",
]
