"""Las pruebas necesitan un PostgreSQL. Usan una base aparte, `<nombre>_pruebas`, que se crea y se borra aquí."""
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest
from sqlalchemy import create_engine, make_url, text

RAIZ = Path(__file__).parents[1]
sys.path.insert(0, str(RAIZ))
principal = make_url(os.environ.get("MIC_BASE_DATOS", "postgresql+psycopg://mic:mic@localhost:5432/mic"))
pruebas = principal.set(database=f"{principal.database}_pruebas")
os.environ["MIC_BASE_DATOS"] = pruebas.render_as_string(hide_password=False)
os.environ["MIC_NORMATIVA_DIAS"] = "0"  # las pruebas no salen a internet
os.environ["MIC_CARPETA_ARCHIVOS"] = tempfile.mkdtemp(prefix="mic-pruebas-")


def _admin(sql):
    with create_engine(principal, isolation_level="AUTOCOMMIT").connect() as c:
        c.execute(text(sql))


@pytest.fixture(scope="session")
def cliente():
    _admin(f'drop database if exists "{pruebas.database}" with (force)')
    _admin(f'create database "{pruebas.database}"')
    from alembic import command
    from alembic.config import Config
    from fastapi.testclient import TestClient

    from app.principal import app
    cfg = Config(str(RAIZ / "alembic.ini"))
    cfg.set_main_option("script_location", str(RAIZ / "migraciones"))
    command.upgrade(cfg, "head")
    with TestClient(app) as c:
        yield c
    from app.bd import motor_bd
    motor_bd.dispose()
    _admin(f'drop database if exists "{pruebas.database}" with (force)')


@pytest.fixture
def ejemplo(cliente):
    """Proyecto ficticio recién creado (incompleto). Se borra al terminar."""
    r = cliente.post("/proyectos/ejemplo")
    assert r.status_code == 201, r.text
    p = r.json()
    yield p
    cliente.delete(f"/proyectos/{p['id']}", params={"codigo": p["codigo"]})


@pytest.fixture
def cambios():
    return json.loads((RAIZ / "ejemplo" / "02_cambios.json").read_text(encoding="utf-8"))
