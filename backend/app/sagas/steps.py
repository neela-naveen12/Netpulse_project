"""Individual steps used by orchestrated Saga workflows."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DeviceCreate, DeviceStatus
from app.sagas.models import (
    IdempotencyStatus,
    SagaIdempotencyKey,
    SagaStepDirection,
    TransactionalOutbox,
)


class SagaStepError(RuntimeError):
    """A forward or compensating step failure."""


@dataclass(frozen=True)
class SagaContext:
    saga_id: UUID
    correlation_id: UUID
    payload: dict[str, Any]


def deterministic_idempotency_key(
    saga_id: UUID,
    step_name: str,
    direction: SagaStepDirection,
) -> str:
    return f"{saga_id}:{step_name}:{direction.value}"


class IdempotentStepExecutor:
    def __init__(self, session: Session | None = None) -> None:
        self._session = session

    def run(
        self,
        context: SagaContext,
        step_name: str,
        direction: SagaStepDirection,
        event_type: str,
        action: Any,
    ) -> tuple[object, bool]:
        if self._session is None:
            return action(), False

        key = deterministic_idempotency_key(context.saga_id, step_name, direction)
        existing = self._session.scalar(
            select(SagaIdempotencyKey).where(SagaIdempotencyKey.idempotency_key == key)
        )
        if existing is not None:
            if existing.status == IdempotencyStatus.SUCCEEDED:
                cached = existing.result_json or {}
                if "__bool__" in cached:
                    return cached["__bool__"], True
                return cached, True

            record = existing
            record.status = IdempotencyStatus.IN_PROGRESS
            record.result_json = None
        else:
            record = SagaIdempotencyKey(
                idempotency_key=key,
                status=IdempotencyStatus.IN_PROGRESS,
                result_json=None,
            )
            self._session.add(record)

        try:
            result = action()
            if isinstance(result, bool):
                result_json = {"__bool__": result}
            elif isinstance(result, dict):
                result_json = dict(result)
            else:
                result_json = {"result": str(result)}
            record.status = IdempotencyStatus.SUCCEEDED
            record.result_json = result_json
            outbox_event_type = (
                "StepCompleted"
                if direction == SagaStepDirection.FORWARD
                else "StepCompensated"
            )
            self._session.add(
                TransactionalOutbox(
                    event_id=uuid4(),
                    event_type=outbox_event_type,
                    aggregate_type="saga",
                    aggregate_id=str(context.saga_id),
                    payload_json={
                        "domain_event_type": event_type,
                        "correlation_id": str(context.correlation_id),
                        "step_name": step_name,
                        "direction": direction.value,
                        "result": result_json,
                    },
                )
            )
            self._session.commit()
            return result, False
        except Exception:
            record.status = IdempotencyStatus.FAILED
            self._session.commit()
            raise


class ProbeSlotService(Protocol):
    def reserve(self, ip_address: str) -> object: ...

    def release(self, ip_address: str) -> bool: ...


class AlertRuleService(Protocol):
    def enable(self, device_id: UUID) -> object: ...

    def disable(self, device_id: UUID) -> bool: ...


class InMemoryProbeSlotService:
    def __init__(self) -> None:
        self.reserved: set[str] = set()

    def reserve(self, ip_address: str) -> dict[str, str]:
        self.reserved.add(ip_address)
        return {"ip_address": ip_address, "reserved": "true"}

    def release(self, ip_address: str) -> bool:
        if ip_address not in self.reserved:
            return False
        self.reserved.remove(ip_address)
        return True


class InMemoryAlertRuleService:
    def __init__(self) -> None:
        self.enabled: set[UUID] = set()

    def enable(self, device_id: UUID) -> dict[str, str]:
        self.enabled.add(device_id)
        return {"device_id": str(device_id), "enabled": "true"}

    def disable(self, device_id: UUID) -> bool:
        if device_id not in self.enabled:
            return False
        self.enabled.remove(device_id)
        return True


class RegisterNodeStep:
    name = "register_node"

    def __init__(self, repository: Any, session: Session | None = None) -> None:
        self._repository = repository
        self._executor = IdempotentStepExecutor(session)

    def execute(self, context: SagaContext) -> Any:
        try:
            def action() -> Any:
                payload = DeviceCreate.model_validate(context.payload)
                payload = payload.model_copy(update={"status": DeviceStatus.PROVISIONING})
                return self._repository.add_device(payload)

            result, _ = self._executor.run(
                context, self.name, SagaStepDirection.FORWARD, "NodeRegistered", action
            )
            return result
        except Exception as error:
            raise SagaStepError("register_node failed") from error

    def compensate(self, context: SagaContext) -> Any:
        device_id = context.payload.get("device_id")
        if device_id is None:
            return None
        try:
            def action() -> Any:
                return self._repository.update_status(UUID(str(device_id)), DeviceStatus.DEPROVISIONED)

            result, _ = self._executor.run(
                context, self.name, SagaStepDirection.COMPENSATE, "NodeDeactivated", action
            )
            return result
        except Exception as error:
            raise SagaStepError("deactivate_node failed") from error


class AssignProbeSlotStep:
    name = "assign_probe_slot"

    def __init__(
        self,
        probe_slot_service: ProbeSlotService,
        session: Session | None = None,
    ) -> None:
        self._probe_slot_service = probe_slot_service
        self._executor = IdempotentStepExecutor(session)

    def execute(self, context: SagaContext) -> object:
        try:
            result, _ = self._executor.run(
                context,
                self.name,
                SagaStepDirection.FORWARD,
                "ProbeSlotAssigned",
                lambda: self._probe_slot_service.reserve(str(context.payload["ip_address"])),
            )
            return result
        except Exception as error:
            raise SagaStepError("assign_probe_slot failed") from error

    def compensate(self, context: SagaContext) -> bool:
        try:
            result, _ = self._executor.run(
                context,
                self.name,
                SagaStepDirection.COMPENSATE,
                "ProbeSlotReleased",
                lambda: self._probe_slot_service.release(str(context.payload["ip_address"])),
            )
            return bool(result)
        except Exception as error:
            raise SagaStepError("release_probe_slot failed") from error


class EnableAlertRuleStep:
    name = "enable_alert_rule"

    def __init__(
        self,
        alert_rule_service: AlertRuleService,
        repository: Any,
        session: Session | None = None,
    ) -> None:
        self._alert_rule_service = alert_rule_service
        self._repository = repository
        self._executor = IdempotentStepExecutor(session)

    def execute(self, context: SagaContext) -> object:
        try:
            def action() -> object:
                device_id = UUID(str(context.payload["device_id"]))
                self._repository.update_status(device_id, DeviceStatus.ONLINE)
                return self._alert_rule_service.enable(device_id)

            result, _ = self._executor.run(
                context, self.name, SagaStepDirection.FORWARD, "AlertRuleEnabled", action
            )
            return result
        except Exception as error:
            raise SagaStepError("enable_alert_rule failed") from error

    def compensate(self, context: SagaContext) -> bool:
        try:
            def action() -> bool:
                device_id = UUID(str(context.payload["device_id"]))
                disabled = bool(self._alert_rule_service.disable(device_id))
                self._repository.update_status(device_id, DeviceStatus.OFFLINE)
                return disabled

            result, _ = self._executor.run(
                context, self.name, SagaStepDirection.COMPENSATE, "AlertRuleDisabled", action
            )
            return bool(result)
        except Exception as error:
            raise SagaStepError("disable_alert_rule failed") from error


DeactivateNodeStep = RegisterNodeStep
ReleaseProbeSlotStep = AssignProbeSlotStep
DisableAlertRuleStep = EnableAlertRuleStep