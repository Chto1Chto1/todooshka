import sqlite3

import pytest

from app import backup
from app.config import DATA_DIR, normalize_db_url
from app.database import IS_SQLITE


def test_database_urls():
    assert normalize_db_url("postgres://u:p@h/d") == "postgresql+asyncpg://u:p@h/d"
    assert normalize_db_url("mysql://u:p@h/d") == "mysql+aiomysql://u:p@h/d"
    assert normalize_db_url("postgresql+asyncpg://h/d") == "postgresql+asyncpg://h/d"


@pytest.mark.skipif(not IS_SQLITE, reason="копия нужна только для SQLite")
async def test_backup_keeps_last_copies():
    folder = DATA_DIR / "backups"
    folder.mkdir(exist_ok=True)
    for day in range(1, 10):
        (folder / f"todooshka-2020-01-{day:02}.db").touch()
    backup.backup_sqlite()
    files = sorted(folder.glob("*.db"))
    assert len(files) == backup.KEEP
    with sqlite3.connect(files[-1]) as db:
        assert db.execute("SELECT count(*) FROM task_status").fetchone() == (3,)
