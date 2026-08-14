"""
Fixture tests for the deal-parser layer (roadmap step 3.4).

Each fixture is a real page snapshot a live scrape run actually saved to
`scrapers/data/raw/` (gitignored) on 2026-07-08, copied here and frozen. The
parser runs against it offline, so a chain redesigning its page shows up as
a failure in the live scheduled run (steps 3.1–3.3), not as a red build here
— and a genuine parser regression shows up here even with no network access
at all, which nothing before this step could tell apart.

Two chains, two different parsing strategies, on purpose: Wendy's falls
through CSS card selectors with a JSON-LD fallback; McDonald's is a single
teaser-card selector. Extending this to the other six deal-scraper sources
is copying one of these two shapes and saving a fixture the same way this
one was — `scrapers/data/raw/<chain>/<crawl_id>/` already exists after any
`foodeals scrape` run — not new test infrastructure.
"""

from __future__ import annotations

import json
from pathlib import Path

from foodeals.models import RawSourceDocument
from foodeals_parser.chains.dominos import DominosParser
from foodeals_parser.chains.jack_in_the_box import JackInTheBoxParser
from foodeals_parser.chains.mcdonalds import McDonaldsParser
from foodeals_parser.chains.taco_bell import TacoBellParser
from foodeals_parser.chains.wendys import WendysParser

FIXTURES = Path(__file__).parent / "fixtures"


def _document(**overrides: object) -> RawSourceDocument:
    defaults: dict[str, object] = dict(
        chain_slug="",
        chain_name="",
        crawl_id="fixture",
        source_name="",
        source_url="",
        content_type="text/html",
        body="",
        fetched_at="2026-07-08T21:36:25+00:00",
    )
    defaults.update(overrides)
    return RawSourceDocument(**defaults)  # type: ignore[arg-type]


class TestWendysOffersPage:
    def test_parses_the_known_offers(self) -> None:
        body = (FIXTURES / "wendys_offers_coupons.html").read_text(encoding="utf-8")
        document = _document(
            chain_slug="wendys",
            chain_name="Wendy's",
            source_name="offers_coupons",
            source_url="https://www.wendys.com/offers-coupons",
            body=body,
        )

        deals = WendysParser().parse_document(document)

        titles = {deal.title for deal in deals}
        assert titles == {
            "$1 off Premium Combo",
            "$3 Off $20+ Purchase",
            "Wendy's Wednesday - Free 6pc Nuggs w/ $5 Purchase",
            "Fryday - Free Any Size Fry w/ $5 Purchase",
        }

    def test_an_empty_page_yields_no_deals_not_an_exception(self) -> None:
        document = _document(
            chain_slug="wendys",
            chain_name="Wendy's",
            source_name="offers_coupons",
            source_url="https://www.wendys.com/offers-coupons",
            body="<html><body>nothing here</body></html>",
        )

        assert WendysParser().parse_document(document) == []


class TestWendysNewHighlightCards:
    """
    "$1 Off Crispy Chicken or 4-piece Nuggets w/ $5 Purchase" and "Free
    Small Chili w/ $5 Purchase" aren't in `wendys_offers_coupons.html`
    (frozen 2026-07-08) -- they're real active, `auto_approved` deals in the
    live DB (found 2026-08-13 while auditing every chain for the same
    "correctly scraped, never structured" pattern McDonald's had), so there's
    no frozen snapshot to replay against. Synthetic HTML built to the same
    `div.brick--highlight-card` shape as the real fixture (verified against
    it directly: title and `field__item` share one div, not nested, which is
    what `_extract_preferred_titles`' regex actually depends on).
    """

    def _card(self, title: str, image_alt: str) -> str:
        return (
            '<div class="brick brick--highlight-card">'
            f'<img alt="{image_alt}" class="media__element" src="x.png"/>'
            '<div class="inner">'
            f'<div class="clearfix field field--name-field-highlightcard-thumbheading field__item">{title}</div>'
            f'<div class="clearfix field field--name-field-highlightcard-cardheading field__item">{title}</div>'
            '<div class="field field--name-field-highlightcard-cta field__item">'
            '<a href="https://order.wendys.com/rewards-store?lang=en_US">Claim Offer</a>'
            "</div></div></div>"
        )

    def _parse(self, cards_html: str):
        document = _document(
            chain_slug="wendys",
            chain_name="Wendy's",
            source_name="offers_coupons",
            source_url="https://www.wendys.com/offers-coupons",
            body=f"<html><body>{cards_html}</body></html>",
        )
        return WendysParser().parse_document(document)

    def test_off_either_or_names_both_items(self) -> None:
        deal = self._parse(
            self._card("$1 Off Crispy Chicken or 4-piece Nuggets w/ $5 Purchase", "Crispy Chicken Sandwich")
        )[0]

        assert deal.deal_type == "fixed_off"
        assert deal.discount_amount == 1.0
        assert deal.deal_items == [
            {"item_name_text": "Crispy Chicken", "item_role": "discounted_item", "quantity": 1},
            {"item_name_text": "4-piece Nuggets", "item_role": "discounted_item", "quantity": 1},
        ]

    def test_free_item_regex_does_not_shadow_existing_hardcoded_titles(self) -> None:
        # "Wendy's Wednesday - Free 6pc Nuggs..." and "Fryday - Free Any Size
        # Fry..." don't start with "Free" (their titles start with the
        # weekday name), so the new anchored `^free\s+...` regex must not
        # fire for them -- the existing "6pc nuggs"/"any size fry" keyword
        # branches stay the only source for these two, unchanged.
        deals = self._parse(
            self._card("Wendy's Wednesday - Free 6pc Nuggs w/ $5 Purchase", "6pc Nuggs")
            + self._card("Fryday - Free Any Size Fry w/ $5 Purchase", "Any Size Fry")
        )
        by_title = {d.title: d for d in deals}

        assert by_title["Wendy's Wednesday - Free 6pc Nuggs w/ $5 Purchase"].deal_items == [
            {"item_name_text": "6 piece Chicken Nuggets", "item_role": "discounted_item", "quantity": 1}
        ]
        assert by_title["Fryday - Free Any Size Fry w/ $5 Purchase"].deal_items == [
            {"item_name_text": "Any Size Fry", "item_role": "discounted_item", "quantity": 1}
        ]

    def test_free_item_starting_with_free_names_the_item(self) -> None:
        deal = self._parse(self._card("Free Small Chili w/ $5 Purchase", "Wendy's Chili"))[0]

        assert deal.deal_type == "free_item"
        assert deal.deal_items == [
            {"item_name_text": "Small Chili", "item_role": "discounted_item", "quantity": 1}
        ]

    def test_cent_price_with_no_dollar_sign_is_still_a_real_price(self) -> None:
        # 2026-08-14: real live card, "99-cent Any Size Soft Drink w/
        # Qualifying Purchase" -- no "$" anywhere in the title, so every
        # existing branch (`"off" and "$"`, `_PURCHASE_RE`'s `w/ $X
        # purchase`) missed it and it landed as `deal_type: "other"` with
        # no price and no deal_items at all, despite being a clean,
        # single-item fixed-price deal.
        deal = self._parse(
            self._card(
                "99-cent Any Size Soft Drink w/ Qualifying Purchase",
                "Glass with Coca-Cola",
            )
        )[0]

        assert deal.deal_type == "fixed_price"
        assert deal.headline_price_amount == 0.99
        assert deal.effective_price_amount == 0.99
        assert deal.deal_items == [
            {"item_name_text": "Any Size Soft Drink", "item_role": "discounted_item", "quantity": 1}
        ]


class TestMcDonaldsDealsPage:
    def test_parses_the_known_offers(self) -> None:
        body = (FIXTURES / "mcdonalds_deals.html").read_text(encoding="utf-8")
        document = _document(
            chain_slug="mcdonalds",
            chain_name="McDonald's",
            source_name="deals",
            source_url="https://www.mcdonalds.com/us/en-us/deals.html",
            body=body,
        )

        deals = McDonaldsParser().parse_document(document)

        assert len(deals) == 5
        assert any(deal.title.startswith("Free Snack Wrap") for deal in deals)
        assert any("McValue" in deal.title for deal in deals)

    def test_an_empty_page_yields_no_deals_not_an_exception(self) -> None:
        document = _document(
            chain_slug="mcdonalds",
            chain_name="McDonald's",
            source_name="deals",
            source_url="https://www.mcdonalds.com/us/en-us/deals.html",
            body="<html><body>nothing here</body></html>",
        )

        assert McDonaldsParser().parse_document(document) == []

    def _parse(self):
        body = (FIXTURES / "mcdonalds_deals.html").read_text(encoding="utf-8")
        document = _document(
            chain_slug="mcdonalds",
            chain_name="McDonald's",
            source_name="deals",
            source_url="https://www.mcdonalds.com/us/en-us/deals.html",
            body=body,
        )
        return McDonaldsParser().parse_document(document)

    def test_under_3_menu_structures_every_bold_item_as_its_own_choice(self) -> None:
        # 2026-08-13: this card's 10 bold items were each captured verbatim
        # into `deal_items` fine, but with no `deal_type`/roles set at all
        # (fell through to the generic "other" case) -- zero evaluated
        # options in production despite naming a McDouble, McChicken, and
        # 4pc Nuggets at a real $3 fixed price.
        deals = self._parse()
        deal = next(d for d in deals if d.title.startswith("The Under $3 Menu"))

        assert deal.deal_type == "fixed_price"
        assert deal.headline_price_amount == 3.0
        names = {item["item_name_text"] for item in deal.deal_items}
        assert names == {
            "Sausage McMuffin", "Sausage Biscuit", "Sausage Burrito", "Hash Browns",
            "Premium Roast Coffee", "McChicken", "McDouble", "4 piece Chicken McNuggets",
            "Fries", "soft drink",
        }
        assert all(item["item_role"] == "discounted_item" for item in deal.deal_items)

    def test_meal_deal_bundles_split_pick_and_get_sentences_into_real_items(self) -> None:
        # 2026-08-13: "Pick a Sausage McMuffin or Sausage Biscuit" and "Get
        # Hash Browns and a small Premium Roast Coffee" were each taken
        # verbatim as one nonsense `included_item` -- never a `choice_item`,
        # so `_build_bundle_options` (requires at least one) always produced
        # zero options for both of these, despite a real $4/$5 price.
        deals = self._parse()

        breakfast = next(d for d in deals if d.title == "$4 Meal Deals: Breakfast")
        assert breakfast.deal_type == "bundle_price"
        assert breakfast.headline_price_amount == 4.0
        choices = {i["item_name_text"] for i in breakfast.deal_items if i["item_role"] == "choice_item"}
        included = {i["item_name_text"] for i in breakfast.deal_items if i["item_role"] == "included_item"}
        assert choices == {"Sausage McMuffin", "Sausage Biscuit"}
        assert included == {"Hash Browns", "Premium Roast Coffee"}

        lunch = next(d for d in deals if d.title.startswith("Meal Deals starting at $5"))
        assert lunch.deal_type == "bundle_price"
        assert lunch.headline_price_amount == 5.0
        choices = {i["item_name_text"] for i in lunch.deal_items if i["item_role"] == "choice_item"}
        included = {i["item_name_text"] for i in lunch.deal_items if i["item_role"] == "included_item"}
        assert choices == {"McDouble", "McChicken"}
        assert included == {"4 piece Chicken McNuggets", "Fries", "Coca-Cola"}


class TestMcDonaldsFreeItemAndDreamDealCards:
    """
    These three card shapes ("Free Big Mac w/ $1 min. Purchase", "Free
    medium Fries with $1 minimum purchase", "Dream deal: $2 Breakfast
    Sandwich") aren't in `mcdonalds_deals.html` -- that fixture was frozen
    2026-07-08, and these appeared in a later successful scrape before
    McDonald's scraping broke 2026-08-11 (real rows in the live DB, title/
    summary/terms copied verbatim from `deals.offer_text`/`deals.summary`).
    Synthetic HTML built to the same `div.teaser` > `cmp-teaser__title` /
    `cmp-teaser__description` shape as the real fixture, since there's no
    frozen live snapshot to replay against for these three specifically.
    """

    def _card(self, title_tag: str, title: str, description_html: str) -> str:
        return (
            '<div class="teaser cmp-teaser--publication-default">'
            '<div class="cmp-teaser"><div class="cmp-teaser__content"><div class="cmp-teaser__body">'
            f'<div class="cmp-teaser__title"><{title_tag}>{title}</{title_tag}></div>'
            f'<div class="cmp-teaser__description">{description_html}</div>'
            "</div></div></div></div>"
        )

    def _parse(self, cards_html: str):
        document = _document(
            chain_slug="mcdonalds",
            chain_name="McDonald's",
            source_name="deals",
            source_url="https://www.mcdonalds.com/us/en-us/deals.html",
            body=f"<html><body>{cards_html}</body></html>",
        )
        return McDonaldsParser().parse_document(document)

    def test_free_big_mac_with_min_purchase(self) -> None:
        html = self._card(
            "h2",
            "Free Big Mac® w/ $1 min. Purchase",
            "<p>Download the app and get a free Big Mac with your first purchase of $1+.*</p>"
            "<p><span class='legal-pub'>*Must opt in to Rewards. Order in the App</span></p>",
        )
        deal = self._parse(html)[0]

        assert deal.deal_type == "free_item"
        assert deal.headline_price_amount == 0.0
        assert deal.min_purchase_amount == 1.0
        assert deal.deal_items == [
            {
                "item_name_text": "Big Mac",
                "item_role": "discounted_item",
                "quantity": 1,
                "discount_kind": "free",
                "benefit_price_amount": 0.0,
            }
        ]

    def test_free_medium_fries_uses_with_not_slash(self) -> None:
        # Same "Free X {w/|with} ..." shape, but this real title uses "with"
        # instead of "w/" -- regression case for a `\b` bug that matched "w/"
        # (a non-word char immediately followed by another non-word char, so
        # `\b` never fires there) but silently failed to match "with" when
        # `\b` sat outside the alternation instead of inside it.
        html = self._card(
            "h3",
            "Free medium Fries with $1 minimum purchase",
            "<p>Download the app and get 'em with your purchase of $1+.*</p>"
            "<p><span class='legal-pub'>*Order in the App</span></p>",
        )
        deal = self._parse(html)[0]

        assert deal.deal_type == "free_item"
        assert deal.min_purchase_amount == 1.0
        assert deal.deal_items[0]["item_name_text"] == "Fries"

    def test_dream_deal_matches_only_named_breakfast_sandwiches(self) -> None:
        html = self._card(
            "h3",
            "Dream deal: $2 Breakfast Sandwich",
            "<p>Choose from a Sausage, Egg &amp; Cheese McGriddles® , "
            "Bacon, Egg &amp; Cheese Biscuit , Egg McMuffin® and more "
            "once a week only in the app.*</p>"
            "<p><span class='legal-pub'>*Order in the App</span></p>",
        )
        deal = self._parse(html)[0]

        assert deal.deal_type == "fixed_price"
        assert deal.headline_price_amount == 2.0
        assert [item["item_name_text"] for item in deal.deal_items] == [
            "Sausage, Egg & Cheese McGriddles",
            "Bacon, Egg & Cheese Biscuit",
            "Egg McMuffin",
        ]

    def test_catalog_matching_does_not_double_count_a_prefix_name(self) -> None:
        # "Sausage McMuffin with Egg" contains "Sausage McMuffin" as a
        # substring -- longest-match-first must claim that span so the
        # shorter name isn't also reported.
        html = self._card(
            "h3",
            "Dream deal: $3 Breakfast Sandwich",
            "<p>Choose from a Sausage McMuffin with Egg or an Egg McMuffin.*</p>"
            "<p><span class='legal-pub'>*Order in the App</span></p>",
        )
        deal = self._parse(html)[0]

        names = [item["item_name_text"] for item in deal.deal_items]
        assert names == ["Sausage McMuffin with Egg", "Egg McMuffin"]
        assert "Sausage McMuffin" not in names


class TestJackInTheBoxDealsPage:
    """
    Fixture captured live 2026-08-12 from the third-party fallback source
    (`jackinthebox-menuus.com/deals/`) — flagged lower-trust in
    `SourceDefinition.notes`. Only the two "N for $X <single item>" titles
    get structured `deal_items`/`deal_type='fixed_price'`; everything else
    on this page is either missing a price entirely, an approximate range,
    or (the "Jack Wraps Expansion" heading) a menu-news recap that says its
    own referenced promo "has ended" — none of that is precise enough to
    turn into a dollar-value claim. See planning/architecture.md.
    """

    def _parse(self):
        body = (FIXTURES / "jackinthebox_deals.html").read_text(encoding="utf-8")
        document = _document(
            chain_slug="jack_in_the_box",
            chain_name="Jack in the Box",
            source_name="deals_fallback",
            source_url="https://jackinthebox-menuus.com/deals/",
            body=body,
        )
        return JackInTheBoxParser().parse_document(document)

    def test_structures_the_two_clean_fixed_price_deals(self) -> None:
        deals = self._parse()
        by_title = {deal.title: deal for deal in deals}

        croissants = by_title["2 for $5.50 Sausage Croissants"]
        assert croissants.deal_type == "fixed_price"
        assert croissants.headline_price_amount == 5.50
        assert croissants.effective_price_amount == 5.50
        assert croissants.deal_items == [
            {"item_name_text": "Sausage Croissant", "item_role": "discounted_item", "quantity": 2}
        ]

        wraps = by_title["2 for $6 Breakfast Jack Wraps"]
        assert wraps.deal_type == "fixed_price"
        assert wraps.headline_price_amount == 6.0
        assert wraps.deal_items == [
            {"item_name_text": "Breakfast Jack Wrap", "item_role": "discounted_item", "quantity": 2}
        ]

    def test_leaves_imprecise_or_priceless_titles_unstructured(self) -> None:
        deals = self._parse()
        by_title = {deal.title: deal for deal in deals}

        # No price anywhere in the source text — nothing to structure.
        assert by_title["Jumbo Jack Meal Deal for Two"].deal_items == []
        assert by_title["Jumbo Meal Deal"].deal_items == []
        assert by_title["Jack’s Meal Deal for Four"].deal_items == []

        # "typically around $1.29-$1.99" is a range, not a fixed price.
        assert by_title["Two Tacos"].deal_items == []

        # Explicitly says its own referenced promo "has ended" — not a live deal.
        assert by_title["Jack Wraps Expansion"].deal_items == []

    def test_an_empty_page_yields_no_deals_not_an_exception(self) -> None:
        document = _document(
            chain_slug="jack_in_the_box",
            chain_name="Jack in the Box",
            source_name="deals_fallback",
            source_url="https://jackinthebox-menuus.com/deals/",
            body="<html><body>nothing here</body></html>",
        )

        assert JackInTheBoxParser().parse_document(document) == []


class TestTacoBellDealsPage:
    """
    Fixture captured live 2026-08-12 from a third-party fallback source
    (brandeating.com's multi-chain promotions page) — flagged lower-trust in
    `SourceDefinition.notes`, same tier as JITB's fallback. Taco Bell's own
    offers-and-deals page was checked first and has zero priced offers in its
    static HTML, only a loyalty-signup CTA. This page covers many chains on
    one URL; the parser scopes to the `id="tacobell"` section only, so
    unrelated chains' deals (with their own $ amounts) never leak in.
    """

    def _parse(self):
        body = (FIXTURES / "brandeating_current_menu_promotions.html").read_text(encoding="utf-8")
        document = _document(
            chain_slug="taco_bell",
            chain_name="Taco Bell",
            source_name="deals_fallback",
            source_url="https://www.brandeating.com/p/current-menu-promotions.html",
            body=body,
        )
        return TacoBellParser().parse_document(document)

    def test_structures_the_two_clean_fixed_price_deals(self) -> None:
        deals = self._parse()
        by_title = {deal.title: deal for deal in deals}

        happier_hour = by_title["Happier Hour Drinks - Medium Fountain Drink or Freeze for $1 from 2 - 5 PM"]
        assert happier_hour.deal_type == "fixed_price"
        assert happier_hour.headline_price_amount == 1.0
        assert happier_hour.deal_items == [
            {"item_name_text": "Medium Fountain Drink", "item_role": "discounted_item", "quantity": 1},
            {"item_name_text": "Freeze", "item_role": "discounted_item", "quantity": 1},
        ]

        party_pack = by_title["Drinks Party Pack - 4 drinks for $5"]
        assert party_pack.deal_type == "fixed_price"
        assert party_pack.headline_price_amount == 5.0
        assert party_pack.deal_items == [
            {"item_name_text": "drinks", "item_role": "discounted_item", "quantity": 4}
        ]

    def test_leaves_unresolvable_bundle_concepts_unstructured(self) -> None:
        # "Build Your Own X"/"Meal for N" name a bundle, not a discrete
        # scraped menu item — same unresolvable shape as Wendy's "Premium
        # Combo" (see deal_linker.py). Captured for visibility, no deal_items.
        deals = self._parse()
        by_title = {deal.title: deal for deal in deals}

        assert by_title["$7 Build Your Own Luxe Cravings Box"].deal_items == []
        assert by_title["$15.00 Meal for 2"].deal_items == []
        assert by_title["$25.00 Meal for 4 (price varies)"].deal_items == []

    def test_skips_priceless_lines_and_other_chains_sections(self) -> None:
        deals = self._parse()
        titles = {deal.title for deal in deals}

        assert not any("Digital Deals" in title for title in titles)
        assert not any("Current Online National Exclusive Items" == title for title in titles)
        # Sanity: nothing from a neighboring chain's section (e.g. Wendy's,
        # which sits right after Taco Bell's div in the source page) leaked in.
        assert not any("Frosty" in title or "Wendy" in title for title in titles)
        assert len(deals) == 5

    def test_an_empty_page_yields_no_deals_not_an_exception(self) -> None:
        document = _document(
            chain_slug="taco_bell",
            chain_name="Taco Bell",
            source_name="deals_fallback",
            source_url="https://www.brandeating.com/p/current-menu-promotions.html",
            body="<html><body>nothing here</body></html>",
        )

        assert TacoBellParser().parse_document(document) == []


class TestDominosCanary:
    """
    `DominosParser` doesn't derive the deal from the page (see its
    docstring for why: the one static string that pairs a price with a
    topping count says "3-Topping", contradicting the DB). It only checks
    that the `tiles.wlc_psc_awareness.toppings` i18next tile still reads
    "CARRYOUT ANY 1-TOPPING", re-affirming a hand-verified $7.99 deal if
    so and yielding nothing (which expires the deal for review) if not.
    Synthetic `__NEXT_DATA__` bodies built to the real nesting
    (`props.pageProps._nextI18Next.initialI18nStore.en.tiles`), verified
    against a live fetch on 2026-08-14 -- no full-page fixture checked in
    given the real page is a ~114KB bag of mostly-unrelated translation
    strings.
    """

    def _body(self, tiles: dict) -> str:
        next_data = {
            "props": {
                "pageProps": {
                    "_nextI18Next": {
                        "initialI18nStore": {"en": {"tiles": tiles}}
                    }
                }
            }
        }
        return (
            '<script id="__NEXT_DATA__" type="application/json">'
            f"{json.dumps(next_data)}"
            "</script>"
        )

    def _parse(self, tiles: dict):
        document = _document(
            chain_slug="dominos",
            chain_name="Domino's",
            source_name="deals_page",
            source_url="https://www.dominos.com/en/deals",
            body=self._body(tiles),
        )
        return DominosParser().parse_document(document)

    def test_expected_toppings_text_yields_the_hand_verified_deal(self) -> None:
        deals = self._parse(
            {"wlc_psc_awareness": {"toppings": "CARRYOUT ANY 1-TOPPING"}}
        )

        assert len(deals) == 1
        deal = deals[0]
        assert deal.deal_type == "fixed_price"
        assert deal.headline_price_amount == 7.99
        assert deal.effective_price_amount == 7.99
        assert deal.requires_pickup is True
        assert deal.excludes_delivery is True
        assert deal.deal_items == [
            {
                "item_name_text": "Pepperoni Pizza (Hand Tossed)",
                "item_role": "discounted_item",
                "quantity": 1,
            }
        ]

    def test_changed_topping_count_yields_no_deals(self) -> None:
        # e.g. a real promo change to 2-topping or 3-topping -- must not
        # keep asserting the old 1-topping claim.
        deals = self._parse(
            {"wlc_psc_awareness": {"toppings": "CARRYOUT ANY 2-TOPPING"}}
        )

        assert deals == []

    def test_missing_awareness_key_yields_no_deals_not_an_exception(self) -> None:
        deals = self._parse({"SomeOtherTile": "unrelated"})

        assert deals == []

    def test_no_next_data_script_yields_no_deals_not_an_exception(self) -> None:
        document = _document(
            chain_slug="dominos",
            chain_name="Domino's",
            source_name="deals_page",
            source_url="https://www.dominos.com/en/deals",
            body="<html><body>nothing here</body></html>",
        )

        assert DominosParser().parse_document(document) == []

    def test_malformed_next_data_json_yields_no_deals_not_an_exception(self) -> None:
        document = _document(
            chain_slug="dominos",
            chain_name="Domino's",
            source_name="deals_page",
            source_url="https://www.dominos.com/en/deals",
            body='<script id="__NEXT_DATA__" type="application/json">{not json</script>',
        )

        assert DominosParser().parse_document(document) == []


class TestDominosMixAndMatchCanary:
    """
    Same shape as `TestDominosCanary`, for the Mix & Match deal ($6.99
    each, any 2+): neither `tiles.mix_match_deal` nor
    `tiles.choose_any_2_or_more` ever carries a price, so both are treated
    as a canary for "the deal, and its 2-item minimum, are still what was
    hand-verified" rather than a source the price is derived from. See
    `DominosParser`'s module docstring for why only one representative
    pizza is priced, not the full pizzas/sides/desserts list.
    """

    def _body(self, tiles: dict) -> str:
        next_data = {
            "props": {
                "pageProps": {
                    "_nextI18Next": {
                        "initialI18nStore": {"en": {"tiles": tiles}}
                    }
                }
            }
        }
        return (
            '<script id="__NEXT_DATA__" type="application/json">'
            f"{json.dumps(next_data)}"
            "</script>"
        )

    def _parse(self, tiles: dict):
        document = _document(
            chain_slug="dominos",
            chain_name="Domino's",
            source_name="deals_page",
            source_url="https://www.dominos.com/en/deals",
            body=self._body(tiles),
        )
        return DominosParser().parse_document(document)

    _VALID_TILES = {
        "mix_match_deal": "Mix & Match Deal",
        "choose_any_2_or_more": "Choose Any 2 or More",
    }

    def test_expected_tiles_yield_the_hand_verified_deal(self) -> None:
        deals = self._parse(self._VALID_TILES)

        assert len(deals) == 1
        deal = deals[0]
        assert deal.title == "Mix & Match Deal"
        assert deal.deal_type == "mix_and_match"
        assert deal.headline_price_amount == 6.99
        assert deal.effective_price_amount == 6.99
        assert deal.minimum_quantity == 2
        assert deal.deal_items == [
            {
                "item_name_text": "Pepperoni Pizza (Hand Tossed)",
                "item_role": "discounted_item",
                "quantity": 1,
            }
        ]

    def test_changed_quantity_text_yields_no_deal(self) -> None:
        # e.g. a real promo change to "Choose Any 3 or More" -- must not
        # keep asserting the old 2-item-minimum claim.
        deals = self._parse(
            {**self._VALID_TILES, "choose_any_2_or_more": "Choose Any 3 or More"}
        )

        assert deals == []

    def test_missing_deal_name_tile_yields_no_deal(self) -> None:
        tiles = dict(self._VALID_TILES)
        del tiles["mix_match_deal"]

        assert self._parse(tiles) == []

    def test_missing_quantity_tile_yields_no_deal(self) -> None:
        tiles = dict(self._VALID_TILES)
        del tiles["choose_any_2_or_more"]

        assert self._parse(tiles) == []

    def test_both_dominos_deals_can_coexist(self) -> None:
        deals = self._parse(
            {**self._VALID_TILES, "wlc_psc_awareness": {"toppings": "CARRYOUT ANY 1-TOPPING"}}
        )

        titles = {deal.title for deal in deals}
        assert titles == {"Large 1-Topping Pizza Carryout Deal", "Mix & Match Deal"}


class TestDominosPerfectCombo:
    """
    Unlike the other two Domino's deals, `tiles.1999PerfectCombo_
    description` is a single complete sentence naming exact quantities
    *and* a real price together -- so this deal's price is derived from
    the page every run instead of hand-entered, and the "canary" here
    doubles as the actual composition check (all four named quantities
    must still be present verbatim, not just some marker text).
    """

    _REAL_DESCRIPTION = (
        "2 Medium 1-Topping Pizzas, 16-piece Parmesan Bread Bites, "
        "8 Piece Cinnamon Bread Twists and a 2 Liter of Coke for $19.99."
    )

    def _body(self, tiles: dict) -> str:
        next_data = {
            "props": {
                "pageProps": {
                    "_nextI18Next": {
                        "initialI18nStore": {"en": {"tiles": tiles}}
                    }
                }
            }
        }
        return (
            '<script id="__NEXT_DATA__" type="application/json">'
            f"{json.dumps(next_data)}"
            "</script>"
        )

    def _parse(self, tiles: dict):
        document = _document(
            chain_slug="dominos",
            chain_name="Domino's",
            source_name="deals_page",
            source_url="https://www.dominos.com/en/deals",
            body=self._body(tiles),
        )
        return DominosParser().parse_document(document)

    def test_real_description_yields_the_derived_price_deal(self) -> None:
        deals = self._parse({"1999PerfectCombo_description": self._REAL_DESCRIPTION})

        assert len(deals) == 1
        deal = deals[0]
        assert deal.title == "Perfect Combo Deal"
        assert deal.deal_type == "bundle_price"
        assert deal.headline_price_amount == 19.99
        assert deal.effective_price_amount == 19.99
        assert deal.deal_items == [
            {
                "item_name_text": "Medium Hand Tossed Pepperoni Pizza",
                "item_role": "included_item",
                "quantity": 2,
            },
            {
                "item_name_text": "Parmesan Bread Bites",
                "item_role": "included_item",
                "quantity": 4,
            },
            {
                "item_name_text": "Cinnamon Bread Twists",
                "item_role": "included_item",
                "quantity": 4,
            },
            {
                "item_name_text": "2-Liter Coca-Cola",
                "item_role": "included_item",
                "quantity": 1,
            },
        ]

    def test_changed_price_is_picked_up_not_ignored(self) -> None:
        # This deal's price is derived, not hand-entered -- a real price
        # change on the page must actually change what this parses to.
        changed = self._REAL_DESCRIPTION.replace("$19.99", "$21.99")
        deals = self._parse({"1999PerfectCombo_description": changed})

        assert deals[0].headline_price_amount == 21.99

    def test_changed_item_quantity_yields_no_deal(self) -> None:
        # e.g. a real promo change to 3 pizzas -- must not keep asserting
        # the old composition.
        changed = self._REAL_DESCRIPTION.replace("2 Medium 1-Topping Pizzas", "3 Medium 1-Topping Pizzas")
        deals = self._parse({"1999PerfectCombo_description": changed})

        assert deals == []

    def test_missing_price_in_description_yields_no_deal(self) -> None:
        no_price = self._REAL_DESCRIPTION.replace(" for $19.99.", ".")
        deals = self._parse({"1999PerfectCombo_description": no_price})

        assert deals == []

    def test_missing_tile_yields_no_deal(self) -> None:
        assert self._parse({}) == []

    def test_all_four_dominos_deals_can_coexist(self) -> None:
        deals = self._parse(
            {
                "1999PerfectCombo_description": self._REAL_DESCRIPTION,
                "wlc_psc_awareness": {"toppings": "CARRYOUT ANY 1-TOPPING"},
                "mix_match_deal": "Mix & Match Deal",
                "choose_any_2_or_more": "Choose Any 2 or More",
                "psc_mix_and_match_tile": {
                    "psc_mix_and_match": "Parmesan Stuffed Crust Mix And Match",
                    "choose_two_or_more": "Choose 2 or more",
                },
            }
        )

        titles = {deal.title for deal in deals}
        assert titles == {
            "Large 1-Topping Pizza Carryout Deal",
            "Mix & Match Deal",
            "Perfect Combo Deal",
            "Parmesan Stuffed Crust Mix & Match Deal",
        }


class TestDominosPSCMixAndMatchCanary:
    """
    PSC counterpart of `TestDominosMixAndMatchCanary`: its two canary
    strings live nested inside one tile (`psc_mix_and_match_tile`) instead
    of two flat ones, but the discipline is identical -- neither ever
    carries the $10.99 price, so both are checked for presence/exact text
    rather than trusted as a price source.
    """

    def _body(self, tiles: dict) -> str:
        next_data = {
            "props": {
                "pageProps": {
                    "_nextI18Next": {
                        "initialI18nStore": {"en": {"tiles": tiles}}
                    }
                }
            }
        }
        return (
            '<script id="__NEXT_DATA__" type="application/json">'
            f"{json.dumps(next_data)}"
            "</script>"
        )

    def _parse(self, tiles: dict):
        document = _document(
            chain_slug="dominos",
            chain_name="Domino's",
            source_name="deals_page",
            source_url="https://www.dominos.com/en/deals",
            body=self._body(tiles),
        )
        return DominosParser().parse_document(document)

    _VALID_TILES = {
        "psc_mix_and_match_tile": {
            "psc_mix_and_match": "Parmesan Stuffed Crust Mix And Match",
            "choose_two_or_more": "Choose 2 or more",
        }
    }

    def test_expected_tile_yields_the_hand_verified_deal(self) -> None:
        deals = self._parse(self._VALID_TILES)

        assert len(deals) == 1
        deal = deals[0]
        assert deal.title == "Parmesan Stuffed Crust Mix & Match Deal"
        assert deal.deal_type == "mix_and_match"
        assert deal.headline_price_amount == 10.99
        assert deal.effective_price_amount == 10.99
        assert deal.minimum_quantity == 2
        assert deal.deal_items == [
            {
                "item_name_text": "Medium Parmesan Stuffed Crust Pepperoni & Italian Sausage Pizza",
                "item_role": "discounted_item",
                "quantity": 1,
            }
        ]

    def test_changed_quantity_text_yields_no_deal(self) -> None:
        tiles = {
            "psc_mix_and_match_tile": {
                **self._VALID_TILES["psc_mix_and_match_tile"],
                "choose_two_or_more": "Choose 3 or more",
            }
        }

        assert self._parse(tiles) == []

    def test_missing_deal_name_yields_no_deal(self) -> None:
        tiles = {
            "psc_mix_and_match_tile": {
                "choose_two_or_more": "Choose 2 or more",
            }
        }

        assert self._parse(tiles) == []

    def test_missing_tile_entirely_yields_no_deal(self) -> None:
        assert self._parse({}) == []

    def test_does_not_fire_on_the_plain_mix_and_match_deal_alone(self) -> None:
        # The plain Mix & Match's flat tiles correctly produce the plain
        # Mix & Match deal, but must not accidentally also satisfy the PSC
        # deal's checks -- each deal requires its own distinct tile.
        deals = self._parse(
            {"mix_match_deal": "Mix & Match Deal", "choose_any_2_or_more": "Choose Any 2 or More"}
        )

        titles = {deal.title for deal in deals}
        assert titles == {"Mix & Match Deal"}
