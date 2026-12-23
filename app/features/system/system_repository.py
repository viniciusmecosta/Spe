from datetime import date, datetime, time
from typing import cast

from sqlalchemy import CursorResult, asc, desc, exists, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.repository import AsyncBaseRepository
from app.features.system.system_models import (
    AuditLog,
    RoutineLog,
    get_local_time,
    normalize_datetime,
)
from app.features.system.system_schemas import AuditLogCreate, RoutineLogCreate


def _build_audit_logs_stmt(
    action: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    order_by: str = "desc",
    skip: int = 0,
    limit: int = 100,
):
    stmt = select(AuditLog).options(selectinload(AuditLog.user))
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if start_date:
        dt_start = normalize_datetime(datetime.combine(start_date, time.min))
        stmt = stmt.where(AuditLog.timestamp >= dt_start)
    if end_date:
        dt_end = normalize_datetime(datetime.combine(end_date, time.max))
        stmt = stmt.where(AuditLog.timestamp <= dt_end)
    order_fn = asc if order_by.lower() == "asc" else desc
    return stmt.order_by(order_fn(AuditLog.timestamp), order_fn(AuditLog.id)).offset(skip).limit(limit)


def _build_routine_logs_stmt(
    routine_type: str | None = None,
    status: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    order_by: str = "desc",
    skip: int = 0,
    limit: int = 100,
):
    stmt = select(RoutineLog)
    if routine_type:
        stmt = stmt.where(RoutineLog.routine_type == routine_type)
    if status:
        stmt = stmt.where(RoutineLog.status == status)
    if start_date:
        start_dt = normalize_datetime(datetime.combine(start_date, time.min))
        stmt = stmt.where(RoutineLog.execution_time >= start_dt)
    if end_date:
        end_dt = normalize_datetime(datetime.combine(end_date, time.max))
        stmt = stmt.where(RoutineLog.execution_time <= end_dt)
    order_fn = asc if order_by == "asc" else desc
    return stmt.order_by(order_fn(RoutineLog.execution_time)).offset(skip).limit(limit)


class AsyncAuditRepository(AsyncBaseRepository[AuditLog, AuditLogCreate, AuditLogCreate]):
    def __init__(self):
        super().__init__(AuditLog)

    async def create(self, db: AsyncSession, obj_in: AuditLogCreate | None = None) -> AuditLog:
        return await super().create(db, obj_in=obj_in)

    async def get_logs(
        self,
        db: AsyncSession,
        action: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        order_by: str = "desc",
        skip: int = 0,
        limit: int = 100,
    ) -> list[AuditLog]:
        stmt = _build_audit_logs_stmt(action, start_date, end_date, order_by, skip, limit)
        result = await db.scalars(stmt)
        return list(result.all())


class AsyncRoutineLogRepository(AsyncBaseRepository[RoutineLog, RoutineLogCreate, RoutineLogCreate]):
    def __init__(self):
        super().__init__(RoutineLog)

    async def get_logs(
        self,
        db: AsyncSession,
        routine_type: str | None = None,
        status: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        order_by: str = "desc",
        skip: int = 0,
        limit: int = 100,
    ) -> list[RoutineLog]:
        stmt = _build_routine_logs_stmt(routine_type, status, start_date, end_date, order_by, skip, limit)
        result = await db.scalars(stmt)
        return list(result.all())

    async def has_routine_run_for_target_date(
            self,
            db: AsyncSession,
            routine_type: str,
            target_date: date,
            status: str | None = "SUCCESS",
    ) -> bool:
        stmt = select(exists().where(
            RoutineLog.routine_type == routine_type,
            RoutineLog.target_date == target_date,
            *([RoutineLog.status == status] if status else [])
        ))
        res = await db.scalar(stmt)
        return bool(res)

    async def has_hourly_routine_run(
            self,
            db: AsyncSession,
            routine_type: str,
            since_time: datetime,
            status: str | None = "SUCCESS",
    ) -> bool:
        stmt = select(exists().where(
            RoutineLog.routine_type == routine_type,
            RoutineLog.execution_time >= normalize_datetime(since_time),
            *([RoutineLog.status == status] if status else [])
        ))
        res = await db.scalar(stmt)
        return bool(res)

    async def get_last_successful_target_date(
            self,
            db: AsyncSession,
            routine_type: str,
    ) -> date | None:
        stmt = select(RoutineLog.target_date).where(
            RoutineLog.routine_type == routine_type,
            RoutineLog.status == "SUCCESS",
            RoutineLog.target_date.isnot(None),
        ).order_by(desc(RoutineLog.target_date)).limit(1)
        return await db.scalar(stmt)

    async def log_execution(
            self,
            db: AsyncSession,
            routine_type: str,
            status: str,
            target_date: date | None = None,
            execution_time: datetime | None = None,
            details: str | None = None,
    ) -> RoutineLog:
        now_local = normalize_datetime(execution_time) if execution_time else get_local_time()
        obj_in = RoutineLogCreate(
            routine_type=routine_type,
            status=status,
            target_date=target_date,
            execution_time=now_local,
            details=details,
        )
        return await self.create(db, obj_in=obj_in)

    async def delete_older_than(
            self,
            db: AsyncSession,
            cutoff_date: datetime,
    ) -> int:
        from sqlalchemy import delete
        stmt = delete(RoutineLog).where(RoutineLog.execution_time < normalize_datetime(cutoff_date))
        res = cast(CursorResult, await db.execute(stmt))
        await db.commit()
        return res.rowcount or 0


async_audit_repository = AsyncAuditRepository()
async_routine_log_repository = AsyncRoutineLogRepository()
