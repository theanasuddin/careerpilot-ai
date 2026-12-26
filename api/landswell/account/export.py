"""Everything we keep about a person, in one file to take along.

It goes by the tables themselves, so what a new table or column holds is in the file without
anyone having to think of it. What stays out is named here.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Column, Table, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import Base, Job

# The columns that say whose a row is.
OWNERS = ("user_id", "added_by")

# Rows that are part of something else, with the column that says what. What has parts of its own
# comes before them.
INSIDE = {
    "application_events": "application_id",
    "application_texts": "application_id",
    "application_cvs": "application_id",
    "interviews": "application_id",
    "interview_preps": "application_id",
    "interview_questions": "application_id",
    "interview_tries": "question_id",
    "agent_steps": "run_id",
}

# Nothing to do with a person who has an account.
NOT_THEIRS = {"demo_visitors"}

# Our own bookkeeping, which says nothing about them or works like a key.
LEFT_OUT = {
    # Whoever has this can turn their emails off.
    "preferences": {"email_token"},
    "documents": {"storage_path", "sha256"},
    "attachments": {"storage_path", "sha256"},
    "jobs": {"canonical_url", "fingerprint", "reader_version", "search_vector"},
    # What their profile is about, as a thousand numbers that only mean something to a model.
    "match_profiles": {"source", "embedding", "embedding_source"},
    "matches": {"source"},
    "match_explanations": {"source"},
    "agent_runs": {"paused", "stop_asked"},
    "agent_steps": {"call_id"},
    "emails": {"key", "html"},
    # The key to their account at OpenRouter, which lists it there.
    "model_accounts": {"sealed_key", "key_name"},
}

NAMES = {"jobs": "jobs_you_added"}


async def everything_about(session: AsyncSession, user_id: uuid.UUID) -> dict[str, Any]:
    """By table, with the parts of an application or a run inside it. Jobs are numbers there,
    and `jobs` says which ones they are."""
    found: dict[str, Any] = {"made_at": datetime.now(UTC)}
    tables = {table.name: table for table in Base.metadata.tables.values()}
    for name, table in tables.items():
        owner = next((table.c[column] for column in OWNERS if column in table.c), None)
        if owner is not None and name not in NOT_THEIRS:
            rows = await _rows(session, table, owner, [user_id])
            found[NAMES.get(name, name)] = [_without(row, owner.name) for row in rows]
    parts_of: dict[str, list[dict[str, Any]]] = {}
    for name, column in INSIDE.items():
        belongs_to = tables[name].c[column]
        whole = next(iter(belongs_to.foreign_keys)).column.table.name
        wholes = parts_of.get(whole) or found.get(whole) or []
        parts = defaultdict[Any, list[dict[str, Any]]](list)
        for row in await _rows(session, tables[name], belongs_to, _ids(wholes)):
            parts[row[column]].append(_without(row, column))
        for each in wholes:
            each[name] = parts[each["id"]]
        parts_of[name] = [part for some in parts.values() for part in some]
    found["jobs"] = await _named(session, _job_ids(found))
    return found


async def _rows(
    session: AsyncSession, table: Table, column: Column[Any], values: list[Any]
) -> list[dict[str, Any]]:
    left_out = LEFT_OUT.get(table.name, set())
    shown = [each for each in table.c if each.name not in left_out]
    rows = select(*shown).where(column.in_(values)).order_by(*table.primary_key)
    return [dict(row) for row in (await session.execute(rows)).mappings()]


def _without(row: dict[str, Any], column: str) -> dict[str, Any]:
    return {name: value for name, value in row.items() if name != column}


def _ids(rows: Iterable[dict[str, Any]]) -> list[Any]:
    return [row["id"] for row in rows]


def _job_ids(found: Any) -> set[int]:
    """Every job that's mentioned anywhere in it, however deep."""
    if isinstance(found, dict):
        ids = {found["job_id"]} if isinstance(found.get("job_id"), int) else set[int]()
        # The steps of the agent list the jobs they were about.
        if isinstance(jobs := found.get("jobs"), list):
            ids |= {job for job in jobs if isinstance(job, int)}
        return ids.union(*(_job_ids(value) for value in found.values()))
    if isinstance(found, list):
        return set[int]().union(*(_job_ids(value) for value in found))
    return set()


async def _named(session: AsyncSession, ids: set[int]) -> dict[str, dict[str, str]]:
    rows = await session.execute(
        select(Job.id, Job.title, Job.company_name, Job.url).where(Job.id.in_(ids)).order_by(Job.id)
    )
    return {
        str(job_id): {"title": title, "company": company, "url": url}
        for job_id, title, company, url in rows
    }
