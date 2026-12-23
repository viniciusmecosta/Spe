from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.repository import AsyncBaseRepository
from app.features.companies.company_models import Company
from app.features.companies.company_schemas import CompanyCreate, CompanyUpdate


class AsyncCompanyRepository(AsyncBaseRepository[Company, CompanyCreate, CompanyUpdate]):
    def __init__(self):
        super().__init__(Company)

    async def get_current(self, db: AsyncSession) -> Company | None:
        stmt = select(Company)
        result = await db.scalars(stmt)
        return result.first()


async_company_repository = AsyncCompanyRepository()
