import ipaddress
from datetime import datetime, timezone
from enum import Enum
from ipaddress import IPv4Address
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DeviceType(str, Enum):
    ROUTER = "router"
    SWITCH = "switch"
    SERVER = "server"


class DeviceStatus(str, Enum):
    ONLINE = "online"
    OFFLINE = "offline"


class DeviceCreate(BaseModel):
    name: str = Field(min_length=1)
    device_type: DeviceType
    ip_address: IPv4Address
    status: DeviceStatus = DeviceStatus.ONLINE

    @field_validator("ip_address", mode="before")
    @classmethod
    def validate_ipv4(cls, value: str | IPv4Address) -> IPv4Address:
        try:
            address = ipaddress.ip_address(value)
        except ValueError as error:
            raise ValueError("ip_address must be a valid IPv4 address") from error
        if not isinstance(address, IPv4Address):
            raise ValueError("ip_address must be a valid IPv4 address")
        return address


class StatusUpdate(BaseModel):
    status: DeviceStatus


class DeviceResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    device_id: UUID
    name: str
    device_type: DeviceType
    ip_address: IPv4Address
    status: DeviceStatus


class AlertResponse(BaseModel):
    device_id: UUID
    message: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
