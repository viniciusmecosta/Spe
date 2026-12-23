from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.features.printers.printer_models import Printer


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    cnpj: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    address: Mapped[str] = mapped_column(String, nullable=False)
    phone: Mapped[str | None] = mapped_column(String, nullable=True)
    logo_path: Mapped[str | None] = mapped_column(String, nullable=True)
    auto_print_receipt: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_printer_id: Mapped[int | None] = mapped_column(Integer,
                                ForeignKey("printers.id", use_alter=True, name="fk_companies_default_printer_id", ondelete="SET NULL", deferrable=True, initially="DEFERRED"),
                                nullable=True)

    printers: Mapped[list["Printer"]] = relationship("Printer", back_populates="company", foreign_keys="Printer.company_id")
    default_printer: Mapped["Printer | None"] = relationship("Printer", foreign_keys=[default_printer_id])
