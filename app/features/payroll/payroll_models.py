from datetime import datetime
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import settings
from app.database.base import Base

if TYPE_CHECKING:
    from app.features.users.user_models import User


def get_local_time():
    return datetime.now(ZoneInfo(settings.TIMEZONE))


class PayrollClosure(Base):
    __tablename__ = "payroll_closures"
    __table_args__ = (
        CheckConstraint("month BETWEEN 1 AND 12", name="payroll_closures_month_check"),
        CheckConstraint("year >= 2000", name="payroll_closures_year_check"),
        Index(
            "uq_payroll_closures_active_period", "year", "month", unique=True,
            postgresql_where=text("deleted_at IS NULL AND is_closed = TRUE"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    month: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    closed_by_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=get_local_time, nullable=False)
    report_path: Mapped[str | None] = mapped_column(String, nullable=True)

    closed_by: Mapped["User"] = relationship("User", foreign_keys=[closed_by_user_id])

    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reopen_observation: Mapped[str | None] = mapped_column(String, nullable=True)

    deleter: Mapped["User | None"] = relationship('User', foreign_keys=[deleted_by])
