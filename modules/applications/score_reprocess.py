"""CLI entry for score reprocess (same logic as POST /applications/reprocess-scores).

Usage: ``cd api && python -m modules.applications.score_reprocess --help``

Prefer the HTTP API with an admin/manager token in production.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Optional

from core.config import settings
from db.postgresql import postgresql_queries

from modules.applications.crud import reprocess_application_scores


async def _cli_main() -> None:
    from dotenv import load_dotenv

    parser = argparse.ArgumentParser(description="Re-score applications with score 0 / Pending.")
    parser.add_argument(
        "--hours",
        type=float,
        default=None,
        metavar="N",
        help="Only applications created in the last N hours (overrides env).",
    )
    parser.add_argument(
        "--no-time-limit",
        action="store_true",
        help="Ignore created_at (all matching score=0 rows).",
    )
    args = parser.parse_args()
    if args.no_time_limit and args.hours is not None:
        parser.error("Use either --hours or --no-time-limit, not both.")

    lookback: Optional[float]
    if args.no_time_limit:
        lookback = 0.0
    elif args.hours is not None:
        lookback = args.hours
    else:
        lookback = None

    api_dir = Path(__file__).resolve().parents[2]
    root_env = api_dir.parent / ".env"
    if root_env.is_file():
        load_dotenv(root_env)
    load_dotenv()

    postgresql_queries.init_pool(
        minconn=settings.DB_POOL_MIN_CONN,
        maxconn=settings.DB_POOL_MAX_CONN,
    )
    try:
        out = await reprocess_application_scores(lookback_hours=lookback)
        print(json.dumps(out, indent=2))
    finally:
        postgresql_queries.close_pool()


if __name__ == "__main__":
    if __package__ is None or __package__ == "":
        api_root = Path(__file__).resolve().parents[2]
        sys.path.insert(0, str(api_root))
    asyncio.run(_cli_main())
