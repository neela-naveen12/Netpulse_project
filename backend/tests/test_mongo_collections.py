from datetime import datetime, timezone
from ipaddress import IPv4Address
from uuid import UUID

from app.db.collections import (
    alert_from_document,
    alert_to_document,
    device_from_document,
    device_to_document,
    ensure_indexes,
)
from app.models import AlertResponse, DeviceResponse, DeviceStatus, DeviceType


class FakeCollection:
    def __init__(self) -> None:
        self.indexes: list[tuple[list[tuple[str, int]], dict[str, object]]] = []

    def create_index(
        self, keys: list[tuple[str, int]], **options: object
    ) -> None:
        self.indexes.append((keys, options))


class FakeDatabase:
    def __init__(self) -> None:
        self.collections: dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        if name not in self.collections:
            self.collections[name] = FakeCollection()
        return self.collections[name]


def test_device_document_round_trip_uses_mongo_compatible_scalars() -> None:
    device = DeviceResponse(
        device_id=UUID("d4e5e9f8-a21d-4c12-8f05-e19f4e3b2ac7"),
        name="Router",
        device_type=DeviceType.ROUTER,
        ip_address=IPv4Address("192.168.1.1"),
        status=DeviceStatus.ONLINE,
        location="Server room",
    )

    document = device_to_document(device)

    assert document["device_id"] == str(device.device_id)
    assert document["ip_address"] == "192.168.1.1"
    assert document["location"] == "Server room"
    assert device_from_document(document) == device


def test_legacy_device_document_defaults_location_to_none() -> None:
    legacy_document = {
        "device_id": "d4e5e9f8-a21d-4c12-8f05-e19f4e3b2ac7",
        "name": "Router",
        "device_type": "router",
        "ip_address": "192.168.1.1",
        "status": "online",
    }

    assert device_from_document(legacy_document).location is None


def test_alert_document_round_trip_preserves_utc_timestamp() -> None:
    alert = AlertResponse(
        device_id=UUID("d4e5e9f8-a21d-4c12-8f05-e19f4e3b2ac7"),
        message="Device went offline",
        timestamp=datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc),
    )

    document = alert_to_document(alert)

    assert isinstance(document["timestamp"], datetime)
    assert alert_from_document(document) == alert


def test_ensure_indexes_uses_stable_idempotent_index_definitions() -> None:
    db = FakeDatabase()

    ensure_indexes(db)
    ensure_indexes(db)

    assert db["devices"].indexes == [
        ([("device_id", 1)], {"unique": True}),
        ([("device_id", 1)], {"unique": True}),
    ]
    assert db["alerts"].indexes == [
        ([("device_id", 1)], {"name": "ix_alerts_device_id"}),
        ([("timestamp", 1)], {"name": "ix_alerts_timestamp"}),
        ([("device_id", 1)], {"name": "ix_alerts_device_id"}),
        ([("timestamp", 1)], {"name": "ix_alerts_timestamp"}),
    ]