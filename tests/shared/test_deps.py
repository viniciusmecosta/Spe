import jwt
import pytest
from fastapi import HTTPException
from unittest.mock import MagicMock, patch

from app.core.security import get_api_key_hash
from app.features.devices.device_models import DeviceCredential
from app.shared.deps import get_current_active_user, get_current_maintainer, get_current_manager, get_current_user, parse_optional_employee_ids, verify_device_api_key
from app.shared.enums import UserRole, DeviceKeyType


@pytest.mark.asyncio
async def test_get_current_user_invalid_jwt():
    db = MagicMock()
    with patch("jwt.decode", side_effect=jwt.PyJWTError("jwt error")):
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(db, "invalid_token")
        assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_get_current_user_no_sub():
    db = MagicMock()
    with patch("jwt.decode", return_value={}):
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(db, "valid_jwt_no_sub")
        assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_get_current_user_not_found(async_db_session):
    with patch("jwt.decode", return_value={"sub": "999999"}):
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(async_db_session, "valid_jwt_non_existent")
        assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_get_current_user_success(async_db_session, async_normal_user):
    with patch("jwt.decode", return_value={"sub": str(async_normal_user.id)}):
        user = await get_current_user(async_db_session, "token")
        assert user.id == async_normal_user.id


def test_get_current_active_user():
    user = MagicMock()
    user.is_active = False
    with pytest.raises(HTTPException) as exc_info:
        get_current_active_user(user)
    assert exc_info.value.status_code == 400

    active_user = MagicMock()
    active_user.is_active = True
    assert get_current_active_user(active_user) == active_user


def test_get_current_manager_forbidden():
    user = MagicMock()
    user.role = UserRole.EMPLOYEE
    with pytest.raises(HTTPException) as exc_info:
        get_current_manager(user)
    assert exc_info.value.status_code == 403


def test_get_current_manager_success():
    user = MagicMock()
    user.role = UserRole.MANAGER
    assert get_current_manager(user) == user


def test_get_current_maintainer_forbidden():
    user = MagicMock()
    user.role = UserRole.MANAGER
    with pytest.raises(HTTPException) as exc_info:
        get_current_maintainer(user)
    assert exc_info.value.status_code == 403


def test_get_current_maintainer_success():
    user = MagicMock()
    user.role = UserRole.MAINTAINER
    assert get_current_maintainer(user) == user


@pytest.mark.asyncio
async def test_verify_device_api_key_none(async_db_session):
    req = MagicMock()
    db = MagicMock()
    with pytest.raises(HTTPException) as exc_info:
        await verify_device_api_key(req, None, db)
    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_verify_device_api_key_invalid(async_db_session):
    req = MagicMock()
    with pytest.raises(HTTPException) as exc_info:
        await verify_device_api_key(req, "invalid_key", async_db_session)
    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_verify_device_api_key_success(async_db_session):
    req = MagicMock()
    raw_key = "valid_device_key_deps_test"
    hashed = get_api_key_hash(raw_key)
    cred = DeviceCredential(name="Relogio Dep", api_key_hash=hashed, key_type=DeviceKeyType.DEVICE, is_active=True)
    async_db_session.add(cred)
    await async_db_session.commit()

    device = await verify_device_api_key(req, raw_key, async_db_session)
    assert device.name == "Relogio Dep"
    assert req.state.device_name == "Relogio Dep"


@pytest.mark.asyncio
async def test_verify_device_api_key_with_custom_header(async_db_session):
    req = MagicMock()
    req.headers = {"X-Device-Name": "Catraca Principal Bloco B"}
    raw_key = "valid_device_key_custom_header_test"
    hashed = get_api_key_hash(raw_key)
    cred = DeviceCredential(name="Chave Geral", api_key_hash=hashed, key_type=DeviceKeyType.DEVICE, is_active=True)
    async_db_session.add(cred)
    await async_db_session.commit()

    device = await verify_device_api_key(req, raw_key, async_db_session)
    assert device.name == "Chave Geral"
    assert req.state.device_name == "Catraca Principal Bloco B"


@pytest.mark.asyncio
async def test_get_current_user_async_db_awaitable(async_normal_user):
    from unittest.mock import AsyncMock
    async_db = AsyncMock()
    mock_res = MagicMock()
    mock_res.first.return_value = async_normal_user
    async_db.scalars = AsyncMock(return_value=mock_res)
    with patch("jwt.decode", return_value={"sub": str(async_normal_user.id)}):
        u = await get_current_user(async_db, "token")
        assert u.id == async_normal_user.id


@pytest.mark.asyncio
async def test_verify_device_key():
    from unittest.mock import AsyncMock
    from app.features.devices.device_models import DeviceCredential
    dev = DeviceCredential(name="D1", api_key_hash="hash", key_type=DeviceKeyType.DEVICE, is_active=True)
    req = MagicMock()

    async_db = AsyncMock()
    mock_res = MagicMock()
    mock_res.first.return_value = dev
    async_db.scalars = AsyncMock(return_value=mock_res)
    with patch("app.shared.deps.get_api_key_hash", return_value="hash"):
        res = await verify_device_api_key(req, "key", async_db)
        assert res == dev


def test_parse_optional_employee_ids():
    assert parse_optional_employee_ids(None) is None
    assert parse_optional_employee_ids([]) is None
    assert parse_optional_employee_ids(["1", "2"]) == [1, 2]
    assert parse_optional_employee_ids(["1,2,3"]) == [1, 2, 3]
    assert parse_optional_employee_ids([" 1 , 2 "]) == [1, 2]
    assert parse_optional_employee_ids(["1,2", "2,3"]) == [1, 2, 3]
    assert parse_optional_employee_ids(["2147483647"]) == [2147483647]


@pytest.mark.parametrize('values', [[""], ["   "], ["abc", "def"], ["1", "", "2"], ["1,bad"], ["0"], ["-1"], ["1.5"], ["١"]])
def test_parse_optional_employee_ids_rejects_invalid_selection(values):
    with pytest.raises(HTTPException) as caught:
        parse_optional_employee_ids(values)
    assert caught.value.status_code == 422


@pytest.mark.asyncio
async def test_get_current_user_auth_version_mismatch(async_db_mock):
    db = async_db_mock
    user = MagicMock()
    user.auth_version = 2
    scalars_res = MagicMock()
    scalars_res.first.return_value = user
    db.scalars.return_value = scalars_res

    with patch("app.shared.deps.jwt.decode", return_value={"sub": "1", "ver": 1}):
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(db=db, token="tok")
        assert exc_info.value.status_code == 401
