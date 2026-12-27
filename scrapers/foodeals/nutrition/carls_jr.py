"""
Carl's Jr. — third-party-sourced nutrition, not the chain's own disclosure.

carlsjr.com's nutrition page is a client-rendered PDF viewer with no data in
its HTML (checked 2026-08-12), so the figures are fastfoodnutrition.org's, at
`confidence = ESTIMATED`.

Since 2026-12-26 they come from `data/ffn/carls_jr.json`, written by
`cli ffn-propose --chain carls_jr` and then reviewed (the reason for every
accepted or excluded row is in its `note`). Before that this module held nine
hand-typed rows for a stored "Carl's Jr." menu that was really Hardee's:
fastfoodmenuprices.com's combined Hardee's/Carl's Jr. page used to list
Hardee's items, and since its 2026-08-28 update lists Carl's Jr.'s own menu
(Famous Star, Western Bacon, Big Carl, Chicken Stars). The menu scrape now
reads that page as Carl's Jr. only and retires the Hardee's items.

Left out on review: fries (the price names no size), the Big Carl and
triple tiers (one page for several patty counts), and items with no page.
"""

from __future__ import annotations

from .ffn import FfnFileNutritionSource


class CarlsJrNutritionSource(FfnFileNutritionSource):
    chain_slug = "carl_s_jr"
    chain_name = "Carl's Jr."
    ffn_chain = "carls_jr"
