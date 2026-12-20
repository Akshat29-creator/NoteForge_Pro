"""Refine FORCE RLS policy on sessions for separate user/admin contexts and exact-token lookup.

Revision ID: 0003_sessions_rls_policy
Revises: 0002_full_app_parity
Create Date: 2026-12-20
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0003_sessions_rls_policy"
down_revision: Union[str, None] = "0002_full_app_parity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DROP POLICY IF EXISTS sessions_tenant_isolation ON sessions")
    op.execute(
        """CREATE POLICY sessions_tenant_isolation ON sessions
           USING (
               (principal_type = 'user' AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
               OR (principal_type = 'admin' AND admin_id = NULLIF(current_setting('app.current_admin_id', true), '')::uuid)
               OR (token_hash = NULLIF(current_setting('app.current_session_token_hash', true), ''))
           )
           WITH CHECK (
               (principal_type = 'user' AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
               OR (principal_type = 'admin' AND admin_id = NULLIF(current_setting('app.current_admin_id', true), '')::uuid)
           )"""
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS sessions_tenant_isolation ON sessions")
    op.execute(
        """CREATE POLICY sessions_tenant_isolation ON sessions
           USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
           WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)"""
    )
