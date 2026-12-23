from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.repository import AsyncBaseRepository
from app.features.printers.printer_models import Printer
from app.features.printers.printer_schemas import PrinterCreate, PrinterUpdate


class AsyncPrinterRepository(AsyncBaseRepository[Printer, PrinterCreate, PrinterUpdate]):
    def __init__(self):
        super().__init__(Printer)

    async def get_by_id(self, db: AsyncSession, printer_id: int) -> Printer | None:
        return await super().get(db, printer_id)

    async def get_all(self, db: AsyncSession, skip: int = 0, limit: int = 100) -> list[Printer]:
        stmt = select(Printer).offset(skip).limit(limit)
        result = await db.scalars(stmt)
        return list(result.all())

    async def delete(self, db: AsyncSession, printer_id: int) -> bool:
        obj = await super().remove(db, id=printer_id)
        return obj is not None


async_printer_repository = AsyncPrinterRepository()
