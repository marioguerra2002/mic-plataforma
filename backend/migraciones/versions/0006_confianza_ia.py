"""confianza y modelo de la revisión con IA"""
from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('revision_memoria', sa.Column('confianza', sa.Integer(), nullable=True))
    op.add_column('revision_memoria', sa.Column('modelo', sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column('revision_memoria', 'modelo')
    op.drop_column('revision_memoria', 'confianza')
