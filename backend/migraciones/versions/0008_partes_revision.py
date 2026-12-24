"""en cuántas partes leyó la memoria el modelo local"""
from alembic import op
import sqlalchemy as sa

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('revision_memoria', sa.Column('partes', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('revision_memoria', 'partes')
