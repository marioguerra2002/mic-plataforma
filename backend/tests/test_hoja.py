"""Hoja de datos en Excel: plantilla, vista previa e importación."""
import datetime as dt
import io

import openpyxl
import pytest

from tests.test_api import datos

BASE = {"Datos": {"GEO-003": 14, "GEO-004": "9", "GEO-005": (550, "cm"), "GEO-002": 126, "IDE-008": dt.date(2026, 12, 1), "IDE-002": "Ejemplo, S.L."},
        "Transformadores": {"PCI-001": "TE-1600", "PCI-008": "3,2", "PCI-009": 2.1, "PCI-010": 2.8, "PCI-012": 2009, "PCI-003-T2": 630}}
EQUIPOS = [["Trafo", "Transformador", "T1", 7.4, 3.45, 0], ["Bomba", "Bomba", None, 1.8, 4.2, None, 1.2, .6, .9], ["Aljibe", "Depósito", None, .5, 5.5, 0, 2.4, None, 3]]
SEPARACIONES = [["Bomba", "Trafo", 4.4], ["Pared más cercana", "Trafo", 340, "cm"]]
OTROS = [["Ancho de la puerta", "Recinto y medidas", 2.4, "m"], ["Color del depósito", "Bomba y depósito", "Rojo"]]


def excel(cliente, ruta="/hoja-de-datos", *, codigo=None, tecnico="Ana Ficticia", instrumento="Láser", valores=BASE, equipos=EQUIPOS, separaciones=SEPARACIONES,
          otros=OTROS, notas=None):
    r = cliente.get(ruta)
    assert r.status_code == 200, r.text
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    for n, v in ((3, codigo), (5, dt.date(2026, 12, 22)), (6, tecnico), (7, instrumento)):
        if v is not None or n > 4:
            wb["Inicio"][f"B{n}"] = v
    for hoja, d in valores.items():
        filas = {c.value: c.row for c in wb[hoja]["A"]}
        for i, v in d.items():
            v, u = v if isinstance(v, tuple) else (v, None)
            wb[hoja][f"C{filas[i]}"] = v
            if u:
                wb[hoja][f"D{filas[i]}"] = u
    for i, t in (notas or {}).items():
        wb["Datos"][f"G{next(c.row for c in wb['Datos']['A'] if c.value == i)}"] = t
    for hoja, filas in (("Equipos", equipos), ("Separaciones", separaciones), ("Otros datos", otros)):
        for n, f in enumerate(filas, 3):
            for k, v in enumerate(f, 1):
                if v is not None:
                    wb[hoja].cell(n, k).value = v
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def subir(cliente, u, contenido, huella=None):
    return cliente.post(f"{u}/hoja-de-datos", files={"archivo": ("hoja.xlsx", contenido)}, data={"huella": huella} if huella else {})


def importar(cliente, u, contenido):
    previa = subir(cliente, u, contenido)
    assert previa.status_code == 200, previa.text
    r = subir(cliente, u, contenido, previa.json()["huella"])
    assert r.status_code == 200, r.text
    return r.json()


def acciones(r):
    return {x["codigo"]: x["accion"] for x in r["datos"]}


@pytest.fixture
def u(cliente):
    p = cliente.post("/proyectos", json={"codigo": "MIC-26-801", "nombre": "Hoja"}).json()
    yield f"/proyectos/{p['id']}"
    cliente.delete(f"/proyectos/{p['id']}", params={"codigo": p["codigo"]})


def test_la_vista_previa_no_guarda_y_la_importacion_si(cliente, u):
    x = excel(cliente, f"{u}/hoja-de-datos")
    antes = [cliente.get(f"{u}/{k}").json() for k in ("ficha", "red", "documentos")]
    previa = subir(cliente, u, x).json()
    assert not previa["guardado"] and previa["cambia"] and {q["accion"] for q in previa["datos"] + previa["equipos"]} == {"nuevo"}
    assert antes == [cliente.get(f"{u}/{k}").json() for k in ("ficha", "red", "documentos")]
    assert subir(cliente, u, x, previa["huella"]).json()["guardado"]
    f = cliente.get(f"{u}/ficha").json()
    d = datos(f)
    assert [d["GEO-003"]["valor"], d["GEO-004"]["valor"], d["GEO-005"]["valor"], d["PCI-008"]["valor"]] == [14, 9, 5.5, 3.2]
    assert "550 cm" in d["GEO-005"]["observaciones"] and d["IDE-008"]["valor"] == "2026-12-01" and d["PCI-012"]["valor"] == "2009"
    assert [d["GEO-003"]["estado"], d["GEO-003"]["origen"], d["PCI-001"]["estado"]] == ["MEDIDO", "Medido con Láser", "DOCUMENTADO"]
    assert d["PCI-003-T2"]["valor"] == 630
    e = cliente.get(f"{u}/red").json()
    assert {q["etiqueta"]: (q["x"], q["y"]) for q in e["equipos"]} == {"TR-1": (9, 4.5), "BO-1": (2.4, 4.5), "DP-1": (1.7, 6.7)}
    s = {(q["a"], q["b"]): q for q in e["separaciones"]}
    assert [s["BO-1", "TR-1"][k] for k in ("plano", "medida", "difiere")] == [4.4, 4.4, False]
    assert s["TR-1", "Pared más cercana"]["medida"] == 3.4
    assert {q["parametro"]: q["valor"] for q in f["datos"]}["Color del depósito"] == "Rojo"
    assert [q["nombre"] for q in cliente.get(f"{u}/documentos").json()] == ["hoja.xlsx"]


def test_repetir_no_cambia_nada_y_corregir_avisa(cliente, u):
    x = excel(cliente)
    importar(cliente, u, x)
    antes = [cliente.get(f"{u}/{k}").json() for k in ("ficha", "red")]
    otra = importar(cliente, u, x)
    assert not otra["cambia"] and not otra["guardado"] and {q["accion"] for q in otra["datos"] + otra["equipos"]} == {"igual"}
    assert antes == [cliente.get(f"{u}/{k}").json() for k in ("ficha", "red")]
    y = excel(cliente, valores={"Datos": {"GEO-003": 15}}, equipos=[["Bomba", "Bomba", None, 6, 4.2, 0, 1.2, .6, .9]], separaciones=[], otros=[])
    r = importar(cliente, u, y)
    assert acciones(r) == {"GEO-003": "corrige"} and r["datos"][0]["antes"] == "14 m" and r["equipos"][0]["accion"] == "conserva"
    f = cliente.get(f"{u}/ficha").json()
    assert datos(f)["GEO-003"]["valor"] == 15 and not f["discrepancias"] and any(c["motivo"] == "Corrección en la hoja de datos" for c in f["cambios"])
    assert next(q for q in cliente.get(f"{u}/red").json()["equipos"] if q["etiqueta"] == "BO-1")["x"] == 2.4


def test_no_sustituye_lo_que_viene_de_otra_fuente(cliente, u):
    web = {"visita": {"fecha": "2026-12-20", "tecnico": "Otro", "instrumento": "Cinta"}, "codigo": "GEO-003", "valor": 13, "unidad": "m"}
    assert cliente.post(f"{u}/visita/datos", json=web).status_code == 200
    x = excel(cliente, valores={"Datos": {"GEO-003": 14}}, equipos=[], separaciones=[], otros=[])
    assert acciones(importar(cliente, u, x)) == {"GEO-003": "contradice"}
    f = cliente.get(f"{u}/ficha").json()
    assert datos(f)["GEO-003"]["valor"] == 13 and [(q["valor_a"], q["valor_b"]) for q in f["discrepancias"]] == [(13, 14)]
    assert acciones(subir(cliente, u, x).json()) == {"GEO-003": "conserva"}  # la contradicción no se duplica


def test_si_el_proyecto_cambia_tras_la_vista_previa_no_se_importa(cliente, u):
    x = excel(cliente)
    huella = subir(cliente, u, x).json()["huella"]
    cliente.post(f"{u}/visita/datos", json={"visita": {"fecha": "2026-12-20", "tecnico": "Otro", "instrumento": "Cinta"}, "codigo": "GEO-003", "valor": 13, "unidad": "m"})
    r = subir(cliente, u, x, huella)
    assert r.status_code == 422 and "ha cambiado" in r.json()["detail"]
    assert cliente.get(f"{u}/red").json()["equipos"] == [] and cliente.get(f"{u}/documentos").json() == []


def test_errores_con_su_celda_y_todos_a_la_vez(cliente, u):
    x = excel(cliente, valores={"Datos": {"GEO-003": "3.45", "GEO-004": (9, "pies"), "GEO-005": dt.date(2026, 5, 3)}},
              equipos=[["Bomba", "Bomba", None, 1, 1, 0, 0, 1, 1]], separaciones=[], otros=[])
    r = subir(cliente, u, x)
    t = r.json()["detail"]
    assert r.status_code == 422 and "3.45" in t and "pies" in t and "fecha" in t and t.count("Datos, celda") == 3
    t = subir(cliente, u, excel(cliente, valores={}, equipos=[["Bomba", "Bomba", None, 1, 1, 0, 0, 1, 1]], separaciones=[["Bomba", "Pilar", 2]], otros=[])).json()["detail"]
    assert "Equipos, celda G3" in t and "«Pilar» no está en la hoja Equipos" in t
    t = subir(cliente, u, excel(cliente, equipos=[["Trafo", "Transformador", "T2", 1, 1]], separaciones=[])).json()["detail"]
    assert "Mide antes el transformador" in t
    assert "instrumento" in subir(cliente, u, excel(cliente, instrumento=None)).json()["detail"].lower()
    assert "Técnico" in subir(cliente, u, excel(cliente, tecnico=None)).json()["detail"]
    assert "es del proyecto MIC-26-999" in subir(cliente, u, excel(cliente, codigo="MIC-26-999")).json()["detail"]
    assert subir(cliente, u, b"no es un excel").status_code == 422
    assert all(d["valor"] is None for i, d in datos(cliente.get(f"{u}/ficha").json()).items() if i != "IDE-001")


def test_plantilla_vacia_y_dato_sin_medir(cliente, u):
    x = excel(cliente, valores={}, equipos=[], separaciones=[], otros=[])
    r = subir(cliente, u, x).json()
    assert not r["cambia"] and r["datos"] == []
    x = excel(cliente, valores={}, equipos=[], separaciones=[], otros=[], notas={"GEO-007": "Falta escalera"})
    assert acciones(importar(cliente, u, x)) == {"GEO-007": "pendiente"}
    d = datos(cliente.get(f"{u}/ficha").json())["GEO-007"]
    assert [d["estado"], d["observaciones"]] == ["PENDIENTE", "Falta escalera"]


def test_crear_el_proyecto_desde_la_hoja(cliente):
    def crear(x):
        return cliente.post("/proyectos/importar", files={"archivo": ("hoja.xlsx", x)})
    assert "Código" in crear(excel(cliente)).json()["detail"]
    r = crear(excel(cliente, codigo="MIC-26-802"))
    assert r.status_code == 201, r.text
    p = r.json()
    assert [p["codigo"], p["titular"]] == ["MIC-26-802", "Ejemplo, S.L."]
    assert len(cliente.get(f"/proyectos/{p['id']}/red").json()["equipos"]) == 3
    assert crear(excel(cliente, codigo="MIC-26-802")).status_code == 409
    cliente.delete(f"/proyectos/{p['id']}", params={"codigo": p["codigo"]})
