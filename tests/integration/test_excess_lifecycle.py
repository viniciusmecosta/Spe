from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select, update
from test_api_workflows import api

from app.features.adjustments.adjustment_models import AdjustmentRequest
from app.features.daily_summaries.daily_summary_models import DailySummary
from app.features.daily_summaries.daily_summary_service import daily_summary_service
from app.features.system.system_models import AuditLog
from app.shared.daily_excess_service import daily_excess_service
from app.shared.enums import AdjustmentType

__all__ = ["api"]
pytestmark = pytest.mark.asyncio


async def _seed_excess_scenario(api):
    user_id = await api.create_employee()
    await api.request("POST", "/schedules/bulk", json={
        "valid_from": "2026-09-01", "valid_until": "2026-09-30", "users": [{
            "user_id": user_id, "schedules": [{"day_of_week": 1, "daily_minutes": 480,
              "entry_1": "08:00", "exit_1": "12:00", "entry_2": "13:00", "exit_2": "17:00",
              "is_daily_excess_enabled": True}],
        }],
    })
    await api.add_punch(user_id, "ENTRY", "08:00")
    await api.add_punch(user_id, "EXIT", "17:00")
    adjustments = await api.json("GET", "/adjustments", params={"scope": "team", "month": 9, "year": 2026})
    excess = next(item for item in adjustments if item["adjustment_type"] == "DAILY_EXCESS")
    return user_id, excess


async def test_excess_approval_transitions_update_summary_and_audit(api, pg_session_factory):
    user_id, excess = await _seed_excess_scenario(api)
    excess_id = excess["id"]

    async def verify(accounted, authorized):
        async with pg_session_factory() as session:
            row = await session.scalar(select(DailySummary).where(
                DailySummary.user_id == user_id, DailySummary.apuration_date == date(2026, 9, 29),
            ))
            assert row.worked_minutes == 540
            assert row.excess_minutes == 60
            assert row.accounted_minutes == accounted
            assert row.authorized_excess_minutes == authorized

    await verify(480, 0)
    response = await api.request("PUT", f"/adjustments/{excess_id}/review", json={"status": "APPROVED", "approved_amount_minutes": 30})
    assert response.json()["approved_amount_minutes"] == 30
    await verify(510, 30)
    async with pg_session_factory() as session:
        before = await session.scalar(select(AdjustmentRequest).where(AdjustmentRequest.id == excess_id))
        prior_status = before.status
        prior_hours = before.approved_amount_hours
        prior_reviewed_at = before.reviewed_at
        audits_before = len(list(await session.scalars(select(AuditLog).where(
            AuditLog.entity_id == excess_id, AuditLog.action == "APPROVE_ADJUSTMENT",
        ))))
    response = await api.request("PUT", f"/adjustments/{excess_id}/review", 400,
                                 json={"status": "APPROVED", "approved_amount_hours": 2})
    assert "excedente" in response.json()["detail"].lower()
    await api.request("PUT", f"/adjustments/{excess_id}/review", 400,
                      json={"status": "APPROVED", "approved_amount_hours": 61 / 60})
    await verify(510, 30)
    async with pg_session_factory() as session:
        after = await session.scalar(select(AdjustmentRequest).where(AdjustmentRequest.id == excess_id))
        assert after.status == prior_status
        assert after.approved_amount_hours == prior_hours
        assert after.reviewed_at == prior_reviewed_at
        audits_after = len(list(await session.scalars(select(AuditLog).where(
            AuditLog.entity_id == excess_id, AuditLog.action == "APPROVE_ADJUSTMENT",
        ))))
        assert audits_after == audits_before
    await api.request("PUT", f"/adjustments/{excess_id}/review", json={"status": "APPROVED", "approved_amount_hours": 1})
    await verify(540, 60)
    await api.request("PUT", f"/adjustments/{excess_id}/review", json={"status": "APPROVED", "approved_amount_hours": 0.5})
    await api.request("PUT", f"/adjustments/{excess_id}/review", json={"status": "APPROVED", "approved_amount_hours": 0.75})
    await verify(525, 45)
    async with pg_session_factory() as session:
        audit = await session.scalar(select(AuditLog).where(
            AuditLog.action == "APPROVE_ADJUSTMENT", AuditLog.entity_id == excess_id,
        ).order_by(AuditLog.id.desc()))
        assert audit.old_data["approved_amount_minutes"] == 30
        assert audit.new_data["approved_amount_minutes"] == 45
    await api.request("PUT", f"/adjustments/{excess_id}/review", json={"status": "REJECTED", "comment": "Revisão sintética"})
    await verify(480, 0)
    await api.request("PUT", f"/adjustments/admin/{excess_id}/revert-status",
                      json={"status": "PENDING", "comment": "Revisão sintética"})
    await verify(480, 0)
    await api.request("PUT", f"/adjustments/{excess_id}/review", json={"status": "APPROVED", "approved_amount_hours": 0})
    await verify(480, 0)
    await api.request("PUT", f"/adjustments/{excess_id}/review", json={"status": "APPROVED", })
    await verify(540, 60)


@pytest.mark.parametrize("review", ["pending", "approved", "rejected"])
async def test_holiday_removes_excess_and_deletion_restores_it(api, pg_session_factory, review):
    user_id, excess = await _seed_excess_scenario(api)
    if review == "approved":
        await api.request("PUT", f"/adjustments/{excess['id']}/review", json={"status": "APPROVED", "approved_amount_hours": 0.5})
    elif review == "rejected":
        await api.request("PUT", f"/adjustments/{excess['id']}/review", json={"status": "REJECTED", "comment": "Revisão sintética"})
    holiday = await api.json("POST", "/holidays/", 201, json={"date": "2026-09-29", "name": "Feriado sintético"})
    async with pg_session_factory() as session:
        pending = await session.scalar(select(AdjustmentRequest).where(
            AdjustmentRequest.user_id == user_id, AdjustmentRequest.target_date == date(2026, 9, 29),
            AdjustmentRequest.adjustment_type == AdjustmentType.DAILY_EXCESS,
            AdjustmentRequest.deleted_at.is_(None),
        ))
        row = await session.scalar(select(DailySummary).where(
            DailySummary.user_id == user_id, DailySummary.apuration_date == date(2026, 9, 29),
        ))
        assert (row.worked_minutes, row.accounted_minutes, row.expected_minutes, row.excess_minutes) == (540, 540, 0, 0)
        assert pending is None
        if review != "pending":
            invalidation = await session.scalar(select(AuditLog).where(
                AuditLog.action == "INVALIDATE_DAILY_EXCESS", AuditLog.entity_id == excess["id"],
            ))
            assert invalidation.old_data["status"] == review.upper()
        await session.run_sync(daily_excess_service.evaluate_user_day_sync, user_id, date(2026, 9, 29))
        await session.commit()
        pending = await session.scalar(select(AdjustmentRequest).where(
            AdjustmentRequest.user_id == user_id, AdjustmentRequest.target_date == date(2026, 9, 29),
            AdjustmentRequest.adjustment_type == AdjustmentType.DAILY_EXCESS,
            AdjustmentRequest.deleted_at.is_(None),
        ))
        assert pending is None
    await api.request("DELETE", f"/holidays/{holiday['id']}")
    async with pg_session_factory() as session:
        pending = await session.scalar(select(AdjustmentRequest).where(
            AdjustmentRequest.user_id == user_id, AdjustmentRequest.target_date == date(2026, 9, 29),
            AdjustmentRequest.adjustment_type == AdjustmentType.DAILY_EXCESS,
            AdjustmentRequest.deleted_at.is_(None),
        ))
        row = await session.scalar(select(DailySummary).where(
            DailySummary.user_id == user_id, DailySummary.apuration_date == date(2026, 9, 29),
        ))
        assert (row.worked_minutes, row.accounted_minutes, row.expected_minutes, row.excess_minutes) == (540, 480, 480, 60)
        assert pending is not None


@pytest.mark.parametrize(("review", "authorized"), [
    ({"status": "APPROVED"}, 60),
    ({"status": "APPROVED", "approved_amount_minutes": 30}, 30),
    ({"status": "REJECTED", "comment": "Revisão sintética"}, 0),
])
@pytest.mark.parametrize("trigger", ["punch", "schedule"])
async def test_invalidated_excess_audit_identifies_employee_day_and_minutes(
    api, pg_session_factory, review, authorized, trigger,
):
    user_id, excess = await _seed_excess_scenario(api)
    await api.request("PUT", f"/adjustments/{excess['id']}/review", json=review)
    if trigger == "punch":
        await api.add_punch(user_id, "ENTRY", "18:00")
        await api.add_punch(user_id, "EXIT", "18:30")
        reason = "Excedente do dia recalculado"
    else:
        await api.request("PUT", "/schedules/bulk/2026-09-01/2026-09-30", json={
            "valid_from": "2026-09-01", "valid_until": "2026-09-30", "users": [{
                "user_id": user_id, "schedules": [{"day_of_week": 1, "daily_minutes": 450,
                  "entry_1": "08:00", "exit_1": "12:00", "entry_2": "13:00", "exit_2": "16:30",
                  "is_daily_excess_enabled": True}],
            }],
        })
        reason = "SCHEDULE_CHANGED"
    employee = await api.json("GET", f"/users/{user_id}")
    logs = await api.json("GET", "/audit/", params={"action": "INVALIDATE_DAILY_EXCESS"})
    log = next(item for item in logs if item["entity_id"] == excess["id"])
    assert log["old_data"] == {
        "user_id": user_id,
        "target_user_name": employee["name"],
        "target_date": "2026-09-29",
        "status": review["status"],
        "excess_minutes": 60,
        "authorized_excess_minutes": authorized,
    }
    assert log["new_data"] == {"reason": reason, "recalculated_minutes": 90}
    async with pg_session_factory() as session:
        stored = await session.scalar(select(AuditLog).where(AuditLog.id == log["id"]))
        assert "target_user_name" not in stored.old_data
    async with pg_session_factory() as session:
        pending = await session.scalar(select(AdjustmentRequest).where(
            AdjustmentRequest.user_id == user_id, AdjustmentRequest.target_date == date(2026, 9, 29),
            AdjustmentRequest.adjustment_type == AdjustmentType.DAILY_EXCESS,
            AdjustmentRequest.deleted_at.is_(None),
        ))
        assert (pending.status.value, pending.amount_minutes) == ("PENDING", 90)


async def _invalidations(api):
    return await api.json("GET", "/audit/", params={"action": "INVALIDATE_DAILY_EXCESS", "order_by": "asc"})


@pytest.mark.parametrize("review", ["APPROVED", "REJECTED"])
@pytest.mark.parametrize("trigger", ["holiday", "delete_punch", "edit_punch"])
async def test_excess_that_disappears_or_shrinks_is_audited_once(api, review, trigger):
    user_id, excess = await _seed_excess_scenario(api)
    records = await api.json("GET", "/time-records", params={"user_id": user_id})
    exit_id = next(item["id"] for item in records if item["record_type"] == "EXIT")
    await api.request("PUT", f"/adjustments/{excess['id']}/review",
                      json={"status": review, "comment": "Revisão sintética"})
    if trigger == "holiday":
        await api.json("POST", "/holidays/", 201, json={"date": "2026-09-29", "name": "Feriado sintético"})
    elif trigger == "delete_punch":
        await api.request("DELETE", f"/time-records/{exit_id}", params={"justification": "Exclusao sintetica"})
    else:
        await api.request("PATCH", f"/time-records/{exit_id}", json={
            "record_datetime": "2026-09-29T16:40:00-03:00", "edit_justification": "Edicao sintetica",
        })
    logs = await _invalidations(api)
    assert [log["old_data"]["excess_minutes"] for log in logs] == [60]
    assert logs[0]["old_data"]["status"] == review
    assert logs[0]["old_data"]["authorized_excess_minutes"] == (60 if review == "APPROVED" else 0)
    assert logs[0]["new_data"] == {
        "reason": "Excedente do dia recalculado",
        "recalculated_minutes": 40 if trigger == "edit_punch" else 0,
    }


async def test_unchanged_or_pending_excess_is_not_audited(api):
    user_id, _ = await _seed_excess_scenario(api)
    await api.add_punch(user_id, "ENTRY", "18:00")
    await api.add_punch(user_id, "EXIT", "18:30")
    adjustments = await api.json("GET", "/adjustments", params={"scope": "team", "month": 9, "year": 2026})
    excess = next(item for item in adjustments if item["adjustment_type"] == "DAILY_EXCESS")
    assert excess["amount_minutes"] == 90
    await api.request("PUT", f"/adjustments/{excess['id']}/review", json={"status": "APPROVED"})
    for _ in range(2):
        await daily_summary_service.recalculate_day(user_id, date(2026, 9, 29))
    assert await _invalidations(api) == []


async def test_repeated_invalidations_and_renamed_employee(api, pg_session_factory):
    user_id, excess = await _seed_excess_scenario(api)
    async with pg_session_factory() as session:
        session.add(AuditLog(
            action="INVALIDATE_DAILY_EXCESS", entity="ADJUSTMENT_REQUESTS", entity_id=excess["id"],
            old_data={"status": "APPROVED", "amount_hours": 1.0, "approved_amount_hours": 1.0},
            new_data={"recalculated_minutes": 0},
        ))
        await session.commit()
    await api.request("PUT", f"/adjustments/{excess['id']}/review",
                      json={"status": "APPROVED", "approved_amount_minutes": 0})
    await api.add_punch(user_id, "ENTRY", "18:00")
    await api.add_punch(user_id, "EXIT", "18:30")
    adjustments = await api.json("GET", "/adjustments", params={"scope": "team", "month": 9, "year": 2026})
    second = next(item for item in adjustments if item["adjustment_type"] == "DAILY_EXCESS")
    await api.request("PUT", f"/adjustments/{second['id']}/review",
                      json={"status": "REJECTED", "comment": "Revisão sintética"})
    await api.add_punch(user_id, "ENTRY", "19:00")
    await api.add_punch(user_id, "EXIT", "19:10")
    await api.request("PUT", f"/users/{user_id}", json={"name": "Colaborador Renomeado"})
    legacy, first_log, second_log = await _invalidations(api)
    assert legacy["old_data"] == {"status": "APPROVED", "amount_hours": 1.0, "approved_amount_hours": 1.0}
    common = {"user_id": user_id, "target_user_name": "Colaborador Renomeado", "target_date": "2026-09-29"}
    assert first_log["old_data"] == {
        **common, "status": "APPROVED", "excess_minutes": 60, "authorized_excess_minutes": 0}
    assert first_log["new_data"]["recalculated_minutes"] == 90
    assert second_log["old_data"] == {
        **common, "status": "REJECTED", "excess_minutes": 90, "authorized_excess_minutes": 0}
    assert second_log["new_data"]["recalculated_minutes"] == 100


@pytest.mark.parametrize("order", ["asc", "desc"])
async def test_audit_pages_do_not_repeat_or_skip_logs_with_same_time(api, pg_session_factory, order):
    async with pg_session_factory() as session:
        moment = datetime(2026, 9, 29, 12, tzinfo=UTC)
        session.add_all([
            AuditLog(action="TIE", entity="SYSTEM", entity_id=number, timestamp=moment) for number in range(9)
        ])
        await session.commit()
        await session.execute(update(AuditLog).where(AuditLog.entity_id == 0).values(new_data={"moved": True}))
        await session.commit()
    ids = []
    for skip in range(0, 9, 2):
        page = await api.json("GET", "/audit/", params={"action": "TIE", "order_by": order, "skip": skip, "limit": 2})
        ids += [item["id"] for item in page]
    assert ids == sorted(ids, reverse=order == "desc")
    assert len(set(ids)) == 9
