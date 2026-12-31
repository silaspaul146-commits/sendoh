"""Money history can be added to, never changed or removed.

The audit log already works this way. The same now holds for the record of
every payment state change, the claim that ties one provider transaction to
one Sendoh payment, and the webhooks received. The application only ever adds
rows to these tables; the database refuses anything else, so neither a bug nor
a stolen application login can rewrite who paid what.

Revision ID: d7e1a3c80028
Revises: c6d9f2b70027
"""
from alembic import op

revision = 'd7e1a3c80028'
down_revision = 'c6d9f2b70027'
branch_labels = None
depends_on = None

TABLES = ('provider_payment_events', 'provider_reference_claims', 'mesomb_webhooks')


def upgrade():
    if op.get_bind().dialect.name != 'postgresql':
        return
    op.execute("""
        CREATE OR REPLACE FUNCTION money_history_append_only() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
        END;
        $$ LANGUAGE plpgsql;
    """)
    for table in TABLES:
        op.execute(f"""
            CREATE TRIGGER {table}_append_only
            BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION money_history_append_only();
        """)


def downgrade():
    if op.get_bind().dialect.name != 'postgresql':
        return
    for table in TABLES:
        op.execute(f'DROP TRIGGER IF EXISTS {table}_append_only ON {table}')
    op.execute('DROP FUNCTION IF EXISTS money_history_append_only()')
