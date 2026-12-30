"""Payments can be live: provider payments accept mode LIVE and name their provider.

Until now the database refused anything but SANDBOX. Existing rows stay SANDBOX
and MESOMB; totals only count the mode the server runs in, so test payments
never count toward live collections.

Revision ID: c6d9f2b70027
Revises: b5c8e1a60026
"""
from alembic import op
import sqlalchemy as sa

revision = 'c6d9f2b70027'
down_revision = 'b5c8e1a60026'
branch_labels = None
depends_on = None

CHECK = "mode IN ('SANDBOX','LIVE')"


def upgrade():
    bind = op.get_bind()
    provider = sa.Column('provider', sa.String(20), nullable=False, server_default='MESOMB')
    if bind.dialect.name == 'sqlite':
        # SQLite drops the old unnamed check when the table is rebuilt.
        with op.batch_alter_table('provider_payments', recreate='always') as b:
            b.add_column(provider)
            b.create_check_constraint('ck_provider_payment_mode', CHECK)
        return
    op.add_column('provider_payments', provider)
    # The first check had no name; find it by what it says and drop it.
    op.execute("""
        DO $$ DECLARE r record; BEGIN
          FOR r IN SELECT conname FROM pg_constraint
                   WHERE conrelid = 'provider_payments'::regclass AND contype = 'c'
                     AND pg_get_constraintdef(oid) LIKE '%SANDBOX%' LOOP
            EXECUTE 'ALTER TABLE provider_payments DROP CONSTRAINT ' || quote_ident(r.conname);
          END LOOP;
        END $$;
    """)
    op.create_check_constraint('ck_provider_payment_mode', 'provider_payments', CHECK)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == 'sqlite':
        with op.batch_alter_table('provider_payments', recreate='always') as b:
            b.drop_constraint('ck_provider_payment_mode', type_='check')
            b.drop_column('provider')
        return
    op.drop_constraint('ck_provider_payment_mode', 'provider_payments', type_='check')
    op.drop_column('provider_payments', 'provider')
