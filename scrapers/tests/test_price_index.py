import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "price_index", Path(__file__).resolve().parents[2] / "website" / "price_index.py"
)
price_index = importlib.util.module_from_spec(spec)
spec.loader.exec_module(price_index)

STATES = """state,name,rank,index,restaurants,mcdonalds_index,mcdonalds_item_median_usd,tacobell_index,tacobell_item_median_usd,as_of
23518,23518,,,1,,,,,2026-12-20
CA,California,5,110,12295,115,6.99,,,2026-12-20
TX,Texas,30,98,14262,90,5.29,9999,1.00,2026-12-20
"""
CITIES = """city,state,index,restaurants,mcdonalds_index,mcdonalds_item_median_usd,tacobell_index,tacobell_item_median_usd,as_of
San Diego,CA,112,381,124,7.39,100,4.99,2026-12-20
City of Somewhere,TX,,5,,,,,2026-12-20
"""


def test_build_keeps_tracked_chains_and_drops_junk():
    data = price_index.build(STATES, CITIES)
    assert data["as_of"] == "2026-12-20"
    assert set(data["states"]) == {"CA", "TX"}              # ZIP-like row skipped
    assert data["states"]["TX"] == {"mcdonald_s": 90}       # 9999 is not a price level
    assert data["cities"] == {"CA": {"san diego": {"mcdonald_s": 124, "taco_bell": 100}}}


def test_city_key_matches_osm_names():
    assert price_index.city_key("City of New York") == "new york"
    assert price_index.city_key("St. Louis") == "st louis"


def test_every_covered_chain_is_a_site_chain():
    gen_spec = importlib.util.spec_from_file_location(
        "generate", Path(__file__).resolve().parents[2] / "website" / "generate.py"
    )
    generate = importlib.util.module_from_spec(gen_spec)
    gen_spec.loader.exec_module(generate)
    assert set(price_index.DTI_KEYS) <= set(generate.BRAND_SLUGS)
