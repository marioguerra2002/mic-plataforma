"""Vigilancia de la normativa. El BOE se simula: aquí se comprueba qué se hace con sus respuestas."""
import datetime as dt

import httpx
import pytest

from tests.test_api import datos  # noqa: F401

RIPCI = "BOE-A-2017-6606"


@pytest.fixture
def boe(cliente, monkeypatch):
    """Respuestas del BOE, modificables en cada prueba. `caido` simula que no hay conexión."""
    from app.bd import Sesion
    from app.modelos import CambioBoe, ConsultaBoe, NormaBoe
    from app.servicios import normativa
    estado = {"caido": False, "normas": {}, "peticiones": []}

    def norma(i, **k):
        estado["normas"][i] = {"titulo": f"Norma {i}", "numero_oficial": "1/2000", "fecha_actualizacion": "20251219T194402Z", "modificada": "20250903", "vigencia_agotada": "N",
                               "estatus_derogacion": "N", "estatus_anulacion": "N", "posteriores": [], **k}
    for i, n in ((RIPCI, "513/2017"), ("BOE-A-2025-7190", "164/2025"), ("BOE-A-2014-6084", "337/2014"), ("BOE-A-2006-5515", "314/2006")):
        norma(i, numero_oficial=n)
    estado["norma"] = norma

    def responder(q: httpx.Request):
        estado["peticiones"].append(q.url.path)
        if estado["caido"]:
            raise httpx.ConnectError("sin red")
        i, que = q.url.path.split("/id/")[1].split("/", 1)
        assert q.headers["accept"] == "application/json"
        if i not in estado["normas"]:
            return httpx.Response(404, json={"status": {"code": "404"}, "data": []})
        d = {k: v for k, v in estado["normas"][i].items() if k not in ("posteriores", "modificada")}
        if que == "analisis":
            x = estado["normas"][i]["posteriores"]  # con la misma forma que la respuesta real
            d = {"materias": [], "referencias": {"posteriores": [{"posterior": x}]} if x else {}}
        if que == "texto/indice":
            d = {"bloque": [{"id": "a1", "fecha_actualizacion": "20170612"}, {"id": "a4", "fecha_actualizacion": estado["normas"][i]["modificada"]}]}
        return httpx.Response(200, json={"status": {"code": "200", "text": "ok"}, "data": [d]})
    monkeypatch.setattr(normativa, "PAUSAS", (0, 0))
    real = httpx.Client
    monkeypatch.setattr(normativa.httpx, "Client", lambda **k: real(transport=httpx.MockTransport(responder)))
    yield estado
    with Sesion.begin() as s:
        for c in (CambioBoe, ConsultaBoe):
            s.query(c).delete()
        for n in s.query(NormaBoe):
            if n.id in (RIPCI, "BOE-A-2025-7190", "BOE-A-2014-6084", "BOE-A-2006-5515"):
                n.consultada = n.intentada = n.situacion = n.actualizada = n.error = None
                n.posteriores = []
            else:
                s.delete(n)


@pytest.fixture
def u(cliente):
    p = cliente.post("/proyectos", json={"codigo": "MIC-26-811", "nombre": "Normas"}).json()
    yield f"/proyectos/{p['id']}"
    cliente.delete(f"/proyectos/{p['id']}", params={"codigo": p["codigo"]})


def poner(cliente, u, **k):
    r = cliente.post(f"{u}/ficha/cambios", json={"normativa": [{"id": "NOR-001", "referencia": "RD 513/2017 (RIPCI)", "aplicabilidad": "Aplica", "fecha_consulta": "2025-10-01", **k}]})
    assert r.status_code == 200, r.text
    return r.json()["normativa"][0]


def fila(cliente, u):
    return cliente.get(f"{u}/ficha").json()["normativa"][0]


def ver(cliente, i=RIPCI):
    p = cliente.get("/normativa").json()
    return p, next(n for n in p["normas"] if n["id"] == i)


def test_primera_consulta_y_cambio_posterior(cliente, boe, u):
    assert poner(cliente, u)["vigilada"] == RIPCI
    assert cliente.post("/normativa/comprobar").json() == {"comprobadas": 4, "cambiadas": 0, "fallidas": 0}
    p, n = ver(cliente)
    assert n["situacion"] == "Vigente" and n["cambios"] == [] and p["avisos"] == 0 and p["consultas"][0]["comprobadas"] == 4
    boe["norma"](RIPCI, numero_oficial="513/2017", modificada="20261201",
                 posteriores=[{"id_norma": "BOE-A-2026-1", "relacion": {"codigo": "270", "texto": "SE MODIFICA"}, "texto": "el art. 4, por Real Decreto 1/2026"}])
    assert cliente.post("/normativa/comprobar").json()["cambiadas"] == 1
    f = fila(cliente, u)
    assert "01/12/2026" in f["aviso"] and f["cambios_boe"] == ["SE MODIFICA el art. 4, por Real Decreto 1/2026 (BOE-A-2026-1)"]
    assert ver(cliente)[0]["avisos"] == 1
    assert cliente.post("/normativa/comprobar").json()["cambiadas"] == 0  # el mismo cambio no se repite
    # La matriz del proyecto no se toca: el aviso se apaga cuando el técnico anota una consulta nueva.
    assert f["fecha_consulta"] == "2025-10-01" and f["aplicabilidad"] == "Aplica"
    assert poner(cliente, u, fecha_consulta=(dt.date.today() + dt.timedelta(days=1)).isoformat())["aviso"] is None


def test_avisa_si_ya_no_esta_vigente(cliente, boe, u):
    poner(cliente, u, fecha_consulta="2026-12-20")
    cliente.post("/normativa/comprobar")
    boe["norma"](RIPCI, numero_oficial="513/2017", estatus_derogacion="S")
    cliente.post("/normativa/comprobar")
    assert "Derogada" in fila(cliente, u)["aviso"] and "Derogada" in ver(cliente)[1]["cambios"][0]["textos"][0]
    assert poner(cliente, u, aplicabilidad="No aplica")["aviso"] is None


def test_sin_conexion_conserva_lo_anterior_y_no_insiste(cliente, boe):
    cliente.post("/normativa/comprobar")
    antes = ver(cliente)[1]
    boe["caido"] = True
    boe["peticiones"].clear()
    assert cliente.post("/normativa/comprobar").json() == {"comprobadas": 0, "cambiadas": 0, "fallidas": 4}
    n = ver(cliente)[1]
    assert len(boe["peticiones"]) == 6 and "no responde" in n["error"] and n["consultada"] == antes["consultada"] and n["situacion"] == "Vigente"


def test_retocar_la_base_de_datos_del_boe_no_es_un_cambio(cliente, boe, u):
    poner(cliente, u)
    cliente.post("/normativa/comprobar")
    boe["norma"](RIPCI, numero_oficial="513/2017", fecha_actualizacion="20261220T100000Z")
    assert cliente.post("/normativa/comprobar").json()["cambiadas"] == 0 and fila(cliente, u)["aviso"] is None


def test_modificacion_que_no_llega_al_texto_consolidado(cliente, boe, u):
    boe["norma"](RIPCI, numero_oficial="513/2017", modificada="20220615", posteriores=[
        {"id_norma": "BOE-A-2025-7190", "relacion": {"texto": "SE MODIFICA"}, "texto": "el documento básico DB-SI, por Real Decreto 164/2025, de 4 de marzo"},
        {"id_norma": "BOE-A-2026-9", "relacion": {"texto": "SE DICTA DE CONFORMIDAD"}, "texto": "por Orden 9/2026, de 4 de mayo"}])
    poner(cliente, u, fecha_consulta="2024-01-01")
    cliente.post("/normativa/comprobar")
    assert ver(cliente)[1]["actualizada"] == "2025-03-04" and "04/03/2025" in fila(cliente, u)["aviso"]


def test_calendario(cliente, boe, monkeypatch):
    from app.bd import Sesion
    from app.modelos import NormaBoe
    from app.servicios import normativa
    monkeypatch.setattr(normativa.ajustes, "normativa_dias", 7)
    assert len(normativa.pendientes()) == 4  # nunca consultadas
    normativa.comprobar(automatica=True)
    assert normativa.pendientes() == [] and ver(cliente)[0]["consultas"][0]["automatica"]
    with Sesion.begin() as s:
        n = s.get(NormaBoe, RIPCI)
        n.consultada = n.intentada = normativa.ahora() - dt.timedelta(days=8)
    assert normativa.pendientes() == [RIPCI]
    boe["caido"] = True
    normativa.comprobar([RIPCI], True)
    assert normativa.pendientes() == []  # acaba de fallar: se reintenta dentro de una hora
    monkeypatch.setattr(normativa, "REINTENTO", dt.timedelta(0))
    assert normativa.pendientes() == [RIPCI]


def test_anadir_quitar_y_enlazar(cliente, boe, u):
    boe["norma"]("BOE-A-2002-18099", titulo="REBT", numero_oficial="842/2002")
    r = cliente.post("/normativa", json={"boe": "https://www.boe.es/buscar/act.php?id=BOE-A-2002-18099"})
    assert r.status_code == 201, r.text
    assert cliente.post("/normativa", json={"boe": "BOE-A-2002-18099"}).status_code == 422
    assert "consolidado" in cliente.post("/normativa", json={"boe": "BOE-A-1900-1"}).json()["detail"]
    assert "identificador" in cliente.post("/normativa", json={"boe": "UNE 23501"}).json()["detail"]
    assert poner(cliente, u, referencia="UNE 23501")["vigilada"] is None
    assert cliente.put(f"{u}/ficha/normativa/NOR-001/boe", json={"boe": "BOE-A-2002-18099"}).status_code == 204
    assert fila(cliente, u)["vigilada"] == "BOE-A-2002-18099"
    assert poner(cliente, u, requisito="Algo")["vigilada"] == "BOE-A-2002-18099"  # editar la norma no pierde el enlace
    assert cliente.put(f"{u}/ficha/normativa/NOR-001/boe", json={"boe": "BOE-A-1-1"}).status_code == 422
    assert cliente.delete("/normativa/BOE-A-2002-18099").status_code == 204
    assert fila(cliente, u)["vigilada"] is None
    poner(cliente, u, referencia="Real Decreto 1513/2017")
    cliente.put(f"{u}/ficha/normativa/NOR-001/boe", json={"boe": None})
    assert fila(cliente, u)["vigilada"] is None  # 1513/2017 no es 513/2017
