"""Тесты очищают базу, поэтому адрес берётся только из TEST_DATABASE_URL.

Без неё используется временный файл SQLite.
"""
import os
import tempfile

os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "")
os.environ["BOT_TOKEN"] = "123456789:TEST_TOKEN_for_unit_tests_only_000000"
os.environ["MINI_APP_URL"] = "https://todooshka.example"
os.environ["TIMEZONE"] = "Asia/Krasnoyarsk"

import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app import config
from app.database import AsyncSessionLocal, init_db
from app.main import app
from app.models import Subject, User


def init_data(user_id=1, name="Анна", age=0, token=config.BOT_TOKEN) -> str:
    """Подписывает данные так же, как это делает Telegram."""
    fields = {
        "auth_date": str(int(time.time()) - age),
        "query_id": "q",
        "user": json.dumps({"id": user_id, "first_name": name}, ensure_ascii=False),
    }
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


@pytest.fixture(autouse=True)
async def clean_db():
    await init_db()
    async with AsyncSessionLocal() as s:
        await s.execute(delete(User))
        await s.execute(delete(Subject))
        await s.commit()


@pytest.fixture
async def db():
    async with AsyncSessionLocal() as session:
        yield session


@pytest.fixture
async def client():
    def make(user_id=1, **kwargs):
        return AsyncClient(
            transport=ASGITransport(app), base_url="http://test",
            headers={"X-Telegram-Init-Data": init_data(user_id, **kwargs)})
    return make
