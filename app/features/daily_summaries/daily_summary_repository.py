from dataclasses import asdict
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.dialects.postgresql import insert

from app.features.daily_summaries.daily_summary_models import DailySummary
from app.features.daily_summaries.daily_summary_schemas import DaySummaryValues


class DailySummaryRepository:
    @staticmethod
    def _upsert_statement(user_id: int, target_date: date, values: DaySummaryValues):
        table = DailySummary.__table__
        update_values = asdict(values)
        update_values["updated_at"] = datetime.now(UTC)
        return (
            insert(table)
            .values(user_id=user_id, apuration_date=target_date, **update_values)
            .on_conflict_do_update(
                constraint="uq_daily_summaries_user_date", set_=update_values,
            )
        )

    def upsert_sync(self, session: Any, user_id: int, target_date: date, values: DaySummaryValues) -> None:
        session.execute(self._upsert_statement(user_id, target_date, values))


daily_summary_repository = DailySummaryRepository()
