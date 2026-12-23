from datetime import datetime
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import settings
from app.database.base import Base
from app.shared.enums import DeviceKeyType

if TYPE_CHECKING:
    from app.features.time_records.time_record_models import TimeRecord
    from app.features.users.user_models import User


def get_local_time():
    return datetime.now(ZoneInfo(settings.TIMEZONE))


class DeviceCredential(Base):
    __tablename__ = "device_credentials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    key_type: Mapped[DeviceKeyType] = mapped_column(Enum(DeviceKeyType), nullable=False, default=DeviceKeyType.DEVICE)
    api_key_hash: Mapped[str] = mapped_column(String, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=get_local_time, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=get_local_time, onupdate=get_local_time, nullable=False)


class Firmware(Base):
    __tablename__ = "firmwares"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    version: Mapped[str] = mapped_column(String, nullable=False)
    file_path: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=get_local_time, nullable=False)


class UserBiometric(Base):
    __tablename__ = "user_biometrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    sensor_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    finger_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=get_local_time, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="biometrics")
    time_records: Mapped[list["TimeRecord"]] = relationship("TimeRecord", back_populates="biometric")
