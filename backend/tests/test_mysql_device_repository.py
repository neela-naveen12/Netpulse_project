from datetime import datetime, timezone
from uuid import UUID
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Alert, Device
from app.models import AlertResponse, DeviceCreate, DeviceStatus
from app.repositories.mysql_device_repository import MySqlDeviceRepository
from app.services.device_service import DeviceAlreadyExistsError

DEVICE_ID = UUID("11111111-1111-1111-1111-111111111111")


def _device_record() -> Device:
    return Device(
        device_id=str(DEVICE_ID),
        name="Router",
        device_type="router",
        ip_address="192.168.1.1",
        status="online",
    )


def test_mysql_repository_returns_domain_objects_and_commits_writes() -> None:
    session = MagicMock(spec=Session)
    repository = MySqlDeviceRepository(session)

    created = repository.add_device(
        DeviceCreate(
            name="Router",
            device_type="router",
            ip_address="192.168.1.1",
        )
    )
    assert created.name == "Router"
    assert isinstance(created.device_id, UUID)
    session.add.assert_called_once()
    session.flush.assert_called_once()
    session.commit.assert_called_once()

    row = _device_record()
    session.scalar.return_value = row
    retrieved = repository.get_device(DEVICE_ID)
    assert retrieved is not None
    assert retrieved.device_id == DEVICE_ID
    assert retrieved is not row

    updated = repository.update_status(DEVICE_ID, DeviceStatus.OFFLINE)
    assert updated is not None
    assert updated.status == DeviceStatus.OFFLINE
    assert row.status == "offline"
    assert session.commit.call_count == 2

    session.scalars.return_value.all.return_value = [row]
    assert repository.list_devices()[0].status == DeviceStatus.OFFLINE

    alert = AlertResponse(
        device_id=DEVICE_ID,
        message="Router offline",
        timestamp=datetime.now(timezone.utc),
    )
    saved = repository.save_alert(alert)
    assert saved == alert
    session.add.assert_called()

    alert_row = Alert(
        device_id=str(DEVICE_ID),
        message="Router offline",
        timestamp=alert.timestamp,
    )
    session.scalars.return_value.all.return_value = [alert_row]
    assert repository.list_alerts() == [alert]

    deleted = repository.delete_device(DEVICE_ID)
    assert deleted is not None
    assert deleted.device_id == DEVICE_ID
    session.delete.assert_called_once_with(row)


def test_mysql_repository_translates_duplicate_integrity_error() -> None:
    session = MagicMock(spec=Session)
    session.flush.side_effect = IntegrityError(
        "INSERT INTO devices",
        {},
        Exception(1062, "Duplicate entry for key ix_devices_device_id"),
    )
    repository = MySqlDeviceRepository(session)
    payload = DeviceCreate(
        name="Router",
        device_type="router",
        ip_address="192.168.1.1",
    )
    expected_id = UUID("00000000-0000-0000-0000-000000000001")
    from unittest.mock import patch

    with patch("app.repositories.mysql_device_repository.uuid4", return_value=expected_id):
        with pytest.raises(DeviceAlreadyExistsError):
            repository.add_device(payload)

    session.rollback.assert_called_once()
    session.commit.assert_not_called()


def test_mysql_repository_rolls_back_nonduplicate_write_errors() -> None:
    session = MagicMock(spec=Session)
    session.commit.side_effect = RuntimeError("write failed")
    repository = MySqlDeviceRepository(session)

    with pytest.raises(RuntimeError, match="write failed"):
        repository.add_device(
            DeviceCreate(
                name="Router",
                device_type="router",
                ip_address="192.168.1.1",
            )
        )

    session.rollback.assert_called_once()
