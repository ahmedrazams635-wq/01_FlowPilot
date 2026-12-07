"""SQLAlchemy models. The DDL (constraints, checks, indexes) lives in migrations/sql."""

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id = mapped_column(String(36), primary_key=True)
    email = mapped_column(String(320), unique=True, nullable=False)
    password_hash = mapped_column(String(255), nullable=False)
    role = mapped_column(String(20), nullable=False)
    is_active = mapped_column(Boolean, nullable=False)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)


class Workflow(Base):
    __tablename__ = "workflows"
    id = mapped_column(String(36), primary_key=True)
    name = mapped_column(String(200), nullable=False)
    description = mapped_column(Text, nullable=False)
    is_active = mapped_column(Boolean, nullable=False)
    current_version = mapped_column(Integer, nullable=False)
    owner_id = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    webhook_token = mapped_column(String(64), unique=True, nullable=False)
    webhook_secret_encrypted = mapped_column(Text, nullable=False)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at = mapped_column(DateTime(timezone=True), nullable=True)


class WorkflowVersion(Base):
    __tablename__ = "workflow_versions"
    __table_args__ = (UniqueConstraint("workflow_id", "version"),)
    id = mapped_column(String(36), primary_key=True)
    workflow_id = mapped_column(String(36), ForeignKey("workflows.id"), nullable=False)
    version = mapped_column(Integer, nullable=False)
    definition = mapped_column(JSONB(none_as_null=True), nullable=False)
    created_by = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)


class Execution(Base):
    __tablename__ = "executions"
    __table_args__ = (UniqueConstraint("workflow_id", "idempotency_key"),)
    id = mapped_column(String(36), primary_key=True)
    workflow_id = mapped_column(String(36), ForeignKey("workflows.id"), nullable=False)
    version = mapped_column(Integer, nullable=False)
    status = mapped_column(String(20), nullable=False)
    trigger_type = mapped_column(String(20), nullable=False)
    trigger_payload = mapped_column(JSONB(none_as_null=True), nullable=False)
    idempotency_key = mapped_column(String(400), nullable=True)
    payload_hash = mapped_column(String(64), nullable=True)
    cancel_requested = mapped_column(Boolean, nullable=False)
    resume_at = mapped_column(DateTime(timezone=True), nullable=True)
    lease_owner = mapped_column(String(36), nullable=True)
    lease_expires_at = mapped_column(DateTime(timezone=True), nullable=True)
    error = mapped_column(Text, nullable=True)
    orchestrator = mapped_column(String(20), nullable=True)
    created_by = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)
    started_at = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at = mapped_column(DateTime(timezone=True), nullable=True)


class StepExecution(Base):
    __tablename__ = "step_executions"
    __table_args__ = (UniqueConstraint("execution_id", "node_id"),)
    id = mapped_column(String(36), primary_key=True)
    execution_id = mapped_column(String(36), ForeignKey("executions.id"), nullable=False)
    node_id = mapped_column(String(64), nullable=False)
    node_type = mapped_column(String(40), nullable=False)
    status = mapped_column(String(20), nullable=False)
    attempts = mapped_column(Integer, nullable=False)
    input = mapped_column(JSONB(none_as_null=True), nullable=True)
    output = mapped_column(JSONB(none_as_null=True), nullable=True)
    error = mapped_column(Text, nullable=True)
    branch = mapped_column(String(20), nullable=True)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)
    started_at = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at = mapped_column(DateTime(timezone=True), nullable=True)


class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = (UniqueConstraint("execution_id", "node_id"),)
    id = mapped_column(String(36), primary_key=True)
    execution_id = mapped_column(String(36), ForeignKey("executions.id"), nullable=False)
    node_id = mapped_column(String(64), nullable=False)
    status = mapped_column(String(20), nullable=False)
    title = mapped_column(Text, nullable=False)
    details = mapped_column(JSONB(none_as_null=True), nullable=True)
    required_role = mapped_column(String(20), nullable=False)
    decided_by = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    comment = mapped_column(Text, nullable=True)
    expires_at = mapped_column(DateTime(timezone=True), nullable=True)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)
    decided_at = mapped_column(DateTime(timezone=True), nullable=True)


class Schedule(Base):
    __tablename__ = "schedules"
    __table_args__ = (UniqueConstraint("workflow_id", "position"),)
    id = mapped_column(String(36), primary_key=True)
    workflow_id = mapped_column(String(36), ForeignKey("workflows.id"), nullable=False)
    position = mapped_column(Integer, nullable=False)
    cron = mapped_column(String(100), nullable=True)
    interval_seconds = mapped_column(Integer, nullable=True)
    payload = mapped_column(JSONB(none_as_null=True), nullable=True)
    next_run_at = mapped_column(DateTime(timezone=True), nullable=False)
    last_run_at = mapped_column(DateTime(timezone=True), nullable=True)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)


class Secret(Base):
    __tablename__ = "secrets"
    id = mapped_column(String(36), primary_key=True)
    name = mapped_column(String(64), unique=True, nullable=False)
    value_encrypted = mapped_column(Text, nullable=False)
    allowed_hosts = mapped_column(JSONB(none_as_null=True), nullable=False)
    created_by = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)


class ExecutionLog(Base):
    __tablename__ = "execution_logs"
    id = mapped_column(String(36), primary_key=True)
    execution_id = mapped_column(String(36), ForeignKey("executions.id"), nullable=False)
    node_id = mapped_column(String(64), nullable=True)
    level = mapped_column(String(10), nullable=False)
    message = mapped_column(Text, nullable=False)
    data = mapped_column(JSONB(none_as_null=True), nullable=True)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id = mapped_column(String(36), primary_key=True)
    actor_id = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    action = mapped_column(String(60), nullable=False)
    entity_type = mapped_column(String(30), nullable=False)
    entity_id = mapped_column(String(36), nullable=False)
    data = mapped_column(JSONB(none_as_null=True), nullable=True)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)


class LLMCall(Base):
    __tablename__ = "llm_calls"
    id = mapped_column(String(36), primary_key=True)
    execution_id = mapped_column(String(36), ForeignKey("executions.id"), nullable=False)
    node_id = mapped_column(String(64), nullable=False)
    provider = mapped_column(String(40), nullable=False)
    model = mapped_column(String(100), nullable=False)
    is_mock = mapped_column(Boolean, nullable=False)
    latency_ms = mapped_column(Integer, nullable=False)
    input_tokens = mapped_column(Integer, nullable=True)
    output_tokens = mapped_column(Integer, nullable=True)
    estimated_cost_usd = mapped_column(Float, nullable=True)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)


class Notification(Base):
    __tablename__ = "notifications"
    id = mapped_column(String(36), primary_key=True)
    execution_id = mapped_column(String(36), ForeignKey("executions.id"), nullable=False)
    node_id = mapped_column(String(64), nullable=False)
    channel = mapped_column(String(20), nullable=False)
    recipient = mapped_column(Text, nullable=False)
    subject = mapped_column(Text, nullable=False)
    message = mapped_column(Text, nullable=False)
    adapter = mapped_column(String(20), nullable=False)
    delivered = mapped_column(Boolean, nullable=False)
    created_at = mapped_column(DateTime(timezone=True), nullable=False)


TABLES = {mapper.local_table.name: mapper.local_table for mapper in Base.registry.mappers}
