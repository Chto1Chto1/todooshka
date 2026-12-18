"""Модель данных из ЛР №5 (database/01_schema.sql) и таблица reminder для SC-03.

Имена таблиц, полей и ограничений совпадают со схемой MySQL, но модель
работает также на SQLite и PostgreSQL. Дату выполнения (триггеры trg_task_bi
и trg_task_bu) дополнительно проставляет services.py.
"""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import (
    BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer,
    String, Text, UniqueConstraint,
)
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .config import utcnow

Id = Integer().with_variant(mysql.INTEGER(unsigned=True), "mysql")
TinyId = Integer().with_variant(mysql.TINYINT(unsigned=True), "mysql")
BigId = (
    BigInteger()
    .with_variant(Integer(), "sqlite")
    .with_variant(mysql.BIGINT(unsigned=True), "mysql")
)
MYSQL = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_unicode_ci",
}


class Base(DeclarativeBase):
    pass


class AcquisitionChannel(Base):
    __tablename__ = "acquisition_channel"
    channel_id: Mapped[int] = mapped_column(TinyId, primary_key=True)
    channel_code: Mapped[str] = mapped_column(String(30))
    channel_name: Mapped[str] = mapped_column(String(100))
    __table_args__ = (
        UniqueConstraint("channel_code", name="uq_channel_code"),
        CheckConstraint("LENGTH(TRIM(channel_name)) > 0", name="ck_channel_name"),
        MYSQL,
    )


class TaskStatus(Base):
    __tablename__ = "task_status"
    status_id: Mapped[int] = mapped_column(TinyId, primary_key=True)
    status_code: Mapped[str] = mapped_column(String(20))
    status_name: Mapped[str] = mapped_column(String(50))
    __table_args__ = (
        UniqueConstraint("status_code", name="uq_status_code"),
        CheckConstraint("LENGTH(TRIM(status_name)) > 0", name="ck_status_name"),
        MYSQL,
    )


class User(Base):
    __tablename__ = "app_user"
    user_id: Mapped[int] = mapped_column(Id, primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger)
    username: Mapped[Optional[str]] = mapped_column(String(64))
    first_name: Mapped[str] = mapped_column(String(100))
    channel_id: Mapped[Optional[int]] = mapped_column(
        TinyId,
        ForeignKey("acquisition_channel.channel_id", onupdate="CASCADE", ondelete="SET NULL"),
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (
        UniqueConstraint("telegram_id", name="uq_app_user_telegram"),
        CheckConstraint("telegram_id > 0", name="ck_app_user_telegram"),
        CheckConstraint("LENGTH(TRIM(first_name)) > 0", name="ck_app_user_first_name"),
        MYSQL,
    )


class Subject(Base):
    """Общий каталог предметов."""
    __tablename__ = "subject"
    subject_id: Mapped[int] = mapped_column(Id, primary_key=True)
    title: Mapped[str] = mapped_column(String(100))
    __table_args__ = (
        UniqueConstraint("title", name="uq_subject_title"),
        CheckConstraint("LENGTH(TRIM(title)) > 0", name="ck_subject_title"),
        MYSQL,
    )


class UserSubject(Base):
    """Предмет в личном списке студента; через него определяется владелец задачи."""
    __tablename__ = "user_subject"
    user_subject_id: Mapped[int] = mapped_column(Id, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Id, ForeignKey("app_user.user_id", onupdate="CASCADE", ondelete="CASCADE"))
    subject_id: Mapped[int] = mapped_column(
        Id, ForeignKey("subject.subject_id", onupdate="CASCADE", ondelete="RESTRICT"))
    display_name: Mapped[Optional[str]] = mapped_column(String(100))
    added_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    subject: Mapped[Subject] = relationship(lazy="joined", innerjoin=True)

    __table_args__ = (
        UniqueConstraint("user_id", "subject_id", name="uq_user_subject"),
        CheckConstraint("display_name IS NULL OR LENGTH(TRIM(display_name)) > 0",
                        name="ck_user_subject_display"),
        MYSQL,
    )

    @property
    def name(self) -> str:
        return self.display_name or self.subject.title


class Task(Base):
    __tablename__ = "task"
    task_id: Mapped[int] = mapped_column(Id, primary_key=True)
    user_subject_id: Mapped[int] = mapped_column(
        Id, ForeignKey("user_subject.user_subject_id", onupdate="CASCADE", ondelete="CASCADE"))
    status_id: Mapped[int] = mapped_column(
        TinyId, ForeignKey("task_status.status_id", onupdate="CASCADE", ondelete="RESTRICT"),
        server_default="1")
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[Optional[str]] = mapped_column(Text)
    due_date: Mapped[Optional[date]] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    user_subject: Mapped[UserSubject] = relationship(lazy="joined", innerjoin=True)
    status: Mapped[TaskStatus] = relationship(lazy="joined", innerjoin=True)

    __table_args__ = (
        CheckConstraint("LENGTH(TRIM(title)) > 0", name="ck_task_title"),
        CheckConstraint("due_date IS NULL OR due_date >= DATE(created_at)",
                        name="ck_task_due_date"),
        CheckConstraint("completed_at IS NULL OR completed_at >= created_at",
                        name="ck_task_completed"),
        Index("idx_task_status_due", "status_id", "due_date"),
        MYSQL,
    )


class Feedback(Base):
    __tablename__ = "feedback"
    feedback_id: Mapped[int] = mapped_column(Id, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Id, ForeignKey("app_user.user_id", onupdate="CASCADE", ondelete="CASCADE"))
    rating: Mapped[int] = mapped_column(TinyId)
    comment_text: Mapped[Optional[str]] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_feedback_rating"),
        MYSQL,
    )


class ActivityLog(Base):
    __tablename__ = "activity_log"
    event_id: Mapped[int] = mapped_column(BigId, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Id, ForeignKey("app_user.user_id", onupdate="CASCADE", ondelete="CASCADE"))
    event_type: Mapped[str] = mapped_column(String(20))
    event_time: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('start', 'subject_added', 'task_created', "
            "'status_changed', 'task_deleted')", name="ck_activity_type"),
        Index("idx_activity_user_time", "user_id", "event_time"),
        Index("idx_activity_type_time", "event_type", "event_time"),
        MYSQL,
    )


class Reminder(Base):
    """Состояние напоминания (сущность «Напоминание» из ЛР №3)."""
    __tablename__ = "reminder"
    reminder_id: Mapped[int] = mapped_column(Id, primary_key=True)
    task_id: Mapped[int] = mapped_column(
        Id, ForeignKey("task.task_id", onupdate="CASCADE", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    __table_args__ = (
        UniqueConstraint("task_id", name="uq_reminder_task"),
        CheckConstraint("status IN ('pending', 'sent', 'failed')", name="ck_reminder_status"),
        MYSQL,
    )
