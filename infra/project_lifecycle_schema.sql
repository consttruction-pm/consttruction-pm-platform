-- PostgreSQL persistence for the authenticated project lifecycle boundary.
-- The application service remains authoritative for authorization semantics.
CREATE TABLE IF NOT EXISTS project_lifecycle_sessions (
    session_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    roles_json TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS project_lifecycle_projects (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    name TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0 CHECK (revision >= 0),
    description TEXT NOT NULL DEFAULT '',
    start_date DATE,
    date_system TEXT NOT NULL DEFAULT 'gregorian'
        CHECK (date_system IN ('gregorian', 'jalali')),
    primary_calendar_id TEXT,
    settings_revision INTEGER NOT NULL DEFAULT 0 CHECK (settings_revision >= 0),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'inactive', 'planned', 'what_if')),
    business_domain TEXT NOT NULL DEFAULT ''
        CHECK (business_domain IN ('', 'construction', 'oil_gas', 'infrastructure',
                                   'industrial', 'energy', 'other')),
    obs_responsible_manager TEXT NOT NULL DEFAULT '',
    website_url TEXT NOT NULL DEFAULT '',
    default_activity_type TEXT NOT NULL DEFAULT 'Task Dependent',
    default_percent_complete_type TEXT NOT NULL DEFAULT 'DURATION',
    activity_id_prefix TEXT NOT NULL DEFAULT '',
    activity_id_suffix TEXT NOT NULL DEFAULT '',
    activity_id_increment INTEGER NOT NULL DEFAULT 10
        CHECK (activity_id_increment BETWEEN 1 AND 10000),
    increment_activity_id BOOLEAN NOT NULL DEFAULT FALSE,
    checkout_state TEXT NOT NULL DEFAULT 'checked_in'
        CHECK (checkout_state IN ('checked_in', 'checked_out')),
    checked_out_by TEXT NOT NULL DEFAULT '',
    checked_out_at TIMESTAMPTZ,
    default_duration_type TEXT NOT NULL DEFAULT 'Fixed Duration & Units',
    default_cost_account_id TEXT NOT NULL DEFAULT '',
    obs_id TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (tenant_id, project_id)
);

-- Existing installations predate project metadata; upgrade in place.
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS description TEXT NOT NULL DEFAULT '';
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS start_date DATE;
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS date_system TEXT NOT NULL DEFAULT 'gregorian';
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS primary_calendar_id TEXT;
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS settings_revision INTEGER NOT NULL DEFAULT 0;
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active';
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS business_domain TEXT NOT NULL DEFAULT '';
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS obs_responsible_manager TEXT NOT NULL DEFAULT '';
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS website_url TEXT NOT NULL DEFAULT '';
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS default_activity_type TEXT NOT NULL DEFAULT 'Task Dependent';
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS default_percent_complete_type TEXT NOT NULL DEFAULT 'DURATION';
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS activity_id_prefix TEXT NOT NULL DEFAULT '';
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS activity_id_suffix TEXT NOT NULL DEFAULT '';
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS activity_id_increment INTEGER NOT NULL DEFAULT 10;
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS increment_activity_id BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS checkout_state TEXT NOT NULL DEFAULT 'checked_in';
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS checked_out_by TEXT NOT NULL DEFAULT '';
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS checked_out_at TIMESTAMPTZ;
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS default_duration_type TEXT NOT NULL DEFAULT 'Fixed Duration & Units';
ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS default_cost_account_id TEXT NOT NULL DEFAULT '';

ALTER TABLE project_lifecycle_projects
    ADD COLUMN IF NOT EXISTS obs_id TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS project_lifecycle_memberships (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    project_role TEXT NOT NULL DEFAULT 'viewer',
    PRIMARY KEY (tenant_id, project_id, user_id),
    FOREIGN KEY (tenant_id, project_id)
        REFERENCES project_lifecycle_projects(tenant_id, project_id)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_project_lifecycle_memberships_user
    ON project_lifecycle_memberships (tenant_id, user_id);
ALTER TABLE project_lifecycle_memberships
    ADD COLUMN IF NOT EXISTS project_role TEXT NOT NULL DEFAULT 'viewer';

CREATE TABLE IF NOT EXISTS project_org_binding (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    organization_id TEXT NOT NULL,
    linked_by_user_id TEXT NOT NULL DEFAULT '',
    linked_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (tenant_id, project_id),
    FOREIGN KEY (tenant_id, project_id)
        REFERENCES project_lifecycle_projects(tenant_id, project_id)
        ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_project_org_binding_organization
    ON project_org_binding (tenant_id, organization_id);

CREATE TABLE IF NOT EXISTS project_lifecycle_status_event (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    event_id TEXT NOT NULL,
    from_status TEXT NOT NULL,
    to_status TEXT NOT NULL,
    actor_user_id TEXT NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL,
    settings_revision INTEGER NOT NULL CHECK (settings_revision >= 0),
    PRIMARY KEY (tenant_id, project_id, event_id),
    FOREIGN KEY (tenant_id, project_id)
        REFERENCES project_lifecycle_projects(tenant_id, project_id)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_project_lifecycle_status_event
    ON project_lifecycle_status_event (tenant_id, project_id, settings_revision);

CREATE TABLE IF NOT EXISTS project_lifecycle_defaults_event (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    event_id TEXT NOT NULL,
    activity_id TEXT NOT NULL,
    applied_activity_type TEXT NOT NULL DEFAULT '',
    applied_percent_complete_type TEXT NOT NULL DEFAULT '',
    applied_duration_type TEXT NOT NULL DEFAULT '',
    applied_cost_account_id TEXT NOT NULL DEFAULT '',
    actor_user_id TEXT NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (tenant_id, project_id, event_id),
    FOREIGN KEY (tenant_id, project_id)
        REFERENCES project_lifecycle_projects(tenant_id, project_id)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_project_lifecycle_defaults_event
    ON project_lifecycle_defaults_event (tenant_id, project_id, recorded_at);

-- Registry of shared reference projects. The project list/get queries union this
-- table in, so it must exist wherever this schema is applied.
CREATE TABLE IF NOT EXISTS cubi_reference_project (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    project_revision BIGINT NOT NULL,
    registered_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id)
);
