"""Which ads someone can see, and which ones a model can."""

import uuid

from sqlalchemy import ColumnElement, and_, or_, select

from careerpilot.db.models import DemoVisitor, Job
from careerpilot.demo import DEMO_PERSON


def listed_for(user_id: uuid.UUID) -> ColumnElement[bool]:
    """What someone's lists of jobs, and the numbers about them, are made of: the ads from the
    job boards, and those they pasted in themselves. The ones that were written for the demo
    aren't among them, because whoever looks for a job there should find real ones."""
    from_boards = Job.added_by.is_(None)
    return from_boards if user_id == DEMO_PERSON else or_(from_boards, Job.added_by == user_id)


def visible_to(user_id: uuid.UUID) -> ColumnElement[bool]:
    """The ads someone can open. For visitors of the demo that's also the ones on its board."""
    in_the_demo = select(DemoVisitor.user_id).where(DemoVisitor.user_id == user_id).exists()
    return or_(
        Job.added_by.is_(None),
        Job.added_by == user_id,
        and_(Job.added_by == DEMO_PERSON, in_the_demo),
    )


def for_models() -> ColumnElement[bool]:
    """Ads that a model may read by itself. What visitors of the demo paste in isn't among
    them."""
    return or_(Job.added_by.is_(None), Job.added_by.not_in(select(DemoVisitor.user_id)))
