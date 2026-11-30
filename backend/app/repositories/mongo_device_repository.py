from uuid import UUID, uuid4

from pymongo import ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.config import settings
from app.db.collections import (
    alert_from_document,
    alert_to_document,
    device_from_document,
    device_to_document,
)
from app.db.mongo import get_mongo_database
from app.models import AlertResponse, DeviceCreate, DeviceResponse, DeviceStatus
from app.services.errors import DeviceAlreadyExistsError


class MongoDeviceRepository:
    def __init__(self, db: Database | None = None) -> None:
        database = db if db is not None else get_mongo_database()
        self._devices = database[settings.devices_collection]
        self._alerts = database[settings.alerts_collection]

    def add_device(
        self, payload: DeviceCreate | DeviceResponse
    ) -> DeviceResponse:
        device = (
            payload
            if isinstance(payload, DeviceResponse)
            else DeviceResponse(device_id=uuid4(), **payload.model_dump())
        )
        try:
            self._devices.insert_one(device_to_document(device))
        except DuplicateKeyError as error:
            raise DeviceAlreadyExistsError(device.device_id) from error
        return device.model_copy(deep=True)

    def list_devices(self) -> list[DeviceResponse]:
        return [device_from_document(document) for document in self._devices.find()]

    def get_device(self, device_id: UUID) -> DeviceResponse | None:
        document = self._devices.find_one({"device_id": str(device_id)})
        return device_from_document(document) if document is not None else None

    def update_status(
        self, device_id: UUID, status: DeviceStatus
    ) -> DeviceResponse | None:
        document = self._devices.find_one_and_update(
            {"device_id": str(device_id)},
            {"$set": {"status": status.value}},
            return_document=ReturnDocument.AFTER,
        )
        return device_from_document(document) if document is not None else None

    def save_alert(self, alert: AlertResponse) -> AlertResponse:
        stored_alert = alert.model_copy(deep=True)
        self._alerts.insert_one(alert_to_document(stored_alert))
        return stored_alert.model_copy(deep=True)

    def list_alerts(self) -> list[AlertResponse]:
        return [alert_from_document(document) for document in self._alerts.find()]

    def delete_device(self, device_id: UUID) -> DeviceResponse | None:
        document = self._devices.find_one_and_delete({"device_id": str(device_id)})
        return device_from_document(document) if document is not None else None