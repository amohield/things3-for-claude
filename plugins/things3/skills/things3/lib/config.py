"""Dynamic configuration: DB path discovery, backup/journal directories."""

import glob
import os

_PATTERN_NEW = (
    "~/Library/Group Containers/JLMPQHK86H.com.culturedcode.ThingsMac"
    "/ThingsData-*/Things Database.thingsdatabase/main.sqlite"
)
_PATTERN_OLD = (
    "~/Library/Group Containers/JLMPQHK86H.com.culturedcode.ThingsMac"
    "/Things Database.thingsdatabase/main.sqlite"
)


def get_db_path() -> str:
    """Find the Things 3 main.sqlite, preferring the newer ThingsData-* layout."""
    try:
        return next(glob.iglob(os.path.expanduser(_PATTERN_NEW)))
    except StopIteration:
        path = os.path.expanduser(_PATTERN_OLD)
        if os.path.exists(path):
            return path
        raise FileNotFoundError(
            "Things 3 database not found. Is Things 3 installed and has it been opened at least once?"
        )


BASE_DIR = os.path.expanduser("~/.things3-claude")
BACKUP_DIR = os.path.join(BASE_DIR, "backups")
SESSION_DIR = os.path.join(BASE_DIR, "sessions")


def ensure_dirs() -> None:
    os.makedirs(BACKUP_DIR, exist_ok=True)
    os.makedirs(SESSION_DIR, exist_ok=True)
