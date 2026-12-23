"""Database engine and per-request sessions.

The API runs as serverless functions, so we keep no connection pool of our own. Supabase's
pooler (Supavisor) does the pooling. Its transaction mode can't use prepared statements, so
we switch asyncpg's statement cache off and give each statement a unique name.
"""

import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool


def create_engine(database_url: str) -> AsyncEngine:
    url = make_url(database_url)
    url = url.update_query_dict({"prepared_statement_cache_size": "0"})
    return create_async_engine(
        url,
        poolclass=NullPool,
        # An error names the query, and what was in it is people's CVs and letters.
        hide_parameters=True,
        connect_args={
            "statement_cache_size": 0,
            "prepared_statement_name_func": lambda: f"__asyncpg_{uuid.uuid4()}__",
            "server_settings": {"application_name": "careerpilot-api"},
        },
    )


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    sessionmaker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    async with sessionmaker() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
