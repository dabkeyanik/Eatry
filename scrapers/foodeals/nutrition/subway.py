"""
Subway — third-party-sourced nutrition, not the chain's own disclosure.

subway.com's nutrition pages time out for plain requests (checked
2026-08-13), so the figures are fastfoodnutrition.org's, at
`confidence = ESTIMATED`.

Since 2026-12-26 they come from `data/ffn/subway.json`, written by
`cli ffn-propose --chain subway` and then reviewed (each row's `note` says
why). Sandwiches use the site's six-inch page, because `subway_menu.py`
prices the six-inch; Subway renamed several (Turkey Breast is now
Oven-Roasted Turkey, Italian B.M.T. is B.M.T.), so those were matched by
hand. Left out: Protein Bowls (no page states the portion the $12-16 price
buys), breakfast sandwiches and wraps (the pages are on flatbread), the
Philly sandwiches, Ham & Salami and Spicy Pepperoni (no page), and four
salads whose page's calories don't add up from its macros.

Before that this module held hand-typed rows for the 2026-08 menu
(Flatizzas, Subway Sliders), which the page no longer lists.
"""

from __future__ import annotations

from .ffn import FfnFileNutritionSource


class SubwayNutritionSource(FfnFileNutritionSource):
    chain_slug = "subway"
    chain_name = "Subway"
    ffn_chain = "subway"
