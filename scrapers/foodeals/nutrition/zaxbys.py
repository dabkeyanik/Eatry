"""
Zaxby's — third-party-sourced nutrition, not the chain's own disclosure.

The first chain added with `ffn-propose` from the start rather than typed
in by hand: `data/ffn/zaxbys.json`, written by
`cli ffn-propose --chain zaxbys` and then reviewed. `confidence = ESTIMATED`.

The site labels every Zaxby's panel "1 serving", which says nothing about
size, so no row was accepted automatically; each accepted row was checked
against the price it ranks with. The reasons for each decision are in the
file's `note` fields. In short:

- Fingerz (5, 10) and boneless wings (5, 10) are accepted; fries are the
  Regular, which is the size the stored price is for.
- Sauced fingerz have no page; the Asian Zensation Zalad's price doesn't
  say fried or grilled; "Chocolate Milkshake" only matched a Chocolate
  Cookie Milkshake. All excluded.
- Traditional wings, the other Zalads, quesadillas, the wrap, Nibblerz and
  the handcrafted drinks have no page close enough (`unmatched`).
"""

from __future__ import annotations

from .ffn import FfnFileNutritionSource


class ZaxbysNutritionSource(FfnFileNutritionSource):
    chain_slug = "zaxbys"
    chain_name = "Zaxby's"
    ffn_chain = "zaxbys"
