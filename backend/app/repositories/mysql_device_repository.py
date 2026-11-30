from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Alert, Device
from app.models import AlertResponse, DeviceCreate, DeviceResponse, DeviceStatus
from app.services.errors import DeviceAlreadyExistsError


class MySqlDeviceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_device(
        self, payload: DeviceCreate | DeviceResponse
    ) -> DeviceResponse:
        domain_device = (
            payload
            if isinstance(payload, DeviceResponse)
            else DeviceResponse(device_id=uuid4(), **payload.model_dump())
        )
        record = Device(
            device_id=str(domain_device.device_id),
            name=domain_device.name,
            device_type=domain_device.device_type.value,
            ip_address=str(domain_device.ip_address),
            status=domain_device.status.value,
            location=domain_device.location,
        )

        try:
            self._session.add(record)
            self._session.flush()
            result = _to_device_response(record)
            self._session.commit()
        except IntegrityError as error:
            self._session.rollback()
            if _is_duplicate_key_error(error):
                raise DeviceAlreadyExistsError(domain_device.device_id) from error
            raise
        except Exception:
            self._session.rollback()
            raise

        return result

    def list_devices(self) -> list[DeviceResponse]:
        records = self._session.scalars(select(Device)).all()
        return [_to_device_response(record) for record in records]

    def get_device(self, device_id: UUID) -> DeviceResponse | None:
        record = self._session.scalar(
            select(Device).where(Device.device_id == str(device_id))
        )
        return _to_device_response(record) if record is not None else None

    def update_status(
        self, device_id: UUID, status: DeviceStatus
    ) -> DeviceResponse | None:
        record = self._session.scalar(
            select(Device).where(Device.device_id == str(device_id))
        )
        if record is None:
            return None

        record.status = status.value
        result = _to_device_response(record)
        try:
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        return result

    def save_alert(self, alert: AlertResponse) -> AlertResponse:
        record = Alert(
            device_id=str(alert.device_id),
            message=alert.message,
            timestamp=alert.timestamp,
        )
        try:
            self._session.add(record)
            self._session.flush()
            result = _to_alert_response(record)
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        return result

    def list_alerts(self) -> list[AlertResponse]:
        records = self._session.scalars(select(Alert)).all()
        return [_to_alert_response(record) for record in records]

    def delete_device(self, device_id: UUID) -> DeviceResponse | None:
        record = self._session.scalar(
            select(Device).where(Device.device_id == str(device_id))
        )
        if record is None:
            return None

        domain_device = _to_device_response(record)
        try:
            self._session.delete(record)
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        return domain_device


def _is_duplicate_key_error(error: IntegrityError) -> bool:
    original = error.orig
    arguments = getattr(original, "args", ())
    if arguments and arguments[0] == 1062:
        return True

    message = str(original).lower()
    return any(
        marker in message
        for marker in ("duplicate entry", "duplicate key", "unique constraint failed")
    )


def _to_device_response(record: Device) -> DeviceResponse:
    return DeviceResponse(
        device_id=UUID(record.device_id),
        name=record.name,
        device_type=record.device_type,
        ip_address=record.ip_address,
        status=record.status,
        location=record.location,
    )


def _to_alert_response(record: Alert) -> AlertResponse:
    return AlertResponse(
        device_id=UUID(record.device_id),
        message=record.message,
        timestamp=record.timestamp,
    )
