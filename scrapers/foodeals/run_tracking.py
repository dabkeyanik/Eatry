"""Per-run bookkeeping for the scheduled ingestion pipeline (roadmap step 3.2).

Writes one row to `parser_runs` per chain per invocation. `raw_source_document_id`
stays NULL on every row: the column's FK assumes a raw-HTML-per-crawl pipeline
this codebase doesn't implement (see migration `20260804000009`, and
`20260804000007` for the same call made about price provenance). `brand_slug`
and `run_kind` are what `check-freshness` (step 3.3) actually queries.
"""

from __future__ import annotations

import os
from datetime import datetime

import psycopg2
import psycopg2.extras


def record_standalone_run(
    *,
    brand_slug: str,
    run_kind: str,
    parser_name: str,
    success: bool,
    count: int,
    started_at: datetime,
    error_message: str | None = None,
) -> None:
    """Same as `record_run`, but opens and closes its own connection.

    For commands like `nutrition` that manage their own DB access inside a
    library call (`apply_facts`) rather than exposing a `DBWriter` the caller
    can log against. Silently skips if `DATABASE_URL` isn't set, since a
    logging call should never be why a command fails.
    """
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        return
    con = psycopg2.connect(database_url, cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        record_run(
            con,
            brand_slug=brand_slug,
            run_kind=run_kind,
            parser_name=parser_name,
            success=success,
            count=count,
            started_at=started_at,
            error_message=error_message,
        )
    finally:
        con.close()


def record_run(
    con,
    *,
    brand_slug: str,
    run_kind: str,
    parser_name: str,
    success: bool,
    count: int,
    started_at: datetime,
    error_message: str | None = None,
) -> None:
    """Insert and commit one `parser_runs` row.

    Commits on its own rather than joining the caller's transaction: a run
    that failed mid-write may have left the connection in an aborted
    transaction state, so callers are expected to `con.rollback()` first when
    recording a failure. Committing here means the log entry survives even
    if the caller's own transaction never does.
    """
    with con.cursor() as cur:
        cur.execute(
            """
            INSERT INTO parser_runs (
                brand_slug, run_kind, parser_name, success,
                error_message, parsed_deal_count, started_at, completed_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
            """,
            (brand_slug, run_kind, parser_name, success, error_message, count, started_at),
        )
    con.commit()
