from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import event, select

from app.features.adjustments.adjustment_models import AdjustmentRequest
from app.features.daily_summaries.daily_summary_exceptions import (
    DailySummaryUnavailableError,
)
from app.features.daily_summaries.daily_summary_models import DailySummary
from app.features.holidays.holiday_models import Holiday
from app.features.reports.dashboard_service import dashboard_service
from app.features.reports.excel_service import excel_service
from app.features.reports.report_exceptions import PendingAdjustmentsExistError
from app.features.reports.report_service import report_service
from app.features.time_records.time_record_models import TimeRecord
from app.features.time_records.time_record_repository import (
    async_time_record_repository,
)
from app.features.users.user_models import User, UserWorkScheduleConfig
from app.shared.enums import AdjustmentStatus, AdjustmentType, RecordType, UserRole

pytestmark = pytest.mark.asyncio
TZ = timezone(timedelta(hours=-3))
MONTH, YEAR = 9, 2026


async def seed(factory, count):
    """Funcionários com jornadas, saldos, abonos e ausências diferentes entre si."""
    async with factory() as session:
        manager = User(username="gestor", name="Gestor", role=UserRole.MAINTAINER, password_hash="x")
        users = [User(username=f"u{i}", name=f"Pessoa {i}", role=UserRole.EMPLOYEE, password_hash="x",
                      is_active=i % 5 != 4) for i in range(count)]
        session.add_all([manager, *users, Holiday(date=date(YEAR, MONTH, 7), name="Feriado")])
        await session.flush()
        for i, user in enumerate(users):
            session.add_all(UserWorkScheduleConfig(
                user_id=user.id, day_of_week=day, daily_minutes=480, is_daily_excess_enabled=i % 2 == 0,
                valid_from=date(YEAR, MONTH, 1), valid_until=date(YEAR, MONTH, 30)) for day in range(5))
        await session.commit()
        for i, user in enumerate(users):
            for day in range(1, 1 + i * 2):
                start = datetime(YEAR, MONTH, day, 8, i, tzinfo=TZ)
                session.add(TimeRecord(user_id=user.id, record_type=RecordType.ENTRY, record_datetime=start))
                if day % 4:
                    session.add(TimeRecord(user_id=user.id, record_type=RecordType.EXIT,
                                           record_datetime=start + timedelta(hours=7 + day % 3, minutes=i)))
            session.add(AdjustmentRequest(user_id=user.id, adjustment_type=AdjustmentType.WAIVER,
                                          target_date=date(YEAR, MONTH, 25), amount_minutes=60 + i,
                                          status=AdjustmentStatus.APPROVED if i % 3 else AdjustmentStatus.PENDING))
        await session.commit()
        return manager.id


async def count_queries(session, operation):
    statements = []
    engine = session.bind.sync_engine

    def record(connection, cursor, statement, *args):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        return await operation, len(statements)
    finally:
        event.remove(engine, "before_cursor_execute", record)


async def test_team_hours_match_individual_reports_with_constant_queries(pg_session_factory):
    manager_id = await seed(pg_session_factory, 8)
    async with pg_session_factory() as session:
        manager = await session.get(User, manager_id)
        team, queries = await count_queries(
            session, dashboard_service.get_team_worked_hours(session, MONTH, YEAR, manager))
    async with pg_session_factory() as session:
        manager = await session.get(User, manager_id)
        ids = (await session.scalars(select(User.id).where(User.role == UserRole.EMPLOYEE))).all()
        individual = {item: await report_service.get_advanced_user_report(session, item, MONTH, YEAR, manager)
                      for item in ids}
    minutes = {item: report.summary.total_accounted_minutes for item, report in individual.items()}
    assert len({value for value in minutes.values() if value}) > 3
    assert {item.user_id: round(item.total_hours * 60) for item in team.employees} == {
        item: value for item, value in minutes.items() if value}
    assert round(team.team_total_hours * 60) == sum(minutes.values())
    assert queries <= 10


async def test_excel_reports_match_individual_reports_with_constant_queries(pg_session_factory, monkeypatch):
    manager_id = await seed(pg_session_factory, 8)
    captured = []
    build = excel_service.workbook_builder.build
    monkeypatch.setattr(excel_service.workbook_builder, "build",
                        lambda month, year, reports, *args: captured.extend(reports) or build(month, year, reports, *args))
    async with pg_session_factory() as session:
        manager = await session.get(User, manager_id)
        _, queries = await count_queries(
            session, excel_service.generate_excel_report(session, MONTH, YEAR, None, manager))
    async with pg_session_factory() as session:
        manager = await session.get(User, manager_id)
        for user, report in captured:
            assert report == await report_service.get_advanced_user_report(session, user.id, MONTH, YEAR, manager)
    assert len(captured) > 3
    assert queries <= 10


async def test_team_hours_still_reject_a_missing_daily_summary(pg_session_factory):
    manager_id = await seed(pg_session_factory, 3)
    async with pg_session_factory() as session:
        summary = await session.scalar(select(DailySummary).where(DailySummary.worked_minutes > 0).limit(1))
        await session.delete(summary)
        await session.commit()
        manager = await session.get(User, manager_id)
        with pytest.raises(DailySummaryUnavailableError):
            await dashboard_service.get_team_worked_hours(session, MONTH, YEAR, manager)


async def test_last_punch_loads_a_single_record(pg_session_factory):
    await seed(pg_session_factory, 5)
    async with pg_session_factory() as session:
        user_id = await session.scalar(select(User.id).where(User.username == "u4"))
        expected = (await session.scalars(select(TimeRecord.id).where(TimeRecord.user_id == user_id)
                                          .order_by(TimeRecord.record_datetime.desc()))).first()
    async with pg_session_factory() as session:
        loaded = []

        def record(target, context):
            loaded.append(target.id)

        event.listen(TimeRecord, "load", record)
        try:
            last = await async_time_record_repository.get_last_by_user(session, user_id)
        finally:
            event.remove(TimeRecord, "load", record)
        assert (last.id, loaded) == (expected, [expected])


async def test_manager_export_is_blocked_only_by_visible_pending_adjustments(pg_session_factory):
    async with pg_session_factory() as session:
        manager = User(username="gestor", name="Gestor", role=UserRole.MANAGER, password_hash="x")
        session.add(manager)
        await session.flush()
        adjustment = AdjustmentRequest(user_id=manager.id, adjustment_type=AdjustmentType.WAIVER,
                                       target_date=date(YEAR, MONTH, 1), amount_minutes=60)
        session.add(adjustment)
        await session.commit()
        now = datetime(YEAR, MONTH + 1, 1)

        with pytest.raises(PendingAdjustmentsExistError):
            await report_service.validate_excel_export_permission(session, manager, MONTH, YEAR, now)

        adjustment.deleted_at = datetime(YEAR, MONTH, 2, tzinfo=TZ)
        await session.commit()
        await report_service.validate_excel_export_permission(session, manager, MONTH, YEAR, now)
