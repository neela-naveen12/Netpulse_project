from datetime import datetime, timezone
from ipaddress import IPv4Address
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from pymongo.errors import DuplicateKeyError

from app.models import AlertResponse, DeviceResponse, DeviceStatus, DeviceType
from app.repositories.mongo_device_repository import MongoDeviceRepository
from app.services.errors import DeviceAlreadyExistsError

DEVICE_ID = UUID("11111111-1111-1111-1111-111111111111")


def _repository() -> tuple[MongoDeviceRepository, MagicMock, MagicMock]:
    db = MagicMock()
    devices = MagicMock()
    alerts = MagicMock()
    db.__getitem__.side_effect = {"devices": devices, "alerts": alerts}.__getitem__
    return MongoDeviceRepository(db), devices, alerts


def _device_document() -> dict[str, object]:
    return {
        "_id": object(),
        "device_id": str(DEVICE_ID),
        "name": "Router",
        "device_type": "router",
        "ip_address": "192.168.1.1",
        "status": "online",
    }


def test_mongo_repository_translates_duplicate_device_id() -> None:
    repository, devices, _ = _repository()
    devices.insert_one.side_effect = DuplicateKeyError("duplicate device_id")
    device = DeviceResponse(
        device_id=DEVICE_ID,
        name="Router",
        device_type=DeviceType.ROUTER,
        ip_address=IPv4Address("192.168.1.1"),
        status=DeviceStatus.ONLINE,
    )

    with pytest.raises(DeviceAlreadyExistsError, match=str(DEVICE_ID)):
        repository.add_device(device)


def test_mongo_repository_returns_models_without_internal_ids() -> None:
    repository, devices, alerts = _repository()
    device_document = _device_document()
    updated_document = {**device_document, "status": "offline"}
    alert_document = {
        "_id": object(),
        "device_id": str(DEVICE_ID),
        "message": "Router offline",
        "timestamp": datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc),
    }
    devices.find.return_value = [device_document]
    devices.find_one.return_value = device_document
    devices.find_one_and_update.return_value = updated_document
    devices.find_one_and_delete.return_value = device_document
    alerts.find.return_value = [alert_document]

    listed = repository.list_devices()
    retrieved = repository.get_device(DEVICE_ID)
    updated = repository.update_status(DEVICE_ID, DeviceStatus.OFFLINE)
    deleted = repository.delete_device(DEVICE_ID)
    listed_alerts = repository.list_alerts()

    assert listed[0].device_id == DEVICE_ID
    assert retrieved is not None and retrieved.model_dump().get("_id") is None
    assert updated is not None and updated.status == DeviceStatus.OFFLINE
    assert deleted is not None and deleted.device_id == DEVICE_ID
    assert listed_alerts == [
        AlertResponse(
            device_id=DEVICE_ID,
            message="Router offline",
            timestamp=alert_document["timestamp"],
        )
    ]
    assert listed_alerts[0].model_dump().get("_id") is None


def test_mongo_repository_saves_alert_and_device_documents() -> None:
    repository, devices, alerts = _repository()
    device = DeviceResponse(
        device_id=DEVICE_ID,
        name="Router",
        device_type=DeviceType.ROUTER,
        ip_address=IPv4Address("192.168.1.1"),
        status=DeviceStatus.ONLINE,
    )
    alert = AlertResponse(device_id=DEVICE_ID, message="Router offline")

    saved_device = repository.add_device(device)
    saved_alert = repository.save_alert(alert)

    assert saved_device == device
    assert "_id" not in devices.insert_one.call_args.args[0]
    assert saved_alert == alert
    assert "_id" not in alerts.insert_one.call_args.args[0]