"""add saga idempotency and transactional outbox tables

Revision ID: 3a2f1c7d9e80
Revises: 241afbc76c19
Create Date: 2026-12-04
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "3a2f1c7d9e80"
down_revision: Union[str, Sequence[str], None] = "241afbc76c19"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "saga_executions",
        sa.Column("saga_id", sa.Uuid(), nullable=False),
        sa.Column("correlation_id", sa.Uuid(), nullable=False),
        sa.Column("workflow_type", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("current_step_index", sa.Integer(), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("error_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("saga_id"),
        mysql_engine="InnoDB",
    )
    op.create_index("ix_saga_executions_correlation_id", "saga_executions", ["correlation_id"])
    op.create_table(
        "saga_step_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("saga_id", sa.Uuid(), nullable=False),
        sa.Column("step_name", sa.String(length=100), nullable=False),
        sa.Column("direction", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["saga_id"], ["saga_executions.saga_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        mysql_engine="InnoDB",
    )
    op.create_index("ix_saga_step_logs_saga_id", "saga_step_logs", ["saga_id"])
    op.create_table(
        "saga_idempotency_keys",
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("result_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("idempotency_key"),
        mysql_engine="InnoDB",
    )
    op.create_table(
        "saga_dead_letters",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("saga_id", sa.Uuid(), nullable=False),
        sa.Column("failed_step_index", sa.Integer(), nullable=False),
        sa.Column("failed_step_name", sa.String(length=100), nullable=False),
        sa.Column("exception_trace", sa.Text(), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("resolved", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["saga_id"], ["saga_executions.saga_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("saga_id"),
        mysql_engine="InnoDB",
    )
    op.create_index("ix_saga_dead_letters_saga_id", "saga_dead_letters", ["saga_id"])
    op.create_table(
        "transactional_outbox",
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("aggregate_type", sa.String(length=100), nullable=False),
        sa.Column("aggregate_id", sa.String(length=100), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("event_id"),
        mysql_engine="InnoDB",
    )
    op.create_index("ix_transactional_outbox_event_type", "transactional_outbox", ["event_type"])
    op.create_index("ix_transactional_outbox_aggregate_id", "transactional_outbox", ["aggregate_id"])


def downgrade() -> None:
    op.drop_index("ix_transactional_outbox_aggregate_id", table_name="transactional_outbox")
    op.drop_index("ix_transactional_outbox_event_type", table_name="transactional_outbox")
    op.drop_table("transactional_outbox")
    op.drop_index("ix_saga_dead_letters_saga_id", table_name="saga_dead_letters")
    op.drop_table("saga_dead_letters")
    op.drop_table("saga_idempotency_keys")
    op.drop_index("ix_saga_step_logs_saga_id", table_name="saga_step_logs")
    op.drop_table("saga_step_logs")
    op.drop_index("ix_saga_executions_correlation_id", table_name="saga_executions")
    op.drop_table("saga_executions")
