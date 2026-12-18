# ToDooshka — лабораторная работа №5 «Моделирование данных системы»

База данных Telegram-бота для планирования учебных задач студентов (MVP из ЛР №1–4).

## Версии ПО
| Компонент | Версия |
|---|---|
| MySQL Server | 8.0.x (скрипты проверены на 8.0.46, InnoDB, utf8mb4) |
| MySQL Workbench | 8.0.x (для model.mwb) |

Требуется MySQL **8.0.16+** (иначе ограничения CHECK не проверяются).

## Схема и права
- Имя схемы: `todooshka_db` (пустая учебная схема, кодировка `utf8mb4`, сортировка `utf8mb4_unicode_ci`).
- Скрипты схему **не создают и не удаляют**. Создать пустую схему и выбрать её (`USE todooshka_db;`) нужно заранее.
- Необходимые права на схему: `CREATE`, `ALTER`, `DROP` (только для процедур-обёрток), `INDEX`, `REFERENCES`, `CREATE VIEW`, `CREATE ROUTINE`, `ALTER ROUTINE`, `EXECUTE`, `TRIGGER`, `CREATE TEMPORARY TABLES`, `SELECT`, `INSERT`, `UPDATE`, `DELETE`.

## Порядок запуска
Выполнять в клиенте `mysql` или в Workbench (SQL Editor) строго по порядку:

```
mysql -u <user> -p todooshka_db < 01_schema.sql
mysql -u <user> -p todooshka_db < 02_seed.sql
mysql -u <user> -p todooshka_db < 03_queries.sql
mysql -u <user> -p todooshka_db < 04_tests.sql
```

1. `01_schema.sql` — 8 таблиц, ключи, ограничения, индексы, 2 триггера.
2. `02_seed.sql` — загрузка 148 строк в одной транзакции (процедура `sp_load_seed` с откатом при ошибке; после загрузки процедура удаляется).
3. `03_queries.sql` — 8 запросов (Q1–Q8) и EXPLAIN. Условная «текущая дата» набора: `2026-11-20`.
4. `04_tests.sql` — 9 негативных и 2 функциональных теста; результат выводится таблицей `test_results`.

При повторном развёртывании используйте **новую пустую схему** (повторный запуск `02_seed.sql` без очистки завершится откатом из-за дубликатов ключей — это штатное поведение).

## Предусловия тестов
- Выполнены `01_schema.sql` и `02_seed.sql`, данные учебного набора не менялись.
- Тесты опираются на строки: `app_user.telegram_id = 100000001`, `user_id = 1 и 5`, `subject_id = 1`, `status_id = 1`, `task_id = 3`, `user_subject (user 1, subject 1)`.
- Режим SQL: по умолчанию в MySQL 8.0 (`STRICT_TRANS_TABLES`).

## Ожидаемые результаты
| Проверка | Ожидание |
|---|---|
| Количество строк после `02_seed.sql` | acquisition_channel 4, task_status 3, app_user 12, subject 12, user_subject 25, task 40, feedback 8, activity_log 44 (всего 148) |
| Объекты схемы | 8 таблиц; ограничения: PRIMARY KEY 8, FOREIGN KEY 7, UNIQUE 5, CHECK 11; триггеры `trg_task_bi`, `trg_task_bu` |
| `03_queries.sql` | Q1 — 4 строки; Q2 — 5; Q3 — 1 (Максим); Q4 — 3 (17/11/12); Q5 — 6; Q6 — 1 (Лена); Q7 — 4; Q8 — 3 просроченные задачи |
| `04_tests.sql` | все 11 тестов со статусом `PASS`; итоговое число строк по-прежнему 148 |

## Состав комплекта
`01_schema.sql`, `02_seed.sql`, `03_queries.sql`, `04_tests.sql`, `README.md`, `diagrams/` (концептуальная, логическая, физическая ER-диаграммы в PNG), `model.mwb` (получается в Workbench: File → New Model → File → Import → Reverse Engineer MySQL Create Script… → `01_schema.sql`, затем Save Model As…).
