"""textos con los que se generó cada memoria"""
from alembic import op
import sqlalchemy as sa

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('documento', sa.Column('huella_textos', sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column('documento', 'huella_textos')
