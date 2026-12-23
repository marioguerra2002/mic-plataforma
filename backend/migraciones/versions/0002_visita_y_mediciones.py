"""visita y mediciones"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('partida',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('clave', sa.String(), nullable=True),
    sa.Column('capitulo', sa.String(), nullable=False),
    sa.Column('descripcion', sa.String(), nullable=False),
    sa.Column('unidad', sa.String(), nullable=False),
    sa.Column('cantidad', sa.Numeric(precision=12, scale=2), nullable=True),
    sa.Column('criterio', sa.String(), nullable=True),
    sa.Column('precio', sa.Numeric(precision=12, scale=2), nullable=True),
    sa.Column('origen_precio', sa.String(), nullable=True),
    sa.Column('observaciones', sa.String(), nullable=True),
    sa.Column('excluida', sa.Boolean(), nullable=False),
    sa.Column('proyecto_id', sa.Uuid(), nullable=False),
    sa.CheckConstraint('precio is null or origen_precio is not null', name=op.f('ck_partida_origen_precio')),
    sa.ForeignKeyConstraint(['proyecto_id'], ['proyecto.id'], name=op.f('fk_partida_proyecto_id_proyecto'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_partida')),
    sa.UniqueConstraint('proyecto_id', 'clave', name=op.f('uq_partida_proyecto_id_clave'))
    )
    op.create_index(op.f('ix_partida_proyecto_id'), 'partida', ['proyecto_id'], unique=False)
    op.add_column('documento', sa.Column('dato', sa.String(), nullable=True))
    op.add_column('equipo', sa.Column('descripcion', sa.String(), nullable=True))
    op.add_column('nodo', sa.Column('descripcion', sa.String(), nullable=True))
    op.add_column('nodo', sa.Column('accesorio', sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column('nodo', 'accesorio')
    op.drop_column('nodo', 'descripcion')
    op.drop_column('equipo', 'descripcion')
    op.drop_column('documento', 'dato')
    op.drop_index(op.f('ix_partida_proyecto_id'), table_name='partida')
    op.drop_table('partida')
