"""Collections from before pricing that have not taken a payment move to the pricing table.

Their members then see the same fees as everyone else: payer covers the Mobile Money
fee and the Sendoh fee; the organizer receives the shares. Collections that already
took a payment, or were settled, keep their original rules so no record changes meaning.

Revision ID: e2f5b8d30023
Revises: d1e4a7c20022
"""
from alembic import op
import sqlalchemy as sa

revision = 'e2f5b8d30023'
down_revision = 'd1e4a7c20022'
branch_labels = None
depends_on = None

# The pricing table's first version, as app.payments.pricing.V1.snapshot() gives it.
SNAPSHOT = {'version': '2026-12-v1', 'collect_bps': 200, 'sendoh_bps': 80, 'sendoh_min': 25, 'sendoh_max': 10000, 'sendoh_small_below': 1000, 'sendoh_small': 20, 'payout_provider_bps': 100, 'payout_sendoh_bps': 0}

collections = sa.table('collections', sa.column('id', sa.String), sa.column('status', sa.String),
                       sa.column('pricing', sa.JSON))
payments = sa.table('provider_payments', sa.column('collection_id', sa.String))
settlements = sa.table('settlements', sa.column('collection_id', sa.String))


def upgrade():
    op.get_bind().execute(collections.update().where(
        collections.c.pricing.is_(None),
        collections.c.status == 'ACTIVE',
        ~sa.exists().where(payments.c.collection_id == collections.c.id),
        ~sa.exists().where(settlements.c.collection_id == collections.c.id),
    ).values(pricing=SNAPSHOT))


def downgrade():
    # Which collections moved is not recorded; they keep the pricing table.
    pass
