"""revisión de la memoria con IA"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('revision_memoria',
    sa.Column('proyecto_id', sa.Uuid(), nullable=False),
    sa.Column('creada', sa.DateTime(timezone=True), nullable=False),
    sa.Column('textos', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('hallazgos', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['proyecto_id'], ['proyecto.id'], name=op.f('fk_revision_memoria_proyecto_id_proyecto'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('proyecto_id', name=op.f('pk_revision_memoria'))
    )


def downgrade() -> None:
    op.drop_table('revision_memoria')
