"""Run the scheduler once against the database in DATABASE_URL, without the HTTP endpoint.
Handy locally, where Supabase Cron isn't calling the API.

    uv run python -m careerpilot.scripts.tick
"""

import asyncio
import json
import logging
from dataclasses import asdict

from careerpilot.core.config import get_settings
from careerpilot.core.db import create_engine, create_sessionmaker
from careerpilot.tasks.tick import run_tick


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    engine = create_engine(get_settings().database_url)
    try:
        summary = await run_tick(create_sessionmaker(engine))
    finally:
        await engine.dispose()
    print(json.dumps(asdict(summary), indent=2))


if __name__ == "__main__":
    asyncio.run(main())
