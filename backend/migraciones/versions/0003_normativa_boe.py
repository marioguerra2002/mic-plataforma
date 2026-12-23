"""vigilancia de la normativa en el BOE"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None

# Lista de partida. Vigilarlas no significa que apliquen: eso lo decide el técnico en cada proyecto.
INICIALES = [
    ('BOE-A-2017-6606', '513/2017', 'Real Decreto 513/2017, de 22 de mayo, por el que se aprueba el Reglamento de instalaciones de protección contra incendios.'),
    ('BOE-A-2025-7190', '164/2025', 'Real Decreto 164/2025, de 4 de marzo, por el que se aprueba el Reglamento de seguridad contra incendios en los establecimientos industriales.'),
    ('BOE-A-2014-6084', '337/2014', 'Real Decreto 337/2014, de 9 de mayo, por el que se aprueban el Reglamento sobre condiciones técnicas y garantías de seguridad en instalaciones '
                                    'eléctricas de alta tensión y sus Instrucciones Técnicas Complementarias ITC-RAT 01 a 23.'),
    ('BOE-A-2006-5515', '314/2006', 'Real Decreto 314/2006, de 17 de marzo, por el que se aprueba el Código Técnico de la Edificación.'),
]


def upgrade() -> None:
    tabla = op.create_table('norma_boe',
    sa.Column('id', sa.String(), nullable=False),
    sa.Column('titulo', sa.String(), nullable=False),
    sa.Column('numero', sa.String(), nullable=True),
    sa.Column('situacion', sa.String(), nullable=True),
    sa.Column('actualizada', sa.DateTime(timezone=True), nullable=True),
    sa.Column('posteriores', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('consultada', sa.DateTime(timezone=True), nullable=True),
    sa.Column('intentada', sa.DateTime(timezone=True), nullable=True),
    sa.Column('error', sa.String(), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_norma_boe'))
    )
    op.create_table('cambio_boe',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('norma_id', sa.String(), nullable=False),
    sa.Column('detectado', sa.DateTime(timezone=True), nullable=False),
    sa.Column('textos', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['norma_id'], ['norma_boe.id'], name=op.f('fk_cambio_boe_norma_id_norma_boe'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_cambio_boe'))
    )
    op.create_index(op.f('ix_cambio_boe_norma_id'), 'cambio_boe', ['norma_id'], unique=False)
    op.create_table('consulta_boe',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('momento', sa.DateTime(timezone=True), nullable=False),
    sa.Column('automatica', sa.Boolean(), nullable=False),
    sa.Column('comprobadas', sa.Integer(), nullable=False),
    sa.Column('cambiadas', sa.Integer(), nullable=False),
    sa.Column('fallidas', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_consulta_boe'))
    )
    op.add_column('norma', sa.Column('boe', sa.String(), nullable=True))
    op.bulk_insert(tabla, [{'id': i, 'numero': n, 'titulo': t, 'posteriores': []} for i, n, t in INICIALES])


def downgrade() -> None:
    op.drop_column('norma', 'boe')
    op.drop_table('consulta_boe')
    op.drop_index(op.f('ix_cambio_boe_norma_id'), table_name='cambio_boe')
    op.drop_table('cambio_boe')
    op.drop_table('norma_boe')
