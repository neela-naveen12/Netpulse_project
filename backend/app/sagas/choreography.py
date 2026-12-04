"""Choreographed Saga workflow coordination."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class EventEnvelope(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    correlation_id: UUID
    causation_id: UUID | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProbeMarkedOffline(EventEnvelope):
    event_type: Literal["ProbeMarkedOffline"] = "ProbeMarkedOffline"
    device_id: UUID
    ip_address: str


class IncidentOpened(EventEnvelope):
    event_type: Literal["IncidentOpened"] = "IncidentOpened"
    incident_id: UUID
    device_id: UUID


class EscalationNotified(EventEnvelope):
    event_type: Literal["EscalationNotified"] = "EscalationNotified"
    incident_id: UUID
    channel: str


class EscalationFailed(EventEnvelope):
    event_type: Literal["EscalationFailed"] = "EscalationFailed"
    incident_id: UUID
    reason: str


class EventBus:
    """Small swappable in-process event bus with event-id deduplication."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[Callable[[object], object]]] = {}
        self._delivered_event_ids: set[UUID] = set()
        self.published: list[object] = []

    def subscribe(
        self,
        event_type: Literal[
            "ProbeMarkedOffline",
            "IncidentOpened",
            "EscalationNotified",
            "EscalationFailed",
        ],
        handler: Callable[[object], object],
    ) -> None:
        self._subscribers.setdefault(event_type, []).append(handler)

    def publish(self, event: object) -> None:
        event_id = getattr(event, "event_id", None)
        if event_id is not None:
            if event_id in self._delivered_event_ids:
                return
            self._delivered_event_ids.add(event_id)

        self.published.append(event)
        event_type = getattr(event, "event_type", "")
        for handler in tuple(self._subscribers.get(event_type, [])):
            handler(event)


class IncidentService:
    def __init__(self, bus: EventBus) -> None:
        self.bus = bus
        self.incidents: dict[UUID, str] = {}
        bus.subscribe("ProbeMarkedOffline", self.on_probe_offline)
        bus.subscribe("EscalationFailed", self.on_escalation_failed)

    def on_probe_offline(self, event: ProbeMarkedOffline) -> IncidentOpened:
        incident_id = uuid4()
        self.incidents[incident_id] = "OPEN"
        incident_opened = IncidentOpened(
            event_id=uuid4(),
            correlation_id=event.correlation_id,
            causation_id=event.event_id,
            incident_id=incident_id,
            device_id=event.device_id,
        )
        self.bus.publish(incident_opened)
        return incident_opened

    def on_escalation_failed(self, event: EscalationFailed) -> None:
        if event.incident_id in self.incidents:
            self.incidents[event.incident_id] = "ESCALATION_UNDELIVERED"


class NotificationService:
    def __init__(self, bus: EventBus, fail_gateway: bool = False) -> None:
        self.bus = bus
        self.fail_gateway = fail_gateway
        bus.subscribe("IncidentOpened", self.on_incident_opened)

    def on_incident_opened(self, event: IncidentOpened) -> None:
        if self.fail_gateway:
            failed = EscalationFailed(
                event_id=uuid4(),
                correlation_id=event.correlation_id,
                causation_id=event.event_id,
                incident_id=event.incident_id,
                reason="notification gateway unavailable",
            )
            self.bus.publish(failed)
            return

        notified = EscalationNotified(
            event_id=uuid4(),
            correlation_id=event.correlation_id,
            causation_id=event.event_id,
            incident_id=event.incident_id,
            channel="webhook",
        )
        self.bus.publish(notified)


InProcessEventBus = EventBus
