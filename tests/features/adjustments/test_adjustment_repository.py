from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest
from app.features.adjustments.adjustment_repository import AsyncAdjustmentRepository
from app.features.adjustments.adjustment_schemas import AdjustmentRequestCreate
from app.shared.enums import AdjustmentStatus, AdjustmentType


async def test_adjustment_repository_all_methods(async_db_session, async_normal_user):
    repo = AsyncAdjustmentRepository()

    obj_in = AdjustmentRequestCreate(
        adjustment_type=AdjustmentType.WAIVER,
        target_date=date(2026, 8, 1),
        amount_hours=2.0,
        reason_text="Doctor appointment",
    )
    created = await repo.create(async_db_session, user_id=async_normal_user.id, obj_in=obj_in)
    assert created.id is not None

    fetched = await repo.get(async_db_session, created.id)
    assert fetched is not None

    user_all = await repo.get_all_by_user(
        async_db_session,
        user_id=async_normal_user.id,
        month=8,
        year=2026,
        status="PENDING",
        order_by="target_date",
        order_direction="asc",
    )
    assert len(user_all) >= 1

    user_all_not_pending = await repo.get_all_by_user(
        async_db_session,
        user_id=async_normal_user.id,
        status="NOT_PENDING",
    )
    assert isinstance(user_all_not_pending, list)

    user_all_year = await repo.get_all_by_user(
        async_db_session,
        user_id=async_normal_user.id,
        year=2026,
    )
    assert len(user_all_year) >= 1

    all_reqs = await repo.get_all(
        async_db_session,
        month=8,
        year=2026,
        status="PENDING",
        order_by="target_date",
        order_direction="asc",
    )
    assert len(all_reqs) >= 1

    all_reqs_year = await repo.get_all(
        async_db_session,
        year=2026,
        status="NOT_PENDING",
    )
    assert isinstance(all_reqs_year, list)

    pending_count = await repo.count_pending(async_db_session, from_date=date(2026, 1, 1))
    assert pending_count >= 1

    updated = await repo.update_status(async_db_session, created, AdjustmentStatus.APPROVED, manager_id=async_normal_user.id,
                                 comment="Approved")
    assert updated.status == AdjustmentStatus.APPROVED

    waivers = await repo.get_waivers_by_user_and_date(async_db_session, async_normal_user.id, date(2026, 8, 1))
    assert len(waivers) >= 1

    att = await repo.create_attachment(async_db_session, created.id, "/tmp/test.pdf", "pdf")
    assert att.id is not None

    await repo.soft_delete(async_db_session, created.id, async_normal_user.id)
    assert (await repo.get(async_db_session, created.id)) is None

    await repo.delete(async_db_session, created.id)


@pytest.mark.asyncio
async def test_async_adjustment_repository(async_db_mock):
    repo = AsyncAdjustmentRepository()
    obj_in = AdjustmentRequestCreate(
        adjustment_type=AdjustmentType.WAIVER,
        target_date=date(2026, 8, 1),
        amount_hours=2.0,
        reason_text="Doctor appointment",
    )
    mock_scalars = MagicMock()
    class DummyAdjustment:
        user_id = 1
        id = 1
    dummy = DummyAdjustment()
    mock_scalars.first.return_value = dummy
    mock_scalars.all.return_value = [dummy]
    async_db_mock.scalars.return_value = mock_scalars

    created = await repo.create(async_db_mock, user_id=1, obj_in=obj_in)
    assert created.user_id == 1

    mock_scalars.first.return_value = created
    mock_scalars.all.return_value = [created]
    async_db_mock.scalar.return_value = 1

    assert await repo.get(async_db_mock, 1) == created
    assert len(await repo.get_all_by_user(async_db_mock, 1, month=8, year=2026, status="PENDING")) == 1
    assert len(await repo.get_all_by_user(async_db_mock, 1, year=2026, status="NOT_PENDING")) == 1
    assert len(await repo.get_all(async_db_mock, month=8, year=2026, status="NOT_PENDING")) == 1
    assert len(await repo.get_all(async_db_mock, year=2026, status="APPROVED")) == 1
    assert await repo.count_pending(async_db_mock, from_date=date(2026, 1, 1)) == 1
    assert len(await repo.get_waivers_by_user_and_date(async_db_mock, 1, date(2026, 8, 1))) == 1

    updated = await repo.update_status(async_db_mock, created, AdjustmentStatus.APPROVED, 1, "Approved")
    assert updated.status == AdjustmentStatus.APPROVED

    att = await repo.create_attachment(async_db_mock, 1, "/tmp/test.pdf", "pdf")
    assert att.file_path == "/tmp/test.pdf"

    await repo.soft_delete(async_db_mock, 1, 1)
    await repo.delete(async_db_mock, 1)


async def test_delete_removes_related_attachments(mocker, async_db_mock):
    repo = AsyncAdjustmentRepository()
    adjustment = MagicMock()
    mocker.patch.object(repo, "get", new_callable=AsyncMock, return_value=adjustment)

    await repo.delete(async_db_mock, 41)

    async_db_mock.execute.assert_awaited_once()
    async_db_mock.delete.assert_awaited_once_with(adjustment)
    async_db_mock.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_async_delete_returns_when_adjustment_does_not_exist(mocker, async_db_mock):
    repo = AsyncAdjustmentRepository()
    mocker.patch.object(repo, "get", new_callable=AsyncMock, return_value=None)

    await repo.delete(async_db_mock, 41)

    async_db_mock.execute.assert_not_awaited()
    async_db_mock.delete.assert_not_awaited()
    async_db_mock.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_lock_waivers_postgresql_branch(async_db_mock):
    repo = AsyncAdjustmentRepository()
    bind = MagicMock()
    bind.dialect.name = "postgresql"
    async_db_mock.get_bind = MagicMock(return_value=bind)

    await repo.lock_waivers(async_db_mock, 10, date(2026, 8, 1))
    async_db_mock.execute.assert_awaited_once()
