"""Each collection keeps its pricing version; each payment records what was charged and its fees."""
from alembic import op
import sqlalchemy as sa

revision = 'c5a7e2b10021'
down_revision = 'b3e8f1a20020'
branch_labels = None
depends_on = None


def upgrade():
    # Nullable: collections created before pricing are read as the first version.
    with op.batch_alter_table('collections') as batch:
        batch.add_column(sa.Column('pricing', sa.JSON(), nullable=True))
    # Nullable: older payments charged exactly their amount.
    with op.batch_alter_table('provider_payments') as batch:
        batch.add_column(sa.Column('charged_amount', sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column('collection_fee', sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column('sendoh_fee', sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column('pricing_version', sa.String(60), nullable=True))


def downgrade():
    with op.batch_alter_table('provider_payments') as batch:
        for column in ('pricing_version', 'sendoh_fee', 'collection_fee', 'charged_amount'):
            batch.drop_column(column)
    with op.batch_alter_table('collections') as batch:
        batch.drop_column('pricing')
