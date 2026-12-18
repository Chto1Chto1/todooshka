# ToDooshka

Telegram-бот и Mini App для планирования учебных задач студентов: предметы, задачи, сроки, статусы и напоминания.

## Что умеет

| Требование (ЛР №2–3) | Где реализовано |
|---|---|
| ФТ-1. Вход по Telegram ID | `/start`, `services.ensure_user` |
| ФТ-2…5. Добавить, посмотреть, удалить, переименовать предмет | бот и Mini App, `services.save_subject`, `delete_subject` |
| ФТ-6, ФТ-7. Создать задачу, указать срок | бот и Mini App, `services.create_task` |
| ФТ-8, ФТ-9. Задачи по предмету и все актуальные | `services.list_tasks` |
| ФТ-10. Статус задачи | `services.update_task` |
| ФТ-11, ФТ-14. Удалить, изменить задачу | `services.delete_task`, `update_task` |
| ФТ-12. Разделение данных | каждый запрос фильтруется по владельцу; тест `test_users_are_isolated` |
| ФТ-13. Напоминания | `bot/reminders.py`: накануне срока, с 9 до 22 часов, один раз, с повтором при сбое |
| НФТ-4. Резервная копия | `backup.py`: ежедневно, последние 7 копий SQLite |
| НФТ-5. Ошибка не останавливает бота | `bot/setup.py`, `on_error` |
| НФТ-7. Токен вне репозитория | `.env` и переменные хостинга |

Данные для проверки гипотез из ЛР №4 тоже собираются: канал привлечения, отзывы, журнал активности.
Ссылка `https://t.me/<бот>?start=community` сразу записывает канал. Коды: `study_group`, `community`, `referral`, `other`.

## Устройство

```
backend/app/
  services.py    бизнес-логика, общая для бота и API
  models.py      таблицы из ЛР №5 и таблица reminder
  auth.py        проверка подписи Telegram
  routers/       API для Mini App
  bot/           диалоги, клавиатуры, напоминания
backend/tests/   тесты
frontend/        Mini App (HTML, CSS, JS без сборки)
database/        скрипты MySQL и ER-диаграммы из ЛР №5
```

Всё работает одним процессом: FastAPI отдаёт Mini App и API, там же запущены бот и планировщик.
Экземпляр должен быть один: Telegram не даёт двум процессам получать обновления с одним токеном.

База по умолчанию — SQLite. Чтобы перейти на PostgreSQL или MySQL 8, задайте `DATABASE_URL`.
Схему MySQL можно создать заранее скриптом `database/01_schema.sql`: приложение добавит только таблицу `reminder`.

## Запуск на своём компьютере

Нужен Python 3.12 или 3.13.

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows; в Linux и macOS: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # в Linux и macOS: cp; затем впишите BOT_TOKEN
uvicorn app.main:app --port 8000
```

Без `MINI_APP_URL` бот работает полностью, но без кнопки Mini App: Telegram открывает только https-адреса.

## Размещение на Railway

1. New Project → Deploy from GitHub repo → этот репозиторий. Root Directory оставьте пустым: `Dockerfile` лежит в корне.
2. Variables: `BOT_TOKEN`.
3. Подключите к сервису Volume с путём `/data`. Без него база исчезнет при следующем развёртывании.
4. Settings → Networking → Generate Domain.
5. Запустите развёртывание ещё раз, чтобы приложение узнало свой адрес.

В логах должна появиться строка `Бот запущен, Mini App: https://…`.

На своём сервере с Docker: заполните `backend/.env` и выполните `docker compose up -d --build`.

## Тесты

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest
```

По умолчанию используется временная база SQLite. Другую **пустую** базу можно указать в `TEST_DATABASE_URL`: тесты удаляют из неё данные.
