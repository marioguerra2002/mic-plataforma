from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import ajustes

motor_bd = create_engine(ajustes.base_datos, pool_pre_ping=True)
Sesion = sessionmaker(motor_bd, expire_on_commit=False)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    })


def obtener_sesion():
    """Una transacción por petición: se confirma si todo va bien y se deshace si algo falla."""
    with Sesion() as s, s.begin():
        yield s
