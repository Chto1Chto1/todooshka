"""Ежедневная копия файла SQLite (НФТ-4). Для PostgreSQL и MySQL — средства сервера."""
import logging
import sqlite3
from contextlib import closing

from .config import DATA_DIR, today
from .database import IS_SQLITE, engine

log = logging.getLogger(__name__)
KEEP = 7


def backup_sqlite() -> None:
    if not IS_SQLITE:
        return
    folder = DATA_DIR / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"todooshka-{today():%Y-%m-%d}.db"
    with closing(sqlite3.connect(engine.url.database)) as src, \
            closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
    for old in sorted(folder.glob("todooshka-*.db"))[:-KEEP]:
        old.unlink()
    log.info("Резервная копия: %s", target.name)
