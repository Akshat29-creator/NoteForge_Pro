"""Full app parity tables & columns + FORCE RLS policies + zero-content admin metadata views.

Revision ID: 0002_full_app_parity
Revises: 0001_initial
Create Date: 2026-12-20
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0002_full_app_parity"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_RLS_TABLES = [
    "messages",
    "sources",
    "document_pages",
    "extraction_cache",
    "prompt_feedback",
    "trace_spans",
]


def _exec_stmts(sql_block: str) -> None:
    stmts: list[str] = []
    buf: list[str] = []
    in_dollar = False
    i = 0
    n = len(sql_block)
    while i < n:
        if sql_block[i : i + 2] == "$$":
            in_dollar = not in_dollar
            buf.append("$$")
            i += 2
            continue
        ch = sql_block[i]
        if ch == ";" and not in_dollar:
            stmt = "".join(buf).strip()
            if stmt:
                stmts.append(stmt)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        stmts.append(tail)
    for stmt in stmts:
        op.execute(stmt)


def upgrade() -> None:
    # 1. Parity columns on existing tables
    _exec_stmts("""
        ALTER TABLE users
            ADD COLUMN IF NOT EXISTS avatar VARCHAR(120) NOT NULL DEFAULT '',
            ADD COLUMN IF NOT EXISTS onboarding_done BOOLEAN NOT NULL DEFAULT false,
            ADD COLUMN IF NOT EXISTS default_model VARCHAR(120),
            ADD COLUMN IF NOT EXISTS default_theme VARCHAR(64),
            ADD COLUMN IF NOT EXISTS gpu_seconds DOUBLE PRECISION NOT NULL DEFAULT 0.0;

        ALTER TABLE sessions
            ADD COLUMN IF NOT EXISTS csrf_token VARCHAR(128) NOT NULL DEFAULT '',
            ADD COLUMN IF NOT EXISTS remember_me BOOLEAN NOT NULL DEFAULT false,
            ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now();

        ALTER TABLE admins
            ADD COLUMN IF NOT EXISTS temp_reset_hash TEXT,
            ADD COLUMN IF NOT EXISTS invited_by VARCHAR(120),
            ADD COLUMN IF NOT EXISTS invite_ip VARCHAR(64) NOT NULL DEFAULT '',
            ADD COLUMN IF NOT EXISTS activated_at TIMESTAMPTZ;

        ALTER TABLE objects
            ADD COLUMN IF NOT EXISTS kind VARCHAR(32) NOT NULL DEFAULT 'upload',
            ADD COLUMN IF NOT EXISTS original_name VARCHAR(255) NOT NULL DEFAULT '';

        ALTER TABLE jobs
            ADD COLUMN IF NOT EXISTS request_id VARCHAR(128),
            ADD COLUMN IF NOT EXISTS progress JSONB NOT NULL DEFAULT '{}'::jsonb;
    """)

    # 2. New per-user content & runtime tables (ALL protected by FORCE RLS)
    _exec_stmts("""
        CREATE TABLE IF NOT EXISTS messages (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            role VARCHAR(16) NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
            content TEXT NOT NULL DEFAULT '',
            model VARCHAR(120),
            stats JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS ix_messages_user_proj ON messages (user_id, project_id, created_at);

        CREATE TABLE IF NOT EXISTS sources (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            object_id UUID REFERENCES objects(id) ON DELETE SET NULL,
            filename VARCHAR(255) NOT NULL,
            source_type VARCHAR(48) NOT NULL,
            mime_type VARCHAR(120),
            size_bytes BIGINT NOT NULL DEFAULT 0,
            language VARCHAR(32),
            est_tokens INTEGER NOT NULL DEFAULT 0,
            warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
            meta JSONB NOT NULL DEFAULT '{}'::jsonb,
            extracted_text TEXT NOT NULL DEFAULT '',
            include_mode VARCHAR(32) NOT NULL DEFAULT 'must_include',
            caption TEXT,
            content_hash VARCHAR(64),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS ix_sources_user_proj ON sources (user_id, project_id, created_at);

        CREATE TABLE IF NOT EXISTS document_pages (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            page_number INTEGER NOT NULL,
            title VARCHAR(240),
            content_text TEXT NOT NULL DEFAULT '',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (project_id, page_number)
        );
        CREATE INDEX IF NOT EXISTS ix_doc_pages_user_proj ON document_pages (user_id, project_id);

        CREATE TABLE IF NOT EXISTS extraction_cache (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            content_hash VARCHAR(64) NOT NULL,
            source_type VARCHAR(48) NOT NULL,
            payload JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (user_id, content_hash)
        );

        CREATE TABLE IF NOT EXISTS prompt_feedback (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            project_id UUID REFERENCES projects(id) ON DELETE CASCADE,
            note_mode VARCHAR(64) NOT NULL DEFAULT '',
            rating INTEGER NOT NULL DEFAULT 0,
            feedback JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS ix_prompt_feedback_user ON prompt_feedback (user_id, created_at DESC);

        CREATE TABLE IF NOT EXISTS trace_spans (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            run_id VARCHAR(128) NOT NULL,
            stage VARCHAR(64) NOT NULL,
            status VARCHAR(24) NOT NULL DEFAULT 'ok',
            latency_ms DOUBLE PRECISION NOT NULL DEFAULT 0.0,
            prompt_tokens INTEGER NOT NULL DEFAULT 0,
            response_tokens INTEGER NOT NULL DEFAULT 0,
            retries INTEGER NOT NULL DEFAULT 0,
            cache_hit BOOLEAN NOT NULL DEFAULT false,
            num_ctx INTEGER NOT NULL DEFAULT 0,
            meta JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS ix_trace_spans_user_run ON trace_spans (user_id, run_id, created_at);
    """)

    # 3. Admin-only operational tables (no user content)
    _exec_stmts("""
        CREATE TABLE IF NOT EXISTS admin_notifications (
            id UUID PRIMARY KEY,
            title VARCHAR(200) NOT NULL,
            body TEXT NOT NULL DEFAULT '',
            severity VARCHAR(24) NOT NULL DEFAULT 'info',
            category VARCHAR(48) NOT NULL DEFAULT 'system',
            is_read BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS ix_admin_notif_created ON admin_notifications (created_at DESC);

        CREATE TABLE IF NOT EXISTS admin_bootstrap_tokens (
            id UUID PRIMARY KEY,
            token_hash VARCHAR(128) NOT NULL UNIQUE,
            reason VARCHAR(32) NOT NULL DEFAULT 'reset_owner',
            expires_at TIMESTAMPTZ NOT NULL,
            used_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE IF NOT EXISTS user_invites (
            id UUID PRIMARY KEY,
            code_hash VARCHAR(128) NOT NULL UNIQUE,
            max_uses INTEGER NOT NULL DEFAULT 1,
            uses_count INTEGER NOT NULL DEFAULT 0,
            expires_at TIMESTAMPTZ,
            created_by_admin_id UUID REFERENCES admins(id) ON DELETE SET NULL,
            revoked_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
    """)

    # 4. ENABLE + FORCE ROW-LEVEL SECURITY on all new per-user tables
    for tbl in NEW_RLS_TABLES:
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""CREATE POLICY {tbl}_tenant_isolation ON {tbl}
                USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
                WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)"""
        )

    # 5. Refresh metadata-only admin views (strictly ZERO content columns!)
    op.execute("CREATE OR REPLACE VIEW admin_meta_projects AS SELECT id, user_id, note_mode, cs_domain, theme, language, created_at, updated_at, deleted_at FROM projects")
    op.execute("CREATE OR REPLACE VIEW admin_meta_objects AS SELECT id, user_id, project_id, bucket, content_type, size_bytes, is_temp, created_at, kind FROM objects")

    # 6. Least-privilege GRANTs (guarded so roles always stay strictly separated)
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'noteforge_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON messages, sources, document_pages, extraction_cache, prompt_feedback, trace_spans, admin_notifications, admin_bootstrap_tokens, user_invites TO noteforge_app;
                GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO noteforge_app;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'noteforge_admin_meta') THEN
                GRANT SELECT, INSERT, UPDATE ON admin_notifications, admin_bootstrap_tokens, user_invites TO noteforge_admin_meta;
                GRANT SELECT ON admin_meta_projects, admin_meta_objects TO noteforge_admin_meta;
                REVOKE ALL ON messages, sources, document_pages, extraction_cache, prompt_feedback, trace_spans FROM noteforge_admin_meta;
            END IF;
        END
        $$;
    """)


def downgrade() -> None:
    for tbl in reversed(NEW_RLS_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON {tbl}")
        op.execute(f"ALTER TABLE IF EXISTS {tbl} DISABLE ROW LEVEL SECURITY")
    for t in [
        "user_invites",
        "admin_bootstrap_tokens",
        "admin_notifications",
        "trace_spans",
        "prompt_feedback",
        "extraction_cache",
        "document_pages",
        "sources",
        "messages",
    ]:
        op.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    op.execute("ALTER TABLE jobs DROP COLUMN IF EXISTS progress, DROP COLUMN IF EXISTS request_id")
    op.execute("ALTER TABLE objects DROP COLUMN IF EXISTS original_name, DROP COLUMN IF EXISTS kind")
    op.execute("ALTER TABLE admins DROP COLUMN IF EXISTS activated_at, DROP COLUMN IF EXISTS invite_ip, DROP COLUMN IF EXISTS invited_by, DROP COLUMN IF EXISTS temp_reset_hash")
    op.execute("ALTER TABLE sessions DROP COLUMN IF EXISTS last_seen_at, DROP COLUMN IF EXISTS remember_me, DROP COLUMN IF EXISTS csrf_token")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS gpu_seconds, DROP COLUMN IF EXISTS default_theme, DROP COLUMN IF EXISTS default_model, DROP COLUMN IF EXISTS onboarding_done, DROP COLUMN IF EXISTS avatar")
