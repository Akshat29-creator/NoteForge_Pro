"""Initial PostgreSQL 17 + pgvector schema, FORCE RLS policies, audit triggers, and restricted roles.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-20
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

RLS_TABLES = [
    "sessions",
    "recovery_codes",
    "projects",
    "documents",
    "versions",
    "chunks",
    "facts",
    "jobs",
    "job_events",
    "objects",
    "figures",
    "templates",
    "preferences",
]


def _exec_stmts(sql_blob: str) -> None:
    """Execute SQL statements one-by-one (required by asyncpg), respecting $$ dollar-quoted bodies."""
    buf: list[str] = []
    in_dollar = False
    for line in sql_blob.splitlines():
        if "$$" in line and line.count("$$") % 2 == 1:
            in_dollar = not in_dollar
        buf.append(line)
        if not in_dollar and line.rstrip().endswith(";"):
            stmt = "\n".join(buf).strip().rstrip(";").strip()
            if stmt:
                op.execute(stmt)
            buf = []
    tail = "\n".join(buf).strip().rstrip(";").strip()
    if tail:
        op.execute(tail)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # 1. Identities (strictly separated)
    _exec_stmts("""
        CREATE TABLE users (
            id UUID PRIMARY KEY,
            username VARCHAR(64) NOT NULL UNIQUE,
            email VARCHAR(255) UNIQUE,
            display_name VARCHAR(120) NOT NULL DEFAULT '',
            password_hash TEXT NOT NULL,
            is_active BOOLEAN NOT NULL DEFAULT true,
            is_guest BOOLEAN NOT NULL DEFAULT false,
            failed_attempts INTEGER NOT NULL DEFAULT 0,
            locked_until TIMESTAMPTZ,
            last_seen_at TIMESTAMPTZ,
            deleted_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_users_username ON users (username);

        CREATE TABLE admins (
            id UUID PRIMARY KEY,
            username VARCHAR(64) NOT NULL UNIQUE,
            display_name VARCHAR(120) NOT NULL DEFAULT '',
            password_hash TEXT NOT NULL,
            role VARCHAR(16) NOT NULL DEFAULT 'admin' CHECK (role IN ('owner', 'admin', 'support')),
            status VARCHAR(16) NOT NULL DEFAULT 'active' CHECK (status IN ('pending', 'active', 'disabled')),
            must_change_password BOOLEAN NOT NULL DEFAULT true,
            totp_secret_enc TEXT,
            totp_enrolled BOOLEAN NOT NULL DEFAULT false,
            backup_codes_hash JSONB NOT NULL DEFAULT '[]'::jsonb,
            failed_attempts INTEGER NOT NULL DEFAULT 0,
            locked_until TIMESTAMPTZ,
            last_login_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_admins_username ON admins (username);

        CREATE TABLE sessions (
            id UUID PRIMARY KEY,
            user_id UUID REFERENCES users(id) ON DELETE CASCADE,
            admin_id UUID REFERENCES admins(id) ON DELETE CASCADE,
            principal_type VARCHAR(16) NOT NULL DEFAULT 'user' CHECK (principal_type IN ('user', 'admin')),
            token_hash VARCHAR(128) NOT NULL UNIQUE,
            ip_address VARCHAR(64) NOT NULL DEFAULT '',
            user_agent VARCHAR(256) NOT NULL DEFAULT '',
            step_up_until TIMESTAMPTZ,
            idle_expires_at TIMESTAMPTZ NOT NULL,
            expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_sessions_user_id ON sessions (user_id);
        CREATE INDEX ix_sessions_admin_id ON sessions (admin_id);
        CREATE INDEX ix_sessions_expires_at ON sessions (expires_at);

        CREATE TABLE recovery_codes (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            code_hash VARCHAR(128) NOT NULL,
            used_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_recovery_codes_user_id ON recovery_codes (user_id);

        CREATE TABLE projects (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title VARCHAR(240) NOT NULL,
            folder VARCHAR(120) NOT NULL DEFAULT 'General',
            tags JSONB NOT NULL DEFAULT '[]'::jsonb,
            note_mode VARCHAR(64) NOT NULL DEFAULT 'auto',
            cs_domain VARCHAR(64),
            theme VARCHAR(64) NOT NULL DEFAULT 'auto',
            language VARCHAR(32) NOT NULL DEFAULT 'auto',
            deleted_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_projects_user_updated ON projects (user_id, updated_at DESC);

        CREATE TABLE documents (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            project_id UUID NOT NULL UNIQUE REFERENCES projects(id) ON DELETE CASCADE,
            markdown TEXT NOT NULL DEFAULT '',
            word_count INTEGER NOT NULL DEFAULT 0,
            page_count INTEGER,
            provenance_state VARCHAR(32) NOT NULL DEFAULT 'general_knowledge',
            search_tsv TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', coalesce(markdown, ''))) STORED,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_documents_user_id ON documents (user_id);
        CREATE INDEX ix_documents_tsv_gin ON documents USING GIN (search_tsv);

        CREATE TABLE versions (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            markdown TEXT NOT NULL,
            summary VARCHAR(240) NOT NULL DEFAULT '',
            page_count INTEGER,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_versions_user_proj ON versions (user_id, project_id, created_at DESC);

        CREATE TABLE chunks (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            chunk_code VARCHAR(32) NOT NULL,
            content TEXT NOT NULL,
            content_hash VARCHAR(64) NOT NULL,
            embedding vector(768),
            search_tsv TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', coalesce(content, ''))) STORED,
            meta JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_chunks_user_proj ON chunks (user_id, project_id);
        CREATE INDEX ix_chunks_hash ON chunks (content_hash);
        CREATE INDEX ix_chunks_tsv_gin ON chunks USING GIN (search_tsv);
        CREATE INDEX ix_chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);

        CREATE TABLE facts (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            fact_code VARCHAR(24) NOT NULL,
            kind VARCHAR(32) NOT NULL DEFAULT 'definition',
            statement TEXT NOT NULL,
            source_chunk VARCHAR(64) NOT NULL DEFAULT '',
            importance INTEGER NOT NULL DEFAULT 2,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_facts_user_proj ON facts (user_id, project_id);

        CREATE TABLE jobs (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            project_id UUID REFERENCES projects(id) ON DELETE SET NULL,
            job_type VARCHAR(48) NOT NULL DEFAULT 'pipeline_run',
            status VARCHAR(24) NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'done', 'error', 'cancelled')),
            model_used VARCHAR(120) NOT NULL DEFAULT '',
            error_code VARCHAR(64),
            gpu_seconds DOUBLE PRECISION NOT NULL DEFAULT 0.0,
            duration_ms INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_jobs_user_status ON jobs (user_id, status);

        CREATE TABLE job_events (
            id BIGSERIAL PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            job_id UUID NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            stage VARCHAR(48) NOT NULL,
            event_type VARCHAR(32) NOT NULL,
            payload JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_job_events_job_id ON job_events (job_id, id);

        CREATE TABLE objects (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            project_id UUID REFERENCES projects(id) ON DELETE CASCADE,
            bucket VARCHAR(120) NOT NULL,
            object_key VARCHAR(512) NOT NULL UNIQUE,
            filename VARCHAR(255) NOT NULL DEFAULT '',
            content_type VARCHAR(120) NOT NULL DEFAULT 'application/octet-stream',
            size_bytes BIGINT NOT NULL DEFAULT 0,
            sha256 VARCHAR(64) NOT NULL,
            is_temp BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_objects_user_proj ON objects (user_id, project_id);
        CREATE INDEX ix_objects_sha256 ON objects (sha256);

        CREATE TABLE figures (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            object_id UUID REFERENCES objects(id) ON DELETE SET NULL,
            slot_id VARCHAR(120) NOT NULL,
            section_title VARCHAR(240) NOT NULL DEFAULT '',
            purpose VARCHAR(32) NOT NULL DEFAULT 'analogy',
            concept TEXT NOT NULL DEFAULT '',
            prompt TEXT NOT NULL DEFAULT '',
            style_lock TEXT NOT NULL DEFAULT '',
            seed BIGINT NOT NULL DEFAULT 0,
            checkpoint VARCHAR(160) NOT NULL DEFAULT '',
            workflow_hash VARCHAR(64) NOT NULL DEFAULT '',
            candidate_idx INTEGER NOT NULL DEFAULT 0,
            gen_ms INTEGER NOT NULL DEFAULT 0,
            checks JSONB NOT NULL DEFAULT '{}'::jsonb,
            vision JSONB NOT NULL DEFAULT '{}'::jsonb,
            decision VARCHAR(32) NOT NULL DEFAULT 'candidate',
            locked BOOLEAN NOT NULL DEFAULT false,
            size_pct INTEGER NOT NULL DEFAULT 60,
            caption TEXT NOT NULL DEFAULT '',
            alt_text TEXT NOT NULL DEFAULT '',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_figures_user_proj_slot ON figures (user_id, project_id, slot_id);

        CREATE TABLE templates (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name VARCHAR(120) NOT NULL,
            config JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_templates_user_id ON templates (user_id);

        CREATE TABLE preferences (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            pref_key VARCHAR(120) NOT NULL,
            pref_value JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_preferences_user_key UNIQUE (user_id, pref_key)
        );
        CREATE INDEX ix_preferences_user_id ON preferences (user_id);

        CREATE TABLE invites (
            id UUID PRIMARY KEY,
            invite_type VARCHAR(16) NOT NULL CHECK (invite_type IN ('user', 'admin')),
            target_role VARCHAR(16) NOT NULL DEFAULT 'user',
            code_hash VARCHAR(128) NOT NULL UNIQUE,
            created_by_admin_id UUID REFERENCES admins(id) ON DELETE SET NULL,
            max_uses INTEGER NOT NULL DEFAULT 1,
            uses_count INTEGER NOT NULL DEFAULT 0,
            expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE audit_log (
            id BIGSERIAL PRIMARY KEY,
            actor_type VARCHAR(16) NOT NULL,
            actor_id VARCHAR(64) NOT NULL,
            action VARCHAR(120) NOT NULL,
            target VARCHAR(120) NOT NULL DEFAULT '',
            ip_address VARCHAR(64) NOT NULL DEFAULT '',
            success BOOLEAN NOT NULL DEFAULT true,
            details JSONB NOT NULL DEFAULT '{}'::jsonb,
            prev_hash VARCHAR(64) NOT NULL DEFAULT 'GENESIS',
            entry_hash VARCHAR(64) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_audit_log_action ON audit_log (action);
        CREATE INDEX ix_audit_log_created_at ON audit_log (created_at DESC);

        CREATE TABLE settings (
            id UUID PRIMARY KEY,
            setting_key VARCHAR(120) NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            value JSONB NOT NULL DEFAULT '{}'::jsonb,
            updated_by_admin_id UUID REFERENCES admins(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_settings_key_ver ON settings (setting_key, version DESC);

        CREATE TABLE feature_flags (
            key VARCHAR(80) PRIMARY KEY,
            enabled BOOLEAN NOT NULL DEFAULT true,
            role_overrides JSONB NOT NULL DEFAULT '{}'::jsonb,
            description TEXT NOT NULL DEFAULT '',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE quotas (
            user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            storage_quota_bytes BIGINT NOT NULL DEFAULT 2147483648,
            jobs_per_day INTEGER NOT NULL DEFAULT 50,
            gpu_seconds_per_day INTEGER NOT NULL DEFAULT 1800,
            max_pages INTEGER NOT NULL DEFAULT 40,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE eval_runs (
            id UUID PRIMARY KEY,
            suite_name VARCHAR(80) NOT NULL,
            prompt_version VARCHAR(64) NOT NULL DEFAULT '',
            model_name VARCHAR(120) NOT NULL DEFAULT '',
            metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
            passed BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_eval_runs_suite ON eval_runs (suite_name, created_at DESC);
    """)

    # 2. Enforce append-only audit_log & automatic admin table audit trigger (NEVER logs secrets!)
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    _exec_stmts("""
        CREATE OR REPLACE FUNCTION fn_audit_log_immutable()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'audit_log is append-only; % is forbidden', TG_OP;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER trg_audit_log_no_update_delete
            BEFORE UPDATE OR DELETE ON audit_log
            FOR EACH ROW EXECUTE FUNCTION fn_audit_log_immutable();

        CREATE OR REPLACE FUNCTION fn_audit_admins_change()
        RETURNS TRIGGER AS $$
        DECLARE
            v_prev TEXT;
            v_action TEXT;
            v_target TEXT;
            v_details JSONB;
            v_hash TEXT;
        BEGIN
            SELECT entry_hash INTO v_prev FROM audit_log ORDER BY id DESC LIMIT 1;
            IF v_prev IS NULL THEN v_prev := 'GENESIS'; END IF;
            v_action := 'admin.db_' || lower(TG_OP);
            IF TG_OP = 'DELETE' THEN
                v_target := OLD.id::text;
                v_details := jsonb_build_object('username', OLD.username, 'role', OLD.role, 'status', OLD.status);
            ELSE
                v_target := NEW.id::text;
                v_details := jsonb_build_object(
                    'username', NEW.username,
                    'role', NEW.role,
                    'status', NEW.status,
                    'must_change_password', NEW.must_change_password,
                    'totp_enrolled', NEW.totp_enrolled
                );
            END IF;
            v_hash := encode(digest(v_prev || '|db_trigger|postgres|' || v_action || '|' || v_target || '|' || v_details::text, 'sha256'), 'hex');
            INSERT INTO audit_log (actor_type, actor_id, action, target, ip_address, success, details, prev_hash, entry_hash)
            VALUES ('db_trigger', 'postgres', v_action, v_target, '', true, v_details, v_prev, v_hash);
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        CREATE EXTENSION IF NOT EXISTS pgcrypto;

        CREATE TRIGGER trg_admins_audit
            AFTER INSERT OR UPDATE OR DELETE ON admins
            FOR EACH ROW EXECUTE FUNCTION fn_audit_admins_change();
    """)

    # 3. Metadata-only Admin views (ZERO user content columns!)
    _exec_stmts("""
        CREATE VIEW admin_meta_users AS
            SELECT id, username, display_name, is_active, is_guest, failed_attempts, locked_until, last_seen_at, deleted_at, created_at
            FROM users;

        CREATE VIEW admin_meta_projects AS
            SELECT id, user_id, note_mode, cs_domain, theme, language, created_at, updated_at, deleted_at
            FROM projects;

        CREATE VIEW admin_meta_jobs AS
            SELECT id, user_id, project_id, job_type, status, model_used, error_code, gpu_seconds, duration_ms, created_at, updated_at
            FROM jobs;

        CREATE VIEW admin_meta_objects AS
            SELECT id, user_id, project_id, bucket, content_type, size_bytes, is_temp, created_at
            FROM objects;
    """)

    # 4. ENABLE + FORCE ROW-LEVEL SECURITY on EVERY per-user table
    for tbl in RLS_TABLES:
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""CREATE POLICY {tbl}_tenant_isolation ON {tbl}
                USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
                WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)"""
        )

    # 5. Least-privilege GRANTs (guarded so migrations also work cleanly in standalone test DBs)
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'noteforge_app') THEN
                GRANT USAGE ON SCHEMA public TO noteforge_app;
                GRANT SELECT, INSERT, UPDATE, DELETE ON users, sessions, recovery_codes, projects, documents, versions, chunks, facts, jobs, job_events, objects, figures, templates, preferences, quotas TO noteforge_app;
                GRANT SELECT, INSERT, UPDATE ON admins, invites, settings, feature_flags, eval_runs TO noteforge_app;
                GRANT SELECT, INSERT ON audit_log TO noteforge_app;
                GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO noteforge_app;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'noteforge_admin_meta') THEN
                GRANT USAGE ON SCHEMA public TO noteforge_admin_meta;
                GRANT SELECT ON admin_meta_users, admin_meta_projects, admin_meta_jobs, admin_meta_objects TO noteforge_admin_meta;
                GRANT SELECT, INSERT, UPDATE ON admins, invites, settings, feature_flags, quotas, eval_runs TO noteforge_admin_meta;
                GRANT SELECT, INSERT ON audit_log TO noteforge_admin_meta;
                GRANT USAGE, SELECT ON SEQUENCE audit_log_id_seq TO noteforge_admin_meta;
                REVOKE ALL ON projects, documents, versions, chunks, facts, figures, objects FROM noteforge_admin_meta;
            END IF;
        END
        $$;
    """)


def downgrade() -> None:
    for tbl in reversed(RLS_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON {tbl}")
        op.execute(f"ALTER TABLE IF EXISTS {tbl} DISABLE ROW LEVEL SECURITY")
    op.execute("DROP VIEW IF EXISTS admin_meta_objects, admin_meta_jobs, admin_meta_projects, admin_meta_users")
    op.execute("DROP TRIGGER IF EXISTS trg_admins_audit ON admins")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_log_no_update_delete ON audit_log")
    op.execute("DROP FUNCTION IF EXISTS fn_audit_admins_change(), fn_audit_log_immutable()")
    for t in [
        "eval_runs", "quotas", "feature_flags", "settings", "audit_log", "invites",
        "preferences", "templates", "figures", "objects", "job_events", "jobs",
        "facts", "chunks", "versions", "documents", "projects",
        "recovery_codes", "sessions", "admins", "users",
    ]:
        op.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
