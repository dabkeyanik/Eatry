"""
linker.py — which stored menu item does a published nutrition fact belong to?

The chain names its own items, and so does whatever scraped our menu rows.
Mostly they agree. Where they do not, something has to decide, and *how* it
decides is the whole question — a scoring function that picks the closest
name is exactly what put one USDA lookup on sixteen McDonald's items.

So nothing here scores similarity. Every rule is a declared normalization
followed by **exact set equality**, and anything that stays ambiguous after
them is reported rather than resolved:

    R1  exact canonical key            "Big Mac"            -> big_mac
    R2  alias recorded in the database  "small fries"       -> small_world_famous_fries
    R3  token set equality              "Chicken McNuggets (4 piece)"
                                        -> 4_piece_chicken_mcnuggets
    R4  token set equality after dropping the chain's own
        sub-brand                       "Latte (Small)"     -> mccafe_latte

R3 and R4 cannot connect two different products the way a similarity score
can: every remaining token must be present on both sides. "Sausage McMuffin"
and "Sausage McMuffin with Egg" differ by a token, so they stay apart.

Two guards make the refusal real, and both are the fan-out bug in its
general form:

  - if one normalized key covers more than one stored item, no fact may use
    it — we do not know which row was meant;
  - if more than one fact lands on the same stored item, none of them may
    write it, unless exactly one got there by R1.

Anything left over is returned in `unlinked`, for a human to look at. An
unlinked item keeps whatever it had, which after Phase 0 is usually
nothing — and no nutrition is better than the wrong chain's nutrition.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

from .base import NutritionFact

#: Rule that produced a link, for the report and for tests.
EXACT_KEY = "exact_key"
DB_ALIAS = "db_alias"
TOKEN_SET = "token_set"
TOKEN_SET_SUB_BRAND = "token_set_sub_brand"

#: Reason a fact could not be linked.
NO_MATCH = "no_match"
AMBIGUOUS_STORED = "ambiguous_stored_items"
AMBIGUOUS_FACTS = "ambiguous_facts"

_TRADEMARK_RE = re.compile(r"[®™©]")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

# A trailing "(Small)" is a size, and the stored rows carry no size at all —
# they were scraped from a price list that quotes one size per item. Dropping
# it is a real assumption, so it is written down here rather than buried in a
# regex: we are saying the stored row means the small.
_SIZE_PARENTHETICAL_RE = re.compile(
    r"\(\s*(?:extra\s+)?(?:small|medium|large|regular|kids?|snack)\b[^)]*\)",
    re.IGNORECASE,
)

# Dropped from both sides before comparing. Only pure connectives: "Sausage,
# Egg & Cheese Bagel" and "Sausage Egg and Cheese Bagel" are one product.
# "with" is deliberately *not* here — "Sausage McMuffin with Egg" is a
# different product from "Sausage McMuffin", and keeping the token is what
# holds them apart.
_CONNECTIVES = frozenset({"and", "the", "a", "an", "of"})

# A chain's own sub-brand is a label, not part of item identity: McDonald's
# publishes "Latte (Small)" for the row our menu scraper stored as "McCafé
# Latte". Per chain, because "McCafé" means something at McDonald's and
# nothing anywhere else.
SUB_BRAND_TOKENS: dict[str, frozenset[str]] = {
    "mcdonald_s": frozenset({"mccafe"}),
    # Chick-fil-A's own published names carry the "Chick-fil-A" brand
    # prefix inconsistently ("Chick-fil-A Chick-n-Strips®" vs. our stored
    # "Chick-n-Strips"; "Chick-fil-A® Nuggets" vs. our stored "Chick-fil-A
    # Nuggets", which already carries it and still needs no help). Same
    # mechanism, same reasoning as McCafé: a label repeated onto some of a
    # chain's own item names but not others is noise, not part of what
    # food the row identifies.
    "chick_fil_a": frozenset({"chick", "fil", "a"}),
}


def _fold(text: str) -> str:
    lowered = _TRADEMARK_RE.sub("", text or "").lower()
    lowered = unicodedata.normalize("NFD", lowered)
    lowered = "".join(ch for ch in lowered if not unicodedata.combining(ch))
    return _NON_ALNUM_RE.sub(" ", lowered).strip()


def canonical_key(name: str) -> str:
    """The stored `menu_items.canonical_key` form of a name.

    Must agree with `db_writer._canonical_key`, which is what wrote the rows.
    """
    return "_".join(_fold(name).split())


def token_set(name: str, *, sub_brand: Iterable[str] = ()) -> frozenset[str]:
    """Identity-bearing tokens, order and punctuation discarded."""
    without_size = _SIZE_PARENTHETICAL_RE.sub(" ", name or "")
    tokens = _fold(without_size).split()
    drop = _CONNECTIVES | frozenset(sub_brand)
    return frozenset(t for t in tokens if t not in drop)


@dataclass(frozen=True)
class Link:
    fact: NutritionFact
    menu_item_id: int
    menu_item_name: str
    method: str


@dataclass(frozen=True)
class Unlinked:
    fact: NutritionFact
    reason: str
    detail: str = ""


@dataclass
class LinkResult:
    links: list[Link] = field(default_factory=list)
    unlinked: list[Unlinked] = field(default_factory=list)

    def summary(self) -> str:
        by_method: dict[str, int] = defaultdict(int)
        for link in self.links:
            by_method[link.method] += 1
        by_reason: dict[str, int] = defaultdict(int)
        for miss in self.unlinked:
            by_reason[miss.reason] += 1
        parts = [f"{k}={v}" for k, v in sorted(by_method.items())]
        parts += [f"{k}={v}" for k, v in sorted(by_reason.items())]
        return ", ".join(parts) or "nothing to link"


def _index(
    items: Sequence[dict[str, Any]],
    key_of,
) -> tuple[dict[Any, dict[str, Any]], set[Any]]:
    """Map key -> item, and the keys that more than one item claims.

    A key claimed twice is unusable: we cannot tell which row was meant, and
    guessing is the bug this module exists to prevent.
    """
    buckets: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        buckets[key_of(item)].append(item)
    unique = {k: v[0] for k, v in buckets.items() if len(v) == 1}
    contested = {k for k, v in buckets.items() if len(v) > 1}
    return unique, contested


def link_facts(
    facts: Sequence[NutritionFact],
    menu_items: Sequence[dict[str, Any]],
    *,
    brand_slug: str = "",
    aliases: dict[str, int] | None = None,
) -> LinkResult:
    """Attach published facts to stored menu items, or explain why not.

    `menu_items` rows need `id`, `name` and `canonical_key`. `aliases` maps a
    normalized alias to a `menu_items.id`, from `menu_item_aliases`.
    """
    result = LinkResult()
    sub_brand = SUB_BRAND_TOKENS.get(brand_slug, frozenset())
    by_id = {item["id"]: item for item in menu_items}

    # `menu_items` has UNIQUE (brand_id, canonical_key), so a contested key
    # should be impossible — indexed the same way as the rest anyway, so that
    # if the constraint ever goes the linker refuses rather than picking
    # whichever row happened to be last.
    by_key, contested_keys = _index(menu_items, lambda i: i["canonical_key"])
    by_tokens, contested_tokens = _index(
        menu_items, lambda i: token_set(i["name"] or i["canonical_key"])
    )
    by_tokens_sub, contested_sub = _index(
        menu_items,
        lambda i: token_set(i["name"] or i["canonical_key"], sub_brand=sub_brand),
    )
    alias_ids = {
        _fold(text): item_id
        for text, item_id in (aliases or {}).items()
        if item_id in by_id
    }

    # Pass one: propose a link per fact, with the rule that produced it.
    proposals: list[Link] = []
    for fact in facts:
        key = canonical_key(fact.item_name)
        tokens = token_set(fact.item_name, sub_brand=sub_brand)
        tokens_plain = token_set(fact.item_name)

        item = by_key.get(key)
        if item is not None:
            proposals.append(Link(fact, item["id"], item["name"], EXACT_KEY))
            continue

        alias_id = alias_ids.get(_fold(fact.item_name))
        if alias_id is not None:
            item = by_id[alias_id]
            proposals.append(Link(fact, item["id"], item["name"], DB_ALIAS))
            continue

        if (
            key in contested_keys
            or tokens_plain in contested_tokens
            or tokens in contested_sub
        ):
            result.unlinked.append(
                Unlinked(
                    fact,
                    AMBIGUOUS_STORED,
                    "more than one stored item normalizes the same way",
                )
            )
            continue

        item = by_tokens.get(tokens_plain)
        if item is not None:
            proposals.append(Link(fact, item["id"], item["name"], TOKEN_SET))
            continue

        if sub_brand:
            item = by_tokens_sub.get(tokens)
            if item is not None:
                proposals.append(
                    Link(fact, item["id"], item["name"], TOKEN_SET_SUB_BRAND)
                )
                continue

        result.unlinked.append(Unlinked(fact, NO_MATCH, f"no stored item for {key!r}"))

    # Pass two: no stored item may be claimed twice. Two published items
    # landing on one row means one of them is not the row's product — write
    # neither, unless exactly one of them matched the key outright.
    claims: dict[int, list[Link]] = defaultdict(list)
    for link in proposals:
        claims[link.menu_item_id].append(link)

    for item_id, competing in claims.items():
        if len(competing) == 1:
            result.links.append(competing[0])
            continue
        exact = [link for link in competing if link.method == EXACT_KEY]
        if len(exact) == 1:
            result.links.append(exact[0])
            losers = [link for link in competing if link is not exact[0]]
        else:
            losers = competing
        names = ", ".join(sorted(link.fact.item_name for link in competing))
        for link in losers:
            result.unlinked.append(
                Unlinked(
                    link.fact,
                    AMBIGUOUS_FACTS,
                    f"{by_id[item_id]['name']!r} is claimed by {len(competing)}"
                    f" published items: {names}",
                )
            )

    return result
