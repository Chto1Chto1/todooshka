import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import config
from .backup import backup_sqlite
from .bot.reminders import run_reminder_check
from .bot.setup import create_bot, create_dispatcher, run_polling
from .database import engine, init_db
from .routers import subjects, tasks
from .services import DomainError, NotFoundError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("apscheduler").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not config.BOT_TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN: получите токен у @BotFather и добавьте "
                           "его в backend/.env или в переменные хостинга.")
    await init_db()
    bot = create_bot()
    scheduler = AsyncIOScheduler(timezone=config.TIMEZONE)
    scheduler.add_job(run_reminder_check, "interval", minutes=10, args=[bot])
    scheduler.add_job(backup_sqlite, "cron", hour=4)
    scheduler.start()
    polling = asyncio.create_task(run_polling(bot, create_dispatcher()))
    yield
    scheduler.shutdown(wait=False)
    polling.cancel()
    with suppress(asyncio.CancelledError):
        await polling
    await bot.session.close()
    await engine.dispose()


app = FastAPI(title="ToDooshka", lifespan=lifespan)
app.include_router(subjects.router)
app.include_router(tasks.router)


@app.exception_handler(DomainError)
async def domain_error(_request: Request, error: DomainError):
    return JSONResponse({"detail": str(error)}, 404 if isinstance(error, NotFoundError) else 400)


@app.get("/health")
async def health():
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return {"status": "ok"}


class Frontend(StaticFiles):
    """Telegram надолго кеширует страницы, поэтому просим сверять версию."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


app.mount("/", Frontend(directory=config.FRONTEND_DIR, html=True))
