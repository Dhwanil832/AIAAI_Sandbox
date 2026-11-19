"""scope users and unfinished reports to a sandbox

Revision ID: scope_users_and_drafts
Revises: add_sandbox_support
Create Date: 2026-10-22

Users created by a demo admin belong to that admin's sandbox (sandbox_id set) and are wiped
with it; seeded/baseline users keep sandbox_id NULL and are read-only for sandbox admins.
Username/email uniqueness becomes per-scope so two visitors can both create "testuser".
"""
from alembic import op
import sqlalchemy as sa

revision = 'scope_users_and_drafts'
down_revision = 'add_sandbox_support'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('sandbox_id', sa.String(), nullable=True))
    op.create_index('ix_users_sandbox_id', 'users', ['sandbox_id'])

    # Global unique indexes -> unique within baseline, and unique within each sandbox
    op.drop_index('ix_users_username', table_name='users')
    op.drop_index('ix_users_email', table_name='users')
    op.create_index('ix_users_username', 'users', ['username'])
    op.create_index('ix_users_email', 'users', ['email'])
    op.create_index('uq_users_username_baseline', 'users', ['username'], unique=True,
                    postgresql_where=sa.text('sandbox_id IS NULL'))
    op.create_index('uq_users_username_sandbox', 'users', ['username', 'sandbox_id'], unique=True,
                    postgresql_where=sa.text('sandbox_id IS NOT NULL'))
    op.create_index('uq_users_email_baseline', 'users', ['email'], unique=True,
                    postgresql_where=sa.text('sandbox_id IS NULL AND email IS NOT NULL'))
    op.create_index('uq_users_email_sandbox', 'users', ['email', 'sandbox_id'], unique=True,
                    postgresql_where=sa.text('sandbox_id IS NOT NULL AND email IS NOT NULL'))

    op.add_column('unfinished_reports', sa.Column('sandbox_id', sa.String(), nullable=True))
    op.create_index('ix_unfinished_reports_sandbox_id', 'unfinished_reports', ['sandbox_id'])


def downgrade():
    op.drop_index('ix_unfinished_reports_sandbox_id', table_name='unfinished_reports')
    op.drop_column('unfinished_reports', 'sandbox_id')
    for name in ('uq_users_email_sandbox', 'uq_users_email_baseline', 'uq_users_username_sandbox', 'uq_users_username_baseline'):
        op.drop_index(name, table_name='users')
    op.drop_index('ix_users_email', table_name='users')
    op.drop_index('ix_users_username', table_name='users')
    op.create_index('ix_users_username', 'users', ['username'], unique=True)
    op.create_index('ix_users_email', 'users', ['email'], unique=True)
    op.drop_index('ix_users_sandbox_id', table_name='users')
    op.drop_column('users', 'sandbox_id')
