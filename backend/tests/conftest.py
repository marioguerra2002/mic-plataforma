"""Las pruebas necesitan un PostgreSQL. Usan una base aparte, `<nombre>_pruebas`, que se crea y se borra aquí."""
import json
import os
import sys
import tempfile
from pathlib import Path

import httpx2
import pytest
from sqlalchemy import create_engine, make_url, text

RAIZ = Path(__file__).parents[1]
sys.path.insert(0, str(RAIZ))
principal = make_url(os.environ.get("MIC_BASE_DATOS", "postgresql+psycopg://mic:mic@localhost:5432/mic"))
pruebas = principal.set(database=f"{principal.database}_pruebas")
os.environ["MIC_BASE_DATOS"] = pruebas.render_as_string(hide_password=False)
os.environ["MIC_HOSTS"] = "testserver"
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


def poner_textos(cliente, u, textos):
    """Guarda la memoria como lo hace la web: con la versión que acaba de leer."""
    return cliente.put(f"{u}/memoria", json={"textos": textos, "version": cliente.get(f"{u}/memoria").json()["version"]})


def respuesta_sse(texto, stop):
    """Lo que envía la API al pedir la respuesta por partes."""
    ev = [{"type": "message_start", "message": {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "content": [], "stop_reason": None,
                                                "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}},
          {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
          {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": texto}},
          {"type": "content_block_stop", "index": 0},
          {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 9}}, {"type": "message_stop"}]
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in ev)


@pytest.fixture
def ia(monkeypatch):
    """Sustituye la API de Claude por una respuesta fija. Comprueba el recorrido, no lo bien que responde la IA."""
    import anthropic
    from pydantic import SecretStr

    from app.servicios import ia as serv
    x = {"estado": 200, "texto": "{}", "stop": "end_turn", "peticiones": []}

    def contestar(q):
        x["peticiones"].append(json.loads(q.content))
        if x["estado"] != 200:
            return httpx2.Response(x["estado"], json={"type": "error", "error": {"type": "authentication_error", "message": "no"}})
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, text=respuesta_sse(x["texto"], x["stop"]))
    monkeypatch.setattr(serv.ajustes, "clave_ia", SecretStr("clave-ficticia"))
    monkeypatch.setattr(serv, "_cliente", lambda: anthropic.Anthropic(api_key="x", max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(contestar))))
    return x
