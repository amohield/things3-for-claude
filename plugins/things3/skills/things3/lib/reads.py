"""Read Things 3 data via vendored things.py. All functions return JSON-serializable dicts."""

import os
import sys

_SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _SKILL_DIR)
sys.path.insert(0, os.path.join(_SKILL_DIR, "vendor"))

import things
from lib.config import get_db_path


def _db():
    from things.database import Database
    return Database(filepath=get_db_path())


def inbox():
    return things.inbox(filepath=get_db_path())


def today():
    return things.today(filepath=get_db_path())


def upcoming():
    return things.upcoming(filepath=get_db_path())


def anytime():
    return things.anytime(filepath=get_db_path())


def someday():
    return things.someday(filepath=get_db_path())


def logbook(last=None):
    if last:
        return things.logbook(filepath=get_db_path(), last=last)
    return things.logbook(filepath=get_db_path())


def trash():
    return things.trash(filepath=get_db_path())


def todos(project=None, area=None, tag=None, status="incomplete"):
    kwargs = {"filepath": get_db_path(), "status": status}
    if project:
        kwargs["project"] = project
    if area:
        kwargs["area"] = area
    if tag:
        kwargs["tag"] = tag
    return things.todos(**kwargs)


def projects(area=None):
    kwargs = {"filepath": get_db_path()}
    if area:
        kwargs["area"] = area
    return things.projects(**kwargs)


def areas():
    return things.areas(filepath=get_db_path())


def tags():
    return things.tags(filepath=get_db_path())


def get(uuid):
    """Get a single item by UUID with full detail (includes checklist, tags)."""
    result = things.get(uuid, filepath=get_db_path())
    if result is None:
        raise ValueError(f"No item found with uuid: {uuid!r}")
    return result


def search(query):
    return things.search(query, filepath=get_db_path())


def counts():
    """Return item counts for each list — useful for framing reviews."""
    db = _db()
    return {
        "inbox": things.inbox(database=db, count_only=True),
        "today": len(things.today(database=db)),
        "upcoming": things.upcoming(database=db, count_only=True),
        "anytime": things.anytime(database=db, count_only=True),
        "someday": things.someday(database=db, count_only=True),
        "logbook": len(things.logbook(database=db)),
        "areas": things.areas(database=db, count_only=True),
        "projects": things.projects(database=db, count_only=True),
    }
