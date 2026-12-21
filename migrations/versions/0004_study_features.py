"""Phase 7 study tables (study_packs, flashcards, quiz_attempts, style_presets) with FORCE RLS.

Revision ID: 0004_study_features
Revises: 0003_sessions_rls_policy
Create Date: 2026-12-21
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0004_study_features"
down_revision: Union[str, None] = "0003_sessions_rls_policy"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STUDY_RLS_TABLES = [
    "study_packs",
    "flashcards",
    "quiz_attempts",
    "style_presets",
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
    _exec_stmts("""
        CREATE TABLE IF NOT EXISTS study_packs (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            title VARCHAR(240) NOT NULL DEFAULT '',
            payload JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (user_id, project_id)
        );
        CREATE INDEX IF NOT EXISTS ix_study_packs_user_proj ON study_packs (user_id, project_id);

        CREATE TABLE IF NOT EXISTS flashcards (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            card_key VARCHAR(128) NOT NULL,
            card_type VARCHAR(24) NOT NULL DEFAULT 'basic',
            topic VARCHAR(160) NOT NULL DEFAULT 'General',
            front TEXT NOT NULL,
            back TEXT NOT NULL,
            fact_id VARCHAR(64) NOT NULL DEFAULT '',
            repetitions INTEGER NOT NULL DEFAULT 0,
            interval_days INTEGER NOT NULL DEFAULT 0,
            ease_factor DOUBLE PRECISION NOT NULL DEFAULT 2.5,
            due_date VARCHAR(16),
            last_quality INTEGER,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (user_id, project_id, card_key)
        );
        CREATE INDEX IF NOT EXISTS ix_flashcards_user_due ON flashcards (user_id, due_date);

        CREATE TABLE IF NOT EXISTS quiz_attempts (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            score INTEGER NOT NULL DEFAULT 0,
            total INTEGER NOT NULL DEFAULT 0,
            accuracy DOUBLE PRECISION NOT NULL DEFAULT 0.0,
            weak_topics JSONB NOT NULL DEFAULT '[]'::jsonb,
            details JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS ix_quiz_attempts_user_proj ON quiz_attempts (user_id, project_id, created_at DESC);

        CREATE TABLE IF NOT EXISTS style_presets (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name VARCHAR(80) NOT NULL,
            config JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (user_id, name)
        );
        CREATE INDEX IF NOT EXISTS ix_style_presets_user ON style_presets (user_id);
    """)

    for tbl in STUDY_RLS_TABLES:
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""CREATE POLICY {tbl}_tenant_isolation ON {tbl}
                USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
                WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)"""
        )

    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'noteforge_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON study_packs, flashcards, quiz_attempts, style_presets TO noteforge_app;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'noteforge_admin_meta') THEN
                REVOKE ALL ON study_packs, flashcards, quiz_attempts, style_presets FROM noteforge_admin_meta;
            END IF;
        END
        $$;
    """)


def downgrade() -> None:
    for tbl in reversed(STUDY_RLS_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON {tbl}")
        op.execute(f"ALTER TABLE IF EXISTS {tbl} DISABLE ROW LEVEL SECURITY")
    for tbl in reversed(STUDY_RLS_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {tbl} CASCADE")
