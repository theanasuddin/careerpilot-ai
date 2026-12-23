"""Deleting an account, for good."""

import uuid

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.account import sign_ins
from careerpilot.db.models import Profile, Task
from careerpilot.documents.storage import CvStorage


async def delete_account(session: AsyncSession, storage: CvStorage, user_id: uuid.UUID) -> None:
    """Commits. Raises StorageError when the files can't be deleted, and then everything else
    is still there, so they can try again."""
    await storage.delete_folder(str(user_id))
    # The scheduler has nothing left to do for them.
    await session.execute(delete(Task).where(Task.payload["user_id"].astext == str(user_id)))
    # Every table with something of theirs is cleared along with the profile. The counts of
    # calls to models stay, without saying whose they were.
    await session.execute(delete(Profile).where(Profile.user_id == user_id))
    await sign_ins.delete(session, user_id)
    await session.commit()
