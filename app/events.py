from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:
    from app.repositories.device_repository import InMemoryDeviceRepository

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DeviceEvent:
    event_type: str
    device_id: UUID


def publish(event: DeviceEvent) -> None:
    logger.info("Device event: %s for %s", event.event_type, event.device_id)


def create_offline_alert(
    repository: InMemoryDeviceRepository, device_id: UUID
) -> None:
    # TODO: Complete in Step 6.
    pass
