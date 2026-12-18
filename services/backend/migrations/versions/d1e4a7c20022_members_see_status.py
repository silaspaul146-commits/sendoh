"""Members can see who has paid, per collection.

Revision ID: d1e4a7c20022
Revises: c5a7e2b10021
"""
from alembic import op
import sqlalchemy as sa

revision = 'd1e4a7c20022'
down_revision = 'c5a7e2b10021'
branch_labels = None
depends_on = None


def upgrade():
    # Existing collections start with the list private; organizers opt in.
    with op.batch_alter_table('collections') as batch:
        batch.add_column(sa.Column('members_see_status', sa.Boolean(), nullable=False,
                                   server_default=sa.false()))


def downgrade():
    with op.batch_alter_table('collections') as batch:
        batch.drop_column('members_see_status')
