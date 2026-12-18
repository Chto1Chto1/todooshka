-- =====================================================================
-- ToDooshka. Лабораторная работа №5
-- 03_queries.sql — проверочные запросы (8 основных + анализ EXPLAIN)
-- Предусловие: выполнены 01_schema.sql и 02_seed.sql.
-- Условная «текущая дата» учебного набора данных: 2026-11-20.
-- =====================================================================

SET NAMES utf8mb4;
SET @today = DATE('2026-11-20');

-- ---------------------------------------------------------------------
-- Q1. Фильтрация и сортировка.
-- Вопрос пользователя: «Какие невыполненные задачи у меня есть и в каком
-- порядке подходят сроки?» (ФТ: просмотр актуальных заданий).
-- Пользователь: Telegram ID 100000001. Задачи без срока выводим в конце.
-- ---------------------------------------------------------------------
SELECT t.task_id, t.title, t.due_date, t.status_id
FROM task t
JOIN user_subject us ON us.user_subject_id = t.user_subject_id
JOIN app_user u      ON u.user_id = us.user_id
WHERE u.telegram_id = 100000001
  AND t.status_id <> 3
ORDER BY t.due_date IS NULL, t.due_date, t.task_id;

-- ---------------------------------------------------------------------
-- Q2. Соединение четырёх таблиц.
-- Требование: список задач пользователя с названием предмета и статуса
-- (сценарий «Просмотреть задачи»). Пользователь: Telegram ID 100000005.
-- ---------------------------------------------------------------------
SELECT COALESCE(us.display_name, s.title) AS subject_title,
       t.title                            AS task_title,
       ts.status_name,
       t.due_date
FROM app_user u
JOIN user_subject us ON us.user_id = u.user_id
JOIN subject s       ON s.subject_id = us.subject_id
JOIN task t          ON t.user_subject_id = us.user_subject_id
JOIN task_status ts  ON ts.status_id = t.status_id
WHERE u.telegram_id = 100000005
ORDER BY s.title, t.due_date;

-- ---------------------------------------------------------------------
-- Q3. LEFT JOIN: поиск отсутствующих связанных записей.
-- Вопрос: «Какие пользователи зашли в бота, но не добавили ни одного
-- предмета?» (потеря пользователей на шаге активации).
-- Считаем непустой ключ дочерней таблицы, а не COUNT(*).
-- ---------------------------------------------------------------------
SELECT u.user_id, u.first_name, u.created_at,
       COUNT(us.user_subject_id) AS subjects_cnt
FROM app_user u
LEFT JOIN user_subject us ON us.user_id = u.user_id
GROUP BY u.user_id, u.first_name, u.created_at
HAVING COUNT(us.user_subject_id) = 0;

-- ---------------------------------------------------------------------
-- Q4. Агрегация с GROUP BY.
-- Вопрос: «Сколько задач в каждом статусе?» (общая картина использования).
-- LEFT JOIN от справочника, чтобы статус без задач тоже попал в результат.
-- ---------------------------------------------------------------------
SELECT ts.status_name,
       COUNT(t.task_id) AS tasks_cnt
FROM task_status ts
LEFT JOIN task t ON t.status_id = ts.status_id
GROUP BY ts.status_id, ts.status_name
ORDER BY ts.status_id;

-- ---------------------------------------------------------------------
-- Q5. Фильтрация групп с HAVING.
-- Вопрос: «Какие предметы выбрали минимум двое студентов и сколько у них
-- задач?» (кандидаты в общие предметы для будущей функции «группа»).
-- Задачи считаем подзапросом, чтобы соединение с user_subject не завышало
-- агрегат количества студентов.
-- ---------------------------------------------------------------------
SELECT s.title,
       COUNT(DISTINCT us.user_id) AS students_cnt,
       (SELECT COUNT(*)
          FROM task t2
          JOIN user_subject us2 ON us2.user_subject_id = t2.user_subject_id
         WHERE us2.subject_id = s.subject_id) AS tasks_cnt
FROM subject s
JOIN user_subject us ON us.subject_id = s.subject_id
GROUP BY s.subject_id, s.title
HAVING COUNT(DISTINCT us.user_id) >= 2
ORDER BY students_cnt DESC, s.title;

-- ---------------------------------------------------------------------
-- Q6. NOT EXISTS.
-- Вопрос: «У каких пользователей есть предметы, но нет ни одной задачи?»
-- (пользователи, не дошедшие до основного сценария SC-01 «Создать задачу»).
-- ---------------------------------------------------------------------
SELECT u.user_id, u.first_name
FROM app_user u
WHERE EXISTS (SELECT 1 FROM user_subject us WHERE us.user_id = u.user_id)
  AND NOT EXISTS (SELECT 1
                    FROM user_subject us
                    JOIN task t ON t.user_subject_id = us.user_subject_id
                   WHERE us.user_id = u.user_id);

-- ---------------------------------------------------------------------
-- Q7. Содержательный вопрос по бизнес-плану (ЛР4, гипотеза BH-03,
-- таблица «Привлечение пользователей»).
-- Вопрос: «Какие каналы привлечения дают пользователей, которые создают
-- задачи и возвращаются на 4-й неделе?»
-- Активация: создана хотя бы одна задача. Удержание: есть событие на
-- 22–28-й день после регистрации. Берём пользователей, зарегистрированных
-- не позже чем за 28 дней до @today. Счётчики считаются подзапросами
-- EXISTS, поэтому соединения не завышают значения.
-- ---------------------------------------------------------------------
SELECT COALESCE(c.channel_name, 'Канал не указан') AS channel,
       COUNT(*) AS users_cnt,
       SUM(EXISTS (SELECT 1
                     FROM user_subject us
                     JOIN task t ON t.user_subject_id = us.user_subject_id
                    WHERE us.user_id = u.user_id))              AS activated_cnt,
       SUM(EXISTS (SELECT 1
                     FROM activity_log a
                    WHERE a.user_id = u.user_id
                      AND a.event_time >= u.created_at + INTERVAL 21 DAY
                      AND a.event_time <  u.created_at + INTERVAL 28 DAY)) AS retained_w4_cnt
FROM app_user u
LEFT JOIN acquisition_channel c ON c.channel_id = u.channel_id
WHERE u.created_at <= @today - INTERVAL 28 DAY
GROUP BY c.channel_id, c.channel_name
ORDER BY users_cnt DESC, channel;

-- ---------------------------------------------------------------------
-- Q8. Представление и выборка из него.
-- Требование: быстрый просмотр актуальных задач (SC-02). Представление
-- v_open_task скрывает пять соединений; число дней до срока считается в
-- выборке (в представлении нельзя использовать пользовательские переменные).
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW v_open_task AS
SELECT u.telegram_id,
       u.first_name,
       COALESCE(us.display_name, s.title) AS subject_title,
       t.task_id,
       t.title                            AS task_title,
       ts.status_name,
       t.due_date
FROM task t
JOIN task_status ts  ON ts.status_id = t.status_id
JOIN user_subject us ON us.user_subject_id = t.user_subject_id
JOIN subject s       ON s.subject_id = us.subject_id
JOIN app_user u      ON u.user_id = us.user_id
WHERE ts.status_code <> 'done';

-- Выборка: просроченные задачи по всем пользователям
SELECT first_name, subject_title, task_title, due_date,
       DATEDIFF(due_date, @today) AS days_left
FROM v_open_task
WHERE due_date < @today
ORDER BY due_date, first_name;

-- ---------------------------------------------------------------------
-- EXPLAIN для Q1-подобного запроса «невыполненные задачи со ближайшим
-- сроком»: проверка использования индекса idx_task_status_due.
-- ---------------------------------------------------------------------
EXPLAIN
SELECT task_id, title, due_date
FROM task
WHERE status_id IN (1, 2)
  AND due_date BETWEEN '2026-11-20' AND '2026-11-30'
ORDER BY due_date;
