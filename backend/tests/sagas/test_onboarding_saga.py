"""Tests for the device onboarding Saga."""

from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.session import Base
from app.models import DeviceStatus
from app.repositories.device_repository import InMemoryDeviceRepository
from app.sagas.models import (
    SagaDeadLetter,
    SagaExecutionStatus,
    TransactionalOutbox,
)
from app.sagas.orchestrator import TargetOnboardingSaga
from app.sagas.steps import (
    AssignProbeSlotStep,
    EnableAlertRuleStep,
    InMemoryAlertRuleService,
    InMemoryProbeSlotService,
    RegisterNodeStep,
    SagaStepError,
)


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as database:
        yield database


def onboarding_payload() -> dict:
    return {
        "name": "RTR-101",
        "device_type": "router",
        "ip_address": "192.168.1.10",
        "status": "online",
    }


def test_happy_path_completes_onboarding(session: Session) -> None:
    repository = InMemoryDeviceRepository()
    probes = InMemoryProbeSlotService()
    alerts = InMemoryAlertRuleService()

    execution = TargetOnboardingSaga(
        session=session,
        device_repository=repository,
        probe_slot_service=probes,
        alert_rule_service=alerts,
    ).execute(onboarding_payload())

    device = repository.list_devices()[0]
    assert execution.status == SagaExecutionStatus.COMPLETED
    assert device.status == DeviceStatus.ONLINE
    assert "192.168.1.10" in probes.reserved
    assert device.device_id in alerts.enabled


def test_step_three_failure_rolls_back(session: Session) -> None:
    repository = InMemoryDeviceRepository()
    probes = InMemoryProbeSlotService()
    alerts = InMemoryAlertRuleService()

    class FailingAlertStep(EnableAlertRuleStep):
        def execute(self, context):
            raise SagaStepError("alert configuration failed")

    saga = TargetOnboardingSaga(
        session=session,
        device_repository=repository,
        probe_slot_service=probes,
        alert_rule_service=alerts,
        steps=[
            RegisterNodeStep(repository, session),
            AssignProbeSlotStep(probes, session),
            FailingAlertStep(alerts, repository, session),
        ],
    )

    execution = saga.execute(onboarding_payload(), correlation_id=uuid4())

    device = repository.list_devices()[0]
    assert execution.status == SagaExecutionStatus.ROLLED_BACK
    assert "192.168.1.10" not in probes.reserved
    assert device.status == DeviceStatus.DEPROVISIONED


def test_transient_probe_compensation_retries_and_rolls_back(session: Session) -> None:
    repository = InMemoryDeviceRepository()

    class TransientProbeService(InMemoryProbeSlotService):
        def __init__(self) -> None:
            super().__init__()
            self.failures_remaining = 2

        def release(self, ip_address: str) -> bool:
            if self.failures_remaining:
                self.failures_remaining -= 1
                raise RuntimeError("simulated DB deadlock")
            return super().release(ip_address)

    probes = TransientProbeService()
    alerts = InMemoryAlertRuleService()

    class FailingAlertStep(EnableAlertRuleStep):
        def execute(self, context):
            raise SagaStepError("alert configuration failed")

    saga = TargetOnboardingSaga(
        session=session,
        device_repository=repository,
        probe_slot_service=probes,
        alert_rule_service=alerts,
        steps=[
            RegisterNodeStep(repository, session),
            AssignProbeSlotStep(probes, session),
            FailingAlertStep(alerts, repository, session),
        ],
        retry_delay_seconds=0,
        sleeper=lambda delay: None,
    )

    execution = saga.execute(onboarding_payload())

    assert execution.status == SagaExecutionStatus.ROLLED_BACK
    assert not probes.reserved


def test_persistent_probe_failure_enters_dlq_and_resumes(session: Session) -> None:
    repository = InMemoryDeviceRepository()

    class PersistentProbeService(InMemoryProbeSlotService):
        def __init__(self) -> None:
            super().__init__()
            self.failing = True

        def release(self, ip_address: str) -> bool:
            if self.failing:
                raise RuntimeError("simulated unreachable probe dependency")
            return super().release(ip_address)

    probes = PersistentProbeService()
    alerts = InMemoryAlertRuleService()

    class FailingAlertStep(EnableAlertRuleStep):
        def execute(self, context):
            raise SagaStepError("alert configuration failed")

    saga = TargetOnboardingSaga(
        session=session,
        device_repository=repository,
        probe_slot_service=probes,
        alert_rule_service=alerts,
        steps=[
            RegisterNodeStep(repository, session),
            AssignProbeSlotStep(probes, session),
            FailingAlertStep(alerts, repository, session),
        ],
        retry_delay_seconds=0,
        sleeper=lambda delay: None,
    )
    saga_id = uuid4()

    execution = saga.execute(onboarding_payload(), saga_id=saga_id)

    assert execution.status == SagaExecutionStatus.COMPENSATION_FAILED
    dead_letter = session.scalar(
        select(SagaDeadLetter).where(SagaDeadLetter.saga_id == saga_id)
    )
    assert dead_letter is not None
    intervention = session.scalars(
        select(TransactionalOutbox).where(
            TransactionalOutbox.event_type == "SagaInterventionRequired"
        )
    ).first()
    assert intervention is not None

    probes.failing = False
    recovered = saga.resume_failed_compensation(saga_id)

    assert recovered.status == SagaExecutionStatus.ROLLED_BACK
    assert dead_letter.resolved is True
