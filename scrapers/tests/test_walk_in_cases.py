"""The walk-in rules are written twice, once for the site (website/here.js,
website/photo.js) and once for the app (food_deals/lib/walk_in/). Both are
checked against shared files of cases, fixtures/walk_in_cases.json and
fixtures/photo_cases.json, whose expected values come from the site's code.
This side checks that the site still gives them; food_deals/test/
walk_in_rules_test.dart and photo_rules_test.dart check the Dart port.
"""

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MAKE_CASES = Path(__file__).parent / "fixtures" / "make_walk_in_cases.js"
MAKE_PHOTO_CASES = Path(__file__).parent / "fixtures" / "make_photo_cases.js"
APP_BRANDS = ROOT / "food_deals" / "assets" / "walk_in_brands.json"


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("script", [MAKE_CASES, MAKE_PHOTO_CASES], ids=["walk-in", "photo"])
def test_site_rules_still_match_the_shared_cases(script):
    out = subprocess.run(["node", str(script), "--check"], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_app_chain_list_matches_the_site():
    """The app's walk-in chain list (an asset, so the picker works offline)
    must name the same chains and OpenStreetMap brand IDs as the site's."""
    spec = importlib.util.spec_from_file_location("generate", ROOT / "website" / "generate.py")
    generate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generate)

    app = {b["slug"]: b for b in json.loads(APP_BRANDS.read_text())}
    assert set(app) == set(generate.BRAND_WIKIDATA)
    for slug, qids in generate.BRAND_WIKIDATA.items():
        assert app[slug]["qids"] == qids, slug
        assert app[slug]["url_slug"] == generate.BRAND_SLUGS[slug], slug
        assert app[slug]["name"].strip(), slug
