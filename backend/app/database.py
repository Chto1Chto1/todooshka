from pathlib import Path

from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from .config import DATABASE_URL
from .models import AcquisitionChannel, Base, TaskStatus

# в MySQL по умолчанию транзакция не видит строк, добавленных параллельным запросом
_options = {"isolation_level": "READ COMMITTED"} if DATABASE_URL.startswith("mysql") else {}
engine = create_async_engine(DATABASE_URL, pool_pre_ping=True, **_options)
IS_SQLITE = engine.dialect.name == "sqlite"

if IS_SQLITE:
    @event.listens_for(engine.sync_engine, "connect")
    def _sqlite_pragmas(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")  # без этого нет каскадного удаления
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

STATUSES = {1: ("new", "Новая"), 2: ("in_progress", "В работе"), 3: ("done", "Выполнена")}
CHANNELS = {
    1: ("study_group", "Учебные группы и знакомые"),
    2: ("community", "Студенческие сообщества"),
    3: ("referral", "Рекомендации пользователей"),
    4: ("other", "Другое"),
}


async def init_db() -> None:
    """Создаёт недостающие таблицы и заполняет справочники."""
    if IS_SQLITE and engine.url.database:
        Path(engine.url.database).parent.mkdir(parents=True, exist_ok=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as session:
        known = set(await session.scalars(select(TaskStatus.status_code)))
        session.add_all(
            TaskStatus(status_id=i, status_code=code, status_name=name)
            for i, (code, name) in STATUSES.items() if code not in known
        )
        known = set(await session.scalars(select(AcquisitionChannel.channel_code)))
        session.add_all(
            AcquisitionChannel(channel_id=i, channel_code=code, channel_name=name)
            for i, (code, name) in CHANNELS.items() if code not in known
        )
        await session.commit()


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
