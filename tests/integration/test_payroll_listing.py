from datetime import UTC, datetime

import pytest

from app.features.payroll.payroll_models import PayrollClosure
from app.features.payroll.payroll_service import payroll_service
from app.features.users.user_models import User
from app.shared.enums import UserRole

pytestmark = pytest.mark.asyncio


async def test_list_periods_names_who_closed_and_reopened(pg_session_factory):
    async with pg_session_factory() as session:
        closer, reopener = (
            User(username=name, name=name, role=UserRole.MAINTAINER, password_hash="x") for name in ("ana", "bia")
        )
        session.add_all([closer, reopener])
        await session.flush()
        session.add_all([
            PayrollClosure(month=1, year=2025, closed_by_user_id=closer.id, deleted_by=reopener.id,
                           deleted_at=datetime.now(UTC), reopen_observation="Correção"),
            PayrollClosure(month=1, year=2025, closed_by_user_id=reopener.id),
        ])
        await session.commit()

    # Sessão nova: nenhum dos dois usuários está carregado, como na consulta feita por uma terceira pessoa.
    async with pg_session_factory() as session:
        january = (await payroll_service.list_periods(session, 2025))[-1]

    assert january["closed_by_name"] == "bia"
    assert sorted((item["action"], item["user_name"]) for item in january["history"]) == [
        ("Fechamento", "ana"), ("Fechamento", "bia"), ("Reabertura", "bia"),
    ]
