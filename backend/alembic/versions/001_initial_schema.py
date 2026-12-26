"""Initial database schema for eeclass India.

Revision ID: 001_initial_schema
Revises: 
Create Date: 2026-11-23 03:45:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '001_initial_schema'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Accounts
    op.create_table(
        'accounts',
        sa.Column('email', sa.String(), primary_key=True),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('role', sa.String(), nullable=False, server_default='user'),
        sa.Column('pw', sa.String(), nullable=False),
        sa.Column('is_minor', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('guardian_contact', sa.String(), nullable=True),
        sa.Column('created', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )

    # 2. Auth Sessions
    op.create_table(
        'auth_sessions',
        sa.Column('token', sa.String(), primary_key=True),
        sa.Column('email', sa.String(), sa.ForeignKey('accounts.email', ondelete='CASCADE'), nullable=False),
        sa.Column('created', sa.Float(), nullable=False),
        sa.Column('last', sa.Float(), nullable=False),
    )

    # 3. Deleted Emails (Hashed for cooldown)
    op.create_table(
        'deleted_emails',
        sa.Column('email_hash', sa.String(), primary_key=True),
        sa.Column('deleted_at', sa.Float(), nullable=False),
    )

    # 4. Recordings
    op.create_table(
        'recordings',
        sa.Column('sid', sa.String(), primary_key=True),
        sa.Column('title', sa.String(), nullable=True),
        sa.Column('owner', sa.String(), nullable=True),
        sa.Column('duration_s', sa.Float(), nullable=True),
        sa.Column('course_id', sa.String(), nullable=True),
        sa.Column('summary', sa.Text(), nullable=True),
        sa.Column('key_points', sa.JSON(), nullable=True),
        sa.Column('has_summary', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('created', sa.DateTime(timezone=True), nullable=True),
        sa.Column('updated', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )

    # 5. DPDP Consents
    op.create_table(
        'consents',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('user_key', sa.String(), nullable=False),
        sa.Column('purpose', sa.String(), nullable=False),
        sa.Column('granted', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('notice_version', sa.String(), nullable=False),
        sa.Column('language', sa.String(), nullable=False, server_default='en'),
        sa.Column('ip_address', sa.String(), nullable=True),
        sa.Column('timestamp', sa.Float(), nullable=False),
    )

    # 6. Guardian Consents
    op.create_table(
        'guardian_consents',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('user_key', sa.String(), nullable=False),
        sa.Column('guardian_contact', sa.String(), nullable=False),
        sa.Column('verification_method', sa.String(), nullable=False, server_default='otp'),
        sa.Column('verified', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('otp_code', sa.String(), nullable=True),
        sa.Column('otp_expires', sa.Float(), nullable=True),
        sa.Column('timestamp', sa.Float(), nullable=False),
    )

    # 7. Grievance Tickets
    op.create_table(
        'grievance_tickets',
        sa.Column('ticket_id', sa.String(), primary_key=True),
        sa.Column('user_key', sa.String(), nullable=False),
        sa.Column('subject', sa.String(), nullable=False),
        sa.Column('details', sa.Text(), nullable=False),
        sa.Column('status', sa.String(), nullable=False, server_default='submitted'),
        sa.Column('created_at', sa.Float(), nullable=False),
        sa.Column('updated_at', sa.Float(), nullable=False),
        sa.Column('response', sa.Text(), nullable=True),
        sa.Column('resolved_at', sa.Float(), nullable=True),
    )

    # 8. Nominations
    op.create_table(
        'nominations',
        sa.Column('user_key', sa.String(), primary_key=True),
        sa.Column('nominee_name', sa.String(), nullable=False),
        sa.Column('nominee_contact', sa.String(), nullable=False),
        sa.Column('relationship', sa.String(), nullable=True),
        sa.Column('updated_at', sa.Float(), nullable=False),
    )

    # 9. Processing Logs (Append-only >= 180 days)
    op.create_table(
        'processing_logs',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('timestamp', sa.Float(), nullable=False),
        sa.Column('user_key', sa.String(), nullable=True),
        sa.Column('action', sa.String(), nullable=False),
        sa.Column('processor', sa.String(), nullable=True),
        sa.Column('data_categories', sa.String(), nullable=True),
        sa.Column('cross_border', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('details', sa.Text(), nullable=True),
    )

    # 10. Breach Register
    op.create_table(
        'breach_register',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('incident_id', sa.String(), unique=True, nullable=False),
        sa.Column('timestamp', sa.Float(), nullable=False),
        sa.Column('severity', sa.String(), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('data_categories', sa.String(), nullable=True),
        sa.Column('affected_count', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('notified_board', sa.Boolean(), nullable=True, server_default=sa.false()),
        sa.Column('notified_cert_in', sa.Boolean(), nullable=True, server_default=sa.false()),
        sa.Column('notified_users', sa.Boolean(), nullable=True, server_default=sa.false()),
        sa.Column('status', sa.String(), nullable=False, server_default='investigating'),
        sa.Column('resolution_notes', sa.Text(), nullable=True),
    )

    # 11. Retention Warnings
    op.create_table(
        'retention_warnings',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('user_key', sa.String(), nullable=False),
        sa.Column('sid', sa.String(), nullable=False),
        sa.Column('data_type', sa.String(), nullable=False),
        sa.Column('warn_timestamp', sa.Float(), nullable=False),
        sa.Column('scheduled_purge', sa.Float(), nullable=False),
        sa.Column('acknowledged', sa.Boolean(), nullable=True, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_table('retention_warnings')
    op.drop_table('breach_register')
    op.drop_table('processing_logs')
    op.drop_table('nominations')
    op.drop_table('grievance_tickets')
    op.drop_table('guardian_consents')
    op.drop_table('consents')
    op.drop_table('recordings')
    op.drop_table('deleted_emails')
    op.drop_table('auth_sessions')
    op.drop_table('accounts')
