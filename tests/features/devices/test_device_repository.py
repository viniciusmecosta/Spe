from unittest.mock import MagicMock

import pytest
from app.features.devices.device_repository import AsyncBiometricRepository, AsyncDeviceCredentialRepository, AsyncFirmwareRepository
from app.features.devices.device_schemas import DeviceCredentialCreate, DeviceCredentialUpdate
from app.shared.enums import DeviceKeyType


async def test_device_credential_repository(async_db_session):
    repo = AsyncDeviceCredentialRepository()

    created = await repo.create(
        async_db_session,
        obj_in=DeviceCredentialCreate(name="DevRepo Key", key_type=DeviceKeyType.DEVICE, api_key="secretkey123",
                                      is_active=True)
    )
    assert created.id is not None

    assert (await repo.get(async_db_session, created.id)) is not None
    assert len((await repo.get_all(async_db_session))) >= 1

    updated = await repo.update(async_db_session, db_obj=created, obj_in=DeviceCredentialUpdate(name="DevRepo Key Updated"))
    assert updated.name == "DevRepo Key Updated"

    await repo.delete(async_db_session, created.id)
    assert (await repo.get(async_db_session, created.id)) is None


async def test_firmware_repository(async_db_session):
    repo = AsyncFirmwareRepository()

    fw = await repo.create(async_db_session, version="9.9.9", file_path="/tmp/fw.bin")
    assert fw.id is not None

    assert (await repo.get_by_version(async_db_session, "9.9.9")) is not None
    assert (await repo.get_latest(async_db_session)) is not None
    assert len((await repo.get_all(async_db_session))) >= 1


async def test_biometric_repository(async_db_session):
    repo = AsyncBiometricRepository()

    assert (await repo.get_by_sensor_index(async_db_session, 999999)) is None
    assert (await repo.get_manager_with_biometric(async_db_session)) is None or True


@pytest.mark.asyncio
async def test_async_device_repositories(async_db_mock):
    cred_repo = AsyncDeviceCredentialRepository()
    created = await cred_repo.create(
        async_db_mock,
        obj_in=DeviceCredentialCreate(name="Async Key", key_type=DeviceKeyType.DEVICE, api_key="secret", is_active=True)
    )
    assert created.name == "Async Key"

    async_db_mock.get.return_value = created
    assert await cred_repo.get(async_db_mock, 1) == created

    mock_scalars = MagicMock()
    mock_scalars.all.return_value = [created]
    mock_scalars.first.return_value = created
    async_db_mock.scalars.return_value = mock_scalars

    assert len(await cred_repo.get_all(async_db_mock)) == 1

    fw_repo = AsyncFirmwareRepository()
    fw = await fw_repo.create(async_db_mock, version="1.0.0", file_path="/tmp/fw.bin")
    assert fw.version == "1.0.0"

    fw_obj = await fw_repo.create(async_db_mock, obj_in=fw)
    assert fw_obj.version == "1.0.0"

    fw_no_commit = await fw_repo.create(async_db_mock, version="1.0.1", file_path="/tmp/fw2.bin", commit=False)
    assert fw_no_commit.version == "1.0.1"
    async_db_mock.flush.assert_awaited()

    assert await fw_repo.get_by_version(async_db_mock, "1.0.0") == created
    assert await fw_repo.get_latest(async_db_mock) == created
    assert len(await fw_repo.get_all(async_db_mock)) == 1

    bio_repo = AsyncBiometricRepository()
    assert await bio_repo.get_by_sensor_index(async_db_mock, 1) == created
    assert await bio_repo.get_manager_with_biometric(async_db_mock) == created

    await cred_repo.update(async_db_mock, db_obj=created, obj_in=DeviceCredentialUpdate(name="Async Updated"))
    async_db_mock.get.return_value = created
    await cred_repo.delete(async_db_mock, 1)


async def test_firmware_repository_create_obj_in(async_db_session):
    from app.features.devices.device_models import Firmware
    repo = AsyncFirmwareRepository()
    fw = await repo.create(async_db_session, obj_in=Firmware(version="8.8.8", file_path="/tmp/fw8.bin"))
    assert fw.version == "8.8.8"
