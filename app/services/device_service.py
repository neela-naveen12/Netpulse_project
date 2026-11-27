from uuid import UUID, uuid4

from app.events import DeviceEvent, create_offline_alert, publish
from app.models import DeviceCreate, DeviceResponse, DeviceStatus
from app.repositories.device_repository import InMemoryDeviceRepository


class DeviceAlreadyExistsError(Exception):
    def __init__(self, device_id: UUID) -> None:
        super().__init__(f"Device {device_id} already exists")


class DeviceNotFoundError(Exception):
    def __init__(self, device_id: UUID) -> None:
        super().__init__(f"Device {device_id} not found")


class DeviceService:
    def __init__(self, repository: InMemoryDeviceRepository) -> None:
        self._repository = repository

    def register(self, payload: DeviceCreate | DeviceResponse) -> DeviceResponse:
        device = (
            payload
            if isinstance(payload, DeviceResponse)
            else DeviceResponse(device_id=uuid4(), **payload.model_dump())
        )
        if self._repository.get_device(device.device_id) is not None:
            raise DeviceAlreadyExistsError(device.device_id)

        device = self._repository.add_device(device)
        publish(DeviceEvent(event_type="device.created", device_id=device.device_id))
        return device

    def list(self) -> list[DeviceResponse]:
        return self._repository.list_devices()

    def get(self, device_id: UUID) -> DeviceResponse:
        device = self._repository.get_device(device_id)
        if device is None:
            raise DeviceNotFoundError(device_id)
        return device

    def update_status(
        self, device_id: UUID, status: DeviceStatus
    ) -> DeviceResponse:
        previous = self._repository.get_device(device_id)
        if previous is None:
            raise DeviceNotFoundError(device_id)

        device = self._repository.update_status(device_id, status)
        if device is None:
            raise DeviceNotFoundError(device_id)
        if (
            previous.status == DeviceStatus.ONLINE
            and device.status == DeviceStatus.OFFLINE
        ):
            create_offline_alert(self._repository, device.device_id)
        publish(DeviceEvent(event_type="device.updated", device_id=device.device_id))
        return device

    def delete_device(self, device_id: UUID) -> None:
        device = self._repository.delete_device(device_id)
        if device is None:
            raise DeviceNotFoundError(device_id)
        publish(DeviceEvent(event_type="device.deleted", device_id=device.device_id))

device_service = DeviceService(InMemoryDeviceRepository())
