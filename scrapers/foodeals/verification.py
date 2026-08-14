"""
verification.py — does this data make sense?

The pipeline had no point at which anything asked that question, which is how
all of the following reached production and stayed there for months:

- a mayonnaise packet ranked #1 by protein per dollar;
- sixteen McDonald's items sharing one `(13.49 g protein, 270 kcal)` tuple,
  ketchup and coffee among them;
- every nutrition value stored per 100 g while every price is per item, so a
  Big Mac reads as 257 kcal against a published 563;
- a Burger King scraper pulling burgerking.com.my for months.

Each check below is a rule that would have caught one of those. They are pure
functions over rows so they can run in three places: on scraped data before it
is written, over the live database as an audit, and in tests.

Severity is the contract:

    ERROR  — do not serve this row. Ranking must exclude it.
    WARN   — serve it, but it wants a human eye.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

ERROR = "error"
WARN = "warn"

# US chains only. A .my domain is Malaysia, and its prices and menu do not
# apply to anyone using this app.
ALLOWED_DEAL_DOMAIN_SUFFIXES = (".com", ".us", ".net", ".org")
BLOCKED_DEAL_DOMAIN_SUFFIXES = (
    ".com.my", ".my", ".co.uk", ".uk", ".ca", ".au", ".com.au", ".in", ".ph",
    ".sg", ".nz", ".ie", ".de", ".fr", ".es", ".it", ".mx", ".br",
)

# A black coffee reporting 16.5 g of protein is matched to the wrong food.
MAX_BEVERAGE_PROTEIN_G = 3.0

# …but a dairy drink legitimately carries protein. McDonald's publishes 11 g
# for a large caramel frappe. Without this the rule would reject correct data
# from the chain itself, which is exactly the kind of false positive that
# gets a verification layer switched off.
DAIRY_DRINK_TOKENS = (
    "frappe", "frappuccino", "latte", "mocha", "cappuccino", "macchiato",
    "milk", "hot chocolate", "chocolate milk", "cocoa", "horchata", "eggnog",
    "smoothie",
    # "frapp": this check is a plain substring test against the raw name, not
    # a normalized token, so an accented "Frappé" fails to contain "frappe"
    # (plain e). It does contain "frapp" — the substring up to the accent.
    # Without this, McCafe Caramel Frappe's real 7 g of protein would trip
    # the 3 g plain-beverage ceiling and get quarantined as implausible.
    "frapp",
)
MAX_DAIRY_DRINK_PROTEIN_G = 20.0
# A condiment packet likewise.
MAX_SAUCE_PROTEIN_G = 3.0
MAX_SAUCE_CALORIES = 200.0

# A single fast-food item above this is implausible; below it, a real one.
MAX_PLAUSIBLE_ITEM_CALORIES = 2500.0
MAX_PLAUSIBLE_ITEM_PROTEIN_G = 200.0

# …but a whole multi-slice pizza legitimately exceeds a single item's normal
# ceiling — this project deliberately stores a whole pie's summed nutrition
# for specific Domino's deals (nutrition/dominos_pizza.py), not a per-slice
# amount, and every "*Pizza*"-named item already in this DB follows the same
# convention (dominos_menu.py: "each crust is one item," priced as a whole
# pie). Matched by name, same approach as `DAIRY_DRINK_TOKENS` above, so a
# genuinely-implausible non-pizza item is still caught. First hit: a medium
# 2-topping Parmesan Stuffed Crust pizza at 2960 kcal (heavier crust + a
# second topping push it past 2500; hand-verified against the PDF, not a
# computation bug) — 4000 leaves headroom for a Large or a heavier specialty
# pizza without opening the door to a genuine error.
WHOLE_PIZZA_TOKENS = ("pizza",)
MAX_PLAUSIBLE_WHOLE_PIZZA_CALORIES = 4000.0

# How many items may legitimately share one nutrition tuple within a brand.
# Two is normal (a combo and its standalone). Sixteen is a fan-out bug.
MAX_ITEMS_PER_NUTRITION_TUPLE = 2

# Categories the chain itself files under condiments. An item sitting in one
# of these while still ranking-eligible got there because the classifier reads
# the *name* and no rule finds the head noun — so "Spicy Ranch" and "Honey"
# stay eligible while "Spicy Buffalo Sauce" next to them does not.
CONDIMENT_CATEGORY_TOKENS = (
    "sauce", "condiment", "dressing", "dip", "extras", "add-on", "add on",
)

# Per-100 g detection. USDA SR Legacy reports per 100 g; the schema stores
# per serving. A menu whose calories never exceed this is reporting per 100 g,
# because real fast-food menus are full of items above it.
PER_100G_CALORIE_CEILING = 700.0
PER_100G_MIN_ITEMS = 20
PER_100G_MAX_SHARE_ABOVE_CEILING = 0.02


@dataclass(frozen=True)
class Finding:
    """One thing wrong with one row (or one whole source)."""

    rule: str
    severity: str
    subject: str
    detail: str

    def __str__(self) -> str:
        return f"[{self.severity.upper()}] {self.rule}: {self.subject} — {self.detail}"


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)

    def add(self, rule: str, severity: str, subject: str, detail: str) -> None:
        self.findings.append(Finding(rule, severity, subject, detail))

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == ERROR]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == WARN]

    @property
    def ok(self) -> bool:
        return not self.errors

    def extend(self, other: "Report") -> None:
        self.findings.extend(other.findings)

    def summary(self) -> str:
        by_rule: dict[str, int] = defaultdict(int)
        for f in self.findings:
            by_rule[f"{f.severity}:{f.rule}"] += 1
        if not by_rule:
            return "clean"
        return ", ".join(f"{k}={v}" for k, v in sorted(by_rule.items()))


def _f(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def check_nutrition_row(item: dict[str, Any]) -> Report:
    """Plausibility of one item's nutrition against what the item is.

    `item` needs: name, item_kind, is_beverage, protein_ranking_eligible,
    calories, protein_g.
    """
    report = Report()
    name = str(item.get("name") or "unnamed")
    kind = str(item.get("item_kind") or "unknown")
    calories = _f(item.get("calories"))
    protein = _f(item.get("protein_g"))

    if protein is not None:
        if item.get("is_beverage") and kind != "shake":
            lowered = name.lower()
            is_dairy = any(token in lowered for token in DAIRY_DRINK_TOKENS)
            ceiling = (
                MAX_DAIRY_DRINK_PROTEIN_G if is_dairy else MAX_BEVERAGE_PROTEIN_G
            )
            if protein > ceiling:
                report.add(
                    "beverage_protein", ERROR, name,
                    f"{protein:g} g protein in a drink (max {ceiling:g})",
                )
        if kind == "sauce" and protein > MAX_SAUCE_PROTEIN_G:
            report.add(
                "condiment_protein", ERROR, name,
                f"{protein:g} g protein in a condiment (max {MAX_SAUCE_PROTEIN_G:g})",
            )
        if protein > MAX_PLAUSIBLE_ITEM_PROTEIN_G:
            report.add(
                "protein_out_of_range", ERROR, name, f"{protein:g} g protein",
            )
        if protein < 0:
            report.add("protein_negative", ERROR, name, f"{protein:g} g")

    if calories is not None:
        if kind == "sauce" and calories > MAX_SAUCE_CALORIES:
            report.add(
                "condiment_calories", WARN, name,
                f"{calories:g} kcal in a condiment",
            )
        is_whole_pizza = any(token in name.lower() for token in WHOLE_PIZZA_TOKENS)
        calorie_ceiling = (
            MAX_PLAUSIBLE_WHOLE_PIZZA_CALORIES if is_whole_pizza else MAX_PLAUSIBLE_ITEM_CALORIES
        )
        if calories > calorie_ceiling:
            report.add(
                "calories_out_of_range", ERROR, name,
                f"{calories:g} kcal (max {calorie_ceiling:g})",
            )
        if calories < 0:
            report.add("calories_negative", ERROR, name, f"{calories:g} kcal")

    if calories is not None and protein is not None:
        # 4 kcal per gram of protein is the floor; allow a little slack for
        # rounding in published tables.
        if protein * 4 > calories * 1.05 + 5:
            report.add(
                "protein_exceeds_energy", ERROR, name,
                f"{protein:g} g protein cannot fit in {calories:g} kcal",
            )
        if calories == 0 and protein == 0:
            report.add("nutrition_all_zero", WARN, name, "0 kcal and 0 g protein")

    return report


def check_nutrition_fanout(items: Sequence[dict[str, Any]]) -> Report:
    """Detect one nutrition record copied across many different items.

    Pass the items for a single brand. Distinct products do not share an exact
    `(protein, calories)` pair more than a couple of times; when they do, one
    lookup result has been applied to everything it half-matched.

    That inference only holds for a source that matched on *names*. Rows
    marked `confirmed` came from the chain itself, keyed by the chain's own
    item id, and a chain publishes rounded figures — calories to the ten,
    protein to the gram — so collisions are arithmetic:

        Deluxe McCrispy, Spicy McCrispy, Spicy Deluxe McCrispy
            all genuinely 530 kcal / 27 g

    Flagging those would mean the verification layer calling the
    authoritative source wrong, which is how a verification layer ends up
    switched off. They are skipped. What replaces the check for those rows is
    stricter, not looser: `nutrition/writer.py` rejects two facts sharing one
    chain item id, which is the fan-out failure stated in terms the chain
    source can actually commit.
    """
    report = Report()
    buckets: dict[tuple[float, float], list[str]] = defaultdict(list)

    for item in items:
        if item.get("nutrition_confidence") == "confirmed":
            continue
        calories = _f(item.get("calories"))
        protein = _f(item.get("protein_g"))
        if calories is None or protein is None:
            continue
        if calories == 0 and protein == 0:
            continue  # genuinely shared by every zero-calorie drink
        buckets[(protein, calories)].append(str(item.get("name") or "unnamed"))

    for (protein, calories), names in buckets.items():
        if len(names) > MAX_ITEMS_PER_NUTRITION_TUPLE:
            sample = ", ".join(sorted(names)[:4])
            report.add(
                "nutrition_fanout", ERROR,
                f"({protein:g} g, {calories:g} kcal)",
                f"shared by {len(names)} items: {sample}"
                + ("…" if len(names) > 4 else ""),
            )
    return report


def check_ranking_eligibility(items: Sequence[dict[str, Any]]) -> Report:
    """Items filed under condiments that are still competing in the ranking.

    `get_top_items` ranks anything `is_food AND protein_ranking_eligible`, and
    the classifier sets those from the item's *name*. It has no rule that finds
    the head noun, so it splits a shelf of identical products:

        Taco Bell, "Sauces & Extras"
            Avocado Ranch Sauce      -> sauce,   ineligible
            Spicy Ranch              -> unknown, ELIGIBLE  (198 kcal, $0.80)
            Reduced-Fat Sour Cream   -> unknown, ELIGIBLE

    Spicy Ranch reached #4 on calories per dollar that way — a smaller version
    of the mayonnaise packet that used to rank #1.

    The chain's own category is the second opinion the name cannot give. It is
    a WARN and not an ERROR because the category is sometimes the wrong one:
    Taco Bell files "Chicken Chipotle Melt" under Sauces & Extras, and that is
    a real entree that should keep ranking. Demoting on category alone would
    trade one silent error for another, so this asks for a human instead.
    """
    report = Report()
    for item in items:
        if not (item.get("is_food") and item.get("protein_ranking_eligible")):
            continue
        if item.get("item_kind") == "sauce":
            continue  # already ineligible by kind; nothing to flag
        category = str(item.get("category") or "").lower()
        if not any(token in category for token in CONDIMENT_CATEGORY_TOKENS):
            continue
        report.add(
            "condiment_ranks_as_food", WARN,
            str(item.get("name") or "unnamed"),
            f"filed under {item.get('category')!r} but ranks as food "
            f"(item_kind={item.get('item_kind')})",
        )
    return report


def check_nutrition_basis(items: Sequence[dict[str, Any]], brand: str) -> Report:
    """Detect a whole brand stored per 100 g instead of per serving.

    Prices are per item. If nutrition is per 100 g, every ranking that divides
    one by the other is meaningless, and it fails silently because the numbers
    all look reasonable in isolation.

    A real fast-food menu has plenty of items above 700 kcal. A menu with
    almost none is not a light menu, it is a menu measured per 100 g.

    This is a heuristic, and it is only needed where the basis is unstated.
    Rows that declare `per_serving` are excluded — a source that says which
    basis it used does not need to be guessed at, and once a brand is fully
    re-sourced there is nothing here left to judge.
    """
    report = Report()
    items = [i for i in items if i.get("serving_basis") != "per_serving"]
    calories = [c for c in (_f(i.get("calories")) for i in items) if c is not None and c > 0]
    if len(calories) < PER_100G_MIN_ITEMS:
        return report

    above = sum(1 for c in calories if c > PER_100G_CALORIE_CEILING)
    share = above / len(calories)
    if share <= PER_100G_MAX_SHARE_ABOVE_CEILING:
        report.add(
            "nutrition_per_100g", ERROR, brand,
            f"only {above}/{len(calories)} items exceed "
            f"{PER_100G_CALORIE_CEILING:g} kcal — values look like per 100 g, "
            "not per serving, so protein per dollar is not comparable",
        )
    return report


def check_deal_source(deal: dict[str, Any]) -> Report:
    """Reject deals scraped from the wrong country's site."""
    report = Report()
    url = str(deal.get("source_url") or "")
    title = str(deal.get("title") or "untitled")
    if not url:
        report.add("deal_no_source", WARN, title, "no source_url")
        return report

    host = url.split("//", 1)[-1].split("/", 1)[0].lower().split(":")[0]
    for suffix in BLOCKED_DEAL_DOMAIN_SUFFIXES:
        if host.endswith(suffix):
            report.add(
                "deal_foreign_domain", ERROR, title,
                f"scraped from {host} — not a US source",
            )
            break
    return report


def check_deal_is_rankable(deal: dict[str, Any]) -> Report:
    """A deal the ranking cannot use is not worth storing.

    The ranking needs an item, a price and nutrition. An offer that names no
    item — `$3 off $20+`, `Wanna save $$ with McValue` — cannot produce a
    protein-per-dollar figure, and inventing a basket to give it one is what
    produced the `ORDER DELIVERY TODAY!` results.
    """
    report = Report()
    title = str(deal.get("title") or "untitled")
    items = deal.get("deal_items") or []
    has_price = any(
        _f(deal.get(field)) is not None
        for field in ("effective_price_amount", "headline_price_amount", "discount_amount")
    )

    if not items:
        report.add(
            "deal_no_items", WARN, title,
            "names no menu item, so it cannot be ranked on its own",
        )
    if not has_price:
        report.add("deal_no_price", WARN, title, "no price or discount amount")
    return report


def check_price_provenance(prices: Sequence[dict[str, Any]], brand: str) -> Report:
    """A price with no recorded source cannot be traced, re-fetched, or aged
    out by machine (roadmap step 1.4).

    WARN, not ERROR: an untraceable price still ranks fine today — this flags
    a bookkeeping gap, not a wrong number. It exists so a brand added later
    without a `price_source_url` wired up (see `cli._menu_scraper_registry`)
    shows up here instead of silently repeating the gap this check was
    written to close.
    """
    report = Report()
    if not prices:
        return report
    missing = [p for p in prices if not p.get("price_source_url")]
    if missing:
        report.add(
            "price_missing_source", WARN, brand,
            f"{len(missing)}/{len(prices)} price observations carry no "
            "price_source_url — untraceable if the source page changes",
        )
    return report


def check_source_yield(
    *, source: str, current_count: int, previous_count: int | None
) -> Report:
    """A source that used to return rows and now returns none is broken.

    Zero is the shape a silent parser failure takes, and without this it is
    indistinguishable from a chain simply having no promos this week.
    """
    report = Report()
    if previous_count is None:
        if current_count == 0:
            report.add("source_empty", WARN, source, "returned 0 rows on first run")
        return report

    if current_count == 0 and previous_count > 0:
        report.add(
            "source_went_empty", ERROR, source,
            f"returned 0 rows, was {previous_count} — treat as a failure, not an empty result",
        )
    elif previous_count >= 10 and current_count < previous_count * 0.5:
        report.add(
            "source_yield_drop", WARN, source,
            f"returned {current_count}, was {previous_count}",
        )
    return report


def verify_brand_menu(brand: str, items: Sequence[dict[str, Any]]) -> Report:
    """Every menu check, for one brand's items."""
    report = Report()
    for item in items:
        report.extend(check_nutrition_row(item))
    report.extend(check_nutrition_fanout(items))
    report.extend(check_nutrition_basis(items, brand))
    report.extend(check_ranking_eligibility(items))
    return report


def verify_deals(deals: Iterable[dict[str, Any]]) -> Report:
    """Every deal check, for a batch of scraped deals."""
    report = Report()
    for deal in deals:
        report.extend(check_deal_source(deal))
        report.extend(check_deal_is_rankable(deal))
    return report
