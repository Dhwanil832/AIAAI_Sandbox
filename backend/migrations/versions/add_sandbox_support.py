"""add sandbox support — baseline/sandbox scoping + sandbox_sessions table

Revision ID: add_sandbox_support
Revises: add_vision_thread
Create Date: 2026-06-25

"""
from alembic import op
import sqlalchemy as sa

revision = 'add_sandbox_support'
down_revision = 'add_vision_thread'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'sandbox_sessions',
        sa.Column('sandbox_id', sa.String(), primary_key=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('last_active_at', sa.DateTime(), nullable=True),
    )

    op.add_column('incident_reports', sa.Column('is_baseline', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('incident_reports', sa.Column('sandbox_id', sa.String(), nullable=True))
    op.create_index('ix_incident_reports_sandbox_id', 'incident_reports', ['sandbox_id'])

    op.add_column('historical_incidents', sa.Column('is_baseline', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('historical_incidents', sa.Column('sandbox_id', sa.String(), nullable=True))
    op.create_index('ix_historical_incidents_sandbox_id', 'historical_incidents', ['sandbox_id'])

    op.add_column('notifications', sa.Column('sandbox_id', sa.String(), nullable=True))
    op.create_index('ix_notifications_sandbox_id', 'notifications', ['sandbox_id'])


def downgrade():
    op.drop_index('ix_notifications_sandbox_id', table_name='notifications')
    op.drop_column('notifications', 'sandbox_id')

    op.drop_index('ix_historical_incidents_sandbox_id', table_name='historical_incidents')
    op.drop_column('historical_incidents', 'sandbox_id')
    op.drop_column('historical_incidents', 'is_baseline')

    op.drop_index('ix_incident_reports_sandbox_id', table_name='incident_reports')
    op.drop_column('incident_reports', 'sandbox_id')
    op.drop_column('incident_reports', 'is_baseline')

    op.drop_table('sandbox_sessions')
