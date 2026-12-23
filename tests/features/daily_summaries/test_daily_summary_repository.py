from datetime import date
from unittest.mock import MagicMock

from sqlalchemy.orm import Session

from app.features.daily_summaries.daily_summary_repository import DailySummaryRepository
from app.features.daily_summaries.daily_summary_schemas import DaySummaryValues


def test_upsert_executes_in_the_given_session():
    session = MagicMock(spec=Session)
    DailySummaryRepository().upsert_sync(session, 3, date(2026, 10, 5), DaySummaryValues(480, 450, 480, 30, 0, 0, 0))
    session.execute.assert_called_once()
