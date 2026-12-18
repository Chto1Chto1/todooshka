-- =====================================================================
-- ToDooshka. Лабораторная работа №5
-- 04_tests.sql — проверка целостности: 9 негативных и 2 функциональных теста
--
-- Предусловие: выполнены 01_schema.sql и 02_seed.sql; данные учебного
-- набора не изменялись (используются user_id = 1, 5; subject_id = 1;
-- status_id = 1; task_id = 3; telegram_id = 100000001).
-- Каждый тест выполняется в транзакции и откатывается. Тест считается
-- успешным (PASS), если получен ожидаемый код ошибки MySQL И в тексте
-- ошибки названо именно проверяемое ограничение/поле. Случайная ошибка
-- другого рода даёт FAIL.
-- Результаты собираются во временной таблице test_results.
-- =====================================================================

SET NAMES utf8mb4;

DROP TEMPORARY TABLE IF EXISTS test_results;
CREATE TEMPORARY TABLE test_results (
    test_id        VARCHAR(5)   NOT NULL,
    test_name      VARCHAR(120) NOT NULL,
    expected_errno INT          NULL,
    expected_obj   VARCHAR(40)  NULL,
    actual_errno   INT          NULL,
    result         VARCHAR(4)   NOT NULL,
    message        TEXT         NULL
) DEFAULT CHARSET=utf8mb4;

DELIMITER $$

DROP PROCEDURE IF EXISTS sp_run_tests$$

CREATE PROCEDURE sp_run_tests()
BEGIN
    DECLARE v_errno INT DEFAULT NULL;
    DECLARE v_msg   TEXT DEFAULT NULL;
    DECLARE v_ok    INT DEFAULT 0;
    DECLARE v_cnt   INT DEFAULT 0;

    -- N1. Дубликат Telegram ID
    SET v_errno = NULL; SET v_msg = NULL;
    BEGIN
        DECLARE EXIT HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1 v_errno = MYSQL_ERRNO, v_msg = MESSAGE_TEXT;
            ROLLBACK;
            INSERT INTO test_results VALUES ('N1', 'Дубликат Telegram ID', 1062, 'uq_app_user_telegram', v_errno,
                IF(v_errno = 1062 AND v_msg LIKE '%uq_app_user_telegram%', 'PASS', 'FAIL'), v_msg);
        END;
        START TRANSACTION;
        INSERT INTO app_user (telegram_id, first_name) VALUES (100000001, 'Дубликат');
        ROLLBACK;
        INSERT INTO test_results VALUES ('N1', 'Дубликат Telegram ID', 1062, 'uq_app_user_telegram', NULL,
            'FAIL', 'Ошибка не возникла: ограничение не сработало');
    END;

    -- N2. Задача с несуществующей связью «пользователь — предмет»
    SET v_errno = NULL; SET v_msg = NULL;
    BEGIN
        DECLARE EXIT HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1 v_errno = MYSQL_ERRNO, v_msg = MESSAGE_TEXT;
            ROLLBACK;
            INSERT INTO test_results VALUES ('N2', 'Задача с несуществующей связью «пользователь — предмет»', 1452, 'fk_task_user_subject', v_errno,
                IF(v_errno = 1452 AND v_msg LIKE '%fk_task_user_subject%', 'PASS', 'FAIL'), v_msg);
        END;
        START TRANSACTION;
        INSERT INTO task (user_subject_id, status_id, title) VALUES (99999, 1, 'Задача-сирота');
        ROLLBACK;
        INSERT INTO test_results VALUES ('N2', 'Задача с несуществующей связью «пользователь — предмет»', 1452, 'fk_task_user_subject', NULL,
            'FAIL', 'Ошибка не возникла: ограничение не сработало');
    END;

    -- N3. NULL в обязательном поле title
    SET v_errno = NULL; SET v_msg = NULL;
    BEGIN
        DECLARE EXIT HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1 v_errno = MYSQL_ERRNO, v_msg = MESSAGE_TEXT;
            ROLLBACK;
            INSERT INTO test_results VALUES ('N3', 'NULL в обязательном поле title', 1048, 'title', v_errno,
                IF(v_errno = 1048 AND v_msg LIKE '%title%', 'PASS', 'FAIL'), v_msg);
        END;
        START TRANSACTION;
        INSERT INTO task (user_subject_id, status_id, title) VALUES (1, 1, NULL);
        ROLLBACK;
        INSERT INTO test_results VALUES ('N3', 'NULL в обязательном поле title', 1048, 'title', NULL,
            'FAIL', 'Ошибка не возникла: ограничение не сработало');
    END;

    -- N4. Срок раньше даты создания задачи
    SET v_errno = NULL; SET v_msg = NULL;
    BEGIN
        DECLARE EXIT HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1 v_errno = MYSQL_ERRNO, v_msg = MESSAGE_TEXT;
            ROLLBACK;
            INSERT INTO test_results VALUES ('N4', 'Срок раньше даты создания задачи', 3819, 'ck_task_due_date', v_errno,
                IF(v_errno = 3819 AND v_msg LIKE '%ck_task_due_date%', 'PASS', 'FAIL'), v_msg);
        END;
        START TRANSACTION;
        INSERT INTO task (user_subject_id, status_id, title, due_date, created_at)
        VALUES (1, 1, 'Срок в прошлом', '2026-11-01', '2026-11-10 10:00:00');
        ROLLBACK;
        INSERT INTO test_results VALUES ('N4', 'Срок раньше даты создания задачи', 3819, 'ck_task_due_date', NULL,
            'FAIL', 'Ошибка не возникла: ограничение не сработало');
    END;

    -- N5. Повторное добавление предмета пользователю
    SET v_errno = NULL; SET v_msg = NULL;
    BEGIN
        DECLARE EXIT HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1 v_errno = MYSQL_ERRNO, v_msg = MESSAGE_TEXT;
            ROLLBACK;
            INSERT INTO test_results VALUES ('N5', 'Повторное добавление предмета пользователю', 1062, 'uq_user_subject', v_errno,
                IF(v_errno = 1062 AND v_msg LIKE '%uq_user_subject%', 'PASS', 'FAIL'), v_msg);
        END;
        START TRANSACTION;
        INSERT INTO user_subject (user_id, subject_id) VALUES (1, 1);
        ROLLBACK;
        INSERT INTO test_results VALUES ('N5', 'Повторное добавление предмета пользователю', 1062, 'uq_user_subject', NULL,
            'FAIL', 'Ошибка не возникла: ограничение не сработало');
    END;

    -- N6. Удаление статуса, на который ссылаются задачи
    SET v_errno = NULL; SET v_msg = NULL;
    BEGIN
        DECLARE EXIT HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1 v_errno = MYSQL_ERRNO, v_msg = MESSAGE_TEXT;
            ROLLBACK;
            INSERT INTO test_results VALUES ('N6', 'Удаление статуса, на который ссылаются задачи', 1451, 'fk_task_status', v_errno,
                IF(v_errno = 1451 AND v_msg LIKE '%fk_task_status%', 'PASS', 'FAIL'), v_msg);
        END;
        START TRANSACTION;
        DELETE FROM task_status WHERE status_id = 1;
        ROLLBACK;
        INSERT INTO test_results VALUES ('N6', 'Удаление статуса, на который ссылаются задачи', 1451, 'fk_task_status', NULL,
            'FAIL', 'Ошибка не возникла: ограничение не сработало');
    END;

    -- N7. Удаление предмета из каталога, выбранного пользователями
    SET v_errno = NULL; SET v_msg = NULL;
    BEGIN
        DECLARE EXIT HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1 v_errno = MYSQL_ERRNO, v_msg = MESSAGE_TEXT;
            ROLLBACK;
            INSERT INTO test_results VALUES ('N7', 'Удаление предмета из каталога, выбранного пользователями', 1451, 'fk_user_subject_subject', v_errno,
                IF(v_errno = 1451 AND v_msg LIKE '%fk_user_subject_subject%', 'PASS', 'FAIL'), v_msg);
        END;
        START TRANSACTION;
        DELETE FROM subject WHERE subject_id = 1;
        ROLLBACK;
        INSERT INTO test_results VALUES ('N7', 'Удаление предмета из каталога, выбранного пользователями', 1451, 'fk_user_subject_subject', NULL,
            'FAIL', 'Ошибка не возникла: ограничение не сработало');
    END;

    -- N8. Оценка отзыва вне диапазона 1–5
    SET v_errno = NULL; SET v_msg = NULL;
    BEGIN
        DECLARE EXIT HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1 v_errno = MYSQL_ERRNO, v_msg = MESSAGE_TEXT;
            ROLLBACK;
            INSERT INTO test_results VALUES ('N8', 'Оценка отзыва вне диапазона 1–5', 3819, 'ck_feedback_rating', v_errno,
                IF(v_errno = 3819 AND v_msg LIKE '%ck_feedback_rating%', 'PASS', 'FAIL'), v_msg);
        END;
        START TRANSACTION;
        INSERT INTO feedback (user_id, rating) VALUES (1, 6);
        ROLLBACK;
        INSERT INTO test_results VALUES ('N8', 'Оценка отзыва вне диапазона 1–5', 3819, 'ck_feedback_rating', NULL,
            'FAIL', 'Ошибка не возникла: ограничение не сработало');
    END;

    -- N9. Пустое (пробельное) название задачи при NOT NULL
    SET v_errno = NULL; SET v_msg = NULL;
    BEGIN
        DECLARE EXIT HANDLER FOR SQLEXCEPTION
        BEGIN
            GET DIAGNOSTICS CONDITION 1 v_errno = MYSQL_ERRNO, v_msg = MESSAGE_TEXT;
            ROLLBACK;
            INSERT INTO test_results VALUES ('N9', 'Пустое (пробельное) название задачи при NOT NULL', 3819, 'ck_task_title', v_errno,
                IF(v_errno = 3819 AND v_msg LIKE '%ck_task_title%', 'PASS', 'FAIL'), v_msg);
        END;
        START TRANSACTION;
        INSERT INTO task (user_subject_id, status_id, title) VALUES (1, 1, '   ');
        ROLLBACK;
        INSERT INTO test_results VALUES ('N9', 'Пустое (пробельное) название задачи при NOT NULL', 3819, 'ck_task_title', NULL,
            'FAIL', 'Ошибка не возникла: ограничение не сработало');
    END;

    -- F1. Триггер: при смене статуса на «Выполнена» проставляется completed_at
    START TRANSACTION;
    UPDATE task SET status_id = 3 WHERE task_id = 3;
    SELECT completed_at IS NOT NULL INTO v_ok FROM task WHERE task_id = 3;
    ROLLBACK;
    INSERT INTO test_results VALUES ('F1', 'Триггер проставляет completed_at при статусе «Выполнена»',
        NULL, NULL, NULL, IF(v_ok = 1, 'PASS', 'FAIL'), NULL);

    -- F2. Каскад: удаление пользователя удаляет его предметы, задачи, отзывы и события
    START TRANSACTION;
    DELETE FROM app_user WHERE user_id = 5;
    SELECT (SELECT COUNT(*) FROM user_subject WHERE user_id = 5)
         + (SELECT COUNT(*) FROM feedback     WHERE user_id = 5)
         + (SELECT COUNT(*) FROM activity_log WHERE user_id = 5)
         + (SELECT COUNT(*) FROM task t
              LEFT JOIN user_subject us ON us.user_subject_id = t.user_subject_id
             WHERE us.user_subject_id IS NULL)
      INTO v_cnt;
    ROLLBACK;
    INSERT INTO test_results VALUES ('F2', 'Каскадное удаление данных пользователя',
        NULL, NULL, NULL, IF(v_cnt = 0, 'PASS', 'FAIL'), NULL);
END$$

DELIMITER ;

CALL sp_run_tests();
DROP PROCEDURE sp_run_tests;

SELECT test_id, test_name, expected_errno, actual_errno, result, message
FROM test_results
ORDER BY test_id;

-- Контроль: тесты не изменили данные (ожидаются 148 строк суммарно)
SELECT (SELECT COUNT(*) FROM acquisition_channel) + (SELECT COUNT(*) FROM task_status)
     + (SELECT COUNT(*) FROM app_user) + (SELECT COUNT(*) FROM subject)
     + (SELECT COUNT(*) FROM user_subject) + (SELECT COUNT(*) FROM task)
     + (SELECT COUNT(*) FROM feedback) + (SELECT COUNT(*) FROM activity_log) AS total_rows;
