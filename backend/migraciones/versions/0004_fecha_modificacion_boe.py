"""la fecha de una norma vigilada es la de su última modificación

Lo consultado con la versión anterior se descarta y se vuelve a pedir: esa fecha y la lista de disposiciones no eran correctas.
"""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def _descartar():
    op.execute("delete from cambio_boe")
    op.execute("update norma_boe set situacion = null, actualizada = null, posteriores = '[]', consultada = null, intentada = null, error = null")


def upgrade() -> None:
    _descartar()
    op.alter_column('norma_boe', 'actualizada', type_=sa.Date(), existing_type=sa.DateTime(timezone=True))


def downgrade() -> None:
    _descartar()
    op.alter_column('norma_boe', 'actualizada', type_=sa.DateTime(timezone=True), existing_type=sa.Date())
