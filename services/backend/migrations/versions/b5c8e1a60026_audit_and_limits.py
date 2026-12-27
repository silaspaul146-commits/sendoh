"""Audit log (append-only), shared rate counters, and when each account began.

Revision ID: b5c8e1a60026
Revises: a4b7d0f50025
"""
from alembic import op
import sqlalchemy as sa

revision = 'b5c8e1a60026'
down_revision = 'a4b7d0f50025'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('created_at', sa.BigInteger, nullable=True))
    op.create_table(
        'audit_events',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('at', sa.BigInteger, nullable=False),
        sa.Column('actor_id', sa.String(36), nullable=True),
        sa.Column('action', sa.String(40), nullable=False),
        sa.Column('subject_id', sa.String(36), nullable=True),
        sa.Column('amount', sa.BigInteger, nullable=True),
        sa.Column('detail', sa.JSON, nullable=True),
    )
    op.create_index('ix_audit_events_at', 'audit_events', ['at'])
    op.create_index('ix_audit_events_actor_id', 'audit_events', ['actor_id'])
    op.create_index('ix_audit_events_action', 'audit_events', ['action'])
    op.create_table(
        'rate_counters',
        sa.Column('key', sa.String(80), primary_key=True),
        sa.Column('window_start', sa.BigInteger, nullable=False),
        sa.Column('count', sa.Integer, nullable=False),
    )
    if op.get_bind().dialect.name == 'postgresql':
        # The application can add to the audit log, never change or remove it.
        op.execute("""
            CREATE FUNCTION audit_events_append_only() RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'audit_events is append-only';
            END;
            $$ LANGUAGE plpgsql;
        """)
        op.execute("""
            CREATE TRIGGER audit_events_append_only
            BEFORE UPDATE OR DELETE ON audit_events
            FOR EACH ROW EXECUTE FUNCTION audit_events_append_only();
        """)


def downgrade():
    if op.get_bind().dialect.name == 'postgresql':
        op.execute('DROP TRIGGER IF EXISTS audit_events_append_only ON audit_events')
        op.execute('DROP FUNCTION IF EXISTS audit_events_append_only()')
    op.drop_table('rate_counters')
    op.drop_index('ix_audit_events_action', 'audit_events')
    op.drop_index('ix_audit_events_actor_id', 'audit_events')
    op.drop_index('ix_audit_events_at', 'audit_events')
    op.drop_table('audit_events')
    with op.batch_alter_table('users') as batch:
        batch.drop_column('created_at')
