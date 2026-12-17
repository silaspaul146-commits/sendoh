"""Codes sent by SMS: daily limits, cost control and delivery tracking."""
from alembic import op
import sqlalchemy as sa

revision = 'b3e8f1a20020'
down_revision = 'a1d9c3ef0019'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('sms_sends',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('phone', sa.String(16), nullable=False),
        sa.Column('purpose', sa.String(16), nullable=False),
        sa.Column('provider', sa.String(16), nullable=False),
        sa.Column('provider_id', sa.String(64)),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False))
    op.create_index('ix_sms_sends_phone', 'sms_sends', ['phone'])
    op.create_index('ix_sms_sends_provider_id', 'sms_sends', ['provider_id'])
    op.create_index('ix_sms_sends_created_at', 'sms_sends', ['created_at'])


def downgrade():
    op.drop_index('ix_sms_sends_created_at', table_name='sms_sends')
    op.drop_index('ix_sms_sends_provider_id', table_name='sms_sends')
    op.drop_index('ix_sms_sends_phone', table_name='sms_sends')
    op.drop_table('sms_sends')
