from alembic import context

from app import modelos  # noqa: F401  (registra las tablas)
from app.bd import Base, motor_bd

with motor_bd.connect() as conexion:
    context.configure(connection=conexion, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
