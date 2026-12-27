"""
classification.py — decide what a menu item *is*.

Split out of `db_writer.py` so it can be tested without a database, because it
was wrong in a way that a database test would never have caught.

The previous implementation asked `token in text` against the item's name,
category and description joined together. Substring matching with no word
boundary meant `"tea" in "country-fried steak biscuit"` was true, and every
item whose name contained *steak* was classified as a beverage:

    Country-Fried Steak Biscuit   -> beverage
    Philly Steak Pizza            -> beverage
    Steak, Egg & Cheese Bagel     -> beverage
    Steak & Egg Burrito           -> beverage

`"bar"` matched *barbecue*, `"egg"` matched *veggie*, `"meal"` matched
*oatmeal*, and `"pie"` matched *pieces*. Everything here matches whole tokens.

`protein_ranking_eligible` is the flag that keeps condiments and drinks out of
a protein-per-dollar ranking. It is read by the ranking RPCs, so a wrong value
here puts a mayonnaise packet at the top of the app.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Sequence

# Tokens are alphanumeric runs; apostrophes are dropped so "dave's" -> "daves".
_TOKEN_RE = re.compile(r"[a-z0-9]+")

# Anything that is drunk rather than eaten. Excludes shakes, which are handled
# separately because they carry real protein and can legitimately be ranked.
_BEVERAGE = (
    "drink", "drinks", "beverage", "beverages", "coffee", "coffees", "tea",
    "teas", "coke", "cola", "sprite", "fanta", "pepsi", "soda", "pop",
    "lemonade", "limeade", "limeades", "juice", "water", "milk", "latte",
    "mocha", "cappuccino", "americano", "espresso", "frappe", "frappuccino",
    "brew", "refresher", "slush", "slushes", "slushie", "icee", "punch",
    "cider", "soft drink", "dr pepper", "mountain dew", "mtn dew",
    "baja blast", "pibb", "pibb xtra", "hi-c", "sweet tea", "iced tea",
    "hot chocolate", "ocean water", "macchiato",
    # "frapp" (not a word): `_TOKEN_RE` is ASCII-only, so an accented name
    # like "McCafe Caramel Frappé" tokenizes to ["...", "frapp"], silently
    # dropping the "é" — "frappe" above never matches. McCafe Caramel Frappe
    # was ranking as food for exactly this reason (Mocha Frappé happened to
    # also match on "mocha" and was unaffected).
    "frapp",
)

# Drunk, but with enough protein to be a real answer to "what should I order".
_SHAKE = (
    "shake", "shakes", "milkshake", "milkshakes", "frosty", "float", "malt",
    "smoothie", "smoothies", "blizzard", "concrete", "freeze",
)

# Condiments and add-ons. Never a meal, never rankable.
_SAUCE = (
    "sauce", "sauces", "dressing", "dressings", "ketchup", "mustard", "mayo",
    "mayonnaise", "dip", "dips", "syrup", "jam", "jelly", "condiment",
    "seasoning", "gravy", "salsa", "guacamole", "queso", "aioli", "relish",
)

_DESSERT = (
    "cookie", "cookies", "churro", "churros", "pie", "pies", "sundae",
    "dessert", "desserts", "brownie", "donut", "doughnut", "cake", "cinnabon",
    "ice cream", "candy bar", "apple pie",
)

_SIDE = (
    "fries", "tots", "totchos", "chips", "nuggets", "nugget", "nuggs",
    "side", "sides", "salad", "coleslaw", "slaw", "biscuit", "hash brown",
    "hash browns", "onion rings", "apple slices", "mac and cheese",
    "mozzarella sticks", "nachos",
)

_BREAKFAST = (
    "breakfast", "croissant", "croissants", "sausage", "egg", "eggs",
    "pancake", "pancakes", "hotcake", "hotcakes", "muffin", "bagel",
    "burrito", "waffle", "waffles", "omelette", "omelet", "scrambler",
)

_COMBO = (
    "combo", "combos", "bundle", "bundles", "meal", "meals", "meal deal",
    "munchie meal", "family box", "feast", "for two", "for four",
)

_ENTREE = (
    "burger", "burgers", "sandwich", "sandwiches", "wrap", "wraps", "whopper",
    "taco", "tacos", "quesadilla", "burrito", "bowl", "pizza", "sub", "subs",
    "melt", "hoagie", "footlong", "chicken", "beef", "steak", "fish",
    "hamburger", "cheeseburger", "baconator", "big mac", "mcchicken",
    "jr", "double", "triple",
)

_SNACK = ("snack", "snacks", "slider", "sliders", "popper", "poppers", "bites")

# A sauce word names the item only when it is the head of the name. In
# "Queso Loaded Fries" or "Loaded Queso Burrito" it is a topping, and the food
# word after it is what you are buying; in "Big Mac Sauce" or "Chips & Queso"
# the sauce word comes last and the item is the condiment. Modifiers like
# "double" and the catch-all "side" are left out: "Guacamole Side" is guacamole.
_FOOD_HEAD = tuple(
    p
    for p in _ENTREE + _SIDE + _DESSERT + _SNACK
    if p not in {"jr", "double", "triple", "side", "sides"}
)

# Dishes whose name ends in a sauce word: the sauce word is the topping or
# the shape, not the item (Carl's Jr.'s Biscuit 'N' Gravy and French Toast
# Dips, 2026-12-26). Kept to named dishes: "Chips & Queso" stays a condiment.
_DISH_PHRASES = (
    "biscuit n gravy", "biscuits n gravy", "biscuit and gravy", "biscuits and gravy",
    "french toast dips",
)

# "Dipping Sauce for Chicken" is still a sauce: a food word after "for" names
# what the sauce goes with, not what the item is.
_FOR = "for"


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokens. `"Dave's Single"` -> `["dave", "s", ...]`."""
    return _TOKEN_RE.findall(text.lower())


def _matches(tokens: Sequence[str], phrases: Iterable[str]) -> bool:
    """True when any phrase appears as consecutive whole tokens.

    Single words must match a whole token, so `"tea"` no longer fires on
    *steak*. Multi-word phrases like `"dr pepper"` match a consecutive run.
    """
    token_set = set(tokens)
    for phrase in phrases:
        parts = _TOKEN_RE.findall(phrase.lower())
        if not parts:
            continue
        if len(parts) == 1:
            if parts[0] in token_set:
                return True
            continue
        span = len(parts)
        for start in range(len(tokens) - span + 1):
            if list(tokens[start : start + span]) == parts:
                return True
    return False


def _last_match_end(tokens: Sequence[str], phrases: Iterable[str]) -> int:
    """Index just past the last whole-token match of any phrase, or -1."""
    end = -1
    for phrase in phrases:
        parts = _TOKEN_RE.findall(phrase.lower())
        if not parts:
            continue
        span = len(parts)
        for start in range(len(tokens) - span + 1):
            if list(tokens[start : start + span]) == parts:
                end = max(end, start + span)
    return end


def _is_condiment(name_tokens: Sequence[str]) -> bool:
    """A sauce word is in the name and no food word follows it."""
    if _matches(name_tokens, _DISH_PHRASES):
        return False
    end = _last_match_end(name_tokens, _SAUCE)
    if end < 0:
        return False
    tail = list(name_tokens[end:])
    if _FOR in tail:
        tail = tail[: tail.index(_FOR)]
    return not _matches(tail, _FOOD_HEAD)


def classify_menu_item(
    *,
    item_name: str,
    category: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Classify one menu item.

    The item's own name is the strongest signal, so it is weighted above the
    category and description: a "Steak Burrito" listed under a "Drinks &
    Sides" section is a burrito. Category and description only decide kinds
    the name is silent on.
    """
    name_tokens = tokenize(item_name or "")
    context_tokens = tokenize(" ".join(p for p in [category or "", description or ""] if p))
    all_tokens = name_tokens + context_tokens

    # Decided on the name alone. A condiment or a drink is what its name says
    # it is, and the surrounding section header is often wrong or generic.
    is_shake = _matches(name_tokens, _SHAKE)
    is_sauce = (not is_shake) and _is_condiment(name_tokens)
    is_beverage = is_shake or (
        (not is_sauce) and _matches(name_tokens, _BEVERAGE)
    )

    # Dessert before side, so "Apple Pie" is not caught by a "pie" side rule,
    # and before entree so "Cookie" does not fall through.
    is_dessert = (
        not (is_shake or is_beverage or is_sauce)
        and _matches(all_tokens, _DESSERT)
    )

    is_entree = _matches(name_tokens, _ENTREE)
    is_side = _matches(name_tokens, _SIDE)
    is_breakfast = _matches(all_tokens, _BREAKFAST)
    is_combo = _matches(all_tokens, _COMBO)
    is_snack = _matches(name_tokens, _SNACK)

    if is_shake:
        item_kind = "shake"
    elif is_beverage:
        item_kind = "beverage"
    elif is_sauce:
        item_kind = "sauce"
    elif is_dessert:
        item_kind = "dessert"
    elif is_combo:
        item_kind = "combo"
    # Entree outruns side and breakfast: a "Sausage Egg McMuffin" is breakfast,
    # but a "Steak Egg & Cheese Bagel" is still the thing you eat as a meal.
    elif is_entree:
        item_kind = "entree"
    elif is_breakfast:
        item_kind = "breakfast"
    elif is_side:
        item_kind = "side"
    elif is_snack:
        item_kind = "snack"
    else:
        item_kind = "unknown"

    is_food = not is_beverage and not is_sauce
    # Shakes are drunk but carry real protein, so they stay rankable.
    protein_ranking_eligible = is_food or is_shake

    return {
        "item_kind": item_kind,
        "is_food": is_food,
        "is_beverage": is_beverage,
        "protein_ranking_eligible": protein_ranking_eligible,
    }
