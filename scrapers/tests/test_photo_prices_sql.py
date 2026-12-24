"""supabase/migrations/20261223000001_photo_prices.sql against a throwaway
Postgres: submit_prices' accept/pending rules, get_store_prices and
get_price_accuracy.

Needs Postgres binaries (initdb, pg_ctl, psql) on PATH; skipped otherwise,
which includes CI.
"""
import json
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MIGRATION = ROOT / "supabase" / "migrations" / "20261223000001_photo_prices.sql"

pytestmark = pytest.mark.skipif(
    not all(shutil.which(b) for b in ("initdb", "pg_ctl", "psql")),
    reason="postgres binaries not installed",
)

# Just enough of backend/schema.sql for the migration's references.
BASE = """
CREATE ROLE anon; CREATE ROLE authenticated;
CREATE TABLE brands (id BIGSERIAL PRIMARY KEY, slug TEXT UNIQUE);
CREATE TABLE menu_items (id BIGSERIAL PRIMARY KEY, brand_id BIGINT REFERENCES brands(id));
CREATE TABLE menu_item_price_observations (
    id BIGSERIAL PRIMARY KEY, menu_item_id BIGINT REFERENCES menu_items(id),
    location_id BIGINT, price_kind TEXT NOT NULL DEFAULT 'base_menu',
    price_amount NUMERIC(10,2) NOT NULL, observed_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
INSERT INTO brands (slug) VALUES ('mcdonald_s'), ('wendy_s');
INSERT INTO menu_items (brand_id) VALUES (1), (1), (2), (1);
INSERT INTO menu_item_price_observations (menu_item_id, price_amount, observed_at) VALUES
    (1, 3.00, NOW() - INTERVAL '1 year'), (1, 3.29, NOW()), (2, 5.49, NOW()), (3, 4.00, NOW());
"""


@pytest.fixture(scope="module")
def psql():
    tmp = Path(tempfile.mkdtemp(prefix="eatry-pg-"))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    subprocess.run(["initdb", "-D", str(tmp / "data"), "-U", "postgres", "--auth=trust"],
                   check=True, capture_output=True)
    subprocess.run(["pg_ctl", "-D", str(tmp / "data"), "-l", str(tmp / "log"), "-w",
                    "-o", f"-p {port} -k {tmp} -c listen_addresses=''", "start"],
                   check=True, capture_output=True)

    def run(sql: str) -> str:
        out = subprocess.run(
            ["psql", "-h", str(tmp), "-p", str(port), "-U", "postgres", "-d", "postgres",
             "-v", "ON_ERROR_STOP=1", "-qAt", "-c", sql],
            capture_output=True, text=True)
        if out.returncode:
            raise RuntimeError(out.stderr)
        return out.stdout.strip()

    run(BASE)
    run(MIGRATION.read_text())
    yield run
    subprocess.run(["pg_ctl", "-D", str(tmp / "data"), "-m", "immediate", "stop"], capture_output=True)
    shutil.rmtree(tmp, ignore_errors=True)


def submit(run, **p):
    body = {"kind": "menu", "brand_slug": "mcdonald_s", "place_key": "node:1", "client_id": "a", **p}
    return json.loads(run(f"SELECT submit_prices('{json.dumps(body)}'::jsonb)"))


def test_in_range_is_accepted_and_shown_at_that_store(psql):
    r = submit(psql, lines=[{"menu_item_id": 1, "raw_name": "McChicken", "price": 3.79, "predicted_price": 3.50}])
    assert r == {"accepted": 1, "pending": 0, "skipped": 0}
    assert psql("SELECT menu_item_id, price, kind FROM get_store_prices('node:1', 'mcdonald_s')") == "1|3.79|menu"
    assert psql("SELECT count(*) FROM get_store_prices('node:2', 'mcdonald_s')") == "0"
    # Checked against the latest national price, not last year's.
    assert psql("SELECT national_price FROM price_submissions WHERE price = 3.79") == "3.29"


def test_misread_waits_until_another_phone_agrees(psql):
    assert submit(psql, place_key="node:9", lines=[{"menu_item_id": 2, "price": 19.99}])["pending"] == 1
    # Same phone again: still waiting.
    assert submit(psql, place_key="node:9", lines=[{"menu_item_id": 2, "price": 19.99}])["pending"] == 1
    assert psql("SELECT count(*) FROM get_store_prices('node:9', 'mcdonald_s')") == "0"
    # A second phone within 5%: both accepted.
    assert submit(psql, place_key="node:9", client_id="b", lines=[{"menu_item_id": 2, "price": 19.49}])["accepted"] == 1
    assert psql("SELECT price FROM get_store_prices('node:9', 'mcdonald_s')") == "19.49"


def test_receipt_that_did_not_add_up_is_not_auto_accepted(psql):
    r = submit(psql, kind="receipt", place_key="node:5", receipt_ok=False,
               lines=[{"menu_item_id": 1, "price": 3.49}])
    assert r == {"accepted": 0, "pending": 1, "skipped": 0}


def test_other_brands_items_and_junk_are_skipped(psql):
    r = submit(psql, place_key="node:6", lines=[
        {"menu_item_id": 3, "price": 4.0},          # a Wendy's item
        {"menu_item_id": "x", "price": 4.0},
        {"menu_item_id": 1, "price": -1},
        {"menu_item_id": 4, "price": 2.0},          # no national price
    ])
    assert r == {"accepted": 0, "pending": 1, "skipped": 3}


def test_bad_requests_raise(psql):
    with pytest.raises(RuntimeError, match="unknown brand"):
        submit(psql, brand_slug="nope", lines=[{"menu_item_id": 1, "price": 3}])
    with pytest.raises(RuntimeError, match="lines must be"):
        submit(psql, lines=[])


def test_old_or_future_dates_become_today(psql):
    submit(psql, place_key="node:7", observed_on="2001-01-01", lines=[{"menu_item_id": 1, "price": 3.5}])
    assert psql("SELECT observed_on = CURRENT_DATE FROM price_submissions WHERE place_key = 'node:7'") == "t"


def test_accuracy_compares_prediction_with_paid_price(psql):
    a = json.loads(psql("SELECT get_price_accuracy()"))
    # Only the first test's line carried a prediction: 3.50 vs 3.79.
    assert a["n"] == 1 and a["median_error"] == pytest.approx(0.077, abs=0.001)


def test_anon_can_only_call_the_functions(psql):
    assert psql("SELECT has_table_privilege('anon', 'price_submissions', 'SELECT')") == "f"
    assert psql("SELECT has_function_privilege('anon', 'submit_prices(jsonb)', 'EXECUTE')") == "t"
