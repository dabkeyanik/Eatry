"""Arby's nutrition: finding the sheet's link on the nutrition page."""
from __future__ import annotations

import pytest

from foodeals.nutrition.arbys import find_pdf_link

ASSET = "//assets.ctfassets.net/30q5w5l98nbx/abc/def"


def test_finds_the_nutrition_sheet_among_the_pages_pdfs():
    # Same shape as the page in December 2026: plain hrefs and an escaped
    # copy in the streamed payload, with three other PDFs listed first.
    html = (
        f'<a href={ASSET}/Arbys_Menu_Items_w-out_Gluten_APR2025.pdf>gluten</a>'
        f'<a href={ASSET}/Arbys_Menu_Items_and_Ingredients_JAN_2027.pdf>x</a>'
        f'<script>self.__next_f.push([1,"{{\\"url\\":\\"{ASSET}/Arbys_Nutritional_and_Allergen_JAN_2027.pdf\\"}}"])</script>'
        f'<a href={ASSET}/APR25_Arbys_Allergen_Info_Alliance.pdf>a</a>'
    )
    assert find_pdf_link(html) == f"{ASSET}/Arbys_Nutritional_and_Allergen_JAN_2027.pdf"


def test_still_reads_the_old_next_data_page():
    html = (
        '<script id="__NEXT_DATA__" type="application/json">'
        f'{{"file":{{"url":"{ASSET}/Arbys_Nutritional_and_Allergen_AUG_2026.pdf"}}}}'
        "</script>"
    )
    assert find_pdf_link(html).endswith("AUG_2026.pdf")


def test_no_sheet_link_is_an_error():
    with pytest.raises(RuntimeError):
        find_pdf_link(f'<a href={ASSET}/Arbys_Menu_Items_w-out_Gluten_APR2025.pdf>x</a>')
