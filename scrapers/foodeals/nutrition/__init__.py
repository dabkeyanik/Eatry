"""Chain-published nutrition sources."""

from .base import (
    PER_100G,
    PER_SERVING,
    ChainNutritionSource,
    NutritionFact,
    NutritionFetchResult,
)
from .burger_king import BurgerKingNutritionSource
from .chick_fil_a import ChickFilANutritionSource
from .dominos import DominosNutritionSource
from .jack_in_the_box import JackInTheBoxNutritionSource
from .linker import LinkResult, link_facts, token_set
from .mcdonalds import McDonaldsNutritionSource
from .panera_bread import PaneraBreadNutritionSource
from .popeyes import PopeyesNutritionSource
from .raising_canes import RaisingCanesNutritionSource
from .taco_bell import TacoBellNutritionSource
from .whataburger import WhataburgerNutritionSource
from .wendys import WendysNutritionSource

NUTRITION_SOURCES: dict[str, type[ChainNutritionSource]] = {
    McDonaldsNutritionSource.chain_slug: McDonaldsNutritionSource,
    TacoBellNutritionSource.chain_slug: TacoBellNutritionSource,
    JackInTheBoxNutritionSource.chain_slug: JackInTheBoxNutritionSource,
    WendysNutritionSource.chain_slug: WendysNutritionSource,
    BurgerKingNutritionSource.chain_slug: BurgerKingNutritionSource,
    WhataburgerNutritionSource.chain_slug: WhataburgerNutritionSource,
    DominosNutritionSource.chain_slug: DominosNutritionSource,
    RaisingCanesNutritionSource.chain_slug: RaisingCanesNutritionSource,
    PopeyesNutritionSource.chain_slug: PopeyesNutritionSource,
    ChickFilANutritionSource.chain_slug: ChickFilANutritionSource,
    PaneraBreadNutritionSource.chain_slug: PaneraBreadNutritionSource,
}

__all__ = [
    "PER_100G",
    "PER_SERVING",
    "ChainNutritionSource",
    "LinkResult",
    "NutritionFact",
    "NutritionFetchResult",
    "BurgerKingNutritionSource",
    "ChickFilANutritionSource",
    "DominosNutritionSource",
    "JackInTheBoxNutritionSource",
    "McDonaldsNutritionSource",
    "PaneraBreadNutritionSource",
    "PopeyesNutritionSource",
    "RaisingCanesNutritionSource",
    "TacoBellNutritionSource",
    "WhataburgerNutritionSource",
    "WendysNutritionSource",
    "NUTRITION_SOURCES",
    "link_facts",
    "token_set",
]
