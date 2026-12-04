"""Orchestrated Saga workflow coordination."""

from __future__ import annotations

import logging
import random
import time
import traceback
from datetime import datetime, timezone
from typing import Any, Callable
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.repositories.device_repository import InMemoryDeviceRepository
from app.sagas.models import (
    SagaDeadLetter,
    SagaExecution,
    SagaExecutionStatus,
    SagaStepDirection,
    SagaStepLog,
    SagaStepStatus,
    TransactionalOutbox,
)
from app.sagas.steps import (
    AssignProbeSlotStep,
    EnableAlertRuleStep,
    InMemoryAlertRuleService,
    InMemoryProbeSlotService,
    RegisterNodeStep,
    SagaContext,
    SagaStepError,
)

logger = logging.getLogger("netpulse.saga")


class TargetOnboardingSaga:
    workflow_type = "target_onboarding"

    def __init__(
        self,
        session: Session | None = None,
        device_repository: Any | None = None,
        probe_slot_service: Any | None = None,
        alert_rule_service: Any | None = None,
        steps: list[Any] | None = None,
        max_compensation_attempts: int = 3,
        retry_delay_seconds: float = 0.01,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self._owns_session = session is None
        self._session = session or SessionLocal()
        self._repository = device_repository or InMemoryDeviceRepository()
        self._probe_slots = probe_slot_service or InMemoryProbeSlotService()
        self._alert_rules = alert_rule_service or InMemoryAlertRuleService()
        self._steps = steps or [
            RegisterNodeStep(self._repository, self._session),
            AssignProbeSlotStep(self._probe_slots, self._session),
            EnableAlertRuleStep(self._alert_rules, self._repository, self._session),
        ]
        self._max_compensation_attempts = max_compensation_attempts
        self._retry_delay_seconds = retry_delay_seconds
        self._sleeper = sleeper

    def execute(
        self,
        payload: dict[str, Any],
        correlation_id: UUID | None = None,
        saga_id: UUID | None = None,
    ) -> SagaExecution:
        saga_id = saga_id or uuid4()
        correlation_id = correlation_id or uuid4()
        execution_payload = dict(payload)
        execution = SagaExecution(
            saga_id=saga_id,
            correlation_id=correlation_id,
            workflow_type=self.workflow_type,
            status=SagaExecutionStatus.PENDING,
            payload_json=execution_payload,
            current_step_index=0,
        )
        self._session.add(execution)
        self._session.commit()

        context_payload = dict(execution_payload)
        completed_steps: list[tuple[int, Any]] = []
        execution.status = SagaExecutionStatus.RUNNING
        self._session.commit()

        try:
            for index, step in enumerate(self._steps):
                execution.current_step_index = index
                step_log = self._start_step_log(execution, step.name, SagaStepDirection.FORWARD)
                context = SagaContext(saga_id, correlation_id, context_payload)

                try:
                    result = step.execute(context)
                    if hasattr(result, "device_id"):
                        context_payload["device_id"] = str(result.device_id)
                    self._session.commit()
                    step_log.status = SagaStepStatus.COMPLETED
                    step_log.completed_at = datetime.now(timezone.utc)
                    completed_steps.append((index, step))
                    self._session.commit()
                except SagaStepError as error:
                    step_log.status = SagaStepStatus.FAILED
                    step_log.completed_at = datetime.now(timezone.utc)
                    self._session.commit()
                    raise error
                except Exception as error:
                    step_log.status = SagaStepStatus.FAILED
                    step_log.completed_at = datetime.now(timezone.utc)
                    self._session.commit()
                    raise SagaStepError(f"{step.name} failed") from error

            execution.status = SagaExecutionStatus.COMPLETED
            execution.error_reason = None
            self._session.commit()
            self._session.refresh(execution)
            return execution

        except SagaStepError as error:
            execution.status = SagaExecutionStatus.COMPENSATING
            execution.error_reason = str(error)
            self._session.commit()
            logger.error(
                "Saga step failed",
                extra={
                    "correlation_id": str(correlation_id),
                    "saga_id": str(saga_id),
                    "error": str(error),
                },
            )

            compensation_steps = list(reversed(completed_steps))
            recovered = self._compensate_all(
                execution,
                context_payload,
                compensation_steps,
            )
            if not recovered:
                return execution

            execution.status = SagaExecutionStatus.ROLLED_BACK
            execution.error_reason = str(error)
            self._session.commit()
            self._session.refresh(execution)
            return execution

    def _compensate_all(
        self,
        execution: SagaExecution,
        context_payload: dict[str, Any],
        compensation_steps: list[tuple[int, Any]],
    ) -> bool:
        context = SagaContext(
            execution.saga_id,
            execution.correlation_id,
            context_payload,
        )

        for step_index, step in compensation_steps:
            step_log = self._start_step_log(
                execution, step.name, SagaStepDirection.COMPENSATE
            )
            last_error: Exception | None = None
            last_exception_trace = ""

            for attempt in range(1, self._max_compensation_attempts + 1):
                try:
                    compensated = step.compensate(context)
                    step_log.status = (
                        SagaStepStatus.NO_OP_COMPENSATED
                        if compensated is False or compensated is None
                        else SagaStepStatus.COMPLETED
                    )
                    step_log.completed_at = datetime.now(timezone.utc)
                    self._session.commit()
                    break
                except Exception as error:
                    last_error = error
                    last_exception_trace = traceback.format_exc()
                    step_log.status = SagaStepStatus.RUNNING
                    self._session.commit()
                    if attempt < self._max_compensation_attempts:
                        jitter = random.uniform(0, self._retry_delay_seconds)
                        delay = self._retry_delay_seconds * (2 ** (attempt - 1)) + jitter
                        self._sleeper(delay)
            else:
                step_log.status = SagaStepStatus.FAILED
                step_log.completed_at = datetime.now(timezone.utc)
                self._session.commit()
                execution.status = SagaExecutionStatus.COMPENSATION_FAILED
                execution.error_reason = str(last_error)
                execution.current_step_index = step_index
                self._session.commit()

                existing = self._session.scalar(
                    select(SagaDeadLetter).where(
                        SagaDeadLetter.saga_id == execution.saga_id
                    )
                )
                dead_letter = existing or SagaDeadLetter(
                    saga_id=execution.saga_id,
                    resolved=False,
                )
                dead_letter.failed_step_index = step_index
                dead_letter.failed_step_name = step.name
                dead_letter.exception_trace = last_exception_trace or repr(last_error)
                dead_letter.payload_json = {
                    "context": context_payload,
                    "completed_step_indices": [
                        index for index, _ in compensation_steps
                    ],
                }
                self._session.add(dead_letter)

                outbox = TransactionalOutbox(
                    event_id=uuid4(),
                    event_type="SagaInterventionRequired",
                    aggregate_type="saga",
                    aggregate_id=str(execution.saga_id),
                    payload_json={
                        "priority": "HIGH",
                        "correlation_id": str(execution.correlation_id),
                        "failed_step_index": step_index,
                        "failed_step_name": step.name,
                        "saga_id": str(execution.saga_id),
                    },
                )
                self._session.add(outbox)
                self._session.commit()
                self._session.refresh(execution)
                return False

        return True

    def resume_failed_compensation(self, saga_id: UUID) -> SagaExecution:
        execution = self._session.get(SagaExecution, saga_id)
        if execution is None:
            raise ValueError(f"Saga {saga_id} was not found")

        dead_letter = self._session.scalar(
            select(SagaDeadLetter).where(
                SagaDeadLetter.saga_id == saga_id,
                SagaDeadLetter.resolved.is_(False),
            )
        )
        if dead_letter is None:
            raise ValueError(f"Saga {saga_id} has no unresolved dead letter")

        payload = dead_letter.payload_json
        context_payload = dict(payload.get("context", execution.payload_json))
        completed_indices = list(payload.get("completed_step_indices", []))

        compensation_steps = [
            (index, self._steps[index])
            for index in completed_indices
            if index <= dead_letter.failed_step_index
            and index < len(self._steps)
        ]
        compensation_steps.sort(key=lambda item: item[0], reverse=True)

        execution.status = SagaExecutionStatus.COMPENSATING
        self._session.commit()

        recovered = self._compensate_all(
            execution,
            context_payload,
            compensation_steps,
        )
        if not recovered:
            return execution

        dead_letter.resolved = True
        execution.status = SagaExecutionStatus.ROLLED_BACK
        execution.error_reason = None
        execution.current_step_index = dead_letter.failed_step_index
        self._session.commit()
        self._session.refresh(execution)
        return execution

    run = execute

    def __enter__(self) -> "TargetOnboardingSaga":
        return self

    def __exit__(self, *args: object) -> None:
        if self._owns_session:
            self._session.close()

    def _start_step_log(
        self,
        execution: SagaExecution,
        step_name: str,
        direction: SagaStepDirection,
    ) -> SagaStepLog:
        step_log = SagaStepLog(
            saga_id=execution.saga_id,
            step_name=step_name,
            direction=direction,
            status=SagaStepStatus.RUNNING,
            started_at=datetime.now(timezone.utc),
        )
        self._session.add(step_log)
        self._session.commit()
        return step_log