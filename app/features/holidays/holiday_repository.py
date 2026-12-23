from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.repository import AsyncBaseRepository
from app.features.holidays.holiday_models import Holiday
from app.features.holidays.holiday_schemas import HolidayCreate


def _month_stmt(month: int, year: int):
    start_date = date(year, month, 1)
    end_date = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return select(Holiday).where(Holiday.date >= start_date, Holiday.date < end_date)


class AsyncHolidayRepository(AsyncBaseRepository[Holiday, HolidayCreate, HolidayCreate]):
    def __init__(self):
        super().__init__(Holiday)

    async def get_all(self, db: AsyncSession) -> list[Holiday]:
        stmt = select(Holiday).order_by(Holiday.date)
        result = await db.scalars(stmt)
        return list(result.all())

    async def get_by_date(self, db: AsyncSession, check_date: date) -> Holiday | None:
        stmt = select(Holiday).where(Holiday.date == check_date)
        result = await db.scalars(stmt)
        return result.first()

    async def get_by_id(self, db: AsyncSession, id: int) -> Holiday | None:
        return await super().get(db, id)

    async def get_by_month(self, db: AsyncSession, month: int, year: int) -> list[Holiday]:
        result = await db.scalars(_month_stmt(month, year))
        return list(result.all())

    async def delete(self, db: AsyncSession, id: int):
        await super().remove(db, id=id)


async_holiday_repository = AsyncHolidayRepository()
