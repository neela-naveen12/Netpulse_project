"""Tests for Saga idempotency behavior."""

from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.session import Base
from app.repositories.device_repository import InMemoryDeviceRepository
from app.sagas.models import (
    SagaStepDirection,
    SagaStepStatus,
    TransactionalOutbox,
)
from app.sagas.orchestrator import TargetOnboardingSaga
from app.sagas.steps import (
    AssignProbeSlotStep,
    EnableAlertRuleStep,
    InMemoryAlertRuleService,
    InMemoryProbeSlotService,
    RegisterNodeStep,
    SagaContext,
    SagaStepError,
)


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as database:
        yield database


def test_duplicate_probe_assignment_is_one_allocation(session: Session) -> None:
    probes = InMemoryProbeSlotService()
    step = AssignProbeSlotStep(probes, session)
    context = SagaContext(uuid4(), uuid4(), {"ip_address": "192.168.1.10"})

    first = step.execute(context)
    second = step.execute(context)

    assert len(probes.reserved) == 1
    assert first == second
    events = session.scalars(
        select(TransactionalOutbox).where(
            TransactionalOutbox.event_type == "StepCompleted"
        )
    ).all()
    assert len(events) == 1
    assert events[0].payload_json["domain_event_type"] == "ProbeSlotAssigned"


def test_compensating_unallocated_probe_is_no_op(session: Session) -> None:
    probes = InMemoryProbeSlotService()
    step = AssignProbeSlotStep(probes, session)
    context = SagaContext(uuid4(), uuid4(), {"ip_address": "192.168.1.20"})

    assert step.compensate(context) is False

    events = session.scalars(
        select(TransactionalOutbox).where(
            TransactionalOutbox.event_type == "StepCompensated"
        )
    ).all()
    assert len(events) == 1


def test_rollback_records_unexecuted_probe_as_no_op(session: Session) -> None:
    repository = InMemoryDeviceRepository()
    probes = InMemoryProbeSlotService()
    alerts = InMemoryAlertRuleService()

    class TimeoutProbeStep(AssignProbeSlotStep):
        def execute(self, context: SagaContext) -> object:
            return {"timeout": True, "reserved": False}

    class FailingAlertStep(EnableAlertRuleStep):
        def execute(self, context: SagaContext) -> object:
            raise SagaStepError("alert configuration failed")

    execution = TargetOnboardingSaga(
        session=session,
        device_repository=repository,
        probe_slot_service=probes,
        alert_rule_service=alerts,
        steps=[
            RegisterNodeStep(repository, session),
            TimeoutProbeStep(probes, session),
            FailingAlertStep(alerts, repository, session),
        ],
    ).execute(
        {
            "name": "RTR-101",
            "device_type": "router",
            "ip_address": "192.168.1.20",
            "status": "online",
        },
        saga_id=uuid4(),
        correlation_id=uuid4(),
    )

    assert execution.status.value == "ROLLED_BACK"
    logs = list(execution.step_logs)
    probe_compensation = next(
        log
        for log in logs
        if log.step_name == "assign_probe_slot"
        and log.direction == SagaStepDirection.COMPENSATE
    )
    assert probe_compensation.status == SagaStepStatus.NO_OP_COMPENSATED