import runpy
from unittest.mock import MagicMock, patch

from sqlalchemy.exc import SQLAlchemyError

import pytest
from app.database import models as _models
from app.features.users.user_models import User
from app.initial_data import init_db, main
from app.shared.enums import UserRole


def test_init_db_creates_user(db_session):
    with patch("app.features.users.user_repository.async_user_repository.get_by_username", return_value=None):
        with patch("app.initial_data.get_password_hash", return_value="hashed"):
            init_db(db_session)


def test_init_db_requires_credentials_for_initial_maintainer(monkeypatch, db_session):
    monkeypatch.setattr("app.initial_data.settings.FIRST_SUPERUSER", "")
    monkeypatch.setattr("app.initial_data.settings.FIRST_SUPERUSER_PASSWORD", "")
    with pytest.raises(ValueError, match="FIRST_SUPERUSER"):
        init_db(db_session)


def test_init_db_skips_empty_credentials_when_maintainer_exists(monkeypatch, db_session):
    monkeypatch.setattr("app.initial_data.settings.FIRST_SUPERUSER", "")
    monkeypatch.setattr("app.initial_data.settings.FIRST_SUPERUSER_PASSWORD", "")
    db_session.add(User(username="root", name="Root", password_hash="x", role=UserRole.MAINTAINER, is_active=True))
    db_session.commit()
    init_db(db_session)
    assert db_session.query(User).count() == 1


@pytest.mark.parametrize("username,password", [("admin", ""), ("", "password")])
def test_init_db_requires_both_credentials(monkeypatch, db_session, username, password):
    monkeypatch.setattr("app.initial_data.settings.FIRST_SUPERUSER", username)
    monkeypatch.setattr("app.initial_data.settings.FIRST_SUPERUSER_PASSWORD", password)
    with pytest.raises(ValueError, match="devem ser informados juntos"):
        init_db(db_session)


def test_init_db_user_exists(db_session):
    fake_user = MagicMock()
    with patch("app.features.users.user_repository.async_user_repository.get_by_username", return_value=fake_user):
        init_db(db_session)


def test_main_success():
    mock_db = MagicMock()
    with patch("app.initial_data.get_db_session") as mock_get_db:
        mock_get_db.return_value.__enter__.return_value = mock_db
        with patch("app.initial_data.init_db") as mock_init:
            main()
            mock_init.assert_called_once_with(mock_db)


def test_main_sqlalchemy_error():
    with patch("app.initial_data.get_db_session") as mock_get_db:
        mock_get_db.return_value.__enter__.side_effect = SQLAlchemyError("DB error")
        with pytest.raises(SQLAlchemyError):
            main()


import sys


def test_initial_data_module_main():
    mock_db = MagicMock()
    with patch("app.database.session.get_db_session") as mock_get_db, \
            patch("app.features.users.user_repository.async_user_repository.get_by_username", return_value=MagicMock()):
        mock_get_db.return_value.__enter__.return_value = mock_db
        with patch.dict(sys.modules):
            sys.modules.pop("app.initial_data", None)
            runpy.run_module("app.initial_data", run_name="__main__", alter_sys=True)
