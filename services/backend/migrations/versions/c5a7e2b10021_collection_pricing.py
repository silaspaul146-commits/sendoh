"""Each collection keeps the pricing table version it was created with."""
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


def downgrade():
    with op.batch_alter_table('collections') as batch:
        batch.drop_column('pricing')
