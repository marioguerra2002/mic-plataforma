"""Fallos encontrados al auditar la v0.6: que no vuelvan."""
import io
import zipfile

import pytest
from conftest import poner_textos


@pytest.fixture
def u(ejemplo):
    return f"/proyectos/{ejemplo['id']}"


def guardar_red(cliente, u, red):
    campos = {"nodos": ("id", "etiqueta", "tipo", "x", "y", "z", "giro", "inclinacion", "descripcion", "accesorio"), "tramos": ("id", "etiqueta", "desde", "hasta", "dn", "material"),
              "equipos": ("id", "etiqueta", "tipo", "referencia", "x", "y", "z", "giro", "descripcion")}
    r = cliente.put(f"{u}/red", json={"version": red["version"], **{k: [{c: x[c] for c in cs} for x in red[k]] for k, cs in campos.items()}})
    assert r.status_code == 200, r.text
    return r.json()


def quitar_boquillas(red, n):
    fuera = [x["id"] for x in red["nodos"] if x["tipo"] == "boquilla"][:n]
    return {**red, "nodos": [x for x in red["nodos"] if x["id"] not in fuera],
            "tramos": [t for t in red["tramos"] if t["desde"] not in fuera and t["hasta"] not in fuera]}


def test_la_auditoria_compara_el_plano_con_la_ficha(cliente, u):
    red = cliente.get(f"{u}/red").json()
    n = sum(x["tipo"] == "boquilla" for x in red["nodos"])
    r = cliente.post(f"{u}/ficha/cambios", json={"datos": [{"id": "DIS-006", "valor": n, "unidad": "ud", "estado": "DOCUMENTADO", "origen": "Anexo", "fecha": "2026-12-20"}]})
    assert r.status_code in (200, 201), r.text
    red = cliente.get(f"{u}/red").json()
    assert not [x for x in red["contraste"] if x["dato"] == "DIS-006"]
    red = guardar_red(cliente, u, quitar_boquillas(red, 4))
    assert [x["plano"] for x in red["contraste"] if x["dato"] == "DIS-006"] == [n - 4]
    a = cliente.post(f"{u}/auditorias", json={"memoria": None, "otros": []}).json()
    i = [x for x in a["incidencias"] if x["dato"] == "DIS-006" and x["codigo"] == "valor_distinto"]
    assert len(i) == 1 and i[0]["criticidad"] == "critico" and f"{n - 4} boquillas" in i[0]["discrepancia"] and a["puertas"]["G4"] == "NO SUPERADA"
    assert cliente.post(f"{u}/plano", json={"formatos": ["pdf"], "escala": None}).json()[0]["situacion"].startswith("BORRADOR")


@pytest.mark.parametrize("cabeceras, estado", [
    ({}, 201), ({"origin": "http://testserver"}, 201), ({"origin": "http://otra.example"}, 403), ({"origin": "null"}, 403),
    ({"origin": "http://testserver:9999"}, 403), ({"sec-fetch-site": "cross-site"}, 403),
    ({"host": "mala.example"}, 403), ({"host": "192.168.1.40:8080", "origin": "http://192.168.1.40:8080"}, 201), ({"host": "[::1]:8080"}, 201),
    ({"host": "mac-de-prueba.local:8080", "origin": "http://mac-de-prueba.local:8080"}, 201), ({"host": "localhost.mala.example"}, 403)])
def test_otra_pagina_no_puede_usar_la_plataforma(cliente, u, cabeceras, estado):
    r = cliente.post(f"{u}/ficha/revision", headers=cabeceras)
    assert r.status_code == estado or (estado == 201 and r.status_code in (200, 422)), r.text


def test_leer_desde_un_dominio_ajeno_se_rechaza(cliente):
    assert cliente.get("/proyectos", headers={"host": "mala.example"}).status_code == 403


def test_cambiar_solo_la_evidencia_deja_rastro(cliente, u):
    v = next(x["valor"] for x in cliente.get(f"{u}/ficha").json()["datos"] if x["id"] == "GEO-005")
    d = {"id": "GEO-005", "valor": v, "unidad": "m", "estado": "MEDIDO", "origen": "Láser", "fecha": "2026-12-01"}
    assert cliente.post(f"{u}/ficha/cambios", json={"datos": [d]}).status_code < 300
    antes = len(cliente.get(f"{u}/ficha").json()["cambios"])
    assert cliente.post(f"{u}/ficha/cambios", json={"motivo": "Repetida", "datos": [{**d, "origen": "Cinta", "fecha": "2026-12-15"}]}).status_code < 300
    c = cliente.get(f"{u}/ficha").json()["cambios"]
    x = next(x for x in c if "Cinta" in str(x))
    assert len(c) == antes + 1 and "Láser, 01/12/2026" in str(x) and "Cinta, 15/12/2026" in str(x) and "Repetida" in str(x)
    cliente.post(f"{u}/ficha/cambios", json={"datos": [{**d, "origen": "Cinta", "fecha": "2026-12-15"}]})
    assert len(cliente.get(f"{u}/ficha").json()["cambios"]) == antes + 1  # repetir lo mismo no anota nada


def test_dos_ventanas_no_se_pisan_la_memoria(cliente, u):
    v = cliente.get(f"{u}/memoria").json()["version"]
    assert cliente.put(f"{u}/memoria", json={"textos": {"objeto": "Uno."}, "version": v}).status_code == 200
    r = cliente.put(f"{u}/memoria", json={"textos": {"objeto": "Dos."}, "version": v})
    assert r.status_code == 409 and cliente.get(f"{u}/memoria").json()["textos"]["objeto"] == "Uno."


def test_cambiar_los_textos_deja_antigua_la_memoria(cliente, u):
    doc = cliente.post(f"{u}/memoria/generar").json()
    viejo = lambda: next(d["desactualizado"] for d in cliente.get(f"{u}/documentos").json() if d["id"] == doc["id"])
    assert viejo() is False
    assert poner_textos(cliente, u, {"objeto": "Otra redacción."}).status_code == 200
    assert viejo() is True
    a = cliente.post(f"{u}/auditorias", json={"memoria": doc["id"], "otros": []}).json()
    assert any("Los textos de la memoria han cambiado" in i["discrepancia"] for i in a["incidencias"])


def test_excel_que_ocupa_demasiado_al_abrirlo(cliente, u):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"<c><v>1</v></c>" * 2_000_000)
    assert len(b.getvalue()) < 200_000
    for ruta in (f"{u}/hoja-de-datos", "/proyectos/importar"):
        r = cliente.post(ruta, files={"archivo": ("bomba.xlsx", b.getvalue())})
        assert r.status_code == 422 and "demasiado contenido" in r.json()["detail"], r.text
