"""Chain-published nutrition sources."""

from .base import (
    PER_100G,
    PER_SERVING,
    ChainNutritionSource,
    NutritionFact,
    NutritionFetchResult,
)
from .arbys import ArbysNutritionSource
from .burger_king import BurgerKingNutritionSource
from .carls_jr import CarlsJrNutritionSource
from .chick_fil_a import ChickFilANutritionSource
from .daves_hot_chicken import DavesHotChickenNutritionSource
from .del_taco import DelTacoNutritionSource
from .dominos import DominosNutritionSource
from .dominos_pizza import DominosPizzaNutritionSource
from .el_pollo_loco import ElPolloLocoNutritionSource
from .hardees import HardeesNutritionSource
from .jack_in_the_box import JackInTheBoxNutritionSource
from .kfc import KFCNutritionSource
from .linker import LinkResult, link_facts, token_set
from .mcdonalds import McDonaldsNutritionSource
from .panda_express import PandaExpressNutritionSource
from .panera_bread import PaneraBreadNutritionSource
from .popeyes import PopeyesNutritionSource
from .raising_canes import RaisingCanesNutritionSource
from .sonic import SonicNutritionSource
from .subway import SubwayNutritionSource
from .taco_bell import TacoBellNutritionSource
from .whataburger import WhataburgerNutritionSource
from .wendys import WendysNutritionSource
from .wingstop import WingstopNutritionSource
from .zaxbys import ZaxbysNutritionSource

NUTRITION_SOURCES: dict[str, type[ChainNutritionSource]] = {
    ArbysNutritionSource.chain_slug: ArbysNutritionSource,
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
    PandaExpressNutritionSource.chain_slug: PandaExpressNutritionSource,
    KFCNutritionSource.chain_slug: KFCNutritionSource,
    SonicNutritionSource.chain_slug: SonicNutritionSource,
    CarlsJrNutritionSource.chain_slug: CarlsJrNutritionSource,
    HardeesNutritionSource.chain_slug: HardeesNutritionSource,
    DominosPizzaNutritionSource.chain_slug: DominosPizzaNutritionSource,
    SubwayNutritionSource.chain_slug: SubwayNutritionSource,
    WingstopNutritionSource.chain_slug: WingstopNutritionSource,
    DelTacoNutritionSource.chain_slug: DelTacoNutritionSource,
    ElPolloLocoNutritionSource.chain_slug: ElPolloLocoNutritionSource,
    ZaxbysNutritionSource.chain_slug: ZaxbysNutritionSource,
    DavesHotChickenNutritionSource.chain_slug: DavesHotChickenNutritionSource,
}

__all__ = [
    "PER_100G",
    "PER_SERVING",
    "ChainNutritionSource",
    "LinkResult",
    "NutritionFact",
    "NutritionFetchResult",
    "ArbysNutritionSource",
    "BurgerKingNutritionSource",
    "CarlsJrNutritionSource",
    "ChickFilANutritionSource",
    "DavesHotChickenNutritionSource",
    "DominosNutritionSource",
    "DominosPizzaNutritionSource",
    "HardeesNutritionSource",
    "JackInTheBoxNutritionSource",
    "KFCNutritionSource",
    "McDonaldsNutritionSource",
    "PandaExpressNutritionSource",
    "PaneraBreadNutritionSource",
    "PopeyesNutritionSource",
    "RaisingCanesNutritionSource",
    "SonicNutritionSource",
    "SubwayNutritionSource",
    "TacoBellNutritionSource",
    "WhataburgerNutritionSource",
    "WendysNutritionSource",
    "NUTRITION_SOURCES",
    "link_facts",
    "token_set",
]
