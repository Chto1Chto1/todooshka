import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import TelegramUnauthorizedError
from aiogram.filters import ExceptionTypeFilter
from aiogram.fsm.storage.memory import MemoryStorage, SimpleEventIsolation
from aiogram.types import (
    BotCommand, ErrorEvent, MenuButtonDefault, MenuButtonWebApp, WebAppInfo,
)

from .. import config
from ..services import DomainError
from .handlers import common, feedback, subjects, tasks
from .middlewares import DbSessionMiddleware

log = logging.getLogger(__name__)


def create_bot() -> Bot:
    return Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))


async def _reply(event: ErrorEvent, text: str) -> None:
    update = event.update
    if update.callback_query:
        await update.callback_query.answer(text[:200], show_alert=True)
    elif update.message:
        await update.message.answer(text, parse_mode=None)


async def on_domain_error(event: ErrorEvent) -> None:
    """Ошибка ввода: состояние диалога не сброшено, можно сразу ввести ещё раз (НФТ-2)."""
    await _reply(event, f"⚠️ {event.exception}")


async def on_error(event: ErrorEvent) -> None:
    """Сбой не останавливает бота: пишем в журнал и сообщаем студенту (НФТ-5)."""
    log.error("Ошибка при обработке обновления %s", event.update.update_id,
              exc_info=event.exception)
    try:
        await _reply(event, "Что-то пошло не так, данные не изменены. Повторите позже.")
    except Exception:
        log.exception("Не удалось сообщить об ошибке")


def create_dispatcher() -> Dispatcher:
    # Изоляция: действия одного студента идут по очереди, двойной клик не создаст две задачи
    dp = Dispatcher(storage=MemoryStorage(), events_isolation=SimpleEventIsolation())
    dp.message.outer_middleware(DbSessionMiddleware())
    dp.callback_query.outer_middleware(DbSessionMiddleware())
    dp.errors.register(on_domain_error, ExceptionTypeFilter(DomainError))
    dp.errors.register(on_error)
    # common первым: кнопки меню работают и посреди диалога; fallback — последним
    dp.include_routers(common.create_router(), subjects.create_router(), tasks.create_router(),
                       feedback.create_router(), common.create_fallback_router())
    return dp


async def _configure(bot: Bot) -> None:
    await bot.delete_webhook()
    await bot.set_my_commands([
        BotCommand(command="start", description="Главное меню"),
        BotCommand(command="help", description="Как пользоваться"),
        BotCommand(command="cancel", description="Отменить ввод"),
    ])
    button = MenuButtonDefault()
    if config.MINI_APP_URL:
        button = MenuButtonWebApp(text="Планировщик", web_app=WebAppInfo(url=config.MINI_APP_URL))
    await bot.set_chat_menu_button(menu_button=button)


async def run_polling(bot: Bot, dp: Dispatcher) -> None:
    """Принимает обновления; если Telegram недоступен при старте, пробует снова."""
    while True:
        try:
            await _configure(bot)
            log.info("Бот запущен, Mini App: %s", config.MINI_APP_URL or "адрес не задан")
            await dp.start_polling(bot, handle_signals=False, close_bot_session=False)
            return
        except TelegramUnauthorizedError:
            log.error("Telegram не принял BOT_TOKEN. Проверьте токен и перезапустите сервис.")
            return
        except Exception as error:
            log.error("Нет связи с Telegram (%s), повтор через 10 секунд", error)
            await asyncio.sleep(10)
