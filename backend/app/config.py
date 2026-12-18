"""Настройки приложения из переменных окружения (НФТ-7: токен не хранится в коде)."""
import os
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = BACKEND_DIR.parent / "frontend"

load_dotenv(BACKEND_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, "").strip() or default


def normalize_db_url(url: str) -> str:
    """Хостинги выдают адрес без асинхронного драйвера — подставляем его сами."""
    scheme, sep, rest = url.partition("://")
    drivers = {
        "postgres": "postgresql+asyncpg",
        "postgresql": "postgresql+asyncpg",
        "mysql": "mysql+aiomysql",
        "sqlite": "sqlite+aiosqlite",
    }
    return f"{drivers.get(scheme, scheme)}{sep}{rest}"


def _mini_app_url() -> str:
    url = _env("MINI_APP_URL")
    if not url and _env("RAILWAY_PUBLIC_DOMAIN"):
        url = "https://" + _env("RAILWAY_PUBLIC_DOMAIN")
    # Telegram принимает для Mini App только https
    return url if url.startswith("https://") else ""


BOT_TOKEN = _env("BOT_TOKEN")
DATA_DIR = Path(_env("DATA_DIR", str(BACKEND_DIR / "data")))
DATABASE_URL = normalize_db_url(
    _env("DATABASE_URL", f"sqlite:///{(DATA_DIR / 'todooshka.db').as_posix()}")
)
MINI_APP_URL = _mini_app_url()
TIMEZONE = ZoneInfo(_env("TIMEZONE", "Asia/Krasnoyarsk"))


def utcnow() -> datetime:
    """Моменты времени хранятся в UTC без зоны, с точностью до секунды (ЛР №5)."""
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def local_now() -> datetime:
    return datetime.now(TIMEZONE)


def today() -> date:
    return local_now().date()
