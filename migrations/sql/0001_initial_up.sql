CREATE TABLE users (
    id VARCHAR(36) PRIMARY KEY,
    email VARCHAR(320) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('admin','editor','approver','viewer')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE workflows (
    id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    current_version INTEGER NOT NULL CHECK (current_version >= 1),
    owner_id VARCHAR(36) NOT NULL REFERENCES users(id),
    webhook_token VARCHAR(64) NOT NULL UNIQUE,
    webhook_secret_encrypted TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ,
    deleted_at TIMESTAMPTZ
);

CREATE TABLE workflow_versions (
    id VARCHAR(36) PRIMARY KEY,
    workflow_id VARCHAR(36) NOT NULL REFERENCES workflows(id),
    version INTEGER NOT NULL,
    definition JSONB NOT NULL,
    created_by VARCHAR(36) NOT NULL REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL,
    UNIQUE (workflow_id, version)
);

CREATE TABLE executions (
    id VARCHAR(36) PRIMARY KEY,
    workflow_id VARCHAR(36) NOT NULL REFERENCES workflows(id),
    version INTEGER NOT NULL,
    status VARCHAR(20) NOT NULL CHECK (status IN
        ('queued','running','waiting','awaiting_approval','succeeded','failed','rejected','cancelled')),
    trigger_type VARCHAR(20) NOT NULL,
    trigger_payload JSONB NOT NULL,
    idempotency_key VARCHAR(400),
    payload_hash VARCHAR(64),
    cancel_requested BOOLEAN NOT NULL DEFAULT FALSE,
    resume_at TIMESTAMPTZ,
    lease_owner VARCHAR(36),
    lease_expires_at TIMESTAMPTZ,
    error TEXT,
    orchestrator VARCHAR(20),
    created_by VARCHAR(36) REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    UNIQUE (workflow_id, idempotency_key)
);
CREATE INDEX ix_executions_status_resume ON executions (status, resume_at);
CREATE INDEX ix_executions_workflow_created ON executions (workflow_id, created_at);

CREATE TABLE step_executions (
    id VARCHAR(36) PRIMARY KEY,
    execution_id VARCHAR(36) NOT NULL REFERENCES executions(id) ON DELETE CASCADE,
    node_id VARCHAR(64) NOT NULL,
    node_type VARCHAR(40) NOT NULL,
    status VARCHAR(20) NOT NULL CHECK (status IN
        ('pending','running','retrying','waiting','succeeded','failed','skipped','rejected')),
    attempts INTEGER NOT NULL DEFAULT 0,
    input JSONB,
    output JSONB,
    error TEXT,
    branch VARCHAR(20),
    created_at TIMESTAMPTZ NOT NULL,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    UNIQUE (execution_id, node_id)
);

CREATE TABLE approvals (
    id VARCHAR(36) PRIMARY KEY,
    execution_id VARCHAR(36) NOT NULL REFERENCES executions(id) ON DELETE CASCADE,
    node_id VARCHAR(64) NOT NULL,
    status VARCHAR(20) NOT NULL CHECK (status IN ('pending','approved','rejected','expired','cancelled')),
    title TEXT NOT NULL,
    details JSONB,
    required_role VARCHAR(20) NOT NULL,
    decided_by VARCHAR(36) REFERENCES users(id),
    comment TEXT,
    expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL,
    decided_at TIMESTAMPTZ,
    UNIQUE (execution_id, node_id)
);
CREATE INDEX ix_approvals_status ON approvals (status, expires_at);

CREATE TABLE schedules (
    id VARCHAR(36) PRIMARY KEY,
    workflow_id VARCHAR(36) NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    cron VARCHAR(100),
    interval_seconds INTEGER,
    payload JSONB,
    next_run_at TIMESTAMPTZ NOT NULL,
    last_run_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL,
    UNIQUE (workflow_id, position)
);
CREATE INDEX ix_schedules_next ON schedules (next_run_at);

CREATE TABLE secrets (
    id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(64) NOT NULL UNIQUE,
    value_encrypted TEXT NOT NULL,
    allowed_hosts JSONB NOT NULL,
    created_by VARCHAR(36) NOT NULL REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE execution_logs (
    id VARCHAR(36) PRIMARY KEY,
    execution_id VARCHAR(36) NOT NULL REFERENCES executions(id) ON DELETE CASCADE,
    node_id VARCHAR(64),
    level VARCHAR(10) NOT NULL,
    message TEXT NOT NULL,
    data JSONB,
    created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX ix_logs_execution ON execution_logs (execution_id, created_at);

CREATE TABLE audit_events (
    id VARCHAR(36) PRIMARY KEY,
    actor_id VARCHAR(36) REFERENCES users(id),
    action VARCHAR(60) NOT NULL,
    entity_type VARCHAR(30) NOT NULL,
    entity_id VARCHAR(36) NOT NULL,
    data JSONB,
    created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX ix_audit_created ON audit_events (created_at);

CREATE TABLE llm_calls (
    id VARCHAR(36) PRIMARY KEY,
    execution_id VARCHAR(36) NOT NULL REFERENCES executions(id) ON DELETE CASCADE,
    node_id VARCHAR(64) NOT NULL,
    provider VARCHAR(40) NOT NULL,
    model VARCHAR(100) NOT NULL,
    is_mock BOOLEAN NOT NULL,
    latency_ms INTEGER NOT NULL,
    input_tokens INTEGER,
    output_tokens INTEGER,
    estimated_cost_usd DOUBLE PRECISION,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE notifications (
    id VARCHAR(36) PRIMARY KEY,
    execution_id VARCHAR(36) NOT NULL REFERENCES executions(id) ON DELETE CASCADE,
    node_id VARCHAR(64) NOT NULL,
    channel VARCHAR(20) NOT NULL,
    recipient TEXT NOT NULL,
    subject TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL,
    adapter VARCHAR(20) NOT NULL,
    delivered BOOLEAN NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);
