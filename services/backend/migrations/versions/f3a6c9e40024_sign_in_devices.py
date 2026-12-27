"""Names of the phones an account is signed in on, for the devices list.

Revision ID: f3a6c9e40024
Revises: e2f5b8d30023
"""
from alembic import op
import sqlalchemy as sa

revision = 'f3a6c9e40024'
down_revision = 'e2f5b8d30023'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'sign_in_devices',
        sa.Column('family_id', sa.String(36), primary_key=True),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('name', sa.String(60), nullable=False),
        sa.Column('platform', sa.String(12), nullable=False),
        sa.Column('signed_in_at', sa.BigInteger, nullable=False),
        sa.Column('last_active_at', sa.BigInteger, nullable=False),
    )
    op.create_index('ix_sign_in_devices_user_id', 'sign_in_devices', ['user_id'])


def downgrade():
    op.drop_index('ix_sign_in_devices_user_id', 'sign_in_devices')
    op.drop_table('sign_in_devices')
