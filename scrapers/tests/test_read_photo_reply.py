"""supabase/functions/read-photo/reply.ts, run under Node with types stripped.

The backup models (Gemma) only promise "some JSON", so what read-photo
accepts from a reply is pinned here: JSON in a code fence is read, a reply
of the wrong shape is refused (and the next model tried), and only the
daily free cap stops the retries.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REPLY_TS = ROOT / "supabase" / "functions" / "read-photo" / "reply.ts"
INDEX_TS = ROOT / "supabase" / "functions" / "read-photo" / "index.ts"


def _node_flags():
    """Flags that let this Node import a .ts file, or None if it can't."""
    if shutil.which("node") is None:
        return None
    for flags in ([], ["--experimental-strip-types"]):
        r = subprocess.run(["node", *flags, "-e", "process.exit(process.features.typescript ? 0 : 1)"],
                           capture_output=True)
        if r.returncode == 0:
            return flags
    return None


FLAGS = _node_flags()
pytestmark = pytest.mark.skipif(FLAGS is None, reason="node with TypeScript support not installed")


def run(expr: str):
    script = (
        f"const R = await import({json.dumps(REPLY_TS.as_uri())});"
        f"process.stdout.write(JSON.stringify({expr}));"
    )
    out = subprocess.run(["node", *FLAGS, "--no-warnings", "--input-type=module", "-e", script],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


MENU = {"is_menu": True, "restaurant": "Wendy's",
        "items": [{"name": "Dave's Single", "menu_name": None, "price": 6.49, "calories": None, "section": None}]}


def test_bare_json_is_read():
    assert run(f"R.parseReply({json.dumps(json.dumps(MENU))})") == MENU


def test_fenced_json_with_prose_is_read():
    text = "Here is the menu:\n```json\n" + json.dumps(MENU) + "\n```\nLet me know!"
    assert run(f"R.parseReply({json.dumps(text)})") == MENU


def test_object_content_passes_through():
    assert run(f"R.parseReply({json.dumps(MENU)})") == MENU


@pytest.mark.parametrize("content", ["", "no json here", "{not json}", "[1, 2]", None])
def test_unreadable_replies_are_null(content):
    assert run(f"R.parseReply({json.dumps(content)})") is None


def test_shape_check_accepts_menu_and_receipt():
    receipt = {"is_receipt": True, "items": [{"name": "MCCHICKEN", "qty": 1}]}
    assert run(f"R.shapeOk('menu', {json.dumps(MENU)})") is True
    assert run(f"R.shapeOk('receipt', {json.dumps(receipt)})") is True
    # A photo that isn't a menu is a valid answer, not a failure.
    assert run("R.shapeOk('menu', {is_menu: false, items: []})") is True


@pytest.mark.parametrize("reply", [
    {"items": []},                                   # no yes/no flag
    {"is_menu": "yes", "items": []},                 # flag not a boolean
    {"is_menu": True, "items": {"name": "x"}},       # items not a list
    {"is_menu": True, "items": [{"price": 3.29}]},   # an item without a name
    {"is_menu": True, "items": ["McChicken $3.29"]}, # items as strings
    {"is_receipt": True, "items": []},               # the other kind's flag
])
def test_shape_check_refuses_wrong_shapes(reply):
    assert run(f"R.shapeOk('menu', {json.dumps(reply)})") is False


def test_only_the_daily_cap_stops_retries():
    day = "Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free model requests per day"
    minute = "Rate limit exceeded: free-models-per-min."
    assert run(f"R.outOfFreeReads(429, {json.dumps(day)})") is True
    assert run(f"R.outOfFreeReads(429, {json.dumps(minute)})") is False
    assert run(f"R.outOfFreeReads(503, {json.dumps(day)})") is False


def test_every_model_tried_is_free():
    """The model list in index.ts: free only, strict ones a subset of it."""
    src = INDEX_TS.read_text()
    block = src[src.index("const DEFAULT_MODELS"):src.index("const MAX_IMAGE_CHARS")]
    ids = re.findall(r'"([^"]+)"', block)
    assert ids, "no model ids found"
    assert all(m.endswith(":free") for m in ids), ids
    assert 'm.endsWith(":free")' in src  # configured models are filtered too
