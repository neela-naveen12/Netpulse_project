import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import AlertResponse, DeviceCreate, DeviceResponse, DeviceStatus
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)

client = TestClient(app)


@pytest.fixture
def device_repository() -> InMemoryDeviceRepository:
    return InMemoryDeviceRepository()


@pytest.fixture(autouse=True)
def clear_devices() -> None:
    for device in client.get("/api/devices").json():
        client.delete(f"/api/devices/{device['device_id']}")


def test_device_lifecycle() -> None:
    created = client.post(
        "/api/devices",
        json={
            "name": "Router",
            "device_type": "router",
            "ip_address": "192.168.1.1",
        },
    )
    assert created.status_code == 201
    device = created.json()
    assert device["name"] == "Router"
    assert device["device_type"] == "router"
    assert device["ip_address"] == "192.168.1.1"
    assert device["status"] == "online"

    device_id = device["device_id"]
    updated = client.patch(f"/api/devices/{device_id}", json={"status": "offline"})
    assert updated.status_code == 200
    assert updated.json()["status"] == "offline"

    assert client.get(f"/api/devices/{device_id}").status_code == 200
    assert client.delete(f"/api/devices/{device_id}").status_code == 204
    assert client.get(f"/api/devices/{device_id}").status_code == 404


def test_create_requires_device_name_and_type() -> None:
    response = client.post(
        "/api/devices",
        json={"name": "", "device_type": "router", "ip_address": "192.168.1.1"},
    )

    assert response.status_code == 422


def test_create_validates_device_type_and_ipv4() -> None:
    invalid_type = client.post(
        "/api/devices",
        json={"name": "Device", "device_type": "network", "ip_address": "192.168.1.1"},
    )
    invalid_ip = client.post(
        "/api/devices",
        json={"name": "Device", "device_type": "router", "ip_address": "999.1.1.1"},
    )

    assert invalid_type.status_code == 422
    assert invalid_ip.status_code == 422


def test_create_accepts_ipv4_and_status_update() -> None:
    created = client.post(
        "/api/devices",
        json={
            "name": "Router",
            "device_type": "router",
            "ip_address": "192.168.1.1",
            "status": "offline",
        },
    )
    assert created.status_code == 201
    device = created.json()
    assert device["status"] == "offline"

    updated = client.patch(
        f"/api/devices/{device['device_id']}",
        json={"status": "online"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "online"


def test_repository_copies_devices_and_alerts() -> None:
    repository = InMemoryDeviceRepository()
    device = repository.add_device(
        DeviceCreate(
            name="Router",
            device_type="router",
            ip_address="192.168.1.1",
        )
    )
    device_copy = repository.get_device(device.device_id)
    assert device_copy is not None
    assert device_copy is not device

    updated = repository.update_status(device.device_id, DeviceStatus.OFFLINE)
    assert updated is not None
    assert updated.status == DeviceStatus.OFFLINE
    stored_device = repository.get_device(device.device_id)
    assert stored_device is not None
    assert stored_device.status == DeviceStatus.OFFLINE

    alert = AlertResponse(device_id=device.device_id, message="Device offline")
    saved_alert = repository.save_alert(alert)
    saved_alert.message = "Changed by caller"
    listed_alerts = repository.list_alerts()
    listed_alerts[0].message = "Changed in returned list"
    assert repository.list_alerts()[0].message == "Device offline"


def test_service_rejects_duplicate_and_missing_devices(
    device_repository: InMemoryDeviceRepository,
) -> None:
    repository = device_repository
    service = DeviceService(repository)
    device = DeviceResponse(
        device_id="11111111-1111-1111-1111-111111111111",
        name="Router",
        device_type="router",
        ip_address="192.168.1.1",
        status="online",
    )

    service.register(device)
    with pytest.raises(DeviceAlreadyExistsError):
        service.register(device)

    missing_id = "22222222-2222-2222-2222-222222222222"
    with pytest.raises(DeviceNotFoundError):
        service.get(missing_id)
    with pytest.raises(DeviceNotFoundError):
        service.update_status(missing_id, DeviceStatus.OFFLINE)


def test_offline_transition_records_exactly_one_alert(
    device_repository: InMemoryDeviceRepository,
) -> None:
    repository = device_repository
    service = DeviceService(repository)

    offline_device = service.register(
        DeviceCreate(
            name="Offline server",
            device_type="server",
            ip_address="192.168.1.2",
            status=DeviceStatus.OFFLINE,
        )
    )
    service.update_status(offline_device.device_id, DeviceStatus.OFFLINE)
    assert repository.list_alerts() == []

    online_device = service.register(
        DeviceCreate(
            name="Online router",
            device_type="router",
            ip_address="192.168.1.3",
        )
    )
    service.update_status(online_device.device_id, DeviceStatus.OFFLINE)
    service.update_status(online_device.device_id, DeviceStatus.OFFLINE)

    alerts = repository.list_alerts()
    assert len(alerts) == 1
    assert alerts[0].device_id == online_device.device_id
    assert alerts[0].message == "Device went offline"
