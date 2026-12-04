"""Persistent state and step logs for Saga workflows."""

from datetime import datetime
from enum import Enum
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, ForeignKey, Integer, JSON, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class SagaExecutionStatus(str, Enum):
	PENDING = "PENDING"
	RUNNING = "RUNNING"
	COMPENSATING = "COMPENSATING"
	COMPLETED = "COMPLETED"
	ROLLED_BACK = "ROLLED_BACK"
	COMPENSATION_FAILED = "COMPENSATION_FAILED"


class SagaStepDirection(str, Enum):
	FORWARD = "FORWARD"
	COMPENSATE = "COMPENSATE"


class SagaStepStatus(str, Enum):
	PENDING = "PENDING"
	RUNNING = "RUNNING"
	COMPLETED = "COMPLETED"
	FAILED = "FAILED"
	NO_OP_COMPENSATED = "NO_OP_COMPENSATED"


class SagaExecution(Base):
	__tablename__ = "saga_executions"

	saga_id: Mapped[UUID] = mapped_column(
		Uuid(as_uuid=True), primary_key=True, default=uuid4
	)
	correlation_id: Mapped[UUID] = mapped_column(
		Uuid(as_uuid=True), nullable=False, default=uuid4, index=True
	)
	workflow_type: Mapped[str] = mapped_column(String(100), nullable=False)
	status: Mapped[SagaExecutionStatus] = mapped_column(
		SAEnum(
			SagaExecutionStatus,
			name="saga_execution_status",
			native_enum=False,
			values_callable=lambda enum_type: [member.value for member in enum_type],
		),
		nullable=False,
		default=SagaExecutionStatus.PENDING,
	)
	current_step_index: Mapped[int] = mapped_column(
		Integer, nullable=False, default=0
	)
	payload_json: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
	error_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
	created_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True), nullable=False, server_default=func.now()
	)
	updated_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True),
		nullable=False,
		server_default=func.now(),
		onupdate=func.now(),
	)

	step_logs: Mapped[list["SagaStepLog"]] = relationship(
		back_populates="execution", cascade="all, delete-orphan"
	)


class SagaStepLog(Base):
	__tablename__ = "saga_step_logs"

	id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
	saga_id: Mapped[UUID] = mapped_column(
		Uuid(as_uuid=True),
		ForeignKey("saga_executions.saga_id", ondelete="CASCADE"),
		nullable=False,
		index=True,
	)
	step_name: Mapped[str] = mapped_column(String(100), nullable=False)
	direction: Mapped[SagaStepDirection] = mapped_column(
		SAEnum(
			SagaStepDirection,
			name="saga_step_direction",
			native_enum=False,
			values_callable=lambda enum_type: [member.value for member in enum_type],
		),
		nullable=False,
	)
	status: Mapped[SagaStepStatus] = mapped_column(
		SAEnum(
			SagaStepStatus,
			name="saga_step_status",
			native_enum=False,
			values_callable=lambda enum_type: [member.value for member in enum_type],
		),
		nullable=False,
		default=SagaStepStatus.PENDING,
	)
	started_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True), nullable=False, server_default=func.now()
	)
	completed_at: Mapped[datetime | None] = mapped_column(
		DateTime(timezone=True), nullable=True
	)

	execution: Mapped[SagaExecution] = relationship(back_populates="step_logs")


class SagaDeadLetter(Base):
	__tablename__ = "saga_dead_letters"

	id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
	saga_id: Mapped[UUID] = mapped_column(
		Uuid(as_uuid=True),
		ForeignKey("saga_executions.saga_id", ondelete="CASCADE"),
		nullable=False,
		unique=True,
		index=True,
	)
	failed_step_index: Mapped[int] = mapped_column(Integer, nullable=False)
	failed_step_name: Mapped[str] = mapped_column(String(100), nullable=False)
	exception_trace: Mapped[str] = mapped_column(Text, nullable=False)
	payload_json: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
	resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
	created_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True), nullable=False, server_default=func.now()
	)
	updated_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True),
		nullable=False,
		server_default=func.now(),
		onupdate=func.now(),
	)


class IdempotencyStatus(str, Enum):
	IN_PROGRESS = "IN_PROGRESS"
	SUCCEEDED = "SUCCEEDED"
	FAILED = "FAILED"


class SagaIdempotencyKey(Base):
	__tablename__ = "saga_idempotency_keys"

	idempotency_key: Mapped[str] = mapped_column(String(255), primary_key=True)
	status: Mapped[IdempotencyStatus] = mapped_column(
		SAEnum(
			IdempotencyStatus,
			name="saga_idempotency_status",
			native_enum=False,
			values_callable=lambda enum_type: [member.value for member in enum_type],
		),
		nullable=False,
		default=IdempotencyStatus.IN_PROGRESS,
	)
	result_json: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
	created_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True), nullable=False, server_default=func.now()
	)
	updated_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True),
		nullable=False,
		server_default=func.now(),
		onupdate=func.now(),
	)


class TransactionalOutbox(Base):
	__tablename__ = "transactional_outbox"

	event_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
	event_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
	aggregate_type: Mapped[str] = mapped_column(String(100), nullable=False)
	aggregate_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
	payload_json: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
	published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
	created_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True), nullable=False, server_default=func.now()
	)


IdempotencyKey = SagaIdempotencyKey
OutboxEvent = TransactionalOutbox