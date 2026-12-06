from sqlalchemy import func, select

from app.db.base import TaskStatus
from app.db.models import Task
from scripts.seed import seed_positions
from scripts.seed_demo_tasks import DEMO, seed_demo_tasks


def test_demo_tasks_need_positions_first(db):
    assert seed_demo_tasks(db) == 0


def test_demo_tasks_are_created_once(db):
    seed_positions(db)
    expected = sum(len(items) for items in DEMO.values())

    assert seed_demo_tasks(db) == expected
    assert seed_demo_tasks(db) == 0
    assert db.scalar(select(func.count(Task.id))) == expected


def test_demo_data_covers_catalog_and_moderation(db):
    seed_positions(db)
    seed_demo_tasks(db)
    statuses = set(db.scalars(select(Task.status)))
    assert statuses == {TaskStatus.PUBLISHED, TaskStatus.NEEDS_REVIEW}
