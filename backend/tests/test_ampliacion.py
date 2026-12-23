"""Visita, datos fuera de la lista, accesorios, separaciones, mediciones y lectura de planos."""
import io
import json
import uuid

import ezdxf
import httpx2
import openpyxl
import pytest
from sqlalchemy import create_engine, text

from tests.test_api import bajar, completar_y_aprobar, datos, red_para_guardar

VISITA = {"fecha": "2026-12-20", "tecnico": "Técnico Ficticio", "instrumento": "Medidor láser"}


def nodo(etiqueta, x, y, z=0, tipo="union", **k):
    return {"id": str(uuid.uuid4()), "etiqueta": etiqueta, "tipo": tipo, "x": x, "y": y, "z": z, **k}


def tramo(etiqueta, a, b, dn=50, material="Acero"):
    return {"id": str(uuid.uuid4()), "etiqueta": etiqueta, "desde": a["id"], "hasta": b["id"], "dn": dn, "material": material}


def poner_red(cliente, u, nodos=(), tramos=(), equipos=()):
    v = cliente.get(f"{u}/red").json()["version"]
    r = cliente.put(f"{u}/red", json={"version": v, "nodos": list(nodos), "tramos": list(tramos), "equipos": list(equipos)})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def u(ejemplo):
    return f"/proyectos/{ejemplo['id']}"


# ---------- visita ----------

def test_medida_de_la_visita_y_correccion(cliente, u):
    def apuntar(valor, visita=VISITA):
        r = cliente.post(f"{u}/visita/datos", json={"visita": visita, "codigo": "PCI-030", "valor": valor, "unidad": "m³"})
        assert r.status_code == 200, r.text
        return r.json()
    assert apuntar(60) == {"codigo": "PCI-030", "contradiccion": False}
    assert apuntar(62) == {"codigo": "PCI-030", "contradiccion": False}  # el mismo técnico se corrige
    f = cliente.get(f"{u}/ficha").json()
    d = datos(f)["PCI-030"]
    assert [d["valor"], d["estado"]] == [62, "MEDIDO"] and "Medidor láser" in d["origen"]
    assert [x["documento"] for x in f["fuentes"] if x["id"] == d["fuente"]] == ["Visita del 20/12/2026, Técnico Ficticio"]
    # Otro día, otro valor: no se sustituye, se abre una contradicción.
    assert apuntar(80, {**VISITA, "fecha": "2026-12-21"})["contradiccion"]


def test_visita_exige_instrumento_y_motivo(cliente, u):
    sin = {"visita": {**VISITA, "instrumento": None}, "codigo": "PCI-030", "valor": 60, "unidad": "m³"}
    assert "instrumento" in cliente.post(f"{u}/visita/datos", json=sin).json()["detail"]
    r = cliente.post(f"{u}/visita/datos", json={"visita": VISITA, "codigo": "PCI-030"})
    assert r.status_code == 422 and "por qué" in r.json()["detail"]
    r = cliente.post(f"{u}/visita/datos", json={"visita": VISITA, "codigo": "PCI-030", "observaciones": "Tapa cerrada"})
    assert r.status_code == 200, r.text
    d = datos(cliente.get(f"{u}/ficha").json())["PCI-030"]
    assert d["valor"] is None and d["estado"] == "PENDIENTE" and "Tapa cerrada" in d["observaciones"]


def test_situar_equipo_no_se_duplica(cliente, u):
    e = {"id": str(uuid.uuid4()), "tipo": "obstaculo", "descripcion": "Pilar", "a_izquierda": 1, "a_abajo": 2, "largo": 0.4, "ancho": 0.6, "alto": 3}
    antes = len(cliente.get(f"{u}/red").json()["equipos"])
    for _ in range(2):
        r = cliente.post(f"{u}/visita/equipos", json=e)
        assert r.status_code == 200, r.text
    q = [x for x in cliente.get(f"{u}/red").json()["equipos"]]
    assert len(q) == antes + 1
    pilar = next(x for x in q if x["tipo"] == "obstaculo")
    assert [pilar["etiqueta"], pilar["x"], pilar["y"], pilar["descripcion"]] == ["OB-1", 1.2, 2.3, "Pilar"]


def test_foto_de_un_dato_no_se_duplica(cliente, u):
    datos_foto = {"dato": "PCI-030", "id": str(uuid.uuid4())}
    ids = {cliente.post(f"{u}/documentos", files={"archivo": ("IMG_1.jpg", b"\xff\xd8foto")}, data=datos_foto).json()["id"] for _ in range(2)}
    assert ids == {datos_foto["id"]}
    d = next(x for x in cliente.get(f"{u}/documentos").json() if x["id"] in ids)
    assert [d["nombre"], d["carpeta"], d["dato"]] == ["PCI-030_foto.jpg", "02_Inspeccion", "PCI-030"]


# ---------- datos fuera de la lista ----------

def test_dato_fuera_de_la_lista(cliente, u):
    e = {"grupo": "GEOMETRIA", "parametro": "Ancho de la puerta", "unidad": "m", "valor": 1.2, "estado": "MEDIDO", "origen": "Visita", "fecha": "2026-12-20"}
    r = cliente.post(f"{u}/ficha/datos", json=e)
    assert r.status_code == 201 and r.json()["codigo"] == "GEO-501", r.text
    assert "GEO-501" in cliente.post(f"{u}/ficha/datos", json=e).json()["detail"]
    assert datos(cliente.get(f"{u}/ficha").json())["GEO-501"]["valor"] == 1.2


# ---------- accesorios y separaciones ----------

def test_accesorios(cliente, u):
    a, b, c, d, e = nodo("N-01", 0, 0), nodo("N-02", 3, 0), nodo("N-03", 6, 0), nodo("N-04", 3, 2), nodo("N-05", 6, 2)
    r = poner_red(cliente, u, [a, b, c, d, e], [tramo("T-01", a, b, 80), tramo("T-02", b, c, 80), tramo("T-03", b, d), tramo("T-04", c, e)])
    assert r["accesorios"] == {b["id"]: ["Te DN80 con ramal DN50"], c["id"]: ["Codo 90° DN80", "Reducción DN80×DN50"]}
    assert r["extremos_libres"] == ["N-01", "N-04", "N-05"]
    c["accesorio"], d["accesorio"] = "Ninguno", "Tapón DN50"
    r = poner_red(cliente, u, [a, b, c, d, e], [tramo("T-01", a, b, 80), tramo("T-02", b, c, 80), tramo("T-03", b, d), tramo("T-04", c, e)])
    assert r["accesorios"] == {b["id"]: ["Te DN80 con ramal DN50"], d["id"]: ["Tapón DN50"]}


def test_separacion_medida_y_en_el_plano(cliente, u):
    def caja(etiqueta, x, tipo="bomba"):
        return {"id": str(uuid.uuid4()), "etiqueta": etiqueta, "tipo": tipo, "x": x, "y": 4, "largo": 1, "ancho": 1, "alto": 1}
    cliente.post(f"{u}/ficha/datos", json={"grupo": "GEOMETRIA", "parametro": "Separación entre BO-2 y BO-1", "unidad": "m", "valor": 1.5, "estado": "MEDIDO",
                                           "origen": "Visita", "fecha": "2026-12-20"})
    r = poner_red(cliente, u, equipos=[caja("BO-1", 2), caja("BO-2", 5)])
    s = next(x for x in r["separaciones"] if {x["a"], x["b"]} == {"BO-1", "BO-2"})
    assert [s["plano"], s["medida"], s["dato"], s["difiere"]] == [2, 1.5, "GEO-501", True]


# ---------- mediciones ----------

def test_mediciones(cliente, u, cambios):
    a, b, c = nodo("N-01", 0, 0), nodo("N-02", 3, 0), nodo("B-01", 3, 2.5, tipo="boquilla")
    tubos = [tramo("T-01", a, b), tramo("T-02", b, c)]
    poner_red(cliente, u, [a, b, c], tubos)
    m = cliente.get(f"{u}/mediciones").json()
    tubo = next(x for x in m["partidas"] if x["capitulo"] == "Tuberías")
    assert [tubo["cantidad"], tubo["precio"], tubo["elementos"]] == [5.5, None, ["T-01", "T-02"]] and m["total"] == 0
    r = cliente.post(f"{u}/mediciones/partidas", json={"clave": tubo["clave"], "precio": 10.1})
    assert r.status_code == 422 and "dónde sale el precio" in r.json()["detail"]
    m = cliente.post(f"{u}/mediciones/partidas", json={"clave": tubo["clave"], "precio": 10.1, "origen_precio": "Oferta ficticia"}).json()
    assert m["total"] == 55.55 and m["sin_precio"] == len(m["partidas"]) - 1
    manual = {"capitulo": "Otras partidas", "descripcion": "Pintura", "unidad": "ud", "cantidad": 2, "precio": 3, "origen_precio": "Oferta ficticia"}
    m = cliente.post(f"{u}/mediciones/partidas", json=manual).json()
    assert m["total"] == 61.55
    d = cliente.post(f"{u}/mediciones/generar").json()
    libro = openpyxl.load_workbook(io.BytesIO(bajar(cliente, u, d)), data_only=True)
    resumen = {f[0].value: f[1].value for f in libro["Resumen"].iter_rows()}
    assert float(resumen["Total parcial"]) == 61.55
    formulas = openpyxl.load_workbook(io.BytesIO(bajar(cliente, u, d)))["Mediciones"]
    assert formulas["G2"].value.startswith("=IF(")
    viejo = lambda: next(x for x in cliente.get(f"{u}/documentos").json() if x["id"] == d["id"])["desactualizado"]
    assert not viejo()
    # Cambiar el diámetro es medir otra cosa: su precio no se arrastra y el Excel queda desactualizado.
    for t in tubos:
        t["dn"] = 80
    poner_red(cliente, u, [a, b, c], tubos)
    m = cliente.get(f"{u}/mediciones").json()
    assert m["total"] == 6 and any("ya no están en el plano" in x for x in m["avisos"]) and viejo()
    a = cliente.post(f"{u}/auditorias", json={"otros": [d["id"]]}).json()
    assert "documento_desactualizado" in [i["codigo"] for i in a["incidencias"]]


# ---------- lectura de planos con IA ----------

PROPUESTA = {
    "recinto": {"largo": 9, "ancho": None, "alto": None},
    "equipos": [{"tipo": "transformador", "nombre": "TRAFO 3", "x": 9, "y": 6, "z": 0, "giro": 0, "largo": 2.2, "ancho": 1.1, "alto": None},
                {"tipo": "obstaculo", "nombre": "Pilar", "x": 1, "y": 1, "z": 0, "giro": 0, "largo": 0.4, "ancho": 0.4, "alto": None}],
    "nodos": [{"clave": "a", "tipo": "suministro", "x": 0.5, "y": 0.5, "z": None}, {"clave": "b", "tipo": "boquilla", "x": 3, "y": 0.5, "z": 2.5}],
    "tramos": [{"desde": "a", "hasta": "b", "dn": None, "material": None}, {"desde": "a", "hasta": "zz", "dn": 50, "material": None}],
    "dudas": ["No se indican alturas."],
}


def subir_plano(cliente, u):
    return cliente.post(f"{u}/documentos", files={"archivo": ("planta.png", b"\x89PNG ficticio")}, data={"tipo": "Plano recibido"}).json()["id"]


def test_lectura_desactivada_sin_clave(cliente, u):
    assert cliente.get("/catalogo").json()["lectura_ia"] is False
    r = cliente.post(f"{u}/lectura", json={"documento_id": subir_plano(cliente, u)})
    assert r.status_code == 422 and "desactivada" in r.json()["detail"]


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
    """Sustituye la API de Claude por una respuesta fija. Comprueba el recorrido, no lo bien que lee la IA."""
    import anthropic
    from pydantic import SecretStr

    from app.servicios import lectura
    x = {"estado": 200, "texto": json.dumps(PROPUESTA), "stop": "end_turn", "peticiones": []}

    def contestar(q):
        x["peticiones"].append(json.loads(q.content))
        if x["estado"] != 200:
            return httpx2.Response(x["estado"], json={"type": "error", "error": {"type": "authentication_error", "message": "no"}})
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, text=respuesta_sse(x["texto"], x["stop"]))
    monkeypatch.setattr(lectura.ajustes, "clave_ia", SecretStr("clave-ficticia"))
    monkeypatch.setattr(lectura, "_cliente", lambda: anthropic.Anthropic(api_key="x", max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(contestar))))
    return x


def test_lectura_revision_y_paso_al_plano(cliente, u, ia):
    doc = subir_plano(cliente, u)
    antes = cliente.get(f"{u}/red").json()
    r = cliente.post(f"{u}/lectura", json={"documento_id": doc})
    assert r.status_code == 200, r.text
    q = r.json()
    assert len(q["tramos"]) == 1 and "descartado 1" in q["dudas"][-1]
    pedido = ia["peticiones"][0]
    assert pedido["model"] == "claude-opus-5-6" and pedido["messages"][0]["content"][0]["type"] == "image" and pedido["output_config"]["format"]["type"] == "json_schema"
    assert cliente.get(f"{u}/red").json()["version"] == antes["version"]  # leer no cambia nada
    envio = {"documento_id": doc, "version": antes["version"], "revisado_por": "Técnico Ficticio", "propuesta": q}
    r = cliente.post(f"{u}/lectura/aplicar", json=envio)
    assert r.status_code == 422 and "a: falta la altura" in r.json()["detail"] and "falta el diámetro" in r.json()["detail"]
    q["nodos"][0]["z"], q["tramos"][0]["dn"] = 2.5, 50
    r = cliente.post(f"{u}/lectura/aplicar", json=envio)
    assert r.status_code == 200, r.text
    ahora = cliente.get(f"{u}/red").json()
    assert [len(ahora[k]) - len(antes[k]) for k in ("nodos", "tramos", "equipos")] == [2, 1, 2]
    previos = {x["id"] for x in antes["equipos"]}
    nuevo = [x for x in ahora["equipos"] if x["id"] not in previos]
    trafo = next(x for x in nuevo if x["tipo"] == "transformador")
    assert trafo["referencia"] not in [x["referencia"] for x in antes["equipos"]] and [trafo["largo"], trafo["alto"]] == [2.2, None]
    assert next(x for x in nuevo if x["tipo"] == "obstaculo")["alto"] is None
    f = cliente.get(f"{u}/ficha").json()
    assert datos(f)["GEO-003"]["valor"] == 12 and any(x["dato"] == "GEO-003" and x["estado"] != "CERRADA" for x in f["discrepancias"])
    assert "revisado por Técnico Ficticio" in datos(f)[f"PCI-008-{trafo['referencia']}"]["origen"]
    assert cliente.post(f"{u}/lectura/aplicar", json=envio).status_code == 409


@pytest.mark.parametrize("cambio, texto", [({"estado": 401}, "no acepta la clave"), ({"stop": "refusal", "texto": ""}, "rechazado"),
                                           ({"stop": "max_tokens", "texto": '{"recinto"'}, "demasiados"), ({"texto": "{}"}, "formato")])
def test_lectura_fallida_se_explica(cliente, u, ia, cambio, texto):
    ia.update(cambio)
    r = cliente.post(f"{u}/lectura", json={"documento_id": subir_plano(cliente, u)})
    assert r.status_code == 422 and texto in r.json()["detail"], r.text


def test_lectura_de_dxf_envia_metros(cliente, u, ia):
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4
    doc.modelspace().add_line((1000, 1000), (13000, 1000))
    s = io.StringIO()
    doc.write(s)
    d = cliente.post(f"{u}/documentos", files={"archivo": ("planta.dxf", s.getvalue().encode())}, data={"tipo": "Plano recibido"}).json()
    assert cliente.post(f"{u}/lectura", json={"documento_id": d["id"]}).status_code == 200
    assert "[[[0.0,0.0],[12.0,0.0]]]" in ia["peticiones"][0]["messages"][0]["content"][0]["text"]


# ---------- actualización ----------

def test_actualizar_desde_la_version_anterior_conserva_los_datos(cliente):
    """Datos guardados con la estructura 0001 siguen igual después de aplicar la 0002."""
    import subprocess
    import sys

    from sqlalchemy import make_url

    from app.config import ajustes
    from tests.conftest import RAIZ
    base = make_url(ajustes.base_datos)
    nueva = base.set(database="mic_actualizacion")
    entorno = {**__import__("os").environ, "MIC_BASE_DATOS": nueva.render_as_string(hide_password=False)}
    admin = create_engine(base, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text("drop database if exists mic_actualizacion with (force)"))
        c.execute(text("create database mic_actualizacion"))
    motor = create_engine(nueva)
    try:
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "0001"], cwd=RAIZ, env=entorno, check=True, capture_output=True)
        with motor.begin() as c:
            pid = uuid.uuid4()
            c.execute(text("insert into proyecto (id, codigo, nombre, etapa, version_reglas, textos, ficha_revision, red_version, ficha_cerrada, ficha_estado) "
                           "values (:p, 'MIC-26-001', 'x', 1, '1', '{}', 1, 3, false, 'EN ELABORACIÓN')"), {"p": pid})
            c.execute(text("insert into nodo (id, proyecto_id, etiqueta, tipo, x, y, z, giro, inclinacion) values (:i, :p, 'N-01', 'union', 1, 2, 3, 0, 0)"),
                      {"i": uuid.uuid4(), "p": pid})
            antes = c.execute(text("select etiqueta, tipo, x, y, z from nodo")).all()
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=RAIZ, env=entorno, check=True, capture_output=True)
        with motor.connect() as c:
            assert c.execute(text("select etiqueta, tipo, x, y, z from nodo")).all() == antes
            assert c.execute(text("select descripcion, accesorio from nodo")).all() == [(None, None)]
    finally:
        motor.dispose()
        with admin.connect() as c:
            c.execute(text("drop database if exists mic_actualizacion with (force)"))
        admin.dispose()
