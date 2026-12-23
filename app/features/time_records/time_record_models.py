from datetime import datetime
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import settings
from app.database.base import Base
from app.shared.enums import RecordType
from app.shared.hashid_service import hashid_service

if TYPE_CHECKING:
    from app.features.devices.device_models import UserBiometric
    from app.features.users.user_models import User


def get_local_time():
    return datetime.now(ZoneInfo(settings.TIMEZONE))


class TimeRecord(Base):
    __tablename__ = "time_records"
    __table_args__ = (
        Index('idx_tr_user_date', 'user_id', 'record_datetime'),
        Index('idx_tr_date_id', 'record_datetime', 'id'),
        Index('idx_tr_ignored', 'is_ignored'),
    )

    USERS_ID = "users.id"
    SET_NULL_ACTION = "SET NULL"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey(USERS_ID, ondelete="RESTRICT"), nullable=False)
    source_adjustment_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("adjustment_requests.id", ondelete="SET NULL"),
                                  nullable=True, unique=True)
    record_type: Mapped[RecordType] = mapped_column(Enum(RecordType), nullable=False)
    record_datetime: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String, nullable=True)
    device_name: Mapped[str | None] = mapped_column(String, nullable=True)
    biometric_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("user_biometrics.id", ondelete=SET_NULL_ACTION), nullable=True)

    edited_by: Mapped[int | None] = mapped_column(Integer, ForeignKey(USERS_ID, ondelete=SET_NULL_ACTION), nullable=True)
    edit_justification: Mapped[str | None] = mapped_column(String, nullable=True)

    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by: Mapped[int | None] = mapped_column(Integer, ForeignKey(USERS_ID, ondelete=SET_NULL_ACTION), nullable=True)
    is_ignored: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    original_record_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("time_records.id", name="fk_time_records_original_record_id",
                                                    ondelete=SET_NULL_ACTION, deferrable=True, initially="DEFERRED"),
                                nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=get_local_time, nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), onupdate=get_local_time, nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="time_records", foreign_keys=[user_id])
    editor: Mapped["User | None"] = relationship("User", foreign_keys=[edited_by])
    deleter: Mapped["User | None"] = relationship("User", foreign_keys=[deleted_by])
    biometric: Mapped["UserBiometric | None"] = relationship("UserBiometric", back_populates="time_records")
    original_record: Mapped["TimeRecord | None"] = relationship("TimeRecord", remote_side=[id], backref="edits")

    @property
    def editor_name(self) -> str | None:
        return self.editor.name if self.editor else None

    @property
    def short_id(self) -> str:
        return hashid_service.encode(self.id)
