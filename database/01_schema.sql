-- =====================================================================
-- ToDooshka: Telegram-бот для планирования учебных задач студентов
-- Лабораторная работа №5. Моделирование данных системы
-- 01_schema.sql — создание структуры БД (MySQL 8.0+, InnoDB, utf8mb4)
--
-- Предусловие: выполняется в ПУСТОЙ учебной схеме (например, todooshka_db).
-- Скрипт НЕ удаляет существующие объекты и НЕ создаёт/удаляет схему.
-- Порядок: справочники -> основные таблицы -> таблицы связей -> журналы.
-- =====================================================================

SET NAMES utf8mb4;

-- ---------------------------------------------------------------------
-- 1. Справочник каналов привлечения (ответы на «Откуда вы узнали о боте?»)
-- ---------------------------------------------------------------------
CREATE TABLE acquisition_channel (
    channel_id    TINYINT UNSIGNED NOT NULL AUTO_INCREMENT,
    channel_code  VARCHAR(30)  NOT NULL,
    channel_name  VARCHAR(100) NOT NULL,
    CONSTRAINT pk_acquisition_channel PRIMARY KEY (channel_id),
    CONSTRAINT uq_channel_code UNIQUE (channel_code),
    CONSTRAINT ck_channel_name CHECK (CHAR_LENGTH(TRIM(channel_name)) > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Справочник каналов привлечения пользователей';

-- ---------------------------------------------------------------------
-- 2. Справочник статусов задачи
-- ---------------------------------------------------------------------
CREATE TABLE task_status (
    status_id    TINYINT UNSIGNED NOT NULL AUTO_INCREMENT,
    status_code  VARCHAR(20)  NOT NULL,
    status_name  VARCHAR(50)  NOT NULL,
    CONSTRAINT pk_task_status PRIMARY KEY (status_id),
    CONSTRAINT uq_status_code UNIQUE (status_code),
    CONSTRAINT ck_status_name CHECK (CHAR_LENGTH(TRIM(status_name)) > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Справочник статусов задачи';

-- ---------------------------------------------------------------------
-- 3. Пользователь бота (идентификация по Telegram ID)
-- ---------------------------------------------------------------------
CREATE TABLE app_user (
    user_id      INT UNSIGNED    NOT NULL AUTO_INCREMENT,
    telegram_id  BIGINT          NOT NULL,
    username     VARCHAR(64)     NULL,
    first_name   VARCHAR(100)    NOT NULL,
    channel_id   TINYINT UNSIGNED NULL,
    created_at   DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_app_user PRIMARY KEY (user_id),
    CONSTRAINT uq_app_user_telegram UNIQUE (telegram_id),
    CONSTRAINT ck_app_user_telegram CHECK (telegram_id > 0),
    CONSTRAINT ck_app_user_first_name CHECK (CHAR_LENGTH(TRIM(first_name)) > 0),
    CONSTRAINT fk_app_user_channel FOREIGN KEY (channel_id)
        REFERENCES acquisition_channel (channel_id)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Пользователь Telegram-бота';

-- ---------------------------------------------------------------------
-- 4. Каталог учебных предметов (общий для всех пользователей)
-- ---------------------------------------------------------------------
CREATE TABLE subject (
    subject_id  INT UNSIGNED NOT NULL AUTO_INCREMENT,
    title       VARCHAR(100) NOT NULL,
    CONSTRAINT pk_subject PRIMARY KEY (subject_id),
    CONSTRAINT uq_subject_title UNIQUE (title),
    CONSTRAINT ck_subject_title CHECK (CHAR_LENGTH(TRIM(title)) > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Каталог учебных предметов';

-- ---------------------------------------------------------------------
-- 5. Связь M:N «Пользователь изучает предмет» (личный список предметов)
-- ---------------------------------------------------------------------
CREATE TABLE user_subject (
    user_subject_id  INT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id          INT UNSIGNED NOT NULL,
    subject_id       INT UNSIGNED NOT NULL,
    display_name     VARCHAR(100) NULL,
    added_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_user_subject PRIMARY KEY (user_subject_id),
    CONSTRAINT uq_user_subject UNIQUE (user_id, subject_id),
    CONSTRAINT ck_user_subject_display CHECK (display_name IS NULL OR CHAR_LENGTH(TRIM(display_name)) > 0),
    CONSTRAINT fk_user_subject_user FOREIGN KEY (user_id)
        REFERENCES app_user (user_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_user_subject_subject FOREIGN KEY (subject_id)
        REFERENCES subject (subject_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Предметы в личном списке пользователя (связь M:N)';

-- ---------------------------------------------------------------------
-- 6. Учебная задача
-- ---------------------------------------------------------------------
CREATE TABLE task (
    task_id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_subject_id  INT UNSIGNED NOT NULL,
    status_id        TINYINT UNSIGNED NOT NULL DEFAULT 1,
    title            VARCHAR(200) NOT NULL,
    description      TEXT         NULL,
    due_date         DATE         NULL,
    created_at       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at     DATETIME     NULL,
    CONSTRAINT pk_task PRIMARY KEY (task_id),
    CONSTRAINT ck_task_title CHECK (CHAR_LENGTH(TRIM(title)) > 0),
    CONSTRAINT ck_task_due_date CHECK (due_date IS NULL OR due_date >= DATE(created_at)),
    CONSTRAINT ck_task_completed CHECK (completed_at IS NULL OR completed_at >= created_at),
    CONSTRAINT fk_task_user_subject FOREIGN KEY (user_subject_id)
        REFERENCES user_subject (user_subject_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_task_status FOREIGN KEY (status_id)
        REFERENCES task_status (status_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    -- дополнительный индекс под запросы «ближайшие сроки среди невыполненных»
    INDEX idx_task_status_due (status_id, due_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Учебные задачи пользователей';

-- ---------------------------------------------------------------------
-- 7. Отзыв пользователя (обратная связь для проверки гипотез BH-01..BH-03)
-- ---------------------------------------------------------------------
CREATE TABLE feedback (
    feedback_id  INT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id      INT UNSIGNED NOT NULL,
    rating       TINYINT UNSIGNED NOT NULL,
    comment_text VARCHAR(500) NULL,
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_feedback PRIMARY KEY (feedback_id),
    CONSTRAINT ck_feedback_rating CHECK (rating BETWEEN 1 AND 5),
    CONSTRAINT fk_feedback_user FOREIGN KEY (user_id)
        REFERENCES app_user (user_id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Обратная связь пользователей';

-- ---------------------------------------------------------------------
-- 8. Журнал активности (метрики активации и удержания, гипотеза BH-03)
-- ---------------------------------------------------------------------
CREATE TABLE activity_log (
    event_id    BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id     INT UNSIGNED    NOT NULL,
    event_type  VARCHAR(20)     NOT NULL,
    event_time  DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_activity_log PRIMARY KEY (event_id),
    CONSTRAINT ck_activity_type CHECK (event_type IN
        ('start', 'subject_added', 'task_created', 'status_changed', 'task_deleted')),
    CONSTRAINT fk_activity_user FOREIGN KEY (user_id)
        REFERENCES app_user (user_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    -- индекс под выборки «активность пользователя за период» (также обслуживает FK)
    INDEX idx_activity_user_time (user_id, event_time),
    -- дополнительный индекс под отчёты «события заданного типа за период»
    INDEX idx_activity_type_time (event_type, event_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Журнал событий пользователей';

-- ---------------------------------------------------------------------
-- Триггеры: согласованность completed_at и статуса «Выполнена»
-- (правило затрагивает две таблицы, поэтому CHECK недостаточно).
-- Запускать в клиенте mysql/Workbench: DELIMITER обрабатывается клиентом.
-- ---------------------------------------------------------------------
DELIMITER $$

CREATE TRIGGER trg_task_bi BEFORE INSERT ON task
FOR EACH ROW
BEGIN
    DECLARE v_code VARCHAR(20);
    SELECT status_code INTO v_code FROM task_status WHERE status_id = NEW.status_id;
    IF v_code = 'done' AND NEW.completed_at IS NULL THEN
        SET NEW.completed_at = NOW();
    ELSEIF v_code IS NOT NULL AND v_code <> 'done' THEN
        SET NEW.completed_at = NULL;
    END IF;
END$$

CREATE TRIGGER trg_task_bu BEFORE UPDATE ON task
FOR EACH ROW
BEGIN
    DECLARE v_code VARCHAR(20);
    SELECT status_code INTO v_code FROM task_status WHERE status_id = NEW.status_id;
    IF v_code = 'done' AND NEW.completed_at IS NULL THEN
        SET NEW.completed_at = NOW();
    ELSEIF v_code IS NOT NULL AND v_code <> 'done' THEN
        SET NEW.completed_at = NULL;
    END IF;
END$$

DELIMITER ;
