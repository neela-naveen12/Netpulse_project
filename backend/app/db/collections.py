from collections.abc import Mapping
from datetime import datetime, timezone
from typing import TypedDict

from pymongo import ASCENDING
from pymongo.database import Database

from app import models
from app.config import settings


class DeviceDocument(TypedDict):
    device_id: str
    name: str
    device_type: str
    ip_address: str
    status: str
    location: str | None


class AlertDocument(TypedDict):
    device_id: str
    message: str
    timestamp: datetime


def device_to_document(device: models.DeviceResponse) -> DeviceDocument:
    return {
        "device_id": str(device.device_id),
        "name": device.name,
        "device_type": device.device_type.value,
        "ip_address": str(device.ip_address),
        "status": device.status.value,
        "location": device.location,
    }


def device_from_document(document: Mapping[str, object]) -> models.DeviceResponse:
    data = _without_mongo_id(document)
    data.setdefault("location", None)
    return models.DeviceResponse.model_validate(data)


def alert_to_document(alert: models.AlertResponse) -> AlertDocument:
    return {
        "device_id": str(alert.device_id),
        "message": alert.message,
        "timestamp": alert.timestamp,
    }


def alert_from_document(document: Mapping[str, object]) -> models.AlertResponse:
    data = _without_mongo_id(document)
    timestamp = data.get("timestamp")
    if isinstance(timestamp, datetime) and timestamp.tzinfo is None:
        data["timestamp"] = timestamp.replace(tzinfo=timezone.utc)
    return models.AlertResponse.model_validate(data)


def _without_mongo_id(document: Mapping[str, object]) -> dict[str, object]:
    data = dict(document)
    data.pop("_id", None)
    return data


def ensure_indexes(db: Database) -> None:
    db[settings.devices_collection].create_index(
        [("device_id", ASCENDING)], unique=True
    )
    alerts = db[settings.alerts_collection]
    alerts.create_index([("device_id", ASCENDING)], name="ix_alerts_device_id")
    alerts.create_index([("timestamp", ASCENDING)], name="ix_alerts_timestamp")