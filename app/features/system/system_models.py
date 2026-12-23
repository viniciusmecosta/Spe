from datetime import date, datetime
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import settings
from app.database.base import Base

if TYPE_CHECKING:
    from app.features.users.user_models import User


def get_local_time():
    return datetime.now(ZoneInfo(settings.TIMEZONE))


def get_local_time_naive():
    tz = ZoneInfo(settings.TIMEZONE)
    return datetime.now(tz).replace(tzinfo=None)


def normalize_datetime(value: datetime) -> datetime:
    timezone = ZoneInfo(settings.TIMEZONE)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone)
    return value.astimezone(timezone)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index('idx_audit_user_action', 'user_id', 'action'),
        Index('idx_audit_entity_time', 'entity', 'entity_id', 'timestamp'),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String, nullable=False)
    entity: Mapped[str] = mapped_column(String, nullable=False)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    old_data: Mapped[dict[str, Any] | None] = mapped_column(JSON().with_variant(JSONB, "postgresql"), nullable=True)
    new_data: Mapped[dict[str, Any] | None] = mapped_column(JSON().with_variant(JSONB, "postgresql"), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=get_local_time, nullable=False)

    user: Mapped["User | None"] = relationship("User", foreign_keys=[user_id])


class RoutineLog(Base):
    __tablename__ = "routine_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    routine_type: Mapped[str] = mapped_column(String, index=True, nullable=False)
    execution_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=get_local_time, nullable=False)
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False)
    details: Mapped[str | None] = mapped_column(String, nullable=True)


class BackgroundJob(Base):
    __tablename__ = "background_jobs"
    __table_args__ = (Index('ix_background_jobs_claim', 'status', 'next_attempt_at'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    deduplication_key: Mapped[str | None] = mapped_column(String, unique=True, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default='PENDING')
    payload: Mapped[dict[str, Any]] = mapped_column(JSON().with_variant(JSONB, 'postgresql'), nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSON().with_variant(JSONB, 'postgresql'), nullable=False, default=dict)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=get_local_time)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_token: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=get_local_time)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=get_local_time)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
