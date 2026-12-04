"""Tests for choreographed Saga workflows."""

from uuid import uuid4

from app.sagas.choreography import (
    EventBus,
    IncidentService,
    NotificationService,
    ProbeMarkedOffline,
)


def test_notification_failure_compensates_incident() -> None:
    bus = EventBus()
    incident_service = IncidentService(bus)
    NotificationService(bus, fail_gateway=True)
    correlation_id = uuid4()

    probe_offline = ProbeMarkedOffline(
        correlation_id=correlation_id,
        causation_id=None,
        device_id=uuid4(),
        ip_address="192.168.1.10",
    )
    bus.publish(probe_offline)

    assert all(
        getattr(event, "correlation_id") == correlation_id
        for event in bus.published
    )

    incident_opened = next(
        event
        for event in bus.published
        if getattr(event, "event_type", None) == "IncidentOpened"
    )
    escalation_failed = next(
        event
        for event in bus.published
        if getattr(event, "event_type", None) == "EscalationFailed"
    )
    assert incident_opened.causation_id == probe_offline.event_id
    assert escalation_failed.causation_id == incident_opened.event_id
    assert len(incident_service.incidents) == 1
    assert "ESCALATION_UNDELIVERED" in incident_service.incidents.values()


def test_duplicate_escalation_failed_is_deduplicated() -> None:
    bus = EventBus()
    IncidentService(bus)
    NotificationService(bus, fail_gateway=True)

    correlation_id = uuid4()
    bus.publish(
        ProbeMarkedOffline(
            correlation_id=correlation_id,
            device_id=uuid4(),
            ip_address="192.168.1.11",
        )
    )

    failure_event = next(
        event
        for event in bus.published
        if getattr(event, "event_type", None) == "EscalationFailed"
    )
    published_before = len(bus.published)
    bus.publish(failure_event)

    assert len(bus.published) == published_before
