"""How close an ad is in meaning to what someone has done and is looking for.

An embedding model turns every ad and every profile into a vector, and texts about the same
things get vectors that point the same way. It sees what lists of skills miss: that "streaming
telemetry from satellites" is close to data engineering. It's only part of one part of the
score, because it can't say why.
"""

import hashlib
import logging
import re
import uuid
from datetime import UTC, datetime

from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.core.config import Settings
from careerpilot.db.models import (
    Job,
    JobRequirements,
    JobVector,
    MatchProfile,
    Preferences,
    Profile,
)
from careerpilot.documents.redact import redact
from careerpilot.jobs.visible import for_models
from careerpilot.llm.providers import Embedder
from careerpilot.llm.router import EMBEDDERS, make_vectors
from careerpilot.profile.store import ProfileParts, read_parts
from careerpilot.reading.blocks import parse_blocks, split_sections
from careerpilot.reading.requirements import READER_VERSION

log = logging.getLogger(__name__)

# The model behind the scores. The others on the list are there to compare it with.
EMBEDDER = EMBEDDERS[0]

BATCH = 16
MAX_AD_TEXT = 6_000
MAX_PERSON_TEXT = 5_000
_SPACES = re.compile(r"\s+")


def about_ad(description_html: str, description_text: str) -> str:
    """What the job is and what it asks for, without the parts about the company and its
    benefits, which read the same in every ad of an employer."""
    sections = split_sections(parse_blocks(description_html))
    kept = [
        " ".join([section.heading, *(block.text for block in section.blocks)])
        for section in sections
        if section.kind != "other"
    ]
    text = "\n".join(kept)
    # Some ads have no headings we know. Then the whole text has to do.
    if len(text) < 400:
        text = description_text
    return _SPACES.sub(" ", text)[:MAX_AD_TEXT]


def about_person(profile: Profile, parts: ProfileParts, preferences: Preferences) -> str:
    """The same for a person: what they look for, what they've done and what they can do. No
    name, no contact details, no employers and no schools. The privacy note in the web app
    says so too."""
    lines: list[str] = []
    if preferences.job_titles:
        lines.append(f"Looking for a job as {', '.join(preferences.job_titles)}.")
    lines += [text for text in (profile.headline, profile.summary) if text]
    for kind in ("experience", "project", "education"):
        for item in parts.items:
            if item.kind == kind:
                lines.append(". ".join([item.title, *item.highlights]))
    if parts.skills:
        lines.append(f"Skills: {', '.join(skill.name for skill in parts.skills)}.")
    return _SPACES.sub(" ", " ".join(redact(lines)))[:MAX_PERSON_TEXT]


async def embed_ads(
    session: AsyncSession, settings: Settings, model: Embedder = EMBEDDER, *, limit: int = BATCH
) -> int:
    """Make vectors for the newest open ads that have none, or whose text has changed.
    Returns how many ads it looked at. Commits. Raises NoModelAvailable."""
    rows = (
        await session.execute(
            select(
                Job.id,
                Job.title,
                Job.description_html,
                Job.description_text,
                JobRequirements.read_at,
                JobVector.source,
            )
            .join(JobRequirements, JobRequirements.job_id == Job.id)
            .outerjoin(JobVector, (JobVector.job_id == Job.id) & (JobVector.model == model.name))
            .where(
                Job.closed_at.is_(None),
                Job.reader_version == READER_VERSION,
                for_models(),
                or_(JobVector.job_id.is_(None), JobVector.made_at < JobRequirements.read_at),
            )
            .order_by(Job.listed_at.desc(), Job.id.desc())
            .limit(limit)
        )
    ).all()
    if not rows:
        return 0
    # Never before the readings, even when the clock that timed those runs ahead of this one.
    # Otherwise these ads would come up again right away.
    made_at = max(datetime.now(UTC), *(row.read_at for row in rows))
    texts: dict[int, str] = {}
    unchanged: list[int] = []
    sources: dict[int, str] = {}
    for job_id, title, html, plain, _, earlier in rows:
        text = model.document.format(title=title, text=about_ad(html, plain))
        sources[job_id] = _hash(text)
        if sources[job_id] == earlier:
            unchanged.append(job_id)
        else:
            texts[job_id] = text
    if unchanged:
        await session.execute(
            update(JobVector)
            .where(JobVector.job_id.in_(unchanged), JobVector.model == model.name)
            .values(made_at=made_at)
            .execution_options(synchronize_session=False)
        )
        await session.commit()
    if texts:
        found = await make_vectors(session, settings, "embed_ads", model, list(texts.values()))
        # An ad may have been deleted while the model was busy.
        still_there = set(await session.scalars(select(Job.id).where(Job.id.in_(texts))))
        values = [
            {
                "job_id": job_id,
                "model": model.name,
                "source": sources[job_id],
                "embedding": vector,
                "made_at": made_at,
            }
            for job_id, vector in zip(texts, found.vectors, strict=True)
            if job_id in still_there
        ]
        if values:
            upsert = insert(JobVector).values(values)
            await session.execute(
                upsert.on_conflict_do_update(
                    index_elements=["job_id", "model"],
                    set_={
                        "source": upsert.excluded.source,
                        "embedding": upsert.excluded.embedding,
                        "made_at": upsert.excluded.made_at,
                    },
                )
            )
        await session.commit()
    return len(rows)


async def embed_person(session: AsyncSession, settings: Settings, user_id: uuid.UUID) -> bool:
    """Make a vector for someone's profile when it has changed. Returns whether it did.
    Commits. Raises NoModelAvailable."""
    row = (
        await session.execute(
            select(Profile, Preferences, MatchProfile)
            .join(Preferences, Preferences.user_id == Profile.user_id)
            .outerjoin(MatchProfile, MatchProfile.user_id == Profile.user_id)
            .where(Profile.user_id == user_id)
        )
    ).one_or_none()
    if row is None:
        return False
    profile, preferences, known = row
    parts = await read_parts(session, user_id)
    text = EMBEDDER.search.format(text=about_person(profile, parts, preferences))
    source = _hash(text)
    if known and known.model == EMBEDDER.name and known.embedding_source == source:
        known.embedded_at = datetime.now(UTC)
        await session.commit()
        return False
    found = await make_vectors(
        session, settings, "embed_profile", EMBEDDER, [text], user_id=user_id
    )
    values = {
        "model": EMBEDDER.name,
        "embedding": found.vectors[0],
        "embedding_source": source,
        "embedded_at": datetime.now(UTC),
        # The ads have to be measured against the new vector first.
        "low": None,
        "high": None,
    }
    await session.execute(
        insert(MatchProfile)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    await session.commit()
    return True


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:32]
