"""Local price levels per chain, from Drive Thru Index's public CSV downloads.

Eatry's menu prices are national averages. Drive Thru Index reads every
restaurant's pickup price from each chain's own ordering app daily and
publishes, per city and per state, an index for each chain: 100 is that
chain's national typical price, 124 means 24% above it. The walk-in page
(/here/) multiplies a chain's prices by the index for the user's city
(falling back to their state) so the numbers it shows are roughly local
before anyone corrects them by hand.

The site says its figures are "free to quote with attribution"; the page
credits it next to every adjusted price ("Source: Drive Thru Index, prices
checked <date>"). It offers no API and no other terms.

Runs as part of generate.py. A failed download keeps the previous JSON
rather than failing the build: slightly old local prices beat none.
"""

from __future__ import annotations

import csv
import io
import json
import urllib.request
from pathlib import Path

BASE_URL = "https://drivethruindex.com/data/"
SOURCE_URL = "https://drivethruindex.com/"

# Eatry brand slug -> Drive Thru Index column prefix. Panera, Subway and
# Dave's Hot Chicken aren't covered by Drive Thru Index, so they stay on
# their listed prices.
DTI_KEYS = {
    "arby_s": "arbys",
    "burger_king": "burgerking",
    "carl_s_jr": "carlsjr",
    "chick_fil_a": "chickfila",
    "domino_s": "dominos",
    "hardee_s": "hardees",
    "jack_in_the_box": "jackinthebox",
    "kfc": "kfc",
    "mcdonald_s": "mcdonalds",
    "panda_express": "pandaexpress",
    "popeyes": "popeyes",
    "raising_cane_s": "raisingcanes",
    "sonic_drive_in": "sonic",
    "taco_bell": "tacobell",
    "wendy_s": "wendys",
    "whataburger": "whataburger",
    "wingstop": "wingstop",
    "del_taco": "deltaco",
    "el_pollo_loco": "elpolloloco",
    "zaxby_s": "zaxbys",
}

# Anything outside this is a data problem, not a price level.
_MIN_INDEX, _MAX_INDEX = 50, 250


def city_key(name: str) -> str:
    """'City of New York' and 'New York' are the same place to a reader."""
    key = " ".join(name.lower().replace(".", "").split())
    for prefix in ("city of ", "town of ", "village of "):
        if key.startswith(prefix):
            key = key[len(prefix):]
    return key


def _indexes(row: dict) -> dict[str, int]:
    out = {}
    for slug, dti in DTI_KEYS.items():
        raw = (row.get(f"{dti}_index") or "").strip()
        try:
            value = int(round(float(raw)))
        except ValueError:
            continue
        if _MIN_INDEX <= value <= _MAX_INDEX:
            out[slug] = value
    return out


def build(states_csv: str, cities_csv: str) -> dict:
    states: dict[str, dict[str, int]] = {}
    as_of = set()
    for row in csv.DictReader(io.StringIO(states_csv)):
        code = (row.get("state") or "").strip().upper()
        if len(code) != 2 or not code.isalpha():
            continue  # the file carries a few non-state rows (ZIP-like keys)
        found = _indexes(row)
        if found:
            states[code] = found
        as_of.add((row.get("as_of") or "").strip())

    cities: dict[str, dict[str, dict[str, int]]] = {}
    for row in csv.DictReader(io.StringIO(cities_csv)):
        code = (row.get("state") or "").strip().upper()
        name = (row.get("city") or "").strip()
        found = _indexes(row)
        if len(code) == 2 and name and found:
            cities.setdefault(code, {})[city_key(name)] = found
        as_of.add((row.get("as_of") or "").strip())

    as_of.discard("")
    return {
        "source": "Drive Thru Index",
        "source_url": SOURCE_URL,
        "as_of": max(as_of) if as_of else None,
        "states": states,
        "cities": cities,
    }


def _download(name: str) -> str:
    request = urllib.request.Request(BASE_URL + name, headers={"User-Agent": "eatry-site-build"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")


def write(path: Path) -> str:
    """Download, build, write. Returns a one-line summary for the build log."""
    try:
        data = build(_download("states.csv"), _download("cities.csv"))
    except Exception as exc:  # network or format: keep yesterday's file
        return f"price index NOT refreshed ({exc}); keeping {path.name} as it was"
    if len(data["states"]) < 40:
        return f"price index NOT refreshed (only {len(data['states'])} states parsed); keeping {path.name}"
    path.write_text(json.dumps(data, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    n_cities = sum(len(c) for c in data["cities"].values())
    return f"wrote {path.name}: {len(data['states'])} states, {n_cities} cities, as of {data['as_of']}"
