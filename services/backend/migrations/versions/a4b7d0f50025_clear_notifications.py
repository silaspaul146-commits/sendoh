"""Notifications and Activity updates can be cleared; the records stay.

Revision ID: a4b7d0f50025
Revises: f3a6c9e40024
"""
from alembic import op
import sqlalchemy as sa

revision = 'a4b7d0f50025'
down_revision = 'f3a6c9e40024'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('notifications', sa.Column('cleared_at', sa.BigInteger, nullable=True))
    op.add_column('activity', sa.Column('cleared_at', sa.BigInteger, nullable=True))


def downgrade():
    for table in ('notifications', 'activity'):
        with op.batch_alter_table(table) as batch:
            batch.drop_column('cleared_at')
